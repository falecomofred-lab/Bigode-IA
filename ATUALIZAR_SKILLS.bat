@echo off
REM Venure.com.br - Tecnologia
REM Rebaixa as skills do GSAP e do Emil Kowalski dos repositorios publicos.
REM Rode quando quiser atualizar; cada pasta e reescrita do zero.
REM As suas habilidades proprias nao sao tocadas (o script para se houver
REM conflito de nome com uma pasta que ele nao instalou).
cd /d "%~dp0"
echo.
echo === CONFERINDO (nada e gravado) ===
python INSTALAR_SKILLS_EXTERNAS.py --conferir
echo.
set /p OK="Baixar e gravar? (s/N) "
if /i not "%OK%"=="s" goto fim
python INSTALAR_SKILLS_EXTERNAS.py
:fim
pause
