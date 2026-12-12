#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  printf 'Instale e abra o Docker Desktop; este modo usa Docker Compose.\n' >&2
  exit 1
fi

mkdir -p local-data
env_file=local-data/workshop.env
if [[ ! -f "$env_file" ]]; then
  command -v openssl >/dev/null 2>&1 || { printf 'OpenSSL é necessário para criar as credenciais locais.\n' >&2; exit 1; }
  postgres_password=$(openssl rand -hex 24)
  minio_password=$(openssl rand -hex 24)
  admin_password=$(openssl rand -hex 24)
  master_key=$(openssl rand -base64 32 | tr '+/' '-_')
  umask 077
  cat > "$env_file" <<EOF
POSTGRES_USER=lofi_local
POSTGRES_PASSWORD=$postgres_password
POSTGRES_DB=lofi_local
DATABASE_URL=postgresql://lofi_local:$postgres_password@postgres:5432/lofi_local
REDIS_URL=redis://redis:6379/0
MINIO_ROOT_USER=lofi_local
MINIO_ROOT_PASSWORD=$minio_password
S3_ENDPOINT=http://minio:9000
S3_BUCKET=lofi-studio
S3_ACCESS_KEY_ID=lofi_local
S3_SECRET_ACCESS_KEY=$minio_password
S3_REGION=us-east-1
STUDIO_ADMIN_USER=local-admin
STUDIO_ADMIN_PASSWORD=$admin_password
STUDIO_MASTER_KEY=$master_key
STUDIO_PUBLIC_ORIGIN=http://127.0.0.1:18787
STUDIO_SIGNUP_ENABLED=0
EOF
  printf 'Usuário local-admin\nSenha %s\n' "$admin_password" > local-data/workshop-admin.txt
  chmod 600 "$env_file" local-data/workshop-admin.txt
  printf 'Credenciais locais salvas em local-data/workshop-admin.txt\n'
fi

compose=(docker compose --env-file "$env_file" -f compose.workshop-local.yaml)
"${compose[@]}" up -d --build
for _ in {1..90}; do
  if curl --silent --fail http://127.0.0.1:18787/health >/dev/null; then
    break
  fi
  sleep 2
done
if ! curl --silent --fail http://127.0.0.1:18787/health >/dev/null; then
  printf 'O Studio não ficou pronto. Veja os logs com: docker compose --env-file %s -f compose.workshop-local.yaml logs studio workshop-worker\n' "$env_file" >&2
  "${compose[@]}" ps
  exit 1
fi

printf 'Visual Workshop local: http://127.0.0.1:18787/studio/criar-video\n'
printf 'Abra Ajustes para salvar a chave OpenRouter e consulte local-data/workshop-admin.txt para entrar.\n'
if command -v open >/dev/null 2>&1; then open http://127.0.0.1:18787/studio/criar-video >/dev/null 2>&1 || true; fi
"${compose[@]}" logs -f studio workshop-worker
