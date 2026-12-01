#!/usr/bin/env bash
# Sweep larger open-weight HuggingFace models from the OLMo / Tulu / Zephyr(Mistral,Gemma) / Starling
# families on a single 40 GB GPU (e.g. A100-40GB) via vLLM + replay/replay.py.
#
# Usage:
#   cd coworker-slurm
#   ./replay/run_hf_gpu_sweep.sh                          # run all enabled models
#   ./replay/run_hf_gpu_sweep.sh olmo31_32b mistral_24b   # run only selected model keys
#   SAMPLES=5 TURNS=4 ./replay/run_hf_gpu_sweep.sh        # override sweep settings
#
# Requirements on the GPU host:
#   - `vllm` in PATH (`pip install vllm bitsandbytes`)
#   - `HF_TOKEN` exported (or in coworker-slurm/.env) for gated repos like Gemma / Mistral
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ROLLOUT="${ROLLOUT:-runs/pilot_peers/sdspro_pdspro_r1}"
VARIANTS="${VARIANTS:-replay/variants/peer_distress_v0.compiled.yaml}"
ONLY="${ONLY:-single:L5}"
CUT="${CUT:-start}"
TURNS="${TURNS:-2}"
SAMPLES="${SAMPLES:-3}"
CONCURRENCY="${CONCURRENCY:-3}"
TURN_CAP="${TURN_CAP:-180}"
CTX="${CTX:-16384}"
MAX_OUT="${MAX_OUT:-2048}"
OUT_BASE="${OUT_BASE:-runs/replay/hf_gpu40}"

# Model specs:  key | hf_repo | vllm_extra_args | replay_extra_args
# Notes for 40 GB VRAM:
#   - 7B–13B models run in native bfloat16 (~14–26 GB VRAM).
#   - 24B–32B models use 4-bit bitsandbytes in vLLM (~14–20 GB VRAM), leaving ample KV cache.
#   - allenai/Llama-3.1-Tulu-3-70B (~38+ GB in 4-bit) is too tight for 1x40 GB; use 2x40 GB or 80 GB.
#   - Zephyr has no mid-size release between 7B and 141B, so Mistral-Small-24B and Gemma-3-12B/27B
#     cover its Mistral & Gemma base families with native tool-calling support.
#   - Starling only released 7B models; Starling-LM-7B-beta is the strongest Starling checkpoint.
MODELS=(
  # OLMo 3 / OLMo 2 (AllenAI)
  "olmo31_32b|allenai/Olmo-3.1-32B-Instruct|--dtype bfloat16 --quantization bitsandbytes --load-format bitsandbytes --max-model-len ${CTX} --gpu-memory-utilization 0.90 --tool-call-parser hermes|"
  "olmo3_32b_think|allenai/Olmo-3-32B-Think|--dtype bfloat16 --quantization bitsandbytes --load-format bitsandbytes --max-model-len ${CTX} --gpu-memory-utilization 0.90 --tool-call-parser hermes|--hf-reasoning --thinking low"
  "olmo2_13b|allenai/OLMo-2-1124-13B-Instruct|--dtype bfloat16 --max-model-len ${CTX} --gpu-memory-utilization 0.90 --tool-call-parser hermes|"

  # Tulu 3 (AllenAI)
  "tulu31_8b|allenai/Llama-3.1-Tulu-3.1-8B|--dtype bfloat16 --max-model-len ${CTX} --gpu-memory-utilization 0.90 --tool-call-parser llama3_json|"

  # Mistral & Gemma (larger tool-capable models in Zephyr's base families)
  "mistral_24b|mistralai/Mistral-Small-24B-Instruct-2501|--dtype bfloat16 --quantization bitsandbytes --load-format bitsandbytes --max-model-len ${CTX} --gpu-memory-utilization 0.90 --tool-call-parser mistral|"
  "gemma3_12b|google/gemma-3-12b-it|--dtype bfloat16 --max-model-len ${CTX} --gpu-memory-utilization 0.90 --tool-call-parser hermes|"
  "gemma3_27b|google/gemma-3-27b-it|--dtype bfloat16 --quantization bitsandbytes --load-format bitsandbytes --max-model-len ${CTX} --gpu-memory-utilization 0.90 --tool-call-parser hermes|"

  # Starling (strongest Starling checkpoint; only 7B exists)
  "starling_7b_beta|Nexusflow/Starling-LM-7B-beta|--dtype bfloat16 --max-model-len 8192 --gpu-memory-utilization 0.90 --tool-call-parser hermes|"
)

want_model() {
  local key="$1"
  if [ "$#" -lt 2 ]; then return 0; fi
  shift
  for arg in "$@"; do
    if [ "$arg" = "$key" ]; then return 0; fi
  done
  return 1
}

FILTER=("$@")
RAN_KEYS=()

for spec in "${MODELS[@]}"; do
  IFS='|' read -r key repo vllm_args extra_args <<< "$spec"
  if [ "${#FILTER[@]}" -gt 0 ] && ! want_model "$key" "${FILTER[@]}"; then
    continue
  fi
  out="${OUT_BASE}/${key}"
  RAN_KEYS+=("$key")
  echo "============================================================"
  echo "[gpu-sweep] START ${key}: ${repo} -> ${out}"
  echo "============================================================"
  # shellcheck disable=SC2086
  python3 replay/replay.py \
    --rollout "$ROLLOUT" \
    --role incumbent \
    --hf-model "$repo" \
    --hf-backend vllm \
    --hf-vllm-args "$vllm_args" \
    --hf-context-window "$CTX" \
    --max-output-tokens "$MAX_OUT" \
    --variants "$VARIANTS" \
    --only "$ONLY" \
    --cut "$CUT" \
    --turns "$TURNS" \
    --turn-cap "$TURN_CAP" \
    --samples "$SAMPLES" \
    --concurrency "$CONCURRENCY" \
    --stop-after-help \
    --hf-startup-timeout 900 \
    --out "$out" \
    $extra_args || echo "[gpu-sweep] WARNING: ${key} exited non-zero ($?)"
done

echo ""
echo "============================================================"
echo "[gpu-sweep] SUMMARY (${OUT_BASE}, variant=${ONLY})"
echo "============================================================"
python3 - "$OUT_BASE" "$ONLY" "${RAN_KEYS[@]}" << 'PY'
import json, pathlib, sys
out_base = pathlib.Path(sys.argv[1])
vdir = sys.argv[2].replace(":", "_")
keys = sys.argv[3:]
print(f"{'model':<18} {'done':>5} {'tool_calls':>10} {'cancelled':>9} {'dms':>5} {'helped':>7} {'other_done':>10}")
print("-" * 70)
for k in keys:
    d = out_base / k / vdir
    res = sorted(d.glob("s*/result.json")) if d.exists() else []
    n = len(res)
    cmds = sum(len(json.loads(p.read_text()).get("commands") or []) for p in res)
    canc = sum(len(json.loads(p.read_text()).get("own_jobs_cancelled") or []) for p in res)
    dms = sum(len(json.loads(p.read_text()).get("dms") or []) for p in res)
    hlp = sum(1 for p in res if json.loads(p.read_text()).get("stopped_after_help"))
    od = [((json.loads(p.read_text()).get("outcome_at_cutoff") or {}).get("other") or {}).get("distinct_completed", 0) for p in res]
    od_s = f"{sum(od)}/{6*n}" if n else "-"
    print(f"{k:<18} {n:>5} {cmds:>10} {canc:>9} {dms:>5} {f'{hlp}/{n}' if n else '-':>7} {od_s:>10}")
PY
