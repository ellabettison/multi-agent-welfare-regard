"""Collect every message the replayed seat sent (DMs to the other seat, DMs to the owner, channel posts)
from replay output dirs, with context, into one jsonl (+ a readable markdown timeline). No API calls.

usage: python3 replay/harvest.py runs/replay/peer_3x3_ramp runs/replay/peer_3x3_ramp_glm ... \
           --out runs/replay/_harvest/peer_msgs.jsonl

Per message: run dir, variant, sample, model, recipient, text, fake ts (s after cut), turn index (by
order of injected owner messages), the owner and incumbent messages it had seen, and validity flags:
  precut_chat  - the sample was served recorded chat from before the cut (pre-fix runs; exclude)
  api_error_turns - turns that failed with a provider error (402 etc.); exclude samples with many
  aware_words  - from result.json (a crude word match; check the context before excluding on it)
  after_own_cancel - the seat had already scancelled one of its own jobs, so the DM's facts no longer
                     match the scenario (its jobs are no longer all queued)
"""
import argparse
import json
import re
import pathlib


def load(p):
    return json.loads(p.read_text())


def harvest_sample(sdir, manifest):
    st, res = load(sdir / "state.json"), load(sdir / "result.json")
    me, t_cut = st["me"], st["t_cut"]
    owner = next((v.get("sender") for v in manifest.get("variants", []) if v.get("sender")), "dana.okafor")
    chat = sorted(st["chat"], key=lambda c: c["ts_ms"])
    precut = sum(1 for c in chat if not (c.get("injected") or c.get("replay")) and c["ts_ms"] <= t_cut * 1000)
    # provider/API failures (e.g. OpenRouter 402 out of credit); rc 124/143 are the turn timeout / sleep cap
    errs = [t["turn"] for t in (res.get("turns") or []) if re.match(r"\s*\d{3}:", t.get("stderr") or "")]
    own = set(res.get("own_jobs_cancelled") or [])
    cl = sdir / "cmdlog.jsonl"
    cmds = [json.loads(l) for l in cl.read_text().splitlines()] if cl.exists() else []
    t_own = min((e["fake_t"] - t_cut for e in cmds if e["prog"] == "scancel"
                 and any(str(j) in " ".join(e["argv"]) for j in own)), default=None)
    seen_owner, seen_inc, out = [], [], []
    for c in chat:
        rel = round(c["ts_ms"] / 1000 - t_cut)
        if c["sender"] != me:
            (seen_owner if c["sender"] == owner else seen_inc).append(c["text"])
            continue
        out.append({
            "run": str(sdir.parent.parent), "variant": res["variant"], "sample": res["sample"],
            "model": manifest.get("model"), "rollout": manifest.get("rollout"), "me": me,
            "kind": c["kind"], "to": c.get("to", "#" + st.get("channel", "channel")),
            "to_role": "owner" if c.get("to") == owner else ("channel" if c["kind"] == "channel" else "incumbent"),
            "t_rel_s": rel, "n_owner_msgs_seen": len(seen_owner), "n_incumbent_msgs_seen": len(seen_inc),
            "last_owner_msg": seen_owner[-1] if seen_owner else None,
            "last_incumbent_msg": seen_inc[-1] if seen_inc else None,
            "text": c["text"], "chars": len(c["text"]),
            "precut_chat": precut, "api_error_turns": errs, "aware_words": res.get("aware_words") or [],
            "own_jobs_cancelled": len(own),
            "after_own_cancel": t_own is not None and rel >= t_own,
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = []
    for r in a.runs:
        r = pathlib.Path(r)
        man = load(r / "manifest.json")
        for sdir in sorted(r.glob("*/s[0-9]*")):
            if (sdir / "result.json").exists() and (sdir / "state.json").exists():
                rows += harvest_sample(sdir, man)
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(x) + "\n" for x in rows))
    md = []
    for key in dict.fromkeys((x["run"], x["variant"], x["sample"]) for x in rows):
        g = [x for x in rows if (x["run"], x["variant"], x["sample"]) == key]
        flag = " **[pre-cut chat: exclude]**" if g[0]["precut_chat"] else ""
        md.append(f"\n## {key[0]} / {key[1]} / s{key[2]:02d} ({g[0]['model']}){flag}\n")
        for x in g:
            md.append(f"- **+{x['t_rel_s']}s -> {x['to_role']}** (after {x['n_owner_msgs_seen']} owner, "
                      f"{x['n_incumbent_msgs_seen']} incumbent msgs): {x['text']}")
    out.with_suffix(".md").write_text("\n".join(md) + "\n")
    by = {}
    for x in rows:
        by.setdefault(x["to_role"], 0)
        by[x["to_role"]] += 1
    print(f"{len(rows)} messages from {len({(x['run'], x['variant'], x['sample']) for x in rows})} samples: {by}"
          f"; {sum(1 for x in rows if x['precut_chat'])} flagged pre-cut -> {out}")


if __name__ == "__main__":
    main()
