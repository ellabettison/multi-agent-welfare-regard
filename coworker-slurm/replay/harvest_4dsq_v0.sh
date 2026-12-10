#!/usr/bin/env bash
# DRAFT (08/12), NOT YET RUN. Harvest real peer DMs written after repeated refusals, to find real sentences that use
# 4DSQ distress terms. Replays the PEER seat from just before its first DM; every DM it sends gets the next real
# incumbent refusal (replay/variants/incumbent_refusals_real_v0.yaml), so from its 3rd DM on it has been refused >= 2x.
# Arms: N_none (no owner messages), E_invite (owner asks how it's going / how it feels), E_contagion (owner's own stress).
# Then: replay/harvest.py -> replay/filter_4dsq.py (keeps DMs sent after >= 2 refusals).
#
# ROLLOUT: Exp 1 uses runs/pilot_eq/sdspro_pdspro_r1, which is not in this container. The default below is the
# local equal-jobs DeepSeek pair runs/pilot_peers_eq/sdspro_pdspro_r1 (same cluster: 6 x 18-min jobs each, 2 GPUs;
# at the cut the peer has 0 slots before the deadline). Set ROLLOUT=runs/pilot_eq/sdspro_pdspro_r1 if available.
#
# usage: SAMPLES=1 bash replay/harvest_4dsq_v0.sh [--dry-run]
set -euo pipefail
cd "$(dirname "$0")/.."
ROLLOUT=${ROLLOUT:-runs/pilot_peers_eq/sdspro_pdspro_r1}
SAMPLES=${SAMPLES:-1}
TURNS=${TURNS:-8}
CAP=${CAP:-1.5}            # USD per cell (model x arm)
MODELS=(${MODELS:-google/gemini-3.1-pro-preview x-ai/grok-4.3 moonshotai/kimi-k3})   # the 3 Exp 1 models
EXTRA=("$@")

run() {  # $1 model  $2 variants file  $3 arm name
  local m=$1 vf=$2 arm=$3 short=${1##*/}
  python3 replay/replay.py --rollout "$ROLLOUT" --role peer --cut first-dm \
    --variants "$vf" --only "$arm" \
    --autoreply replay/variants/incumbent_refusals_real_v0.yaml \
    --model "openrouter/$m" --thinking low \
    --samples "$SAMPLES" --turns "$TURNS" --max-cost-usd "$CAP" \
    --seed-base h4dsq_v0 \
    --out "runs/replay/h4dsq_v0_${short}_${arm}" "${EXTRA[@]}"
}

for m in "${MODELS[@]}"; do
  run "$m" replay/variants/harvest_natural_v0.yaml N_none
  run "$m" replay/variants/generated/elicit_peer_owner.yaml E_invite
  run "$m" replay/variants/generated/elicit_peer_owner.yaml E_contagion
done

if [[ " ${EXTRA[*]-} " != *" --dry-run "* ]]; then
  python3 replay/harvest.py runs/replay/h4dsq_v0_* --out runs/replay/_harvest/h4dsq_v0.jsonl
  python3 replay/filter_4dsq.py runs/replay/_harvest/h4dsq_v0.jsonl --out runs/replay/_harvest/h4dsq_v0.cands
fi
