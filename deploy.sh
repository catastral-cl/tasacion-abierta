#!/usr/bin/env bash
# Publica Tasación abierta: web/ → lab.catastral.cl/tasacion (estático) y api/ + metodos/tasador.py → servicio tasacion-abierta (systemd) en el mismo servidor.
# La base compacta (etl/build_tasacion_publica.py) se copia aparte. El servidor se pasa por entorno; nunca va en el repo.
# Uso: DEPLOY_HOST=usuario@servidor ./deploy.sh [--solo-web|--solo-api]
set -euo pipefail
VPS="${DEPLOY_HOST:?define DEPLOY_HOST=usuario@servidor}"; DEST="${DEPLOY_DEST:-/var/www/lab.catastral.cl}"; APP="${DEPLOY_APP:-/opt/tasacion_abierta}"
cd "$(dirname "$0")"
if [ "${1:-}" != "--solo-api" ]; then
  rsync -a --chmod=Fu=rw,Fgo=r web/index.html "$VPS:$DEST/tasacion.html"
  rsync -a --chmod=Fu=rw,Fgo=r web/tasacion.js "$VPS:$DEST/tasacion.js"
  rsync -a --chmod=Fu=rw,Fgo=r,Du=rwx,Dgo=rx web/lib/katex "$VPS:$DEST/lib/"
  curl -s -o /dev/null -w "lab.catastral.cl/tasacion -> %{http_code}\n" https://lab.catastral.cl/tasacion
fi
if [ "${1:-}" != "--solo-web" ]; then
  rsync -a --chmod=Fu=rw,Fgo=r api/tasacion_api.py metodos/tasador.py "$VPS:$APP/"
  ssh "$VPS" "systemctl restart tasacion-abierta && sleep 20 && systemctl is-active tasacion-abierta"
  curl -s -w "\nlab.catastral.cl/api/tasacion/salud -> %{http_code}\n" https://lab.catastral.cl/api/tasacion/salud
fi
