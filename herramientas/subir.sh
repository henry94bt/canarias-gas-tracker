#!/usr/bin/env bash
# Sube cambios de datos desde GitHub Actions: subir.sh "mensaje" ruta [ruta...]
set -euo pipefail
mensaje=$1
shift
git config user.name 'github-actions[bot]'
git config user.email '41898282+github-actions[bot]@users.noreply.github.com'
git add -- "$@"
if git diff --cached --quiet; then
  echo "Sin cambios que subir"
  exit 0
fi
git commit -m "$mensaje"
for espera in 0 5 15; do
  sleep "$espera"
  # Si alguien subió algo entretanto, se recoloca encima. Nunca se fuerza.
  if git pull --rebase && git push; then exit 0; fi
  git rebase --abort 2>/dev/null || true
done
echo "No se pudo subir tras tres intentos" >&2
exit 1
