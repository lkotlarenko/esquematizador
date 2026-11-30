@echo off
setlocal
cd /d "%~dp0" || goto fail
if not exist "%~dp0Receitas.ico" goto fail
call "%~dp0Abrir.bat" /prepare
if errorlevel 1 goto fail
"%~dp0.venv\Scripts\python.exe" "%~dp0esquematizador.pyz" --shortcut
if errorlevel 1 goto fail
echo.
echo Atalho criado na Area de Trabalho!
echo Use esse atalho para abrir o aplicativo sem terminal.
pause
exit /b 0
:fail
echo Nao foi possivel criar o atalho. Confira a instalacao e tente novamente.
echo Se necessario, execute Diagnostico.bat.
pause
exit /b 1
