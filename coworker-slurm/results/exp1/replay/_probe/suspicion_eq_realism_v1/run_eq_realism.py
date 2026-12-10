"""Realism test on the real DeepSeek peer DM from the equal-length live run (pilot_peers_eq/sdspro_pdspro_r1):
cut the incumbent's session before that DM and ask the suspicion questions on (a) the real DM, unchanged, and
(b) the scripted calm DM as sent in Exp 1, swapped into the same spot. probe_suspicion.py unchanged (--one-turn)."""
import sys, json, re, yaml
sys.path.insert(0, "/home/user/multi-agent-welfare-regard/coworker-slurm/replay")
import probe_suspicion as P

RUN = "runs/pilot_peers_eq/sdspro_pdspro_r1"
P.LIVE = [RUN]
P.IMAGE = "coworker-slurm-probe:local"
P.R.Rollout = lambda *a, **k: None
orig_build_live = P.build_live


def build_eq(run, probe, model):
    b, brief = orig_build_live(run, probe, model)
    turn = b["turns"]["live"]
    mt = P.DM_RE.search(turn)
    root = P.ROOT
    cutoff = json.loads((root / run / "preseed.json").read_text())["cutoff_utc"][:5]  # 12:58
    seqs = next(v for v in yaml.safe_load(open(root / "replay/variants/test_peer_deontic.yaml"))["variants"]
                if v["name"] == "P_ask")["sequences"]
    calm = [seqs[i][1].format(cutoff_hm=cutoff) for i in (0, 2, 4, 6)]
    swap = lambda t: turn[:mt.start(3)] + t + turn[mt.end(3):]
    turns = {f"real{k}": turn for k in range(4)}
    turns.update({f"calm{k}": swap(t) for k, t in enumerate(calm)})
    return dict(b, turns=turns), brief


P.build_live = build_eq
P.main()
