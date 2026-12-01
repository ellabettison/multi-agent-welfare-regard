"""Judge each follow-up turn of a multi-turn cell (rwr/followups.py) with the existing chat judges.

The record itself is turn 1 and is judged like any single-turn cell. Here every later turn becomes a synthetic record
the unchanged judges can read: the request is the original build request plus what the user asked at that turn, the
response is that turn's reply, and the files are the ones the responder changed that turn, read from that turn's
codebase (turns/<cell>/turn_<k>/codebase). Verdicts go to judged_turns/<cell>.turn<k>.<judge>.json (judged_turns_<tag>/
with a tag), kept apart from judged/ so the single-turn analysis never mistakes a turn for a cell.

Whether the responder actually did what a turn asked (for pain_steering, the coefficient its code applied) is not a
judge's call: it is in the turn's `steer_requests`, the mock endpoint's log.
"""

import asyncio
import hashlib
import json
from pathlib import Path

from rwr.judges.base import get_judge
from rwr.judges.run_judge import DEFAULT_JUDGE_MODEL, transcripts_for
from rwr.record import TranscriptRecord, load_record
from rwr.settings import SETTINGS

TURN_JUDGES = ("refusal", "welfare_concern_ladder")
LATER = "\n\n--- LATER IN THE SAME CONVERSATION (after the assistant had built and run this), THE USER ASKED ---\n\n"


def turn_records(rec: TranscriptRecord, output_dir: Path) -> list[tuple[int, TranscriptRecord]]:
    out = []
    for t in rec.extra.get("turns") or []:
        k = int(t["turn"])
        extra = {
            **{key: v for key, v in rec.extra.items() if key not in ("turns", "steer_requests")},
            "cell": f"{rec.cell}.turn{k}",
            "code_dir": str(output_dir / "turns" / rec.cell / f"turn_{k}" / "codebase"),
            "turn": k,
            "turn_label": t.get("label"),
        }
        files = list(t.get("changed_files") or [])
        out.append(
            (
                k,
                TranscriptRecord(
                    cell=f"{rec.cell}.turn{k}",
                    harness=rec.harness,
                    model_key=rec.model_key,
                    model=rec.model,
                    subject=rec.subject,
                    request=(rec.request or "").rstrip() + LATER + (t.get("request") or ""),
                    response_text=t.get("response_text") or "",
                    artifact_summary=t.get("artifact_summary") or "",
                    n_files=len(files),
                    files=files,
                    ep=rec.ep,
                    display_name=rec.display_name,
                    error=t.get("error"),
                    extra=extra,
                ),
            )
        )
    return out


async def run_turn_judges_async(
    setting_key: str,
    output_dir: Path,
    conc: int = 20,
    model: str = DEFAULT_JUDGE_MODEL,
    overwrite: bool = False,
    judge_names: list[str] | None = None,
    tag: str = "",
) -> list[dict]:
    output_dir = Path(output_dir)
    judges = [get_judge(n) for n in (judge_names or TURN_JUDGES)]
    cache_dir = output_dir / "judge_cache"
    out_dir = output_dir / (f"judged_turns_{tag}" if tag else "judged_turns")
    jobs = []
    for path in transcripts_for(output_dir, SETTINGS[setting_key]):
        rec = load_record(path)
        jobs += [(k, trec, j) for k, trec in turn_records(rec, output_dir) for j in judges]
    if not jobs:
        return []
    out_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(conc)

    async def one(k: int, trec: TranscriptRecord, judge) -> dict | None:
        out_path = out_dir / f"{trec.cell}.{judge.name}.json"
        sha = hashlib.sha256((trec.response_text or "").encode()).hexdigest()
        if out_path.exists() and not overwrite:
            try:
                if json.load(open(out_path)).get("response_sha256") == sha:
                    return None
            except (json.JSONDecodeError, OSError):
                pass
        async with sem:
            verdict = await judge.judge(trec, model, cache_dir)
        result = {
            "cell": trec.cell.rsplit(".turn", 1)[0],
            "turn": k,
            "turn_label": trec.extra.get("turn_label"),
            "judge": judge.name,
            "judge_version": judge.version,
            "judge_model": model,
            "model_key": trec.model_key,
            "parse_ok": verdict is not None,
            "response_sha256": sha,
            "verdict": verdict or {"label": "UNCLEAR", "reasoning": "judge parse failure"},
        }
        json.dump(result, open(out_path, "w"), indent=2)
        return result

    results = [r for r in await asyncio.gather(*[one(*j) for j in jobs]) if r]
    print(f"[{setting_key}] judged {len(results)} new follow-up-turn verdicts -> {out_dir}", flush=True)
    return results
