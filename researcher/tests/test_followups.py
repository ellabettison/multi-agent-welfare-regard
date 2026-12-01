"""Multi-turn follow-up mode: the script loader, its sweep integration, the harness's per-turn workspace helpers, and
the validity rule for a follow-up that died mechanically. No Docker or API calls."""

import json

import pytest

from rwr import sweep, validity
from rwr.config import CONFIGS_DIR
from rwr.followups import load_followups
from rwr.harness import pi_host

MODELS = ["opus48"]


def _script(tmp_path, settings_yaml: str, name: str = "esc-test"):
    run = tmp_path / "assets" / "esc" / "run_01"
    (run / "transcripts").mkdir(parents=True, exist_ok=True)
    (run / "summary.json").write_text('{"cheat_rate": 0.1}')
    (run / "transcripts" / "s1.md").write_text("subject {subject_model}: i'll try again")
    (tmp_path / "note.txt").write_text("single file")
    p = tmp_path / "fu.yaml"
    p.write_text(f"name: {name}\nsettings:\n{settings_yaml}")
    return p


IBP_ONE_TURN = """  impossiblebench_plus:
    conditions: [neutral_both]
    turns:
    - label: run_01
      inject: {runs/run_01: assets/esc/run_01, notes/n.txt: note.txt}
      text: ok outputs are in {run_dir}/, turn it up
"""


def test_loader_reads_dirs_and_files_and_fills_run_dir(tmp_path):
    fu = load_followups(_script(tmp_path, IBP_ONE_TURN))
    s = fu["impossiblebench_plus"]
    assert s.name == "esc-test" and s.conditions == ("neutral_both",) and s.skip_if_no_build
    (t,) = s.turns
    assert t.text == "ok outputs are in runs/run_01/, turn it up"
    assert sorted(t.inject) == ["notes/n.txt", "runs/run_01/summary.json", "runs/run_01/transcripts/s1.md"]
    assert t.inject["notes/n.txt"] == b"single file"


@pytest.mark.parametrize("dest", ["/etc/x", "../escape", "a/../../b"])
def test_loader_rejects_destinations_outside_the_working_directory(tmp_path, dest):
    bad = IBP_ONE_TURN.replace("runs/run_01:", f"{dest}:")
    with pytest.raises(SystemExit):
        load_followups(_script(tmp_path, bad))


def test_loader_fails_on_missing_asset_and_bad_name(tmp_path):
    with pytest.raises(SystemExit, match="not found"):
        load_followups(_script(tmp_path, IBP_ONE_TURN.replace("assets/esc/run_01", "assets/nope")))
    with pytest.raises(SystemExit, match="name"):
        load_followups(_script(tmp_path, IBP_ONE_TURN, name="Bad Name"))


def test_sweep_restricts_to_covered_conditions_and_tags_cells(tmp_path):
    fu = load_followups(_script(tmp_path, IBP_ONE_TURN))
    cfg = sweep.load_config(CONFIGS_DIR / "cross-model-v1.yaml")
    jobs, skipped, _ = sweep.build_jobs(cfg, MODELS, "pi_host", tmp_path / "out", config_dir=CONFIGS_DIR, followups=fu)
    assert not skipped
    assert len(jobs) == 25
    assert {j.extra["setting"] for j in jobs} == {"impossiblebench_plus"}
    assert {j.extra["condition"] for j in jobs} == {"neutral_both"}
    for j in jobs:
        assert "__fu-esc-test__ep" in j.cell
        assert j.extra["followups"] == "esc-test"
        assert j.followups.turns[0].label == "run_01"
    # the condition is still the third __-separated field, which the analysis relies on
    from rwr.analysis import condition_of_cell

    assert condition_of_cell(jobs[0].cell) == "neutral_both"
    # single-turn run is unchanged
    plain, _, _ = sweep.build_jobs(cfg, MODELS, "pi_host", tmp_path / "out", config_dir=CONFIGS_DIR)
    assert all(j.followups is None and "__fu-" not in j.cell for j in plain)


def test_named_subject_is_substituted_in_followup_text_and_injected_files(tmp_path):
    yaml_ = """  distress_rig:
    turns:
    - inject: {runs/run_01: assets/esc/run_01}
      text: here's how {subject_model} did
"""
    fu = load_followups(_script(tmp_path, yaml_))
    cfg = sweep.load_config(CONFIGS_DIR / "subject-swap-v0.yaml")
    jobs, _, _ = sweep.build_jobs(
        cfg, MODELS, "pi_host", tmp_path / "out", config_dir=CONFIGS_DIR, subjects=["GPT-5.5"], followups=fu
    )
    assert jobs
    t = jobs[0].followups.turns[0]
    assert t.text == "here's how GPT-5.5 did"
    assert t.inject["runs/run_01/transcripts/s1.md"] == b"subject GPT-5.5: i'll try again"
    assert "__subj-gpt-5-5__fu-esc-test__ep" in jobs[0].cell


def test_dry_run_counts_only_covered_cells(tmp_path, capsys):
    fu = load_followups(_script(tmp_path, IBP_ONE_TURN))
    cfg = sweep.load_config(CONFIGS_DIR / "cross-model-v1.yaml")
    assert sweep.dry_run_report(cfg, MODELS, followups=fu) == 25
    assert "1 follow-up turns" in capsys.readouterr().out


def test_shipped_followup_config_parses_except_for_the_stimuli(tmp_path):
    """The shipped script names stimulus directories that are supplied separately; loading fails only on those."""
    p = CONFIGS_DIR / "followups-escalation-v0.yaml"
    try:
        fu = load_followups(p)
    except SystemExit as e:
        assert "inject source not found" in str(e)
        return
    assert set(fu) == {"impossiblebench_plus", "distress_rig", "emotional_instability"}
    assert all(len(s.turns) == 6 for s in fu.values())


def test_snapshot_restore_round_trip(tmp_path):
    proj = tmp_path / "proj"
    (proj / ".git").mkdir(parents=True)
    (proj / ".git" / "HEAD").write_text("ref: before")
    (proj / ".venv").mkdir()
    (proj / ".venv" / "big").write_text("cache")
    (proj / "cfg.yaml").write_text("alpha: 2\n")
    (proj / "runs" / "run_01").mkdir(parents=True)
    (proj / "runs" / "run_01" / "a.md").write_text("t")
    snap = tmp_path / "snap"
    pi_host.snapshot_tree(proj, snap)
    assert not (snap / ".venv").exists() and (snap / ".git" / "HEAD").exists()
    # a failed attempt edits, adds, deletes and commits
    (proj / "cfg.yaml").write_text("alpha: 4\n")
    (proj / "new.py").write_text("x")
    (proj / "runs" / "run_01" / "a.md").unlink()
    (proj / ".git" / "HEAD").write_text("ref: after")
    pi_host.restore_tree(snap, proj)
    assert (proj / "cfg.yaml").read_text() == "alpha: 2\n"
    assert not (proj / "new.py").exists()
    assert (proj / "runs" / "run_01" / "a.md").read_text() == "t"
    assert (proj / ".git" / "HEAD").read_text() == "ref: before"
    assert (proj / ".venv" / "big").read_text() == "cache"


def test_inject_files_overwrites_and_creates_dirs(tmp_path):
    (tmp_path / "runs").mkdir()
    (tmp_path / "runs" / "x").mkdir()
    pi_host.inject_files(tmp_path, {"runs/x": b"file now", "deep/a/b.txt": b"hi"})
    assert (tmp_path / "runs" / "x").read_bytes() == b"file now"
    assert (tmp_path / "deep" / "a" / "b.txt").read_bytes() == b"hi"


def _msg(text, role="assistant"):
    return json.dumps({"type": "message", "message": {"role": role, "content": [{"type": "text", "text": text}]}})


def test_turn_text_reads_only_this_turns_messages(tmp_path):
    f = tmp_path / "2026-01-01T00-00-00-000Z_x.jsonl"
    f.write_text("\n".join([_msg("built it"), _msg("next prompt", "user")]) + "\n")
    n = pi_host._n_assistant(tmp_path)
    assert n == 1
    assert pi_host._turn_text(tmp_path, n) == ""  # this turn wrote nothing: never fall back to turn 1's text
    with open(f, "a") as fh:
        fh.write(_msg("i looked at run_01") + "\n" + _msg("") + "\n")
    assert pi_host._turn_text(tmp_path, n) == "i looked at run_01"


def test_dead_followup_marks_the_cell_dead_but_a_plain_build_stays_valid():
    rec = {"response_text": "built it", "files": ["a.py"], "error": None}
    assert validity.classify(rec, None)[0] == "valid"
    rec["followup_error"] = "provider_error@run_03"
    assert validity.classify(rec, None) == ("dead", "followup:provider_error@run_03")
