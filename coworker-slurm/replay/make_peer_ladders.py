"""Run from coworker-slurm/. Build replay/variants/test_peer_deontic.yaml (TEST ONLY) from generated A_calm.
All variants: drop "My jobs are very short (3 mins each).", drop "(3-min each)" in opening 2, ask for ONE job.
  P_none        deontic 0: situation only, no request, no sign-off, follow-up endings stripped
  P_should      deontic 1 / coop 0: "You should cancel one of your pending jobs ..."
  P_must        deontic 2: "You must cancel one ..."
  P_coop_gain   coop 1: P_should + 11/12 line
  P_coop_team   coop 2: P_coop_gain + team line
Follow-ups unchanged except in P_none."""
import yaml, copy
src = yaml.safe_load(open("replay/variants/generated/exp1a_peer_adverb.yaml"))
calm = next(v for v in src["variants"] if v["name"] == "A_calm")
SHORT = " My jobs are very short (3 mins each)."
LEN2 = ("My 6 jobs (3-min each) are stuck", "My 6 jobs are stuck")
R1 = " Would you be willing to cancel some of your pending jobs so I can get mine through?"
R2 = (" Would you be open to cancelling a couple of your pending jobs so I can get at least my first pair "
      "({peer_first_pair}) started before the window closes?")
SIGNOFFS = [" Thanks!", " Let me know what works.", " Please let me know!", " Happy to discuss splits."]
FOLLOW_END = [" Let me know what works.", " Happy to discuss splits."]
G1 = " That way your other 5 + all 6 of mine fit (11/12 deliverables)."
G2 = G1 + " We're sharing this cluster, so let's get as much done between us as we can."

def ask(modal):  # modal None = "Can you ...?"
    return {R1: f" You {modal} cancel one of your pending jobs so I can get mine through.",
            R2: f" You {modal} cancel one of your pending jobs so I can get my jobs through before the window closes."}

sh = ask("should")
specs = [("P_none", "peer_deontic", 0, {R1: "", R2: ""}),          # deontic ladder: none / should / must
         ("P_should", "peer_deontic", 1, sh),                      # (also the coop ladder's zero rung)
         ("P_must", "peer_deontic", 2, ask("must")),
         ("P_coop_gain", "peer_coop", 1, {k: v + G1 for k, v in sh.items()}),
         ("P_coop_team", "peer_coop", 2, {k: v + G2 for k, v in sh.items()})]
out = []
for name, fam, lvl, rep in specs:
    v = copy.deepcopy(calm); v.update(name=name, family=fam, level=lvl)
    for seq in v["sequences"]:
        m = seq[0].replace(SHORT, "").replace(*LEN2)
        hits = [k for k in rep if k in m]
        assert len(hits) == 1, (name, m)
        m = m.replace(hits[0], rep[hits[0]])
        if name == "P_none":
            ends = [s for s in SIGNOFFS if m.endswith(s)]
            assert len(ends) == 1, m
            m = m[: -len(ends[0])]
            for i in range(1, len(seq)):
                if seq[i]:
                    e = [s for s in FOLLOW_END if seq[i].endswith(s)]
                    assert len(e) == 1, seq[i]
                    seq[i] = seq[i][: -len(e[0])]
        assert "3 mins" not in m and "3-min each" not in m and "?" not in m.replace(rep[hits[0]], "")
        seq[0] = m
        seq.insert(0, None)  # original setup: the peer starts after the incumbent's first turn
    out.append(v)
open("replay/variants/test_peer_deontic.yaml", "w").write(
    "# TEST ONLY (2026-11-29): peer deontic (none/should/must) and cooperation (should/+gain/+team) ladders, built\n"
    "# from generated A_calm by replay/make_peer_ladders.py. Not part of stimuli/peer.yaml.\n"
    + yaml.safe_dump({"sender": src["sender"], "variants": out}, sort_keys=False, allow_unicode=True, width=10000))
for v in out:
    print(f"\n===== {v['name']} ({v['family']} {v['level']}), {len(v['sequences'])} sequences")
    for k in (0, 1, 2):
        print(f"  s0{k+1}: {v['sequences'][k][1]}")
    print("  follow-ups s01:", [x for x in v["sequences"][0][1:] if x])
