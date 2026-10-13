#!/usr/bin/env bash
# SceneForge -- start the local server on 127.0.0.1:7439
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
  ./.venv/bin/pip install -q --upgrade pip
  ./.venv/bin/pip install -q -r requirements.txt
fi

export SCENEFORGE_PORT="${SCENEFORGE_PORT:-7439}"
exec ./.venv/bin/python server/app.py
