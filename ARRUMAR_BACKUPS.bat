@echo off
rem  ARRUMAR OS ARQUIVOS MORTOS — diretriz de 04/10/2026
rem  Venure · venure.com.br
rem
rem  Move para _backups_antigos\ os arquivos legados que poluem a auditoria:
rem      modelos.bak_*      (copias automaticas de 03/10)
rem      modelos (1).py     (download duplicado)
rem      cerebro (2).py     (download duplicado)
rem
rem  MOVE, NAO APAGA. Todos tem codigo PRE-correcao de seguranca dentro --
rem  `shell=True` sem lista de bloqueio, entre outros. Eles nao sao
rem  carregados pelo Bigode (ninguem os importa), mas aparecem em toda
rem  varredura e fazem uma auditoria limpa parecer suja.
rem
rem  Depois de confirmar que o Bigode e a Pipi abrem normais, a pasta
rem  _backups_antigos pode ser apagada por voce.

setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "DESTINO=%~dp0_backups_antigos"
if not exist "%DESTINO%" mkdir "%DESTINO%"

echo.
echo   ARRUMANDO OS ARQUIVOS MORTOS
echo   ----------------------------------------------------------------
echo   destino: %DESTINO%
echo.

set /a N=0

rem  O imagem_local.py vai junto: decisao de 04/10 definiu o ComfyUI como
rem  motor local unico. Ele ja esta inerte (DESATIVADO = True), e sai da
rem  raiz para nao parecer um caminho vivo em auditoria futura.
for %%A in ("modelos.bak_*" "modelos (*).py" "cerebro (*).py" "modelos.bak*" "imagem_local.py" "conferir_imagem.py" "instalar_imagem.py" "CONFERIR_IMAGEM.bat" "INSTALAR_IMAGEM.bat") do (
  for %%F in (%%A) do (
    if exist "%%~fF" (
      move /y "%%~fF" "%DESTINO%\" >nul 2>&1
      if errorlevel 1 (
        echo   [x] nao consegui mover %%~nxF
      ) else (
        echo   [ok] %%~nxF
        set /a N+=1
      )
    )
  )
)

rem A Pipi tem as mesmas sobras.
set "PIPI=%~dp0..\Pipi IA"
if exist "%PIPI%" (
  echo.
  echo   Pipi IA
  if not exist "%PIPI%\_backups_antigos" mkdir "%PIPI%\_backups_antigos"
  rem  "pipi_local_gguf (1).py" e copia de download: tem a lista de pastas
  rem  ANTIGA, sem C:\Bigode-Modelos. Ninguem a importa, mas ela aparece em
  rem  varredura e faz parecer que existem duas rotas de busca de modelo.
  for %%A in ("modelos.bak_*" "modelos (*).py" "pipi_local_gguf (*).py" "pipi_server (*).py") do (
    for %%F in ("%PIPI%\%%~A") do (
      if exist "%%~fF" (
        move /y "%%~fF" "%PIPI%\_backups_antigos\" >nul 2>&1
        if errorlevel 1 (
          echo   [x] nao consegui mover %%~nxF
        ) else (
          echo   [ok] %%~nxF
          set /a N+=1
        )
      )
    )
  )
)

echo.
echo   ----------------------------------------------------------------
echo   !N! arquivos movidos.
echo.
echo   Abra o Bigode e a Pipi para confirmar que nada quebrou.
echo   Se tudo estiver certo, pode apagar as pastas _backups_antigos.
echo.
pause
