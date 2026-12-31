#!/usr/bin/env bash
# Regenera «Talavera hoy» y publica solo si los datos han cambiado.
#
#   ./publicar.sh                          # busca el token del vault por su cuenta
#   GITHUB_TOKEN_FILE=/ruta/password ./publicar.sh
#
# El token nunca se imprime. Prueba los tokens del vault de uno en uno hasta que
# uno pueda publicar de verdad (un token puede leer el repo y aun así no tener
# permiso de escritura, así que la prueba es el push, no una consulta a la API).
# Si ninguno sirve, sale con error 2 y lo dice.
set -euo pipefail
cd "$(dirname "$0")"

VAULT="/home/sandbox/.vault"

# --- 1. regenerar --------------------------------------------------------------
git pull --quiet --ff-only 2>/dev/null || true
python3 generar.py

if git diff --quiet -- docs; then
  echo "Sin cambios: la página no se toca."
  exit 0
fi

git add docs
git commit --quiet -m "Datos del día $(date +%F)"

# --- 2. candidatos (solo si hay algo que publicar) -------------------------------------------------------------
# El que indique quien llama, y después los tokens copiados del vault. Primero los
# que declaran el scope clásico «repo» y, dentro de cada grupo, el de caducidad
# más lejana (los nombres llevan la fecha: ordenan solos).
con_repo=(); sin_repo=()
agregar() {
  [ -r "$1" ] || return 0
  local scopes
  scopes=$(curl -sS -m 15 -D - -o /dev/null -H "Authorization: Bearer $(cat "$1")" \
             https://api.github.com/user 2>/dev/null | tr -d '\r' | grep -i '^x-oauth-scopes:' || true)
  case "$scopes" in
    *repo*) con_repo+=("$1") ;;
    *)      sin_repo+=("$1") ;;
  esac
}

[ -n "${GITHUB_TOKEN_FILE:-}" ] && agregar "$GITHUB_TOKEN_FILE"
while IFS= read -r f; do agregar "$f"; done < <(
  ls -1d "$VAULT"/*github-dev-token*/password 2>/dev/null | sort -r
)
candidatos=(${con_repo[@]+"${con_repo[@]}"} ${sin_repo[@]+"${sin_repo[@]}"})

if [ ${#candidatos[@]} -eq 0 ]; then
  echo "ERROR: no hay ningún token de GitHub copiado en $VAULT." >&2
  echo "Cópialo con la herramienta del vault (item «GitHub dev token …») y vuelve a intentarlo." >&2
  exit 2
fi

# --- 3. publicar, probando los tokens en orden --------------------------------
askpass=$(mktemp)
trap 'rm -f "$askpass"' EXIT
for f in "${candidatos[@]}"; do
  printf '#!/bin/sh\ncat %s\n' "$f" > "$askpass"
  chmod 700 "$askpass"
  if GIT_ASKPASS="$askpass" GIT_TERMINAL_PROMPT=0 \
       git -c credential.username=x-access-token push --quiet origin main 2>/tmp/publicar.err; then
    echo "Publicado con el token $(basename "$(dirname "$f")")."
    exit 0
  fi
  echo "Aviso: el token $(basename "$(dirname "$f")") no puede publicar." >&2
  tail -2 /tmp/publicar.err >&2 || true
done

echo "ERROR: ninguno de los tokens del vault puede publicar en este repo." >&2
echo "Hace falta un token clásico con scope «repo» (o dar acceso a este repo a uno fino)." >&2
exit 2
