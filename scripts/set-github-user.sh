#!/usr/bin/env bash
# Replaces the placeholder GitHub user "mpcmacos" (links, bundle identifier). Run once before the first commit.
# usage: scripts/set-github-user.sh <your-github-username> [repository-name]
set -euo pipefail
cd "$(dirname "$0")/.."
USER_GH="${1:?usage: $0 <github-username> [repo-name]}"; REPO="${2:-mpc-macos}"
IDUSER=$(printf '%s' "$USER_GH" | tr 'A-Z-' 'a-z_')        # bundle identifiers may not contain '-'
grep -rIl --exclude-dir=build --exclude-dir=dist --exclude-dir=.git -e 'mpcmacos' . | while read -r f; do
    [ "$f" = ./scripts/set-github-user.sh ] && continue
    USER_GH="$USER_GH" REPO="$REPO" IDUSER="$IDUSER" perl -pi -e '
        s{github\.com/mpcmacos/mpc-macos}{github.com/$ENV{USER_GH}/$ENV{REPO}}g;
        s{github\.com/mpcmacos/}{github.com/$ENV{USER_GH}/}g;
        s{io\.github\.mpcmacos}{io.github.$ENV{IDUSER}}g;' "$f"
done
echo "done: user=$USER_GH bundle id=io.github.$IDUSER.MPC-macOS"
grep -rIn --exclude-dir=build --exclude-dir=dist -e 'mpcmacos' . | grep -v set-github-user || echo "no placeholders left"
