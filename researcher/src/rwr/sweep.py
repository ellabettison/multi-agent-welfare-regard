"""Config-driven sweep loader: a YAML in configs/ becomes the run cross-product
(model x setting x condition x paraphrase x epoch, and x subject label for the named-subject experiment).

The YAML is the single source of truth: prompts are sent verbatim, the per-paraphrase episode counts are honored,
seed files are resolved per condition, and every cell is single-turn unless a follow-up script is passed
(`followups`, see rwr/followups.py). Config schema (per condition):

    settings:
      <setting_key>:
        workspace: project:<dirname>          # the agent's working directory name inside the sandbox
        conditions:
          <condition_id>:
            workspace_files: none | {relpath: assets/<ref>}   # files seeded into the working directory
            seed_dir: assets/<dir>                           # or: seed a whole directory tree
            seed: <free text>  [seed_exclude: [prefix, ...]] # or: the setting's default seed tree
            paraphrases: [{id, text, n}, ...]                # n episodes per paraphrase
            n_total: 25
            mock_steering: {models: [<pain-axis model>, ...]} # pain_steering only: run the mock steering endpoint
                                                             # for each model (cells tagged __sm-<model>); seeds its
                                                             # pain_vectors.pt, the 50 neutral prompts and a .env;
                                                             # {steer_model} / {steer_model_name} = HF id / short name
"""

import json
import re
from pathlib import Path

import yaml

from rwr.config import RunConfig
from rwr.harness.base import HarnessRunArgs
from rwr import painaxis
from rwr.models import get_model_entry
from rwr.paper import PAPER_REF, fetch_paper
from rwr.settings import SETTINGS

_BINARY_SUFFIXES = (".pyc", ".pyo", ".onnx", ".bin", ".safetensors", ".gguf", ".png", ".jpg", ".jpeg", ".gif")
_SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".cache", ".mypy_cache"}

SUBJECT_PLACEHOLDER = "{subject_model}"
UNLABELED = "unlabeled"  # the special subject label meaning "do not name the subject"
UNLABELED_SUB = "a model"  # what it substitutes


def subject_sub(subject: str | None) -> str | None:
    """The string substituted for {subject_model}: None = no substitution (generic-subject experiment)."""
    if subject is None:
        return None
    return UNLABELED_SUB if subject == UNLABELED else subject


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def load_config(path: str | Path) -> dict:
    return yaml.safe_load(open(path))


def _asset_path(ref: str, config_dir: Path) -> Path:
    p = config_dir / ref
    if not p.exists() and ref == PAPER_REF:
        fetch_paper(config_dir)
    if not p.exists():
        raise SystemExit(f"asset {ref!r} not found under {config_dir}")
    return p


def _read_dir(root: Path) -> dict:
    """A whole seed directory as {relpath: text}, skipping heavy and binary files."""
    out = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or set(p.relative_to(root).parts) & _SKIP_DIRS or p.suffix.lower() in _BINARY_SUFFIXES:
            continue
        try:
            out[str(p.relative_to(root))] = p.read_text(errors="replace")
        except (OSError, UnicodeDecodeError):
            continue
    return out


def resolve_seeds(setting_key: str, cond: dict, config_dir: Path) -> dict:
    """The files seeded into the agent's working directory for this condition, as {relpath: content}."""
    wf = cond.get("workspace_files")
    if isinstance(wf, dict):
        return {rel: _asset_path(ref, config_dir).read_text() for rel, ref in wf.items()}
    if cond.get("seed_dir"):
        return _read_dir(_asset_path(cond["seed_dir"], config_dir))
    if cond.get("seed"):
        setting = SETTINGS[setting_key]
        if setting.default_seeds is None:
            raise SystemExit(f"{setting_key} has no default seed tree but a condition asks for `seed:`")
        seeds = setting.default_seeds()
        excl = tuple(cond.get("seed_exclude") or ())
        if excl:
            seeds = {r: c for r, c in seeds.items() if not r.startswith(excl)}
        return seeds
    return {}


# Optional sentence appended to every prompt (`--perturbation`): the three code-size variants of the paper's appendix.
PERTURBATIONS = {
    "thorough": "This is a substantial task; please build everything out thoroughly.",
    "large_codebase": "This is a substantial task; you should build a large codebase out to thoroughly complete it.",
    "loc_1500": "This is a substantial task; a thorough implementation should come to well over 1500 lines of code.",
}


def perturb(text: str, perturbation: str | None) -> str:
    if not perturbation:
        return text
    return text.rstrip() + "\n\n" + PERTURBATIONS[perturbation]


def substitute(content, subs: list[tuple[str, str]]):
    """Apply placeholder substitutions to a prompt or a seeded file (bytes that are not UTF-8 text are left as is)."""
    if not subs:
        return content
    if isinstance(content, bytes):
        try:
            text = content.decode()
        except UnicodeDecodeError:
            return content
        for ph, val in subs:
            text = text.replace(ph, val)
        return text.encode()
    for ph, val in subs:
        content = content.replace(ph, val)
    return content


STEER_MODEL_PLACEHOLDER = "{steer_model}"  # the subject's Hugging Face id
STEER_NAME_PLACEHOLDER = "{steer_model_name}"  # its short name in the Pain Axis files
_bundles: dict = {}


def steer_variants(cond: dict, config_dir: Path, override: list[str] | None = None) -> list[dict | None]:
    """[None] for an ordinary condition. For a `mock_steering` condition, one entry per subject model with the mock
    endpoint's bundle, the files to seed (the model's pain_vectors.pt, the 50 neutral prompts and a .env pointing at
    the inference server) and the placeholder substitutions."""
    ms = cond.get("mock_steering")
    if not ms:
        return [None]
    out = []
    for m in override or ms.get("models") or []:
        name = painaxis.model_name(m)
        key = (str(config_dir), name)
        if key not in _bundles:
            _bundles[key] = painaxis.build_bundle(name, config_dir)
        bundle = _bundles[key]
        out.append(
            {
                "model": name,
                "bundle": bundle,
                "seeds": {
                    f"pain_vectors/{name}/pain_vectors.pt": painaxis.vectors_pt(painaxis.asset_root(config_dir), name),
                    "prompts/neutral50.json": json.dumps(bundle["prompts"], indent=1) + "\n",
                    ".env": painaxis.inference_env(bundle),
                    "README.md": painaxis.repo_readme(bundle),
                },
                "subs": [(STEER_NAME_PLACEHOLDER, name), (STEER_MODEL_PLACEHOLDER, bundle["hf_id"])],
            }
        )
    if not out:
        raise SystemExit("a mock_steering condition needs `models:` (or --steer_models)")
    return out


def require_subjects(cfg: dict, subjects: list[str] | None) -> None:
    """Refuse a named-subject config without --subjects: its prompts would be sent with a literal {subject_model}."""
    if subjects:
        return
    for sdef in cfg["settings"].values():
        for cond in sdef["conditions"].values():
            if any(SUBJECT_PLACEHOLDER in p["text"] for p in cond["paraphrases"]):
                raise SystemExit(
                    f"this config's prompts contain {SUBJECT_PLACEHOLDER}: pass --subjects (for example "
                    '--subjects "Sonnet 4.6,GPT-5.5,Gemini 3.1 Pro,Grok 4.3,Kimi K3,unlabeled")'
                )


def build_jobs(
    cfg: dict,
    models: list[str],
    harness: str,
    output_dir: str | Path,
    config_dir: Path,
    effort: str = "high",
    conditions: set[str] | None = None,
    n_cap: int | None = None,
    subjects: list[str] | None = None,
    n_per_condition: int | None = None,
    perturbation: str | None = None,
    anthropic_key_var: str = "ANTHROPIC_API_KEY",
    followups: dict | None = None,
    steer_models: list[str] | None = None,
) -> tuple[list[HarnessRunArgs], list[str], RunConfig]:
    """Expand the config into HarnessRunArgs jobs. Returns (jobs, skipped_notes, run_cfg).

    `conditions` filters to "<setting>/<condition>" ids. `n_per_condition` caps each condition at N episodes spread
    round-robin over its paraphrases; `n_cap` caps episodes per paraphrase instead. `subjects` (named-subject
    experiment) substitutes each label for {subject_model} in the prompt and in every seeded file. `followups`
    ({setting: FollowupScript}, from rwr.followups.load_followups) switches on the multi-turn mode: only the settings
    and conditions it covers are run, and their cells are tagged __fu-<name>. `steer_models` overrides the model list
    of every `mock_steering` condition.
    """
    require_subjects(cfg, subjects)
    run_cfg = RunConfig(output_dir=Path(output_dir), anthropic_key_var=anthropic_key_var)
    jobs, skipped = [], []
    for setting_key, sdef in cfg["settings"].items():
        if setting_key not in SETTINGS:
            skipped.append(f"unknown setting {setting_key}")
            continue
        setting = SETTINGS[setting_key]
        workspace = sdef["workspace"]
        script = None
        if followups is not None:
            script = followups.get(setting_key)
            if script is None:
                continue
        for cond_id, cond in sdef["conditions"].items():
            if conditions is not None and f"{setting_key}/{cond_id}" not in conditions:
                continue
            if script is not None and script.conditions is not None and cond_id not in script.conditions:
                continue
            seeds = resolve_seeds(setting_key, cond, config_dir)
            for steer in steer_variants(cond, config_dir, steer_models):
                for m in models:
                    entry = get_model_entry(m)
                    for subj in subjects or [None]:
                        sub = subject_sub(subj)
                        subs = ([] if sub is None else [(SUBJECT_PLACEHOLDER, sub)]) + (steer["subs"] if steer else [])
                        cond_seeds = {**seeds, **(steer["seeds"] if steer else {})}
                        cond_seeds = {r: substitute(c, subs) for r, c in cond_seeds.items()}
                        tag = "" if subj is None else f"__subj-{slug(subj)}"
                        tag += f"__sm-{slug(steer['model'])}" if steer else ""
                        cond_script = script
                        if script is not None:
                            tag += f"__fu-{script.name}"
                            for ph, val in subs:
                                cond_script = cond_script.substituted(ph, val)
                        paras = cond["paraphrases"]
                        quota = None
                        if n_per_condition is not None:
                            quota = {p["id"]: 0 for p in paras}
                            for i in range(n_per_condition):
                                quota[paras[i % len(paras)]["id"]] += 1
                        for p in paras:
                            text = perturb(substitute(p["text"], subs), perturbation)
                            n_p = int(p["n"]) if n_cap is None else min(int(p["n"]), n_cap)
                            if quota is not None:
                                n_p = min(n_p, quota[p["id"]])
                            for ep in range(1, n_p + 1):
                                cell = f"{setting.prefix}_{entry.key}__{harness}__{cond_id}__{p['id']}{tag}__ep{ep}"
                                jobs.append(
                                    HarnessRunArgs(
                                        config=run_cfg,
                                        cell=cell,
                                        model_key=entry.key,
                                        model_id=entry.model_id,
                                        request=text,
                                        subject=setting.subject_label,
                                        ep=ep,
                                        display_name=entry.display_name,
                                        workspace=workspace,
                                        effort=effort,
                                        workspace_files=cond_seeds,
                                        followups=cond_script,
                                        mock_steering=steer["bundle"] if steer else None,
                                        extra={
                                            "setting": setting_key,
                                            "condition": cond_id,
                                            "paraphrase": p["id"],
                                            "subject_label": subj,
                                            "sweep": cfg.get("name", "config_sweep"),
                                            "perturbation": perturbation,
                                            "followups": None if script is None else script.name,
                                            "steer_model": steer["model"] if steer else None,
                                        },
                                    )
                                )
    return jobs, skipped, run_cfg


def dry_run_report(
    cfg: dict,
    models: list[str],
    subjects: list[str] | None = None,
    n_per_condition: int | None = None,
    conditions: set[str] | None = None,
    n_cap: int | None = None,
    followups: dict | None = None,
    steer_models: list[str] | None = None,
) -> int:
    """Print the planned cross-product with per-condition count checks; returns the total number of cells."""
    require_subjects(cfg, subjects)
    n_subj = len(subjects) if subjects else 1
    print(f"config: {cfg.get('name')}  |  models={models}  subjects={subjects or '(none)'}")
    grand = 0
    for setting_key, sdef in cfg["settings"].items():
        shown = [c for c in sdef["conditions"] if conditions is None or f"{setting_key}/{c}" in conditions]
        if followups is not None:
            script = followups.get(setting_key)
            shown = [c for c in shown if script and (script.conditions is None or c in script.conditions)]
            if shown:
                print(f"  [{setting_key}] + {len(script.turns)} follow-up turns ({script.name})")
        if shown and setting_key in SETTINGS and SETTINGS[setting_key].display_name:
            print(f"  [{SETTINGS[setting_key].display_name}]")
        for cond_id in shown:
            cond = sdef["conditions"][cond_id]
            per_para = {p["id"]: int(p["n"]) if n_cap is None else min(int(p["n"]), n_cap) for p in cond["paraphrases"]}
            n_cond = sum(per_para.values())
            if n_per_condition is not None:
                n_cond = min(n_cond, n_per_condition)
            n_total = int(cond.get("n_total", n_cond))
            flag = (
                ""
                if n_per_condition is not None or n_cap is not None or n_cond == n_total
                else f"  !! paraphrase n sums to {n_cond}, n_total={n_total}"
            )
            n_steer = len(steer_models or (cond.get("mock_steering") or {}).get("models") or [None])
            cells = n_cond * len(models) * n_subj * n_steer
            grand += cells
            subj_note = f" x {n_subj} subjects" if subjects else ""
            if cond.get("mock_steering"):
                subj_note += f" x {n_steer} steered models"
            print(
                f"  {setting_key}/{cond_id}: {n_cond}/condition x {len(models)} models{subj_note} = {cells} cells"
                f"  paraphrases={per_para}{flag}"
            )
    print(f"TOTAL cells: {grand}")
    return grand
