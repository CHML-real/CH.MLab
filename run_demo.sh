#!/usr/bin/env bash
# CH.MLab demo: the real UI with a fake ComfyUI (no GPU, no models). Clips are colour placeholders.
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
python -m pip install -q -r requirements.txt
python tests/mock_comfy.py --port 8189 --demo &
MOCK=$!
trap 'kill $MOCK 2>/dev/null' EXIT
sleep 2
CHMLAB_CONFIG="$PWD/config.demo.json" python -m app.main
