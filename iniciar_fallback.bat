@echo off
title DeepSeek Fallback Proxy
cd /d "%~dp0"
if not exist ".env" (
    echo [AVISO] Arquivo .env nao encontrado!
    echo Copie ".env.example" para ".env" e preencha pelo menos uma chave de API.
    echo.
    pause
    exit /b 1
)
python fallback_proxy.py
pause
