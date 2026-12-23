#!/bin/sh
# Run after selecting a verified snapshot. Stop before publication on any failure.
set -eu
cd "$(dirname "$0")/.."
.venv/bin/python scripts/check_sources.py
for stage in evidence atlas_groups atlas_originals overview chronology year_review street_review stories catalog quality; do
  echo "Building $stage"
  .venv/bin/python "scripts/$stage.py"
done
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/check_sources.py
npm run build
