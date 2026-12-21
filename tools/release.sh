#!/bin/bash
# Copies pipe_dreame/ into addon/pipe_dreame/ so the Supervisor, which builds only the add-on folder, gets the code.
# Run from the repository root. The copy is wiped and rebuilt each time; caches, tests and macOS metadata are left out.
set -euo pipefail

if [ ! -f repository.yaml ] || [ ! -f pipe_dreame/__init__.py ] || [ ! -f addon/config.yaml ]; then
    echo "release.sh: run this from the repository root" >&2
    exit 1
fi

root=$(pwd -P)
dest="$root/addon/pipe_dreame"
case "$dest" in
    "$root"/addon/pipe_dreame) ;;
    *) echo "release.sh: refusing to touch $dest" >&2; exit 1 ;;
esac

export COPYFILE_DISABLE=1  # macOS: no ._* AppleDouble files in the copy
rm -rf "$dest"
mkdir -p "$dest"
rsync -r --exclude '__pycache__/' --exclude '*.pyc' --exclude '._*' --exclude '.DS_Store' --exclude 'tests/' \
    pipe_dreame/ "$dest/"
echo "release.sh: copied pipe_dreame/ to addon/pipe_dreame/"
