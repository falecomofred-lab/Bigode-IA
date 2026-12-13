@echo off
rem  POR QUE AS HABILIDADES SOMEM — a conta da janela
rem  Venure · venure.com.br · 04/10/2026
rem
rem  Mede cada bloco do prompt e fecha a conta: o que entra, o que sobra,
rem  e quanto falta. Nao altera nada.
rem
rem  O log do Bigode diz 20+ vezes:
rem     "prompt grande demais para a janela de 12288:
rem      tirei OS PROJETOS DO FRED, HABILIDADES DISPONIVEIS"
rem  Este arquivo mostra de onde vem o aperto.

setlocal
cd /d "%~dp0"

set "PY=%LOCALAPPDATA%\Bigode\python\python.exe"
if not exist "%PY%" set "PY=G:\Outros computadores\USB e dispositivos externos\Pen IA\Cerebro\python\python.exe"
if not exist "%PY%" set "PY=%~dp0python\python.exe"
if not exist "%PY%" set "PY=python"

"%PY%" medir_prompt.py

echo.
pause
