@echo off
chcp 65001 >nul
title Bigode IA — Ouvinte & Wake Word
color 0B

echo ==============================================================================
echo  VENURE · BIGODE IA — SERVIÇO DE ESCUTA ATIVA & WAKE WORD (ASSISTENTE AMBIENTE)
echo ==============================================================================
echo.

rem 1. Verifica Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERRO] Python não foi encontrado no PATH do sistema.
    echo Certifique-se de executar pelo terminal onde o Python do Bigode está instalado.
    pause
    exit /b 1
)

rem 2. Verifica se as bibliotecas de áudio estão instaladas
python -c "import sounddevice, numpy" >nul 2>&1
if %errorlevel% neq 0 (
    echo [•] Instalando dependências de áudio leves (sounddevice e numpy)...
    pip install sounddevice numpy --quiet
    if %errorlevel% neq 0 (
        echo [!] Aviso: Falha ao instalar sounddevice via pip. Tentando continuar...
    ) else (
        echo [OK] Dependências instaladas com sucesso!
    )
    echo.
)

rem 3. Inicia o serviço Bigode Ouvinte
echo [•] Iniciando serviço de escuta contínua...
python "%~dp0bigode_ouvinte.py"

if %errorlevel% neq 0 (
    echo.
    echo [!] O serviço foi encerrado.
    pause
)
