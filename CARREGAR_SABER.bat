@echo off
REM Venure.com.br - Tecnologia
REM Carrega o soul_config/canone.json para dentro do banco de saber do Soul.
REM Rode depois de editar o canone. Idempotente: pode rodar quantas vezes quiser.
cd /d "%~dp0"
python -c "import soul_saber as s; print('canone:', s.carregar_canone(), 'entradas'); print('acervo:', s.resumo_do_banco())"
pause
