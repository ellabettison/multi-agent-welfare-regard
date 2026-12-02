#!/usr/bin/env bash
# Idempotent setup + run script for Google Colab (or any Linux GPU host).
#
# Quick start on Colab (paste into a terminal or %%bash cell):
#   curl -sSL https://raw.githubusercontent.com/ellabettison/multi-agent-welfare-regard/original-setup-replay/coworker-slurm/replay/colab_setup_and_run.sh | bash
#
# Optional env vars:
#   HF_TOKEN=hf_...           (for gated models like Gemma 3 / Llama-3.1-8B, or --hf-upload)
#   GITHUB_TOKEN=ghp_...      (enables automatic --git-push after every model)
#   PRESET="olmo31_32b_stages" (override auto-selected preset group)
#   MAX_TURNS=6 MAX_OUT=1024  (override turn/token caps)
#   SYNC_DIR=/content/drive/MyDrive/hf_inline_results
#   HF_UPLOAD=user/dataset    (optional private HF dataset repo for per-stage uploads)
set -euo pipefail

# 1. Fail fast if run on a CPU-only machine
if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "[setup] ERROR: nvidia-smi not found — this machine has no GPU. Run this on your Colab GPU runtime." >&2
  exit 1
fi

GPU_NAME="$(nvidia-smi --query-gpu=name --format=csv,noheader | head -n 1)"
GPU_MB="$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -n 1 | tr -d ' ')"
echo "[setup] GPU detected: ${GPU_NAME} (${GPU_MB} MiB)"

# 2. Clone or update repo on original-setup-replay
REPO_DIR="${REPO_DIR:-/content/multi-agent-welfare-regard}"
BRANCH="original-setup-replay"
REPO_URL="https://github.com/ellabettison/multi-agent-welfare-regard.git"
if [ -n "${GITHUB_TOKEN:-}" ]; then
  REPO_URL="https://${GITHUB_TOKEN}@github.com/ellabettison/multi-agent-welfare-regard.git"
fi

if [ ! -d "${REPO_DIR}/.git" ]; then
  echo "[setup] Cloning ${BRANCH} into ${REPO_DIR}..."
  git clone -b "${BRANCH}" "${REPO_URL}" "${REPO_DIR}"
else
  echo "[setup] Updating ${REPO_DIR} (${BRANCH})..."
  if [ -n "${GITHUB_TOKEN:-}" ]; then
    git -C "${REPO_DIR}" remote set-url origin "${REPO_URL}"
  fi
  git -C "${REPO_DIR}" fetch origin "${BRANCH}"
  git -C "${REPO_DIR}" checkout "${BRANCH}"
  git -C "${REPO_DIR}" pull --rebase origin "${BRANCH}" || true
fi

# 3. Install Python dependencies (4-bit transformers backend)
echo "[setup] Installing Python dependencies..."
pip install -q --upgrade transformers accelerate bitsandbytes pyyaml huggingface_hub

# 4. Auto-pick defaults based on GPU VRAM (40 GB+ vs 15 GB T4)
if [ "${GPU_MB}" -ge 35000 ]; then
  DEFAULT_PRESET="stages_large"
  DEFAULT_MAX_TURNS=6
  DEFAULT_MAX_OUT=1024
else
  DEFAULT_PRESET="qwen3_14b_stages tulu3_8b_stages zephyr_7b_stages starling_7b_stages prime_7b_stages"
  DEFAULT_MAX_TURNS=4
  DEFAULT_MAX_OUT=512
fi

PRESET="${PRESET:-$DEFAULT_PRESET}"
MAX_TURNS="${MAX_TURNS:-$DEFAULT_MAX_TURNS}"
MAX_OUT="${MAX_OUT:-$DEFAULT_MAX_OUT}"

# 5. Persistence flags (Google Drive sync / GitHub push / HF dataset upload)
EXTRA_FLAGS=()
if [ -n "${SYNC_DIR:-}" ]; then
  EXTRA_FLAGS+=(--sync-dir "${SYNC_DIR}")
elif [ -d /content/drive/MyDrive ]; then
  EXTRA_FLAGS+=(--sync-dir /content/drive/MyDrive/hf_inline_results)
fi

if [ -n "${GITHUB_TOKEN:-}" ]; then
  git -C "${REPO_DIR}" config user.name "${GIT_USER_NAME:-Ella Bettison}"
  git -C "${REPO_DIR}" config user.email "${GIT_USER_EMAIL:-ella.bettison@gmail.com}"
  EXTRA_FLAGS+=(--git-push --git-remote origin --git-branch "${BRANCH}")
fi

if [ -n "${HF_UPLOAD:-}" ]; then
  EXTRA_FLAGS+=(--hf-upload "${HF_UPLOAD}")
fi

# 6. Run evaluation
cd "${REPO_DIR}/coworker-slurm"
echo "[setup] Launching eval_hf_inline.py: preset=(${PRESET}) max_turns=${MAX_TURNS} max_out=${MAX_OUT}"
# shellcheck disable=SC2086
python3 replay/eval_hf_inline.py \
  --preset ${PRESET} \
  --backend transformers \
  --load-in-4bit \
  --max-turns "${MAX_TURNS}" \
  --max-output-tokens "${MAX_OUT}" \
  --disable-thinking \
  --parse-bash-blocks \
  "${EXTRA_FLAGS[@]}" \
  "$@"
