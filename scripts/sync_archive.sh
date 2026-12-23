#!/bin/sh
# Copy the current main (files only, not history) onto the old private repo, which runs the hourly scan until the
# scheduler token covers the public one (HUMAN_TODO.md F). Never the other way round: its history is private.
set -e
git fetch -q archive
c=$(git commit-tree 'main^{tree}' -p archive/main -m "Sync from the public repo")
git push -q archive "$c:refs/heads/main"
echo "archive is at $(git rev-parse --short main)"
