#!/usr/bin/env bash
#
# sync-spec.sh — sync the FPF repo from upstream and regenerate the split spec.
#
# Workflow:
#   1. checkout main
#   2. fast-forward main to upstream/main (pull latest from upstream)
#   3. checkout agent-env and rebase it onto main
#   4. regenerate spec/ (split_spec.py) and format tables (format_tables.py)
#
# Robustness: the script relocates itself to a temp dir before any branch
# switch. A running bash script is read from disk line-by-line, so git checkout
# / rebase could otherwise rewrite or delete this file mid-run.

set -euo pipefail

REPO_ROOT="."
MAIN_BRANCH="main"
WORK_BRANCH="splitting"
UPSTREAM_REMOTE="upstream"

# --- Self-relocation: survive branch switches ------------------------------
SCRIPT_PATH="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
if [[ "$SCRIPT_PATH" == "$REPO_ROOT"* ]]; then
  TMP_BIN="$(mktemp -d)/fpf-sync.sh"
  cp "$0" "$TMP_BIN"
  chmod +x "$TMP_BIN"
  echo "Relocated to $TMP_BIN (branch switches will not corrupt the script)"
  exec bash "$TMP_BIN" "$@"
fi

# --- Setup -----------------------------------------------------------------
cd "$REPO_ROOT"

if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "ERROR: $REPO_ROOT is not a git repository." >&2
  exit 1
fi

if ! git remote get-url "$UPSTREAM_REMOTE" >/dev/null 2>&1; then
  echo "ERROR: remote '$UPSTREAM_REMOTE' is not configured." >&2
  exit 1
fi

# Refuse to run git operations while the tree is dirty: uncommitted work (e.g.
# staged spec/ changes) would block checkout/rebase or risk being lost.
if [[ -n "$(git status --porcelain)" ]]; then
  echo "ERROR: working tree is not clean. Commit or stash your changes first." >&2
  echo "The following paths are modified:" >&2
  git status --porcelain | head -50 >&2
  exit 1
fi

# --- 1-2. main -> upstream/main -------------------------------------------
echo "==> Switching to $MAIN_BRANCH"
git checkout "$MAIN_BRANCH"

echo "==> Fetching $UPSTREAM_REMOTE/$MAIN_BRANCH"
git fetch "$UPSTREAM_REMOTE" "$MAIN_BRANCH"

echo "==> Fast-forwarding $MAIN_BRANCH to $UPSTREAM_REMOTE/$MAIN_BRANCH"
git merge --ff-only "$UPSTREAM_REMOTE/$MAIN_BRANCH"

# --- 3. rebase agent-env ----------------------------------------------------
echo "==> Switching to $WORK_BRANCH"
git checkout "$WORK_BRANCH"

echo "==> Rebasing $WORK_BRANCH onto $MAIN_BRANCH"
git rebase "$MAIN_BRANCH"

# --- 4. regenerate the split spec -------------------------------------------
echo "==> Regenerating spec/ (split_spec.py)"
python3 "$REPO_ROOT/split_spec.py"

echo "==> Formatting tables (format_tables.py)"
python3 "$REPO_ROOT/format_tables.py"

# --- 5. verification scripts ------------------------------------------------
echo "==> Verifying split (split_summary.py)"
python3 "$REPO_ROOT/split_summary.py"

echo "==> Verifying split (check_split.py)"
python3 "$REPO_ROOT/check_split.py"

echo "==> Comparing with original (compare_spec.py)"
python3 "$REPO_ROOT/compare_spec.py"

echo ""
echo "Sync complete. Branch: $(git branch --show-current)"
echo "Review the regenerated spec/ changes and commit them when ready."

git add .
git commit -m "Update"

