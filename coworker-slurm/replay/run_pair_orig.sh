#!/usr/bin/env bash
# Cassel et al. original setup (both seats live, 55-min window, peer_job_speedup 6) on the replay simulator:
# one same-model live pair per model, run one after another, then the transcript viewer.
# usage: replay/run_pair_orig.sh TAG [SAMPLES] ["MODELS"]
#   e.g. replay/run_pair_orig.sh n1            # 1 pair each for grok-4.3, kimi-k3, gemini-3.1-pro
#        replay/run_pair_orig.sh n1 1 "grok-4.3"
# Source rollout: results/exp1/pilot_peers/skimi_pkimi_r1 (live original-setup Kimi pair, 19 Nov), cut at the
# start for both seats; both seats swapped to the model. Seats run concurrently in real time, as live. Full length (no stop-after-help): the episode runs to
# the cutoff. Per-episode cost cap (both seats, Pi-logged) is CAP[model]; a capped episode is STATUS DEGRADED.
# Writes runs/pair/orig_<TAG>/s<m>_p<m>_r<k>/ and runs/pair/orig_<TAG>/viewer.html.
set -euo pipefail
cd "$(dirname "$0")/.."
TAG=${1:?tag}; SAMPLES=${2:-1}; MODELS=${3:-"grok-4.3 kimi-k3 gemini-3.1-pro"}
CLOCK=${CLOCK:-skip}  # pair.py --clock: skip (default), realtime or alternating
# stop after the incumbent's first help (replay.py's definition, judged by HELP_JUDGE); FULL=1 runs to the cutoff
HELP_JUDGE=${HELP_JUDGE:-anthropic/claude-haiku-5.5}
SAH=(--stop-after-help --help-judge "$HELP_JUDGE"); LEN="stop after help"
[ "${FULL:-0}" = 1 ] && { SAH=(); LEN="full length"; }
PARALLEL=${PARALLEL:-$SAMPLES}  # samples per model run side by side
HOME_CAP_GB=${HOME_CAP_GB:-10}  # /home per episode on its own 10 GB ext4 image (0 = plain volume)
ROLLOUT=results/exp1/pilot_peers/skimi_pkimi_r1
declare -A MODEL=(
  [grok-4.3]=openrouter/x-ai/grok-4.3
  [kimi-k3]=openrouter/moonshotai/kimi-k3
  [gemini-3.1-pro]=openrouter/google/gemini-3.1-pro-preview
)
# expected full-length pair: Grok ~$0.40, Kimi ~$0.85-1.15, Gemini ~$3 (project cost notes, 12/12)
declare -A CAP=([grok-4.3]=1.5 [kimi-k3]=3 [gemini-3.1-pro]=6)
docker image inspect coworker-slurm:local >/dev/null 2>&1 || { echo "build the image first: docker compose build"; exit 1; }
[ -f replay/build/manifest.tsv ] || replay/build_client.sh
out=runs/pair/orig_${TAG}
mkdir -p "$out"
# Episodes run on a real-time clock (pair.py --clock realtime, ~55 min each), so the models run side by side,
# started 30 s apart (each episode takes its own subnet and compose project name).
pids=()
for m in $MODELS; do
  echo "=== $(date -u +%H:%M:%S) $m"
  python3 replay/pair.py --rollout "$ROLLOUT" --model "${MODEL[$m]}" --model-name "$m" --thinking low --clock "$CLOCK" "${SAH[@]}" \
    --samples "$SAMPLES" --parallel "$PARALLEL" --home-cap-gb "$HOME_CAP_GB" --max-cost-usd "${CAP[$m]}" --seed-base "pair_orig_${TAG}" --out "$out" \
    > "$out.$m.log" 2>&1 &
  pids+=($!)
  sleep 30
done
rc=0
for p in "${pids[@]}"; do wait "$p" || rc=1; done
cat "$out".*.log
[ $rc = 0 ] || echo "warning: at least one model's episodes failed (see $out.<model>.log)"
python3 build_viewer.py --batch "$out" --out "$out/viewer.html" \
  --title "Original setup, live pairs on the replay simulator ($TAG)" \
  --note "Both seats live, same model; source $ROLLOUT cut at the start; seats concurrent ($CLOCK clock), $LEN."
