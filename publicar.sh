#!/usr/bin/env bash
# Regenera «Talavera hoy» y publica solo si los datos han cambiado.
# Uso: ./publicar.sh
set -euo pipefail
cd "$(dirname "$0")"

TOKEN_FILE="/home/sandbox/.vault/github-dev-token-expires-2027-01-07-9ed8a1/password"
if [ ! -r "$TOKEN_FILE" ]; then
  echo "ERROR: no está el token de GitHub en el vault ($TOKEN_FILE)." >&2
  exit 2
fi

git pull --quiet --ff-only 2>/dev/null || true

python3 generar.py

if git diff --quiet -- docs; then
  echo "Sin cambios: la página no se toca."
  exit 0
fi

git add docs
git commit --quiet -m "Datos del día $(date +%F)"
askpass=$(mktemp)
trap 'rm -f "$askpass"' EXIT
printf '#!/bin/sh\ncat %s\n' "$TOKEN_FILE" > "$askpass"
chmod 700 "$askpass"
GIT_ASKPASS="$askpass" GIT_TERMINAL_PROMPT=0 \
  git -c credential.username=x-access-token push --quiet origin main
echo "Publicado."
