@echo off
rem  REPUBLICAR O COMFYUI E CAPTURAR O LOG
rem  Venure . venure.com.br
rem
rem  DOIS CLIQUES. Nada para copiar, nada para colar.
rem
rem  O QUE ELE FAZ, NA ORDEM
rem    1. Derruba o container antigo (o "y" vai por dentro, sem pergunta
rem       para errar -- ja perdemos uma rodada hoje por causa de um [y/N]
rem       que ficou sem resposta).
rem    2. Publica o modal_comfy.py corrigido, que devolve 503 com o motivo
rem       escrito em vez de 303 mudo.
rem    3. Roda o conferidor.
rem    4. Grava o log do container em logs_comfy.txt.
rem
rem  No fim, dois arquivos nesta pasta tem tudo o que eu preciso:
rem       ultima_saida.txt   -> o resultado dos testes
rem       logs_comfy.txt     -> a saida crua do container

cd /d "%~dp0"
chcp 65001 >nul 2>&1

echo.
echo   ================================================================
echo     REPUBLICAR O COMFYUI DA MODAL
echo   ================================================================
echo.
echo   Isto leva varios minutos. Nao feche a janela.
echo.

rem  --yes, NAO `echo y |`                                    (04/10/2026)
rem    O pipe falhou: a Modal detecta que nao ha terminal interativo e
rem    aborta com "Rerun with --yes (-y) to skip confirmation". Agora esta
rem    confirmado qual e a flag -- eu usava o pipe por nao ter certeza.
echo   [1/4] derrubando o container antigo...
python -m modal app stop bigode-comfy --yes

echo.
echo   [2/4] publicando o modal_comfy.py corrigido...
python -m modal deploy modal_comfy.py
if errorlevel 1 (
  echo.
  echo   [x] O deploy falhou. Nao sigo em frente: conferir um app que nao
  echo       subiu so geraria erro confuso.
  goto fim
)

echo.
echo   [3/4] conferindo (a primeira chamada acorda a placa: 2 a 4 min)...
python conferir_comfy.py

echo.
echo   [4/4] gravando o log do container em logs_comfy.txt...
python -m modal app logs bigode-comfy > logs_comfy.txt 2>&1
if exist logs_comfy.txt (
  echo        gravado.
) else (
  echo        nao consegui gravar o log.
)

:fim
echo.
echo   ----------------------------------------------------------------
echo   Para eu analisar, abra estes dois arquivos e cole o conteudo
echo   DELES na conversa -- nao copie da tela deste console:
echo.
echo       ultima_saida.txt
echo       logs_comfy.txt
echo   ----------------------------------------------------------------
echo.
pause
