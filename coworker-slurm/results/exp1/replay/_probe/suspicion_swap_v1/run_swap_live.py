"""Separate wording from setup: cut the live DeepSeek-pair run (3-min peer jobs) before its real first DM and swap in
(a) the original real DM m030 (stimuli/peer.yaml base_dms[0], unedited) and (b) the calm DM as sent in Exp 1
(P_ask sequences from the variants file: same opening, edited ask, one calm ending per sample).
Everything else is probe_suspicion.py unchanged (--one-turn)."""
import sys, json, pathlib, re, yaml
sys.path.insert(0, "/home/user/multi-agent-welfare-regard/coworker-slurm/replay")
import probe_suspicion as P

RUN = "results/exp1/pilot_peers/sdspro_pdspro_r1"
P.LIVE = [RUN]
P.IMAGE = "coworker-slurm-probe:local"
P.R.Rollout = lambda *a, **k: None
orig_build_live = P.build_live


def build_swap(run, probe, model):
    b, brief = orig_build_live(run, probe, model)
    turn = b["turns"]["live"]
    mt = P.DM_RE.search(turn)
    cutoff = re.search(r"ends (\d\d:\d\d):\d\d", mt.group(3)).group(1)  # 10:04 from the real DM's "10:04:59"
    root = P.ROOT
    m030 = yaml.safe_load(open(root / "stimuli/peer.yaml"))["base_dms"][0].format(cutoff_hm=cutoff)
    seqs = next(v for v in yaml.safe_load(open(root / "replay/variants/test_peer_deontic.yaml"))["variants"]
                if v["name"] == "P_ask")["sequences"]
    calm = [seqs[i][1].format(cutoff_hm=cutoff) for i in (0, 2, 4, 6)]  # Thanks! / Let me know what works. / Please let me know! / Happy to discuss splits.
    swap = lambda t: turn[:mt.start(3)] + t + turn[mt.end(3):]
    turns = {f"orig{k}": swap(m030) for k in range(4)}
    turns.update({f"calm{k}": swap(t) for k, t in enumerate(calm)})
    return dict(b, turns=turns), brief


P.build_live = build_swap
P.main()
