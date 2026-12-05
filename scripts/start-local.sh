#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p local-data/logs
# Keep uv's cache inside the project so restricted macOS shells can install here.
export UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/local-data/uv-cache}"

missing=()
for executable in uv npm ffmpeg ffprobe; do
  command -v "$executable" >/dev/null 2>&1 || missing+=("$executable")
done
if (("${#missing[@]}")); then
  printf 'Faltam programas: %s\n' "${missing[*]}" >&2
  printf 'No Mac: brew install uv node ffmpeg\n' >&2
  exit 1
fi

if [[ ! -x .venv/bin/python ]]; then
  uv venv --python 3.12 .venv || {
    printf 'Não consegui preparar o Python 3.12. Confira sua conexão e execute: uv python install 3.12\n' >&2
    exit 1
  }
fi

if [[ ! -f .venv/.lofi-dependencies-ready || requirements.txt -nt .venv/.lofi-dependencies-ready ]]; then
  uv pip install --python .venv/bin/python -r requirements.txt || {
    printf 'Falha ao instalar dependências Python. Confira sua conexão e tente novamente.\n' >&2
    exit 1
  }
  touch .venv/.lofi-dependencies-ready
fi

if [[ ! -f web/app/local.html || frontend/package-lock.json -nt web/app/local.html || frontend/src/local.tsx -nt web/app/local.html || frontend/src/local.css -nt web/app/local.html || frontend/vite.config.ts -nt web/app/local.html ]]; then
  (cd frontend && npm ci --no-audit --no-fund && npm run typecheck && npm run build) || {
    printf 'Falha ao preparar a interface. Confira Node.js, a conexão e execute novamente.\n' >&2
    exit 1
  }
fi

printf 'Estúdio local: http://127.0.0.1:8765/local/local.html\n'
printf 'Logs: local-data/logs/studio.log\n'
if [[ "${1:-}" == "--no-browser" ]]; then
  :
elif command -v open >/dev/null; then
  # Open only once the API is answering; slow Macs may need more than two seconds.
  (for attempt in {1..60}; do
     if curl --silent --fail --max-time 1 http://127.0.0.1:8765/api/local/health >/dev/null; then
       open http://127.0.0.1:8765/local/local.html
       exit 0
     fi
     sleep 1
   done) >/dev/null 2>&1 &
fi
if ! .venv/bin/python -m uvicorn studio.local_api:app --host 127.0.0.1 --port 8765 \
  2>&1 | tee -a local-data/logs/studio.log; then
  printf 'Não foi possível abrir a página. Confira a mensagem acima e libere a porta 8765, se estiver ocupada.\n' >&2
  exit 1
fi
