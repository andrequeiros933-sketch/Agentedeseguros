#!/bin/bash
# Dois cliques neste arquivo (Mac) rodam o panorama de todas as seguradoras configuradas.
cd "$(dirname "$0")"
[ -f .venv/bin/activate ] && source .venv/bin/activate
echo "=== Panorama das seguradoras ==="
echo "Se a seguradora pedir token/código ou captcha, resolva na janela do Chrome."
echo
python3 robo.py panorama "$@"
echo
read -p "Aperte ENTER para fechar."
