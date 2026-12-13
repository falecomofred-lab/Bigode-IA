@echo off
rem  CONFERIR O COMFYUI DA MODAL
rem  Venure . venure.com.br
rem
rem  DOIS CLIQUES. Nada para copiar, nada para colar.
rem
rem  O resultado aparece na tela E fica gravado em ultima_saida.txt, na
rem  mesma pasta. Se precisar me mandar, abra esse arquivo -- nao copie
rem  da tela do console.

cd /d "%~dp0"
chcp 65001 >nul 2>&1

echo.
echo   Conferindo o ComfyUI da Modal...
echo   A primeira chamada acorda a placa e leva de 2 a 4 minutos.
echo.

rem  Tenta o Python do PATH; se nao houver, tenta o lancador do Windows.
where python >nul 2>&1
if %errorlevel%==0 (
  python "%~dp0conferir_comfy.py"
  goto fim
)
where py >nul 2>&1
if %errorlevel%==0 (
  py "%~dp0conferir_comfy.py"
  goto fim
)

echo   [x] Nao achei o Python nesta maquina (nem "python" nem "py").
echo       Sem ele eu nao consigo conferir nada.

:fim
echo.
echo   ----------------------------------------------------------------
echo   O texto acima tambem esta em:  ultima_saida.txt
echo   ----------------------------------------------------------------
echo.
pause
