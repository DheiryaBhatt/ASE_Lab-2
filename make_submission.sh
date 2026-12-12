#!/usr/bin/env bash
# Build the PANDA material ZIP from the committed state of the repo.
#   ./make_submission.sh 07        -> group-07_lab2.zip with top folder group-07/
# Only tracked files go in (git archive), so .env, .venv/, runs/ and agent workspaces stay out.
# Commit everything first: uncommitted changes are NOT in the ZIP.
set -euo pipefail
cd "$(dirname "$0")"

group="${1:?usage: ./make_submission.sh <group number, e.g. 07>}"
name="group-${group}"
out="${name}_lab2.zip"

if ! git diff --quiet HEAD --; then
  echo "warning: uncommitted changes, they will not be in the ZIP" >&2
fi

git archive --format=zip --prefix="${name}/" -o "$out" HEAD

if unzip -l "$out" | grep -E '(^|/)\.env$|\.venv/|/workspace|\.mp4$'; then
  echo "error: forbidden file in $out" >&2
  exit 1
fi
echo "wrote $out ($(du -h "$out" | cut -f1))"
