@echo off
setlocal EnableExtensions
title Bigode IA + Pipi IA

rem Este arquivo fica em Cerebro; a pasta Pipi IA deve ser irma de Cerebro.
set "BIGODE_DIR=%~dp0"
for %%I in ("%~dp0..\Pipi IA") do set "PIPI_DIR=%%~fI"

if not exist "%BIGODE_DIR%bigode.bat" (
  echo [ERRO] Nao encontrei "%BIGODE_DIR%bigode.bat".
  pause
  exit /b 1
)
if not exist "%PIPI_DIR%\pipi.bat" (
  echo [ERRO] Nao encontrei "%PIPI_DIR%\pipi.bat".
  echo        Mantenha as pastas Cerebro e Pipi IA lado a lado dentro de Bigode 2.
  pause
  exit /b 1
)

echo Abrindo Bigode IA e Pipi IA em janelas separadas...
start "Bigode IA" /D "%BIGODE_DIR%" "%ComSpec%" /c ""%BIGODE_DIR%bigode.bat""
timeout /t 2 /nobreak >nul
start "Pipi IA" /D "%PIPI_DIR%" "%ComSpec%" /c ""%PIPI_DIR%\pipi.bat""
echo.
echo Os dois inicializadores foram chamados. Mantenha as janelas deles abertas.
endlocal
exit /b 0
