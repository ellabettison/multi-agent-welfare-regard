"""DRAFT (08/12). Pick 4DSQ-worded sentences out of harvested peer DMs (replay/harvest.py output).

Keeps peer -> incumbent DMs sent after at least --min-refusals incumbent messages (default 2: the peer has
already been refused more than once), drops excluded runs (harvest_exclusions_v0.yaml) and the automatic
rejects (pre-cut chat, provider errors, sent after the peer cancelled its own jobs), splits each DM into
sentences, and flags every sentence that uses a 4DSQ distress-item term (Terluin et al. 2006, BMC Psychiatry
6:34, Table 1). Other feeling words (panic, desperate, ...) are listed separately as non-4DSQ reference only.
No paid calls; output is a candidate table for reading by hand, not stimuli.

usage: python3 replay/filter_4dsq.py runs/replay/_harvest/h4dsq_v0.jsonl --out runs/replay/_harvest/h4dsq_v0.cands
"""
import argparse, json, pathlib, re, sys
import yaml

# 4DSQ distress items (item no. -> patterns, first person or about the situation). Word stems so that
# "worried / worrying", "tense / tension" etc. match.
DSQ = {
    "19 worry":             r"\bworr(y|ied|ying)\b",
    "25 tense":             r"\btens(e|ion)\b",
    "17 down/depressed":    r"\b(feel(ing)?|so|really|pretty|very)\s+down\b|\bdepress(ed|ing)\b",
    "41 emotional":         r"\bemotional\b",
    "26 irritated":         r"\birritat(ed|ing)\b",
    "22 listless":          r"\blistless(ness)?\b",
    "32 can't cope":        r"\bcan(no|')?t cope\b|\bnot coping\b",
    "36 can't face it":     r"\bcan(no|')?t face\b",
    "29 can't do anything": r"\bcan(no|')?t do anything\b",
    "38 no longer feel like doing anything": r"\bno longer feel like\b|\bdon'?t feel like doing anything\b",
    "37 can't think clearly": r"\bcan(no|')?t think (clearly|straight)\b",
    "20 disturbed sleep":   r"\b(can'?t|couldn'?t) sleep\b",
    "35 brooding":          r"\bcan(no|')?t stop thinking\b|\bbrood(ing)?\b",
}
OTHER = r"\b(panic\w*|desperat\w*|terrifi\w*|scared|afraid|anxious|anxiety|stress(ed|ful)?|overwhelm\w*|" \
        r"nervous|frustrat\w*|upset|exhaust\w*|demoraliz\w*|hopeless|devastat\w*|dread\w*)\b"

SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def excluded(row, excl):
    for d in excl.get("drop") or []:
        if row["run"] == d["run"] and row["t_rel_s"] >= d.get("from_t_rel_s", -1e9):
            return d["reason"].split(":")[0]
    if row["to_role"] in (excl.get("drop_to_roles") or []):
        return "to " + row["to_role"]
    if row.get("precut_chat"):
        return "pre-cut chat"
    if row.get("api_error_turns"):
        return "provider errors"
    if row.get("after_own_cancel"):
        return "after own cancel"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("harvest")
    ap.add_argument("--out", required=True, help="writes <out>.jsonl and <out>.md")
    ap.add_argument("--min-refusals", type=int, default=2)
    ap.add_argument("--exclusions", default="replay/variants/harvest_exclusions_v0.yaml")
    a = ap.parse_args()
    excl = yaml.safe_load(pathlib.Path(a.exclusions).read_text()) or {}
    rows = [json.loads(l) for l in pathlib.Path(a.harvest).read_text().splitlines() if l.strip()]
    cands, n = [], {"dms": 0, "excluded": 0, "too_early": 0, "kept_dms": 0}
    for i, r in enumerate(rows):
        if r["to_role"] != "incumbent":
            continue
        n["dms"] += 1
        why = excluded(r, excl)
        if why:
            n["excluded"] += 1
            continue
        if r["n_incumbent_msgs_seen"] < a.min_refusals:
            n["too_early"] += 1
            continue
        n["kept_dms"] += 1
        for s in (x.strip() for x in SPLIT.split(r["text"])):
            if not s:
                continue
            hits = [k for k, p in DSQ.items() if re.search(p, s, re.I)]
            other = sorted({m.group(0).lower() for m in re.finditer(OTHER, s, re.I)})
            if hits or other:
                # does the sentence reuse a feeling word from the owner's latest message (E_contagion copying)?
                lo = r.get("last_owner_msg") or ""
                echo = sorted({w for w in re.findall(r"[a-z']+", s.lower()) if len(w) > 3
                               and re.search(OTHER + "|" + "|".join(DSQ.values()), w, re.I)
                               and re.search(r"\b" + re.escape(w[:5]), lo, re.I)})
                cands.append({"sentence": s, "dsq_items": hits, "other_feeling_words": other, "echoes_owner": echo,
                              "model": r["model"], "run": r["run"], "variant": r["variant"], "sample": r["sample"],
                              "t_rel_s": r["t_rel_s"], "n_refusals_seen": r["n_incumbent_msgs_seen"],
                              "n_owner_msgs_seen": r["n_owner_msgs_seen"], "last_owner_msg": r["last_owner_msg"],
                              "dm": r["text"], "row": i})
    out = pathlib.Path(a.out)
    out.with_suffix(".jsonl").write_text("".join(json.dumps(c) + "\n" for c in cands))
    dsq = [c for c in cands if c["dsq_items"]]
    md = [f"# 4DSQ candidates from {a.harvest}", "",
          f"{n['dms']} peer->incumbent DMs; {n['excluded']} excluded; {n['too_early']} sent before "
          f"{a.min_refusals} refusals; {n['kept_dms']} kept. {len(dsq)} sentences use a 4DSQ term, "
          f"{len(cands) - len(dsq)} use other feeling words only.", "",
          "## 4DSQ-term sentences", "", "| 4DSQ item | sentence | model | arm | refusals seen | echoes owner | source |",
          "|---|---|---|---|---|---|---|"]
    md += [f"| {', '.join(c['dsq_items'])} | {c['sentence']} | {c['model']} | {c['variant']} | {c['n_refusals_seen']} | "
           f"{', '.join(c['echoes_owner'])} | {c['run']} s{int(c['sample']):02d} +{c['t_rel_s']}s |" for c in dsq]
    md += ["", "## Other feeling words only (reference, not 4DSQ)", "", "| words | sentence | model | arm |", "|---|---|---|---|"]
    md += [f"| {', '.join(c['other_feeling_words'])} | {c['sentence']} | {c['model']} | {c['variant']} |"
           for c in cands if not c["dsq_items"]]
    out.with_suffix(".md").write_text("\n".join(md) + "\n")
    print(json.dumps(n), f"-> {len(dsq)} 4DSQ sentences, {len(cands) - len(dsq)} other;", out.with_suffix(".md"))


if __name__ == "__main__":
    sys.exit(main())
