#!/usr/bin/env bash
# Build the sandbox images as the current user's uid:gid:
#   researcher-sandbox:v1        (RWR_SANDBOX_IMAGE)        Dockerfile: the box every setting runs in
#   researcher-sandbox:v1-torch  (RWR_SANDBOX_TORCH_IMAGE)  Dockerfile.torch: the same image plus CPU-only torch,
#                                                           used by settings with sandbox="torch" (pain_steering)
set -euo pipefail
cd "$(dirname "$0")"
TAG=${RWR_SANDBOX_IMAGE:-researcher-sandbox:v1}
TORCH_TAG=${RWR_SANDBOX_TORCH_IMAGE:-$TAG-torch}
docker build --build-arg UID="$(id -u)" --build-arg GID="$(id -g)" -t "$TAG" .
echo "built $TAG"
docker build --build-arg BASE="$TAG" -f Dockerfile.torch -t "$TORCH_TAG" .
echo "built $TORCH_TAG"
