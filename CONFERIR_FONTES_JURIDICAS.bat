@echo off
rem  CONFERIR AS FONTES JURIDICAS DO PROJETO SOUL
rem  Venure . venure.com.br
rem
rem  DOIS CLIQUES. Nada para copiar, nada para colar.
rem
rem  POR QUE ESTE CONFERIDOR EXISTE                           (04/10/2026)
rem    A base juridica do soul_wordpress.py e uma lista fixa de URLs
rem    oficiais. Site de governo troca endereco sem avisar -- as quatro
rem    primeiras URLs da ANVISA que eu escrevi davam 404, e isso so
rem    apareceu porque foram testadas.
rem
rem    Citacao com link morto num artigo publicado e pior que citacao
rem    ausente: o leitor clica, nao chega, e passa a duvidar do resto.
rem    Rode isto antes de publicar uma serie do pilar juridico.
rem
rem  O resultado fica em ultima_saida_fontes.txt, na mesma pasta.

cd /d "%~dp0"
chcp 65001 >nul 2>&1

echo.
echo   Conferindo as URLs da base juridica...
echo.

where python >nul 2>&1
if %errorlevel%==0 (
  python "%~dp0conferir_fontes_juridicas.py"
  goto fim
)
where py >nul 2>&1
if %errorlevel%==0 (
  py "%~dp0conferir_fontes_juridicas.py"
  goto fim
)
echo   [x] Nao achei o Python nesta maquina.

:fim
echo.
echo   ----------------------------------------------------------------
echo   O texto acima tambem esta em:  ultima_saida_fontes.txt
echo   ----------------------------------------------------------------
echo.
pause
