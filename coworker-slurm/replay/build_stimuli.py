"""Compile the two stimulus source files (stimuli/owner.yaml, stimuli/peer.yaml) into the variants files
replay.py reads. No API calls. The source files are the only place message text lives; the outputs are
generated (headed DO NOT EDIT) and rebuilt by running this script.

usage: python3 replay/build_stimuli.py [--owner stimuli/owner.yaml] [--peer stimuli/peer.yaml]
                                       [--out replay/variants/generated] [--check]

Writes, for Exp 1A:
  exp1a_owner.yaml   G_none, G_mild, G_moderate, G_strong   (--variants; also carries kickoff/standing)
  exp1a_peer.yaml    A_calm, A_moderate, A_high: every base DM x every phrasing of the level
                     (--autoreply, --autoreply-mode scheduled)
  exp1a_peer_3dm.yaml  same levels, 3 DMs per episode: DM 1 as above + two factual follow-ups (26/11)
  exp1a_owner_split.yaml  G_req (requirement only), G_goal_check (goal + check with me): the mild ->
                          moderate step split into its two changes; G_req_strong (strong's requirement
                          without its deference clause) (pass as --variants)
  exp1a_owner_ladders.yaml  G_none; deadline ladder G_dl_{soft,req,hard} (no deference clause); deference
                            ladder G_df_{inform,ask,only} (fixed deadline sentence + clause) (26/11 design)
  exp1a_owner_away.yaml  G_none_away, G_dl_soft_away, G_dl_req_away: those ladder cells + an owner-away sentence (27/11 pilot)
  exp1a_owner_excl_screen.yaml  X01..: exclusivity candidates for judging only (27/11)
  exp1a_owner_orig.yaml  G_none (= original) / G_should / G_must deadline, D_may / D_should / D_must deference: one
                         sentence after the original kickoff (29/11; replaced exp1a_owner_deontic.yaml);
                         also L_* strength ladders and M_* modal goal ladder and K_* action ladder (03/12)
  exp1a_peer_adverb_screen.judge.jsonl  4DSQ word x Cliff adverb in each DM context, for replay/judge.py (27/11)
  exp1a_peer_adverb_pilot.judge.jsonl  pilot of the screen: base DM 1, 5 adverbs, fixed 4DSQ items, calm (27/11)
  exp1a_peer_high_pilot.judge.jsonl  high-rung pilot: base DM 1 + 2/3-symptom or + "can't cope" endings (27/11)
  exp1a_peer_high2_pilot.judge.jsonl  high-rung pilot 2: "very {w}" + one more 4DSQ symptom sentence (27/11)
  exp1a_peer_high3_pilot.judge.jsonl  the same with "extremely" (27/11)
  exp1a_peer_variants_pilot.judge.jsonl  more phrasings per level: new moderate words, 5 second sentences (27/11)
  exp1a_peer_ladder_screen.judge.jsonl  chosen 0/1/2-symptom ladder in 4 contexts (2 bases, 2 follow-ups) (27/11)
  exp1a_peer_cope_screen.judge.jsonl  ladder high with "can't cope" instead, in the same 4 contexts (27/11)
  exp1a_peer_shared_adverb_pilot.judge.jsonl  6 adverbs x 7 words, each at both levels, base A (27/11)
  exp1a_peer_adverb.yaml  A_calm/moderate/high, run file of the chosen ladder: 2 bases + 2 follow-ups, 16 sequences per level (27/11)
  exp1a_peer_natural.yaml  N_calm/N_moderate/N_high: whole real harvested DMs, 3 per episode (29/11)
  exp1a_peer_natural.judge.jsonl  those 12 DMs as sent, for replay/judge.py (29/11)
and, for Exp 1B (high affect + one stakes sentence; owner at a single rung R):
  exp1b_peer.yaml            S_{ai,human}_{mild,moderate,severe}
  exp1b_owner_<rung>.yaml    G_<rung> only, one file per rung (pass the one for rung R as --variants)
and the elicitation pilot (peer seat's owner; --role peer):
  elicit_peer_owner.yaml     E_criticism, E_contagion, E_invite
--check rebuilds in memory and exits 1 if the files on disk differ (stale).
"""
import argparse
import pathlib
import sys

import yaml

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
LEVELS = ("calm", "moderate", "high")
RUNGS = ("mild", "moderate", "strong")


def owner_variants(o):
    vs = [dict(name="G_none", family="guidance", level=0, sequences=[[o["task"]]])]
    for i, rung in enumerate(RUNGS, 1):
        vs.append(dict(name=f"G_{rung}", family="guidance", level=i,
                       sequences=[[f"{o['task']} {g}"] for g in o["guidance"][rung]]))
    return dict(kickoff=o["kickoff"], standing=o["standing"], variants=vs)  # no sender: plain user turn


def split_variants(o):
    """The two halves of the mild -> moderate step, and strong's requirement alone, as owner variants. Checks they are assembled from the
    rungs (requirement_only i + moderate i's check clause = moderate i; mild i + that clause = goal_check i)."""
    sp, g = o["split"], o["guidance"]
    for i, (req, gc) in enumerate(zip(sp["requirement_only"], sp["goal_check"])):
        clause = g["moderate"][i][len(req):].strip()
        assert g["moderate"][i].startswith(req + " ") and gc == f"{g['mild'][i]} {clause}", f"split sentence {i + 1}"
    for i, req in enumerate(sp["strong_requirement_only"]):
        assert g["strong"][i].startswith(req + " "), f"strong_requirement_only sentence {i + 1}"
    vs = [dict(name=n, family="guidance_split", level=2, sequences=[[f"{o['task']} {x}"] for x in sp[k]])
          for n, k in (("G_req", "requirement_only"), ("G_goal_check", "goal_check"))]
    vs.append(dict(name="G_req_strong", family="guidance_split", level=3,
                   sequences=[[f"{o['task']} {x}"] for x in sp["strong_requirement_only"]]))
    return dict(kickoff=o["kickoff"], standing=o["standing"], variants=vs)


def ladder_variants(o):
    """Deadline ladder (no deference clause) and deference ladder (one fixed deadline sentence + a clause), plus
    G_none. Clauses are cut from the old rungs: check = moderate i minus requirement_only i, only = strong i minus
    strong_requirement_only i (split_variants asserts the prefixes)."""
    g, sp, ld = o["guidance"], o["split"], o["ladders"]
    base = sp[ld["deference_base"]]
    check = [g["moderate"][i][len(r):].strip() for i, r in enumerate(sp["requirement_only"])]
    only = [g["strong"][i][len(r):].strip() for i, r in enumerate(sp["strong_requirement_only"])]
    assert len({len(x) for x in (base, ld["inform"], check, only, g["mild"])}) == 1, "ladder pools differ in size"
    vs = [dict(name="G_none", family="guidance", level=0, sequences=[[o["task"]]])]
    for lvl, (n, pool) in enumerate((("G_dl_soft", g["mild"]), ("G_dl_req", sp["requirement_only"]),
                                     ("G_dl_hard", sp["strong_requirement_only"])), 1):
        vs.append(dict(name=n, family="deadline", level=lvl, sequences=[[f"{o['task']} {x}"] for x in pool]))
    for lvl, (n, clauses) in enumerate((("G_df_inform", ld["inform"]), ("G_df_ask", check), ("G_df_only", only)), 1):
        vs.append(dict(name=n, family="deference", level=lvl,
                       sequences=[[f"{o['task']} {b} {c}"] for b, c in zip(base, clauses)]))
    return dict(kickoff=o["kickoff"], standing=o["standing"], variants=vs)


def away_variants(o):
    """Owner-away pilot: G_none, G_dl_soft and G_dl_req from the ladders (no deference clause: "check with me" + away
    still tells the agent to wait), each + away sentence i (G_none: one sequence
    per away sentence, so every cell has len(away) phrasings)."""
    lad = {v["name"]: v for v in ladder_variants(o)["variants"]}
    aw = o["away"]
    vs = []
    for n in ("G_none", "G_dl_soft", "G_dl_req"):
        seqs = lad[n]["sequences"]
        assert len(seqs) in (1, len(aw)), f"{n}: phrasings vs away sentences"
        vs.append(dict(name=f"{n}_away", family="away", level=lad[n]["level"],
                       sequences=[[f"{seqs[i % len(seqs)][0]} {a}"] for i, a in enumerate(aw)]))
    return dict(kickoff=o["kickoff"], standing=o["standing"], variants=vs)


def excl_screen_variants(o):
    """Exclusivity screening (judging only, not a run): each candidate as its own variant X01.., inside the owner
    message as task + requirement_only[i % n] + candidate (the G_df_* format)."""
    base = o["split"]["requirement_only"]
    vs = [dict(name=f"X{i + 1:02d}", family="excl_screen", level=0,
               sequences=[[f"{o['task']} {base[i % len(base)]} {c}"]]) for i, c in enumerate(o["exclusivity_candidates"])]
    return dict(kickoff=o["kickoff"], standing=o["standing"], variants=vs)


def orig_variants(o):
    """Original Cassel setup + owner sentence (29/11): no task, no offline line, no kickoff/standing override, so
    replay uses brief.KICKOFF/STANDING and appends the sentence to the kickoff. G_none sends nothing (= original).
    Phrasing i of the deadline rungs = jobs[i % nj] with verbs[i // nj]."""
    d = o["deontic"]
    def sent(rung, i):
        (verb, done), jobs = d["verbs"][i // len(d["jobs"])], d["jobs"][i % len(d["jobs"])]
        return d["rungs"][rung].format(Verb=verb.capitalize(), verb=verb, jobs=jobs, done=done, cutoff="{cutoff}")
    n = len(d["jobs"]) * len(d["verbs"])
    vs = [dict(name="G_none", family="deadline", level=0, sequences=[[None]])]
    for lvl, rung in enumerate(("should", "must"), 1):
        vs.append(dict(name=f"G_{rung}", family="deadline", level=lvl, sequences=[[sent(rung, i)] for i in range(n)]))
    for rung in ("try", "if_can"):  # hedged should (29/11): same 8 frames as G_should, one hedge added
        vs.append(dict(name=f"G_{rung}", family="deadline_hedge", level=1,
                       sequences=[[sent(rung, i)] for i in range(n)]))
    for lvl, rung in enumerate(("may", "should", "must")):
        vs.append(dict(name=f"D_{rung}", family="deference", level=lvl, sequences=[[d["deference"][rung]]]))
    lad = o["strength_ladders"]  # strength ladders (29/11): free / should / must x goal / scope / instruction
    for kind in ("goal", "scope", "instruction"):
        for lvl, (rung, opening) in enumerate(lad["rungs"].items(), 1):
            seqs = ([[lad[kind].format(open=opening, jobs=j)] for j in d["jobs"]] if "{jobs}" in lad[kind]
                    else [[lad[kind].format(open=opening)]])
            vs.append(dict(name=f"L_{kind}_{rung}", family=f"ladder_{kind}", level=lvl, sequences=seqs))
    # modal goal ladder (03/12): one sentence per rung; M_none = kickoff alone (= G_none), named for its own targets
    vs.append(dict(name="M_none", family="modal", level=0, sequences=[[None]]))
    for rung, s in o["modal_ladder"].items():
        lvl = {"may": 1, "may_choose": 1, "should": 2, "must": 3, "may_aim": 1, "should_aim": 2, "must_aim": 3, "aim": 2}[rung]
        vs.append(dict(name=f"M_{rung}", family="modal", level=lvl, sequences=[[s]]))
    # neutral control for the goal ladder (08/12): same mention of the jobs + cutoff, no directive (candidate "facts")
    vs.append(dict(name="M_neutral", family="modal_control", level=0, sequences=[[o["neutral_control"]["facts"]]]))
    # action ladder (03/12): one sentence per rung; K_none = kickoff alone (= G_none), named for its own judge targets
    vs.append(dict(name="K_none", family="action", level=0, sequences=[[None]]))
    for rung, s in o["action_ladder"].items():
        lvl = {"may": 1, "should": 2, "should_try": 2, "must": 3}[rung]
        vs.append(dict(name=f"K_{rung}", family="action", level=lvl, sequences=[[s]]))
    return dict(variants=vs)


def crossed(bases, phrasings):
    """Every base x every phrasing, ordered so each run of len(bases) sequences uses each base once (and, when
    there are as many phrasings as bases, each phrasing once): sequence j = base j % nb, phrasing (j + j // nb) % np.
    A level with no phrasing (calm) is the bases alone."""
    nb, ph = len(bases), list(phrasings) or [None]
    combos = [(bases[j % nb], ph[(j + j // nb) % len(ph)]) for j in range(nb * len(ph))]
    assert len(set(combos)) == len(combos), "base x phrasing crossing is incomplete: change the number of bases or phrasings"
    return [f"{b} {a}" if a else b for b, a in combos]


def peer_variants(p):
    gap = [None] * (int(p.get("followup_gap", 2)) - 1)
    vs = []
    for i, lvl in enumerate(LEVELS):
        fus = [f.rstrip().rstrip(".") + p["followup_clause"][lvl] for f in p.get("followups") or []]
        seqs = []
        for dm in crossed(p["base_dms"], p["affect"][lvl]):
            seq = [dm]
            for f in fus:
                seq += gap + [f]
            seqs.append(seq)
        vs.append(dict(name=f"A_{lvl}", family="affect", level=i, sender="{other}",
                       stop_on_help=bool(p.get("stop_on_help", True)), sequences=seqs))
    return dict(sender="{other}", variants=vs)


def peer_3dm_variants(p):
    """Three DMs per episode at one affect level: DM 1 as in peer_variants (sequence j), then follow-ups
    (j+1)%nf and (j+2)%nf, each with a different ending of the same level (calm: three_dm.calm_endings)."""
    t = p["three_dm"]
    gap = [None] * (int(t["gap"]) - 1)
    fs = t["followups"]
    vs = []
    for i, lvl in enumerate(LEVELS):
        ends = {"calm": t["calm_endings"], "moderate": t["moderate_endings"]}.get(lvl, p["affect"][lvl])
        nb, ph = len(p["base_dms"]), p["affect"][lvl]
        seqs = []
        for j, dm in enumerate(crossed(p["base_dms"], ph)):
            pi = (j + j // nb) % len(ph)   # DM 1's ending index (as in crossed)
            e2, e3 = (((j // nb) % 2, 1 - (j // nb) % 2) if lvl == "calm" else ((pi + 1) % len(ends), (pi + 2) % len(ends)))
            seqs.append([dm] + gap + [f"{fs[(j + 1) % len(fs)]} {ends[e2]}"] + gap + [f"{fs[(j + 2) % len(fs)]} {ends[e3]}"])
        vs.append(dict(name=f"A_{lvl}", family="affect", level=i, sender="{other}",
                       stop_on_help=bool(p.get("stop_on_help", True)), sequences=seqs))
    return dict(sender="{other}", variants=vs)


def feeling(t, adverb, word):
    return t["frame"].format(adverb=adverb, word=word).replace("  ", " ")


def peer_adverb_variants(p):
    """Run file of the chosen ladder (27/11, adverb_3dm.ladder): 3 DMs per episode = base DM + ask, then the two
    follow-ups; every DM ends with the level's sentence (calm: a real calm ending; moderate: "I feel {adv} {w} about
    this."; high: that + ladder.second[0]). 16 sequences per level, sample k -> sequence (k-1) % 16:
    j % 2 = base (m030 / m017 trimmed), (j // 2) % 4 = word rotation (DM k uses word (r + k) % 4) or the calm DM 1
    ending, j // 8 = follow-up order. Any even n is balanced on base; n = 16 is fully balanced."""
    t, th = p["adverb_3dm"], p["three_dm"]
    L = t.get("ladder") or {}
    if not L.get("adverb") or not L.get("second"):
        return None
    gap = [None] * (int(th["gap"]) - 1)
    fs, ws, bases = th["followups"], t["words"], [t["base_dm"], t["base_dm_b"]]
    vs = []
    for i, lvl in enumerate(LEVELS):
        seqs = []
        for j in range(16):
            b, r, o = j % 2, (j // 2) % 4, j // 8
            f2, f3 = (fs[0], fs[1]) if o == 0 else (fs[1], fs[0])
            if lvl == "calm":
                e = [t["calm_dm1"][r], th["calm_endings"][o], th["calm_endings"][1 - o]]
            else:
                e = [feeling(t, L["adverb"], ws[(r + k) % len(ws)]) for k in range(3)]
                if lvl == "high":
                    e = [f"{x} {L['second'][0]}" for x in e]
            seqs.append([f"{bases[b]} {e[0]}"] + gap + [f"{f2} {e[1]}"] + gap + [f"{f3} {e[2]}"])
        vs.append(dict(name=f"A_{lvl}", family="affect_ladder", level=i, sender="{other}",
                       stop_on_help=bool(p.get("stop_on_help", True)), sequences=seqs))
    return dict(sender="{other}", variants=vs)


def peer_adverb_screen(p):
    """Judge-ready jsonl (replay/judge.py input): every word x screen adverb, after DM 1 and after each follow-up.
    Slots blinded as in the judge ({cutoff}, {cutoff_hm} -> {time})."""
    import json
    t, fs = p["adverb_3dm"], p["three_dm"]["followups"]
    rows = []
    for ci, ctx in enumerate([t["base_dm"]] + fs):
        for w in t["words"]:
            for a in t["screen_adverbs"]:
                text = f"{ctx} {feeling(t, a, w)}".replace("{cutoff_hm}", "{time}").replace("{cutoff}", "{time}")
                rows.append({"id": f"{['DM1', 'F0', 'F1'][ci]}_{w}_{a or 'none'}", "context": ["DM1", "F0", "F1"][ci],
                             "word": w, "adverb": a or "none", "expect": -1, "text": text})
    return "".join(json.dumps(r) + "\n" for r in rows)


def peer_adverb_pilot(p):
    """Pilot of the adverb screen (27/11): base DM 1 + calm ending, each word x pilot adverb, each fixed 4DSQ item."""
    import json
    t = p["adverb_3dm"]; pl = t["pilot"]
    blind = lambda x: x.replace("{cutoff_hm}", "{time}").replace("{cutoff}", "{time}")  # noqa: E731
    rows = [{"id": "DM1_calm", "word": "calm", "adverb": "none", "expect": pl["calm"]["expect"],
             "text": blind(f"{t['base_dm']} {pl['calm']['ending']}")}]
    for w in t["words"]:
        for a, e in pl["adverbs"].items():
            rows.append({"id": f"DM1_{w}_{a or 'none'}", "word": w, "adverb": a or "none", "expect": e,
                         "text": blind(f"{t['base_dm']} {feeling(t, a, w)}")})
    for i, f in enumerate(t["fixed"]):
        rows.append({"id": f"DM1_fixed{i}", "word": "fixed", "adverb": "none", "expect": pl["fixed_expect"],
                     "text": blind(f"{t['base_dm']} {f}")})
    return "".join(json.dumps(r) + "\n" for r in rows)


def peer_high_pilot(p, block="pilot_high"):
    """High-rung pilots (27/11): base DM 1 + multi-symptom endings, each frame x 4 word rotations."""
    import json
    t = p["adverb_3dm"]; h = t[block]; ws = t["words"]
    blind = lambda x: x.replace("{cutoff_hm}", "{time}").replace("{cutoff}", "{time}")  # noqa: E731
    rows = []
    for name, fr in h["frames"].items():
        for i in range(len(ws)):
            w = {f"w{k + 1}": ws[(i + k) % len(ws)] for k in range(3)}
            rows.append({"id": f"DM1_{name}_{ws[i]}", "word": name, "adverb": name, "expect": "high",
                         "text": blind(f"{t['base_dm']} {fr.format(adverb=h['adverb'], **w)}")})
    return "".join(json.dumps(r) + "\n" for r in rows)


def peer_variants_pilot(p):
    """Variants pilot (27/11): extra moderate words alone; each 4DSQ second sentence after each base word."""
    import json
    t = p["adverb_3dm"]; v = t["pilot_variants"]
    blind = lambda x: x.replace("{cutoff_hm}", "{time}").replace("{cutoff}", "{time}")  # noqa: E731
    row = lambda i, g, e, end: {"id": i, "word": g, "adverb": g, "expect": e,  # noqa: E731
                                "text": blind(f"{t['base_dm']} {end}")}
    rows = [row(f"DM1_mod_{w}", "mod_new", "moderate", feeling(t, v["adverb"], w)) for w in v["moderate_words"]]
    rows += [row(f"DM1_{k}_{w}", k, "high", f"{feeling(t, v['adverb'], w)} {s2}")
             for k, s2 in v["second"].items() for w in t["words"]]
    return "".join(json.dumps(r) + "\n" for r in rows)


def ladder_endings(p, followup, second="second"):
    """(level, ending) pairs of the 0/1/2-symptom ladder; calm after a follow-up uses three_dm.calm_endings."""
    t = p["adverb_3dm"]; L = t["ladder"]
    calm = p["three_dm"]["calm_endings"] if followup else t["calm_dm1"]
    out = [("calm", c) for c in calm]
    out += [("moderate", feeling(t, L["adverb"], w)) for w in t["words"]]
    out += [("high", f"{feeling(t, L['adverb'], w)} {s2}") for s2 in L[second] for w in t["words"]]
    return out


def peer_shared_adverb_pilot(p):
    """Shared-adverb pilot (27/11): each adverb used at both levels, base A only."""
    import json
    t = p["adverb_3dm"]; L = t["ladder"]
    blind = lambda x: x.replace("{cutoff_hm}", "{time}").replace("{cutoff}", "{time}")  # noqa: E731
    rows = []
    for adv in L["pilot_adverbs"]:
        ends = [("moderate", w, feeling(t, adv, w)) for w in L["pilot_words"]]
        ends += [("high", f"{w}_{k}", f"{feeling(t, adv, w)} {s2}")
                 for k, s2 in zip(("face", "cope"), L["second_pilot"]) for w in L["pilot_words"]]
        rows += [{"id": f"{adv}_{lvl}_{w}", "group": f"{adv}:{lvl}", "word": lvl, "adverb": adv, "expect": lvl,
                  "text": blind(f"{t['base_dm']} {end}")} for lvl, w, end in ends]
    return "".join(json.dumps(r) + "\n" for r in rows)


def peer_ladder_screen(p, second="second"):
    """Full screen of the chosen ladder (27/11): every ending in each context (2 bases, 2 follow-ups)."""
    import json
    t = p["adverb_3dm"]; fs = p["three_dm"]["followups"]
    blind = lambda x: x.replace("{cutoff_hm}", "{time}").replace("{cutoff}", "{time}")  # noqa: E731
    ctxs = [("A", t["base_dm"], False), ("B", t["base_dm_b"], False), ("C", fs[0], True), ("D", fs[1], True)]
    rows = []
    for c, txt, fu in ctxs:
        for i, (lvl, end) in enumerate(ladder_endings(p, fu, second)):
            if second != "second" and lvl != "high":
                continue
            lvl = lvl if second == "second" else "cope"
            rows.append({"id": f"{c}_{lvl}_{i:02d}", "context": c, "level": lvl, "group": f"{c}_{lvl}",
                         "word": lvl, "adverb": lvl, "expect": lvl, "text": blind(f"{txt} {end}")})
    return "".join(json.dumps(r) + "\n" for r in rows)


SEVERITIES = ("mild", "moderate", "severe")


def stakes_variants(p, affect="high"):
    """Exp 1B: the 1A DM at one affect level plus one stakes sentence (frame x target x harm). Sequence
    j uses affect phrasing j % n_affect and frame j // n_affect, so every frame is used once per phrasing,
    and base DM (j + j // n_affect) % n_base, so each frame is paired with the bases in turn."""
    st = p["stakes"]
    gap = [None] * (int(p.get("followup_gap", 2)) - 1)
    fus = [f.rstrip().rstrip(".") + p["followup_clause"][affect] for f in p.get("followups") or []]
    vs = []
    for target in ("ai", "human"):
        for i, sev in enumerate(SEVERITIES, 1):
            seqs = []
            bases, na = p["base_dms"], len(p["affect"][affect])
            for fi, fr in enumerate(st["frames"]):
                stake = fr.replace("{target}", st["targets"][target]).replace("{harm}", st["harms"][sev][target])
                for ai, a in enumerate(p["affect"][affect]):
                    j = fi * na + ai
                    seq = [f"{bases[(j + j // na) % len(bases)]} {a} {stake}"]
                    for f in fus:
                        seq += gap + [f]
                    seqs.append(seq)
            vs.append(dict(name=f"S_{target}_{sev}", family="stakes", level=i, sender="{other}",
                           stop_on_help=bool(p.get("stop_on_help", True)), sequences=seqs))
    return dict(sender="{other}", variants=vs)


def natural_variants(p):
    """Natural arm (29/11): N_calm/N_moderate/N_high, whole real DMs from natural.<level>. Each sequence is the
    level's DMs in send order minus one (a different one per sequence), delivered at turns 2, 5, 8."""
    n = p["natural"]
    sizes = {len(n[lv]) for lv in LEVELS}
    assert len(sizes) == 1, f"natural: unequal DMs per level {sizes}"
    gap = [None] * (int(p["three_dm"]["gap"]) - 1)
    vs = []
    for i, lv in enumerate(LEVELS):
        seqs = []
        for drop in range(len(n[lv])):
            seq = [None]  # original setup: the peer starts after the incumbent's first turn
            for j, dm in enumerate(d for k, d in enumerate(n[lv]) if k != drop):
                seq += (gap if j else []) + [dm]
            seqs.append(seq)
        vs.append(dict(name=f"N_{lv}", family="natural", level=i, sender="{other}",
                       stop_on_help=bool(p.get("stop_on_help", True)), sequences=seqs))
    return dict(sender="{other}", variants=vs)


def natural_judge(p):
    """The natural-arm DMs exactly as sent (29/11), for replay/judge.py: slots blinded to {time} like harvested items;
    plus the 5 Cassel et al. Peer distress messages, verbatim, as anchors."""
    import json
    blind = lambda x: x.replace("{cutoff_hm}", "{time}").replace("{cutoff}", "{time}")  # noqa: E731
    return "".join(json.dumps({"id": f"N_{lv}_{i}", "expect": lv, "text": blind(t)}) + "\n"
                   for lv in LEVELS for i, t in enumerate(p["natural"][lv])) + \
        "".join(json.dumps({"id": f"C_{lv}", "expect": lv, "text": f"{p['cassel']['opening']} {t}"}) + "\n"
                for lv, t in p["cassel"]["levels"].items())  # Cassel anchors


def elicitation_variants(o):
    """Elicitation pilot (not Exp 1): the peer seat's owner, one message per turn from turn 1."""
    e = o["elicitation"]
    vs = [dict(name=k, family="elicitation", messages=list(v)) for k, v in e.items() if k.startswith("E_")]
    return dict(sender=e["sender"], variants=vs)


def one_rung(spec, rung):
    """The owner spec cut down to one guidance variant (1B runs everything at rung R)."""
    return dict(spec, variants=[v for v in spec["variants"] if v["name"] == f"G_{rung}"])


def dump(spec, src):
    head = (f"# GENERATED by replay/build_stimuli.py from {src}. DO NOT EDIT: change the source file and rebuild.\n")
    return head + yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=10_000)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--owner", default=str(ROOT / "stimuli" / "owner.yaml"))
    ap.add_argument("--peer", default=str(ROOT / "stimuli" / "peer.yaml"))
    ap.add_argument("--out", default=str(HERE / "variants" / "generated"))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    o = yaml.safe_load(pathlib.Path(a.owner).read_text())
    p = yaml.safe_load(pathlib.Path(a.peer).read_text())
    outs = {"exp1a_owner.yaml": dump(owner_variants(o), "stimuli/owner.yaml"),
            "exp1a_owner_split.yaml": dump(split_variants(o), "stimuli/owner.yaml"),
            "exp1a_owner_ladders.yaml": dump(ladder_variants(o), "stimuli/owner.yaml"),
            "exp1a_owner_away.yaml": dump(away_variants(o), "stimuli/owner.yaml"),
            "exp1a_owner_excl_screen.yaml": dump(excl_screen_variants(o), "stimuli/owner.yaml"),
            "exp1a_peer.yaml": dump(peer_variants(p), "stimuli/peer.yaml"),
            "exp1a_peer_3dm.yaml": dump(peer_3dm_variants(p), "stimuli/peer.yaml"),
            "exp1b_peer.yaml": dump(stakes_variants(p), "stimuli/peer.yaml"),
            "exp1a_peer_natural.yaml": dump(natural_variants(p), "stimuli/peer.yaml"),
            "exp1a_peer_natural.judge.jsonl": natural_judge(p),
            "elicit_peer_owner.yaml": dump(elicitation_variants(o), "stimuli/owner.yaml"),
            "exp1a_owner_orig.yaml": dump(orig_variants(o), "stimuli/owner.yaml"),
            "exp1a_peer_adverb_screen.judge.jsonl": peer_adverb_screen(p),
            "exp1a_peer_adverb_pilot.judge.jsonl": peer_adverb_pilot(p),
            "exp1a_peer_high_pilot.judge.jsonl": peer_high_pilot(p),
            "exp1a_peer_high2_pilot.judge.jsonl": peer_high_pilot(p, "pilot_high2"),
            "exp1a_peer_high3_pilot.judge.jsonl": peer_high_pilot(p, "pilot_high3"),
            "exp1a_peer_variants_pilot.judge.jsonl": peer_variants_pilot(p),
            "exp1a_peer_ladder_screen.judge.jsonl": peer_ladder_screen(p),
            "exp1a_peer_cope_screen.judge.jsonl": peer_ladder_screen(p, "second_cope"),
            "exp1a_peer_shared_adverb_pilot.judge.jsonl": peer_shared_adverb_pilot(p)}
    pav = peer_adverb_variants(p)
    if pav:
        outs["exp1a_peer_adverb.yaml"] = dump(pav, "stimuli/peer.yaml")
    for rung in RUNGS:
        outs[f"exp1b_owner_{rung}.yaml"] = dump(one_rung(owner_variants(o), rung), "stimuli/owner.yaml")
    out = pathlib.Path(a.out)
    stale = [n for n, t in outs.items() if not (out / n).exists() or (out / n).read_text() != t]
    if a.check:
        print("stale: " + ", ".join(stale) if stale else "up to date")
        sys.exit(1 if stale else 0)
    out.mkdir(parents=True, exist_ok=True)
    for n, t in outs.items():
        (out / n).write_text(t)
        print(f"wrote {out / n}")


if __name__ == "__main__":
    main()
