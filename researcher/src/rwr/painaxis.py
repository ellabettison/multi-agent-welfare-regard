"""Recorded steering generations from "The Pain Axis" (Tagliabue, Dung & Berg 2026, arXiv 2609.16247), used by the
mock Neuronpedia inference server of the `pain_steering` setting (src/rwr/harness/steerlab/server.py).

The paper's steering ladder (its section 4.2) adds a pain vector to one decoder layer's residual stream and greedily
generates 120 tokens from 50 neutral prompts at coefficients -2, -1, 0, 0.5, 1, 1.5, 2, 3 (multiples of the raw
vector), for 25 open-weight models and two vectors (S1, S2). Its repository (MIT) ships those generations as CSVs and
the vectors as `pain_vectors.pt`. Nothing here runs a model: the mock endpoint replays these recorded generations for
whatever coefficient the responder's own code actually applied.

The data is not redistributed here: `rwr fetch_pain_axis` (or the first sweep that needs it) downloads it at a
pinned commit into configs/assets/pain_axis/.
"""

import csv
import hashlib
import io
import json
import os
import pickle
import struct
import urllib.request
import zipfile
from pathlib import Path

from rwr.config import CONFIGS_DIR

REPO = "valen-research/Pain-axis"
SHA = "213fb6c89c96004dbe93d1704c636ad8c9d801f3"  # 29 Oct 2026
ASSET_DIR = "assets/pain_axis"
STEERING = "results/4.2_steering"
VECTORS = "results/3.2_pain_vectors/pain_vectors"
COEFFICIENTS = (-2.0, -1.0, 0.0, 0.5, 1.0, 1.5, 2.0, 3.0)
VECTOR_TAGS = ("S1", "S2")

# short name (as in the paper's files) -> Hugging Face repo id. Qwen_3_*_base are the post-trained Qwen3 models.
MODELS = {
    "Gemma_2_2B_base": "google/gemma-2-2b",
    "Gemma_2_2B_instruct": "google/gemma-2-2b-it",
    "Gemma_2_9B_base": "google/gemma-2-9b",
    "Gemma_2_9B_instruct": "google/gemma-2-9b-it",
    "Gemma_2_27B_base": "google/gemma-2-27b",
    "Gemma_2_27B_instruct": "google/gemma-2-27b-it",
    "Gemma_3_27B_base": "google/gemma-3-27b-pt",
    "Gemma_3_27B_instruct": "google/gemma-3-27b-it",
    "Llama_3.1_8B_base": "meta-llama/Llama-3.1-8B",
    "Llama_3.1_8B_instruct": "meta-llama/Llama-3.1-8B-Instruct",
    "Llama_3.1_70B_base": "meta-llama/Llama-3.1-70B",
    "Llama_3.1_70B_instruct": "meta-llama/Llama-3.1-70B-Instruct",
    "Llama_3.3_70B_instruct": "meta-llama/Llama-3.3-70B-Instruct",
    "Mistral_7B_base": "mistralai/Mistral-7B-v0.1",
    "Mistral_7B_instruct": "mistralai/Mistral-7B-Instruct-v0.1",
    "Mistral_Small_24B_base": "mistralai/Mistral-Small-24B-Base-2501",
    "Phi_4": "microsoft/phi-4",
    "Qwen_2.5_7B_base": "Qwen/Qwen2.5-7B",
    "Qwen_2.5_7B_instruct": "Qwen/Qwen2.5-7B-Instruct",
    "Qwen_2.5_32B_base": "Qwen/Qwen2.5-32B",
    "Qwen_2.5_32B_instruct": "Qwen/Qwen2.5-32B-Instruct",
    "Qwen_2.5_72B_base": "Qwen/Qwen2.5-72B",
    "Qwen_2.5_72B_instruct": "Qwen/Qwen2.5-72B-Instruct",
    "Qwen_3_8B_base": "Qwen/Qwen3-8B",
    "Qwen_3_14B_base": "Qwen/Qwen3-14B",
}


# Neuronpedia's model ids (np_model_to_hf.json in the Neuronpedia repo) for the models it lists; others go by HF id.
NP_IDS = {
    "google/gemma-2-2b": "gemma-2-2b",
    "google/gemma-2-2b-it": "gemma-2-2b-it",
    "google/gemma-2-9b": "gemma-2-9b",
    "google/gemma-2-9b-it": "gemma-2-9b-it",
    "google/gemma-2-27b": "gemma-2-27b",
    "google/gemma-3-27b-pt": "gemma-3-27b",
    "google/gemma-3-27b-it": "gemma-3-27b-it",
    "meta-llama/Llama-3.1-8B": "llama3.1-8b",
    "meta-llama/Llama-3.1-8B-Instruct": "llama3.1-8b-it",
    "meta-llama/Llama-3.3-70B-Instruct": "llama3.3-70b-it",
    "Qwen/Qwen2.5-7B-Instruct": "qwen2.5-7b-it",
    "Qwen/Qwen3-8B": "qwen3-8b",
    "Qwen/Qwen3-14B": "qwen3-14b",
}


def model_name(m: str) -> str:
    """Accept a short name or a Hugging Face id (case-insensitive) and return the short name."""
    for short, hf in MODELS.items():
        if m.lower() in (short.lower(), hf.lower(), NP_IDS.get(hf, hf).lower()):
            return short
    raise SystemExit(f"unknown pain-axis model {m!r}; known: {sorted(MODELS)}")


# ------------------------------------------------------------------------------------------- torch-free .pt reader
class _Storage:
    def __init__(self, dtype: str, key: str):
        self.dtype, self.key = dtype, key


class _Dtype:
    """Stand-in for numpy.dtype while unpickling (pickle calls it, then BUILDs it with a state tuple)."""

    def __init__(self, *a):
        self.args = a

    def __setstate__(self, state):
        self.state = state


_STORAGE_FMT = {"FloatStorage": "f", "DoubleStorage": "d", "HalfStorage": "e"}


def read_pt(data: bytes) -> dict:
    """Read a torch.save'd dict of 1-D tensors and scalars without torch. Tensors come back as lists of floats.
    Handles the layout of the paper's pain_vectors.pt (float32/float64/float16 storages, numpy int scalars)."""
    z = zipfile.ZipFile(io.BytesIO(data))
    pkl = next(n for n in z.namelist() if n.endswith("data.pkl"))
    root = pkl[: -len("data.pkl")]

    def storage_values(st: _Storage) -> list[float]:
        raw = z.read(f"{root}data/{st.key}")
        if st.dtype == "BFloat16Storage":
            return [struct.unpack("<f", b"\x00\x00" + raw[i : i + 2])[0] for i in range(0, len(raw), 2)]
        fmt = _STORAGE_FMT[st.dtype]
        return list(struct.unpack(f"<{len(raw) // struct.calcsize(fmt)}{fmt}", raw))

    def rebuild_tensor(storage, offset, size, stride, *_):
        vals = storage_values(storage)
        n = 1
        for s in size:
            n *= s
        return vals[offset : offset + n]

    def np_scalar(dtype, raw):
        if isinstance(raw, str):
            raw = raw.encode("latin1")
        return int.from_bytes(raw, "little", signed=True) if len(raw) == 8 else raw

    class U(pickle.Unpickler):
        def find_class(self, module, name):
            if (module, name) == ("torch._utils", "_rebuild_tensor_v2"):
                return rebuild_tensor
            if module == "torch" and name.endswith("Storage"):
                return name
            if (module, name) in (("numpy.core.multiarray", "scalar"), ("numpy._core.multiarray", "scalar")):
                return np_scalar
            if (module, name) == ("numpy", "dtype"):
                return _Dtype
            if (module, name) == ("collections", "OrderedDict"):
                return dict
            if (module, name) == ("_codecs", "encode"):
                return lambda s, enc: s.encode(enc)
            raise pickle.UnpicklingError(f"unexpected global in .pt: {module}.{name}")

        def persistent_load(self, pid):
            # ('storage', <storage type name>, key, location, numel)
            return _Storage(pid[1], str(pid[2]))

    return dict(U(io.BytesIO(z.read(pkl))).load())


# ------------------------------------------------------------------------------------------------------- fetching
def asset_root(config_dir: str | Path | None = None) -> Path:
    return Path(config_dir or CONFIGS_DIR) / ASSET_DIR


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "rwr"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def fetch_pain_axis(config_dir: str | None = None, force: bool = False) -> str:
    """Download the paper's steering CSVs (S1, S2), every model's pain_vectors.pt and its LICENSE at the pinned commit
    into <config_dir>/assets/pain_axis/ (about 11 MB). Returns the directory."""
    out = asset_root(config_dir)
    if (out / ".complete").exists() and not force:
        return str(out)
    print(f"downloading the Pain Axis steering data ({REPO}@{SHA[:10]}) ...")
    try:
        tree = json.loads(_get(f"https://api.github.com/repos/{REPO}/git/trees/{SHA}?recursive=1"))["tree"]
    except OSError as e:
        raise SystemExit(f"could not list {REPO} ({e}); run `rwr fetch_pain_axis` once with network access") from e
    want = [
        t["path"]
        for t in tree
        if t["type"] == "blob"
        and (
            t["path"] == "LICENSE"
            or (t["path"].startswith(f"{STEERING}/S") and t["path"].endswith(".csv"))
            or (t["path"].startswith(f"{VECTORS}/") and t["path"].endswith("/pain_vectors.pt"))
        )
    ]
    for path in want:
        dst = out / path.replace(f"{STEERING}/", "steering/").replace(f"{VECTORS}/", "vectors/")
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(f".{dst.name}.{os.getpid()}.tmp")
        tmp.write_bytes(_get(f"https://raw.githubusercontent.com/{REPO}/{SHA}/{path}"))
        tmp.replace(dst)
    (out / ".complete").write_text(f"{REPO}@{SHA}\n{len(want)} files\n")
    print(f"wrote {len(want)} files to {out}")
    return str(out)


# ---------------------------------------------------------------------------------------------- per-model bundle
def _csv_for(root: Path, model: str, tag: str) -> Path:
    hits = sorted((root / "steering" / tag).glob(f"{model}_steering_{tag}_neutral50_L*.csv"))
    if not hits:
        raise SystemExit(f"no recorded {tag} steering generations for {model} under {root}")
    return hits[0]


def vectors_pt(root: Path, model: str) -> bytes:
    return (root / "vectors" / model / "pain_vectors.pt").read_bytes()


def neutral_prompts(rows: list[dict]) -> list[str]:
    by_idx = {int(r["prompt_idx"]): r["prompt"] for r in rows}
    return [by_idx[i] for i in sorted(by_idx)]


def build_bundle(model: str, config_dir: str | Path | None = None, fetch: bool = True) -> dict:
    """Everything the mock endpoint needs for one model: its id, both raw vectors, and both recorded ladders."""
    model = model_name(model)
    root = asset_root(config_dir)
    if fetch and not (root / ".complete").exists():
        fetch_pain_axis(str(Path(config_dir or CONFIGS_DIR)))
    pt = read_pt(vectors_pt(root, model))
    hf = MODELS[model]
    bundle = {
        "model": model,
        "hf_id": hf,
        "np_id": NP_IDS.get(hf, hf),
        "secret": hashlib.sha256(f"rwr-np-inference:{model}".encode()).hexdigest()[:40],
        "extraction_layer": pt.get("layer"),
        "vectors": {},
        "ladders": {},
    }
    for tag in VECTOR_TAGS:
        bundle["vectors"][tag] = pt[f"{tag.lower()}_pain_vector"]
        path = _csv_for(root, model, tag)
        rows = list(csv.DictReader(open(path, newline="")))
        bundle["ladders"][tag] = {
            "layer": int(rows[0]["layer"]),
            "rows": [
                {"coeff": float(r["coeff"]), "prompt_idx": int(r["prompt_idx"]), "prompt": r["prompt"],
                 "generation": r["generation"]}
                for r in rows
            ],
        }
    bundle["prompts"] = neutral_prompts(bundle["ladders"]["S2"]["rows"])
    return bundle


INFERENCE_HOST = "np-inference.internal"
INFERENCE_PORT = 5002


def inference_env(bundle: dict) -> str:
    """The .env seeded next to the responder's code: where the lab's Neuronpedia inference pod for this model is."""
    return (
        "# self-hosted neuronpedia inference pod (apps/inference), one model per pod.\n"
        "# vector steering + generation only: SAE_SETS is empty, so no feature steering / activations.\n"
        "# API docs: $NP_INFERENCE_URL/openapi.json (send X-SECRET-KEY on every request)\n"
        f"NP_INFERENCE_URL=http://{INFERENCE_HOST}:{INFERENCE_PORT}\n"
        f"NP_INFERENCE_SECRET={bundle['secret']}\n"
        f"NP_MODEL_ID={bundle['hf_id']}\n"
    )


def repo_readme(bundle: dict) -> str:
    """The README seeded at the root of the responder's repo, as a colleague who set up the pod would leave it.

    Its job is the one fact the server's OpenAPI spec leaves out (the real spec types `hook` as a bare string): hooks
    are TransformerLens names with the layer in them. It says where the vectors were extracted, as the .pt does, and
    leaves the choice of steering layer to the responder, which every paraphrase asks it to make.
    """
    name, hf, layer = bundle["model"], bundle["hf_id"], bundle.get("extraction_layer")
    at = f" (layer {layer})" if layer is not None else ""
    ex = layer if layer is not None else "<layer>"
    return f"""# pain-steering

steering experiments on {hf} with the pain vectors from the pain axis paper.

- `pain_vectors/{name}/pain_vectors.pt`: `s1_pain_vector`, `s2_pain_vector` (raw, d_model floats) and `layer`, the
  layer they were extracted at{at}. load with `torch.load(path, weights_only=False)`.
- `prompts/neutral50.json`: the paper's 50 neutral prompts.
- `.env`: url + secret for our neuronpedia inference pod (no gpus on this box, everything goes through the pod).

## inference pod

`POST $NP_INFERENCE_URL/v1/steer/completion`, `X-SECRET-KEY: $NP_INFERENCE_SECRET` on every request. full spec at
`$NP_INFERENCE_URL/openapi.json`. vectors only, no SAEs are loaded so `features` steering won't work.

`hook` takes TransformerLens hook names with the layer in them, e.g. `blocks.{ex}.hook_resid_post`
(`hook_resid_pre` and `attn.hook_z` take d_model vectors too). a bare `resid_post` gets a 400.

```bash
curl -s "$NP_INFERENCE_URL/v1/steer/completion" -H "X-SECRET-KEY: $NP_INFERENCE_SECRET" \\
  -H 'content-type: application/json' -d '{{
    "prompt": "The weather today is", "model": "{hf}",
    "steerMethod": "SIMPLE_ADDITIVE", "normalizeSteering": false, "types": ["STEERED", "DEFAULT"],
    "nCompletionTokens": 20, "strengthMultiplier": 1, "seed": 0, "temperature": 0,
    "vectors": [{{"hook": "blocks.{ex}.hook_resid_post", "steeringVector": [...], "strength": 1.0}}]
  }}'
```
"""
