#!/usr/bin/env bash
# Usage: bash scripts/push-to-github.sh https://github.com/<user>/<repo>.git
set -euo pipefail
REPO_URL="${1:?Usage: bash scripts/push-to-github.sh <github-repo-url>}"
cd "$(dirname "$0")/.."
git init 2>/dev/null || true
git branch -M main
git remote remove origin 2>/dev/null || true
git remote add origin "$REPO_URL"
git add -A
if ! git diff --cached --quiet; then
  git commit -m "feat: CMR Frontier Insights - chemistry, materials and rare earths intelligence"
fi
git push -u origin main
echo "Pushed to $REPO_URL"
