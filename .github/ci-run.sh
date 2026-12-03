#!/usr/bin/env bash
# Run one CI command in a throwaway Python container on the self-hosted runner (ci-runner-01).
# The runner image has no Python, so each job starts python:<.python-version>, installs the pinned
# uv, syncs the locked dependencies and runs the command. pip and uv caches live in a Docker
# volume on the host, so repeat runs install from cache.
# Usage (from a workflow step): .github/ci-run.sh make test
set -euo pipefail

: "${GITHUB_WORKSPACE:?run this from a GitHub Actions job}" "${UV_VERSION:?set UV_VERSION in the workflow}"
python_version="$(<"$GITHUB_WORKSPACE/.python-version")"

exec docker run --rm \
  -v "$GITHUB_WORKSPACE:$GITHUB_WORKSPACE" -w "$GITHUB_WORKSPACE" \
  -v payroll-support-triage-ci-cache:/cache \
  -e PIP_CACHE_DIR=/cache/pip -e UV_CACHE_DIR=/cache/uv \
  -e UV_LINK_MODE=copy -e UV_PYTHON_DOWNLOADS=never -e PYTHONDONTWRITEBYTECODE=1 \
  -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0='*' \
  -e FORBIDDEN_TERMS \
  "python:${python_version}-trixie" \
  sh -c 'pip install --quiet --root-user-action=ignore --disable-pip-version-check "uv==$0" \
    && uv sync --locked --quiet && exec "$@"' "$UV_VERSION" "$@"
