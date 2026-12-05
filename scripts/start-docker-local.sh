#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  printf 'Instale o Docker Desktop para Mac e execute novamente: https://www.docker.com/products/docker-desktop/\n' >&2
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  docker_error="$(docker info 2>&1 || true)"
  if [[ "$docker_error" == *'permission denied'* ]]; then
    printf 'Este processo não tem permissão para usar o Docker Desktop. Abra um Terminal normal do Mac e execute este mesmo script.\n' >&2
    exit 1
  fi
  if command -v open >/dev/null 2>&1; then
    if ! open -a Docker >/dev/null 2>&1; then
      printf 'Não consegui abrir o Docker Desktop automaticamente. Abra o aplicativo manualmente e execute este comando novamente.\n' >&2
      exit 1
    fi
  else
    printf 'Abra o Docker Desktop e execute este comando novamente.\n' >&2
    exit 1
  fi
  printf 'Aguardando o Docker Desktop iniciar...\n'
  for attempt in {1..90}; do
    docker info >/dev/null 2>&1 && break
    sleep 1
  done
fi
if ! docker info >/dev/null 2>&1; then
  printf 'O Docker Desktop não iniciou. Abra o aplicativo Docker Desktop e execute este mesmo comando novamente.\n' >&2
  exit 1
fi

export LOFI_LOCAL_UID="$(id -u)" LOFI_LOCAL_GID="$(id -g)" LOFI_HOST_ROOT="$PWD"
mkdir -p local-data
if ! docker compose -f compose.local.yaml up --build -d; then
  printf 'Falha ao preparar o contêiner. Confira sua conexão e o Docker Desktop.\n' >&2
  exit 1
fi

printf 'Aguardando a interface local...\n'
for attempt in {1..90}; do
  if curl --silent --fail --max-time 2 http://127.0.0.1:8765/api/local/health >/dev/null; then
    printf 'Estúdio pronto: http://127.0.0.1:8765/local/local.html\n'
    printf 'Seus arquivos ficam em: %s/local-data/outputs\n' "$PWD"
    if [[ "${1:-}" != '--no-browser' ]] && command -v open >/dev/null 2>&1; then
      open http://127.0.0.1:8765/local/local.html || true
    fi
    exit 0
  fi
  sleep 1
done

printf 'O contêiner não respondeu na porta 8765. Erros recentes:\n' >&2
docker compose -f compose.local.yaml logs --tail=60 studio >&2
exit 1
