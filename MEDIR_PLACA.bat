@echo off
rem  A PLACA DE VIDEO AJUDA? — dois cliques
rem  Venure · venure.com.br · 04/10/2026
rem
rem  Sobe o motor duas vezes (com e sem a placa) e compara.
rem  Leva uns 5 minutos. Nao altera nada: so mede.
rem
rem  Pode rodar com o Bigode aberto: este teste usa a porta 8099.

setlocal
cd /d "%~dp0"

set "PY=%LOCALAPPDATA%\Bigode\python\python.exe"
if not exist "%PY%" set "PY=G:\Outros computadores\USB e dispositivos externos\Pen IA\Cerebro\python\python.exe"
if not exist "%PY%" set "PY=%~dp0python\python.exe"
if not exist "%PY%" set "PY=python"

"%PY%" medir_placa.py

echo.
pause
