#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -f esquematizador.pyz ]]; then echo 'Extraia o ZIP completo.' >&2; exit 1; fi
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
if ! .venv/bin/python -c 'import tkinter, requests, docx, googleapiclient, google_auth_oauthlib, PIL.ImageTk'; then
  .venv/bin/python -m pip install -r requirements.txt
fi
if [[ -f requirements-transcricao.txt ]] && ! .venv/bin/python -c 'import youtube_transcript_api' 2>/dev/null; then
  .venv/bin/python -m pip install --retries 1 --timeout 15 -r requirements-transcricao.txt || echo 'Aviso: transcrição indisponível; o restante do aplicativo funciona normalmente.' >&2
fi
.venv/bin/python esquematizador.pyz --check
exec .venv/bin/python esquematizador.pyz
