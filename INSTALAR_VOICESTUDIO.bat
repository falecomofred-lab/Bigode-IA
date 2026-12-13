@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title INSTALAR / ABRIR VOICESTUDIO - Bigode IA (Venure)
cd /d "%~dp0"

echo ======================================================================
echo   V O I C E S T U D I O   —   Voz e Clonagem Local no Bigode IA
echo   Repositorio: https://github.com/debpalash/voicestudio
echo   Porta local: http://127.0.0.1:3900
echo ======================================================================
echo.

rem 1. Configura variaveis recomendadas para Ryzen / Radeon integrada no Windows 11
rem    Evita erro de compilacao do Triton/torch.compile em maquinas sem GPU NVIDIA
powershell -NoProfile -Command "[Environment]::SetEnvironmentVariable('TORCH_COMPILE_DISABLE', '1', 'User')" >nul 2>&1
set "TORCH_COMPILE_DISABLE=1"

rem 2. Verifica se o VoiceStudio ja esta rodando na porta 3900
powershell -NoProfile -Command "if (Test-NetConnection 127.0.0.1 -Port 3900 -InformationLevel Quiet) { exit 0 } else { exit 1 }" >nul 2>&1
if not errorlevel 1 (
    echo [OK] O VoiceStudio ja esta aberto e respondendo em http://127.0.0.1:3900 !
    echo      O Bigode IA ja pode falar, clonar vozes e transcrever 100%% local.
    echo.
    start "" "http://127.0.0.1:3900"
    pause
    exit /b 0
)

rem 3. Procura executavel instalado do VoiceStudio no Windows
set "VS_EXE="
if exist "%LOCALAPPDATA%\Programs\VoiceStudio\VoiceStudio.exe" set "VS_EXE=%LOCALAPPDATA%\Programs\VoiceStudio\VoiceStudio.exe"
if not defined VS_EXE if exist "%LOCALAPPDATA%\VoiceStudio\VoiceStudio.exe" set "VS_EXE=%LOCALAPPDATA%\VoiceStudio\VoiceStudio.exe"
if not defined VS_EXE if exist "%ProgramFiles%\VoiceStudio\VoiceStudio.exe" set "VS_EXE=%ProgramFiles%\VoiceStudio\VoiceStudio.exe"

if defined VS_EXE (
    echo [OK] VoiceStudio encontrado em: "%VS_EXE%"
    echo Iniciando o VoiceStudio...
    start "" "%VS_EXE%"
    echo.
    echo Aguardando o servidor local subir na porta 3900...
    for /l %%N in (1,1,45) do (
        powershell -NoProfile -Command "if (Test-NetConnection 127.0.0.1 -Port 3900 -InformationLevel Quiet) { exit 0 } else { exit 1 }" >nul 2>&1
        if not errorlevel 1 (
            echo [OK] VoiceStudio online em http://127.0.0.1:3900 !
            pause
            exit /b 0
        )
        timeout /t 1 /nobreak >nul
    )
    echo [AVISO] O aplicativo abriu, mas pode estar baixando o ambiente na primeira execucao.
    pause
    exit /b 0
)

echo [INFO] O VoiceStudio ainda nao esta instalado neste computador.
echo        Iniciando o instalador oficial (debpalash/VoiceStudio v0.5.7)...
echo.
echo        DICA PARA SEU PC (Ryzen + Radeon Integrada):
echo        - Na primeira abertura, o VoiceStudio detecta CPU/Vulkan automaticamente.
echo        - Para velocidade instantanea em CPU, ative o OmniVoice GGUF, KittenTTS ou PocketTTS.
echo        - Para clonar sua voz (estilo ElevenLabs), basta enviar um audio limpo de 5 a 15s
echo          na aba "Voice Cloning" ou pedir direto no chat do Bigode IA!
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://voicestudio.sh/install.ps1 | iex"
echo.
echo Instalacao concluida (ou aberta no assistente). Quando o VoiceStudio estiver aberto,
echo o Bigode IA detectara a porta 3900 automaticamente!
pause
endlocal
