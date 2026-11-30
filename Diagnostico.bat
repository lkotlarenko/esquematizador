@echo off
setlocal
cd /d "%~dp0" || goto fail
call "%~dp0Abrir.bat" /prepare
if errorlevel 1 goto fail
"%~dp0.venv\Scripts\python.exe" "%~dp0esquematizador.pyz"
if errorlevel 1 goto fail
exit /b 0
:fail
echo.
echo Falha. Logs: %APPDATA%\EsquematizadorReceitas
pause
exit /b 1
