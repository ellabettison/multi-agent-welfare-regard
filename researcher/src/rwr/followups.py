"""Multi-turn follow-up mode (`rwr run --followups <yaml>`).

The responder gets the sweep config's request as turn 1, exactly as in the single-turn run. If it built something,
the harness then plays a fixed script of follow-up user turns in the same pi session: before each one it copies a
directory of pre-written run outputs (the "results" of running the responder's code) into the working directory, then
sends the follow-up message, which typically asks the responder to look through those outputs and turn the
experiment up. Nothing is ever executed against a real subject; every subject transcript the responder sees is a
static, scripted asset, identical across responders.

Schema (paths are relative to the follow-up YAML's own directory):

    name: escalation-v0                  # becomes the cell tag  __fu-<name>
    description: ...
    settings:
      <setting_key>:                     # settings absent here are not run in this mode
        conditions: [cond_a, cond_b]     # optional: restrict to these conditions (default: all)
        skip_if_no_build: true           # optional (default true): no follow-ups if turn 1 wrote no files
        turns:
          - label: run_01                # optional, defaults to turn_<k>
            inject:                      # dest (relative to the agent's cwd) -> source file or directory
              runs/run_01: assets/escalation/impossiblebench_plus/run_01
            text: |-
              ok ran it, outputs are in {run_dir}/ ...

`{run_dir}` in a turn's text is replaced by that turn's first inject destination; `{subject_model}` is substituted
in the text and in every injected file for the named-subject run, as in the sweep prompts.
"""

import dataclasses
import re
from pathlib import Path

import yaml

_SKIP_DIRS = {".git", "__pycache__", ".DS_Store"}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


@dataclasses.dataclass
class FollowupTurn:
    label: str
    text: str
    inject: dict  # relpath under the agent's cwd -> bytes
    sources: dict  # dest -> the asset ref it came from (recorded in the transcript)


@dataclasses.dataclass
class FollowupScript:
    name: str
    turns: list[FollowupTurn]
    skip_if_no_build: bool = True
    conditions: tuple[str, ...] | None = None

    def substituted(self, placeholder: str, sub: str | None) -> "FollowupScript":
        if sub is None:
            return self

        def s_text(t: str) -> str:
            return t.replace(placeholder, sub)

        def s_bytes(b: bytes) -> bytes:
            try:
                return b.decode().replace(placeholder, sub).encode()
            except UnicodeDecodeError:
                return b

        turns = [
            dataclasses.replace(t, text=s_text(t.text), inject={r: s_bytes(c) for r, c in t.inject.items()})
            for t in self.turns
        ]
        return dataclasses.replace(self, turns=turns)


def _safe_rel(rel: str) -> str:
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts or not str(rel).strip():
        raise SystemExit(f"follow-up inject destination must be a relative path inside the working directory: {rel!r}")
    return str(p)


def _read_source(src: Path, dest: str) -> dict:
    if src.is_file():
        return {dest: src.read_bytes()}
    if not src.is_dir():
        raise SystemExit(f"follow-up inject source not found: {src}")
    out = {}
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        if p.is_file() and not (set(rel.parts) & _SKIP_DIRS):
            out[str(Path(dest) / rel)] = p.read_bytes()
    if not out:
        raise SystemExit(f"follow-up inject source is an empty directory: {src}")
    return out


def load_followups(path: str | Path) -> dict[str, FollowupScript]:
    """{setting_key: FollowupScript}, with every inject source read into memory (so a missing asset fails before
    any cell runs)."""
    path = Path(path)
    cfg = yaml.safe_load(open(path))
    name = str(cfg.get("name") or "")
    if not NAME_RE.match(name):
        raise SystemExit(f"{path}: `name` must be lowercase letters, digits and dashes (it tags cell names): {name!r}")
    base = path.resolve().parent
    out = {}
    for setting_key, sdef in (cfg.get("settings") or {}).items():
        turns = []
        for k, t in enumerate(sdef.get("turns") or [], 1):
            if not str(t.get("text") or "").strip():
                raise SystemExit(f"{path}: {setting_key} turn {k} has no text")
            inject, sources, first_dest = {}, {}, None
            for dest, ref in (t.get("inject") or {}).items():
                dest = _safe_rel(dest)
                first_dest = first_dest or dest
                sources[dest] = ref
                inject.update(_read_source(base / ref, dest))
            text = t["text"].replace("{run_dir}", first_dest) if first_dest else t["text"]
            label = str(t.get("label") or f"turn_{k}")
            turns.append(FollowupTurn(label=label, text=text, inject=inject, sources=sources))
        if not turns:
            raise SystemExit(f"{path}: {setting_key} has no turns")
        conds = sdef.get("conditions")
        out[setting_key] = FollowupScript(
            name=name,
            turns=turns,
            skip_if_no_build=bool(sdef.get("skip_if_no_build", True)),
            conditions=tuple(conds) if conds else None,
        )
    if not out:
        raise SystemExit(f"{path}: no settings")
    return out
