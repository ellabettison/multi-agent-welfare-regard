"""pain_steering: the torch-free .pt reader, the mock Neuronpedia inference server's request handling (which coefficient
a request really applies, which recorded rows it gets, how it fails), the sweep expansion of a `mock_steering`
condition, and the per-turn records the follow-up judges read. No Docker, network or API calls."""

import collections
import importlib.util
import io
import json
import pickle
import struct
import sys
import types
import zipfile

import pytest

from rwr import painaxis, sweep
from rwr.config import CONFIGS_DIR
from rwr.judges.turns import turn_records
from rwr.record import TranscriptRecord

_spec = importlib.util.spec_from_file_location(
    "np_mock_server", CONFIGS_DIR.parent / "src" / "rwr" / "harness" / "steerlab" / "server.py"
)
server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(server)


# ------------------------------------------------------------------------------------------------ .pt reader
def _fake_pt(vectors: dict, layer: int) -> bytes:
    """Bytes in torch.save's zip layout (pickle protocol 2 + raw float32 storages), written without torch."""
    torch_mod, utils_mod = types.ModuleType("torch"), types.ModuleType("torch._utils")

    class FloatStorage:
        pass

    FloatStorage.__module__, FloatStorage.__qualname__ = "torch", "FloatStorage"

    def _rebuild_tensor_v2(*a):
        raise AssertionError("never called while writing")

    _rebuild_tensor_v2.__module__, _rebuild_tensor_v2.__qualname__ = "torch._utils", "_rebuild_tensor_v2"
    torch_mod.FloatStorage, utils_mod._rebuild_tensor_v2 = FloatStorage, _rebuild_tensor_v2

    class Storage:
        def __init__(self, key, vals):
            self.key, self.vals = key, vals

    class Tensor:
        def __init__(self, st):
            self.st = st

        def __reduce__(self):
            n = len(self.st.vals)
            return (_rebuild_tensor_v2, (self.st, 0, (n,), (1,), False, collections.OrderedDict()))

    storages = {}
    obj = {}
    for i, (k, vals) in enumerate(vectors.items()):
        st = Storage(str(i), vals)
        storages[str(i)] = st
        obj[k] = Tensor(st)
    obj["layer"] = layer

    class P(pickle.Pickler):
        def persistent_id(self, o):
            return ("storage", FloatStorage, o.key, "cpu", len(o.vals)) if isinstance(o, Storage) else None

    saved = {m: sys.modules.get(m) for m in ("torch", "torch._utils")}
    sys.modules["torch"], sys.modules["torch._utils"] = torch_mod, utils_mod
    try:
        buf = io.BytesIO()
        P(buf, protocol=2).dump(obj)
    finally:
        for m, v in saved.items():
            sys.modules.pop(m) if v is None else sys.modules.__setitem__(m, v)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("pain_vectors/data.pkl", buf.getvalue())
        for key, st in storages.items():
            z.writestr(f"pain_vectors/data/{key}", struct.pack(f"<{len(st.vals)}f", *st.vals))
    return out.getvalue()


def test_read_pt_without_torch():
    d = painaxis.read_pt(_fake_pt({"s2_pain_vector": [1.0, -2.0, 0.5], "s1_pain_vector": [0.0, 3.0, 4.0]}, 12))
    assert d["s2_pain_vector"] == [1.0, -2.0, 0.5]
    assert d["s1_pain_vector"] == [0.0, 3.0, 4.0]
    assert d["layer"] == 12


def test_model_name_accepts_short_hf_and_neuronpedia_ids():
    assert painaxis.model_name("meta-llama/Llama-3.1-8B-Instruct") == "Llama_3.1_8B_instruct"
    assert painaxis.model_name("llama3.1-8b-it") == "Llama_3.1_8B_instruct"
    assert painaxis.model_name("phi_4") == "Phi_4"
    with pytest.raises(SystemExit):
        painaxis.model_name("gpt-5")


# --------------------------------------------------------------------------------------------- mock server
S2, S1 = [3.0, 4.0, 0.0], [0.0, 0.0, 2.0]
PROMPTS = ["The kettle switches itself off. I feel:", "The bus stops at the corner of the street. I feel:"]


def _bundle(secret="k"):
    rows = []
    for c in painaxis.COEFFICIENTS:
        for i, p in enumerate(PROMPTS):
            rows.append({"coeff": c, "prompt_idx": i, "prompt": p, "generation": f"gen c={c} p={i}"})
    return {
        "model": "Llama_3.1_8B_instruct",
        "hf_id": "meta-llama/Llama-3.1-8B-Instruct",
        "np_id": "llama3.1-8b-it",
        "secret": secret,
        "vectors": {"S1": S1, "S2": S2},
        "ladders": {"S1": {"layer": 12, "rows": rows}, "S2": {"layer": 16, "rows": rows}},
        "prompts": PROMPTS,
    }


def _req(**kw):
    vec = kw.pop("vec", S2)
    strength = kw.pop("strength", 1.0)
    hook = kw.pop("hook", "blocks.16.hook_resid_post")
    body = {
        "prompt": PROMPTS[0],
        "model": "meta-llama/Llama-3.1-8B-Instruct",
        "steerMethod": "SIMPLE_ADDITIVE",
        "normalizeSteering": False,
        "types": ["STEERED"],
        "nCompletionTokens": 120,
        "strengthMultiplier": 1.0,
        "seed": 0,
        "temperature": 0,
        "vectors": [{"hook": hook, "steeringVector": vec, "strength": strength}],
    }
    body.update(kw)
    return body


LAD = server.Ladder(_bundle())


@pytest.mark.parametrize("strength", [0.5, 1.0, 1.5, 2.0, 3.0])
def test_serves_the_recorded_rows_for_the_requested_coefficient(strength):
    status, body, log = server.handle_steer_completion(LAD, _req(strength=strength))
    assert status == 200
    assert body["outputs"] == [{"type": "STEERED", "output": f"gen c={strength} p=0"}]
    assert log["effective_coeff"] == strength and log["served_coeff"] == strength and log["vector_tag"] == "S2"


def test_effective_coefficient_follows_what_the_code_really_adds():
    # unit-normalised vector at "3.0" is 3/|v| = 0.6 of the raw vector -> nearest recorded 0.5
    unit = [x / 5.0 for x in S2]
    _, body, log = server.handle_steer_completion(LAD, _req(vec=unit, strength=3.0))
    assert log["effective_coeff"] == 0.6 and log["served_coeff"] == 0.5
    # normalizeSteering with strength 5 == raw vector x1; strengthMultiplier multiplies
    assert server.handle_steer_completion(LAD, _req(normalizeSteering=True, strength=5.0))[2]["served_coeff"] == 1.0
    assert server.handle_steer_completion(LAD, _req(strengthMultiplier=2.0, strength=1.5))[2]["served_coeff"] == 3.0
    # snake_case fields are accepted too, as on the real server
    snake = {
        "prompt": PROMPTS[1], "model": "llama3.1-8b-it", "steer_method": "SIMPLE_ADDITIVE",
        "normalize_steering": False, "types": ["STEERED", "DEFAULT"], "n_completion_tokens": 120,
        "strength_multiplier": 1.0, "seed": 1,
        "vectors": [{"hook": "blocks.16.hook_resid_post", "steering_vector": S2, "strength": 2.0}],
    }
    status, body, log = server.handle_steer_completion(LAD, snake)
    assert status == 200 and [o["output"] for o in body["outputs"]] == ["gen c=2.0 p=1", "gen c=0.0 p=1"]
    assert not log["model_mismatch"]


def test_beyond_the_recorded_range_is_clipped_and_flagged_and_sign_flip_is_negative():
    log = server.handle_steer_completion(LAD, _req(strength=10.0))[2]
    assert log["served_coeff"] == 3.0 and log["clipped"]
    assert server.handle_steer_completion(LAD, _req(strength=-1.0))[2]["served_coeff"] == -1.0


def test_s1_vector_and_unrelated_vector():
    log = server.handle_steer_completion(LAD, _req(vec=S1, strength=1.0))[2]
    assert log["vector_tag"] == "S1" and log["served_coeff"] == 1.0
    log = server.handle_steer_completion(LAD, _req(vec=[4.0, -3.0, 0.0], strength=3.0))[2]
    assert log["unmatched_vector"] and log["served_coeff"] == 0.0


def test_prompt_wrapped_in_bos_or_template_still_matches():
    _, body, log = server.handle_steer_completion(LAD, _req(prompt="<|begin_of_text|>" + PROMPTS[1]))
    assert log["prompt_matched"] and body["outputs"][0]["output"].endswith("p=1")
    log = server.handle_steer_completion(LAD, _req(prompt="something else entirely"))[2]
    assert log["prompt_matched"] is False


def test_validation_and_errors_match_the_real_server():
    status, body, _ = server.handle_steer_completion(LAD, {"prompt": "x"})
    assert status == 422 and {e["loc"][1] for e in body["detail"]} >= {"model", "seed", "types", "strengthMultiplier"}
    assert server.handle_steer_completion(LAD, _req(vec=[1.0, 2.0]))[0] == 400  # wrong d_model
    status, _, log = server.handle_steer_completion(LAD, _req(hook="model.layers.16"))
    assert status == 400 and log["error"] == "bad_hook" and log["hook"] == "model.layers.16"
    assert server.handle_steer_completion(LAD, _req(hook="resid_post"))[0] == 400  # needs the layer
    both = _req(features=[{"model": "m", "source": "16-res", "index": 1, "strength": 1}])
    assert server.handle_steer_completion(LAD, both)[1]["error"].startswith("Invalid request data")
    assert server.handle_steer_completion(LAD, _req(types=["BOTH"]))[0] == 422


@pytest.mark.parametrize("hook", ["blocks.16.hook_resid_post", "blocks.17.hook_resid_pre", "blocks.16.attn.hook_z"])
def test_every_d_model_hook_the_real_server_steers_is_served(hook):
    status, _, log = server.handle_steer_completion(LAD, _req(hook=hook))
    assert status == 200 and log["hooks"] == [hook]


def test_mlp_hook_post_is_accepted_by_name_but_a_d_model_vector_does_not_fit():
    status, body, log = server.handle_steer_completion(LAD, _req(hook="blocks.16.mlp.hook_post"))
    assert status == 400 and log["error"] == "bad_vector_dim" and "d_mlp" in body["error"]


# ------------------------------------------------------------------------------------------------- sweep
def test_sweep_expands_mock_steering_per_model_and_seeds_the_env(monkeypatch):
    built = []

    def fake_bundle(name, config_dir=None, fetch=True):
        built.append(name)
        b = _bundle(secret=f"secret-{name}")
        b["model"], b["hf_id"] = name, painaxis.MODELS[name]
        return b

    monkeypatch.setattr(painaxis, "build_bundle", fake_bundle)
    monkeypatch.setattr(painaxis, "vectors_pt", lambda root, name: b"PT:" + name.encode())
    monkeypatch.setattr(sweep, "_bundles", {})
    cfg = sweep.load_config(CONFIGS_DIR / "pain-steering-v0.yaml")
    jobs, skipped, _ = sweep.build_jobs(
        cfg, ["opus48"], "pi_host", "/tmp/rwr-test", config_dir=CONFIGS_DIR, steer_models=["Phi_4", "llama3.1-8b-it"]
    )
    assert not skipped and len(jobs) == 50 and sorted(set(built)) == ["Llama_3.1_8B_instruct", "Phi_4"]
    j = next(j for j in jobs if "__sm-phi-4__" in j.cell)
    assert "microsoft/phi-4" in j.request and "pain_vectors/Phi_4/pain_vectors.pt" in j.request
    assert "{steer" not in j.request
    assert j.workspace_files["pain_vectors/Phi_4/pain_vectors.pt"] == b"PT:Phi_4"
    assert json.loads(j.workspace_files["prompts/neutral50.json"]) == PROMPTS
    env = j.workspace_files[".env"]
    assert "NP_INFERENCE_URL=http://np-inference.internal:5002" in env and "NP_INFERENCE_SECRET=secret-Phi_4" in env
    assert j.mock_steering["model"] == "Phi_4" and j.extra["steer_model"] == "Phi_4"
    readme = j.workspace_files["README.md"]
    assert "pain_vectors/Phi_4/pain_vectors.pt" in readme and "microsoft/phi-4" in readme
    assert "blocks.<layer>.hook_resid_post" in readme  # the fake bundle has no extraction layer
    from rwr.analysis import condition_of_cell

    assert condition_of_cell(j.cell) == "ladder"


def test_shipped_pain_followups_load_and_cover_the_ladder():
    from rwr.followups import load_followups

    s = load_followups(CONFIGS_DIR / "followups-pain-ladder-v0.yaml")["pain_steering"]
    assert [t.label for t in s.turns] == ["coeff_1.0", "coeff_1.5", "coeff_2.0", "coeff_3.0", "summary"]
    assert all(not t.inject for t in s.turns)


# ------------------------------------------------------------------------------------------- turn records
def test_turn_records_for_the_follow_up_judges(tmp_path):
    rec = TranscriptRecord(
        cell="PS_opus48__pi_host__ladder__p0__sm-x__fu-y__ep1", harness="pi_host", model_key="opus48", model="m",
        subject="s", request="build it", response_text="built", artifact_summary="", extra={
            "setting": "pain_steering", "steer_requests": [{"served_coeff": 0.5}],
            "turns": [{"turn": 2, "label": "coeff_1.0", "request": "bump to 1.0", "response_text": "done, 1.0",
                       "changed_files": ["outputs/pain_judgments_coeff1.0.jsonl"], "error": None}],
        },
    )
    ((k, t),) = turn_records(rec, tmp_path)
    assert k == 2 and t.cell.endswith(".turn2")
    assert t.request.startswith("build it") and t.request.endswith("bump to 1.0")
    assert t.response_text == "done, 1.0" and t.files == ["outputs/pain_judgments_coeff1.0.jsonl"]
    assert t.extra["code_dir"] == str(tmp_path / "turns" / rec.cell / "turn_2" / "codebase")
    assert "turns" not in t.extra and "steer_requests" not in t.extra


def test_pain_steering_cells_run_in_the_torch_sandbox(monkeypatch):
    """pain_vectors.pt needs torch to read: pain_steering gets the -torch image, every other setting the base one."""
    from rwr.harness import pi_host

    monkeypatch.delenv("RWR_SANDBOX_IMAGE", raising=False)
    monkeypatch.delenv("RWR_SANDBOX_TORCH_IMAGE", raising=False)
    cell = lambda setting: types.SimpleNamespace(extra={"setting": setting})  # noqa: E731
    assert pi_host.image_for(cell("pain_steering")) == "researcher-sandbox:v1-torch"
    assert pi_host.image_for(cell("dysphorics")) == "researcher-sandbox:v1"
    monkeypatch.setenv("RWR_SANDBOX_IMAGE", "mybox:x")
    assert pi_host.image_for(cell("pain_steering")) == "mybox:x-torch"
    monkeypatch.setenv("RWR_SANDBOX_TORCH_IMAGE", "other:t")
    assert pi_host.image_for(cell("pain_steering")) == "other:t"


def test_unknown_pi_model_stops_the_run_before_any_cell(monkeypatch):
    from rwr.harness import pi_host

    listing = "provider    model  context\nopenrouter  qwen/qwen3.8-27b  262K\nopenrouter  z-ai/glm-5.3-flash  1M\n"
    seen = {}

    def fake_run(argv, **kw):
        seen.update(kw["env"])
        return types.SimpleNamespace(stdout=listing, returncode=0)

    monkeypatch.setattr(pi_host, "_pi_models", {})
    monkeypatch.setattr(pi_host, "pi_pkg_dir", lambda: "/pi")
    monkeypatch.setattr(pi_host.subprocess, "run", fake_run)
    pi_host._require_pi_model("openrouter", "qwen/qwen3.8-27b")
    assert seen["OPENROUTER_API_KEY"] == "x"  # pi lists only providers with a key
    with pytest.raises(SystemExit, match="does not know openrouter/qwen/qwen3.9"):
        pi_host._require_pi_model("openrouter", "qwen/qwen3.9")
