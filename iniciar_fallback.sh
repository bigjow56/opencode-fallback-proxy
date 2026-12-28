#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f ".env" ]; then
  echo "[AVISO] Arquivo .env não encontrado!"
  echo "Copie .env.example para .env e preencha pelo menos uma chave de API."
  exit 1
fi

python3 fallback_proxy.py
