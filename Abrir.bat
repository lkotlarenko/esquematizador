@echo off
setlocal
cd /d "%~dp0" || goto fail
set "APP=%~dp0esquematizador.pyz"
set "PY=%~dp0.venv\Scripts\python.exe"
set "PYW=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%APP%" goto missing
if not exist "%PY%" goto setup
if not exist "%PYW%" goto setup
"%PY%" -c "import tkinter, requests, docx, googleapiclient, google_auth_oauthlib, PIL.ImageTk" >nul 2>&1
if errorlevel 1 goto setup
goto check
:setup
if not exist "%~dp0Instalar.bat" goto missing
if not exist "%~dp0requirements.txt" goto missing
echo Preparando o aplicativo. A primeira instalacao pode levar alguns minutos.
call "%~dp0Instalar.bat" /auto
if errorlevel 1 goto fail
:check
if not exist "%PYW%" goto fail
"%PY%" "%APP%" --check
if errorlevel 1 goto fail
if /i "%~1"=="/prepare" exit /b 0
start "" "%PYW%" "%APP%"
if errorlevel 1 goto fail
exit /b 0
:missing
echo Arquivos ausentes. Extraia o ZIP completo antes de abrir.
goto fail
:fail
echo.
echo Nao foi possivel abrir o Esquematizador.
echo Logs: %APPDATA%\EsquematizadorReceitas
if /i not "%~1"=="/prepare" pause
exit /b 1
