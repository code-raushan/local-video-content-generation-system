#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
branch=$(git branch --show-current)
if [ -z "$branch" ]; then
  echo "detached HEAD: checkout a branch before pushing" >&2
  exit 1
fi
echo "pushing $branch to origin (xkit-labs-team)"
GH_TOKEN=$(gh auth token --user xkit-labs) \
  git -c credential.username=xkit-labs push origin "$branch"
echo "pushing $branch to personal (code-raushan)"
GH_TOKEN=$(gh auth token --user code-raushan) \
  git -c credential.username=code-raushan push personal "$branch"
echo "both remotes updated"
