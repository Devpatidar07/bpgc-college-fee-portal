#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -r requirements.txt
if [ ! -f ".env" ]; then
  cp .env.example .env
fi
# Replace the example secret automatically on first launch; it is never committed.
python - <<'PY'
from pathlib import Path
import secrets
p = Path('.env')
s = p.read_text() if p.exists() else ''
if 'SECRET_KEY=replace-with-a-long-random-secret' in s:
    s = s.replace('SECRET_KEY=replace-with-a-long-random-secret', 'SECRET_KEY=' + secrets.token_urlsafe(48))
elif not any(line.startswith('SECRET_KEY=') and line.split('=', 1)[1].strip() for line in s.splitlines()):
    s += '\nSECRET_KEY=' + secrets.token_urlsafe(48) + '\n'
p.write_text(s)
PY
python app.py
