@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "%~dp0requirements.txt" (
    echo Arquivo requirements.txt ausente. Extraia o ZIP completo.
    if /i not "%~1"=="/auto" pause
    exit /b 1
)
set "LOGDIR=%APPDATA%\EsquematizadorReceitas"
if not exist "%LOGDIR%" mkdir "%LOGDIR%"
set "LOG=%LOGDIR%\install.log"
>"%LOG%" echo Instalacao do Esquematizador - %DATE% %TIME%
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys, tkinter, venv; assert sys.version_info >= (3,10)" >nul 2>&1
    if not errorlevel 1 goto libraries
)
call :detect
if defined PY_EXE goto create
 echo.
 echo O Esquematizador precisa do Python 3.10 ou superior, com Tcl/Tk.
 echo Python ainda nao foi encontrado neste computador.
 echo Podemos instalar o Python 3.12 oficial para sua conta usando o Windows.
 echo Nao e necessario comprar nada ou criar uma conta Python.
 where winget.exe >nul 2>&1
 if errorlevel 1 goto manual
 choice /C SN /N /M "Instalar Python automaticamente? [S] Sim / [N] Nao (guia manual): "
 if errorlevel 2 goto manual
 echo Instalando Python 3.12. Confira eventuais mensagens do Windows...
 winget install --id Python.Python.3.12 --exact --source winget --scope user --accept-source-agreements --accept-package-agreements
 if errorlevel 1 goto manual
 call :detect
 if not defined PY_EXE (
    echo Python foi instalado, mas ainda nao esta disponivel neste terminal.
    echo Feche esta janela e execute Instalar.bat novamente.
    goto fail
 )
:create
 echo Criando ambiente virtual...
 "%PY_EXE%" %PY_ARGS% -m venv .venv >>"%LOG%" 2>&1
 if errorlevel 1 goto fail
:libraries
 echo Instalando bibliotecas...
 ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt >>"%LOG%" 2>&1
 if errorlevel 1 goto fail
 ".venv\Scripts\python.exe" -c "import tkinter, requests, docx, googleapiclient, google_auth_oauthlib, PIL.ImageTk" >>"%LOG%" 2>&1
 if errorlevel 1 goto fail
 if exist "%~dp0requirements-transcricao.txt" (
    echo Preparando recurso opcional de transcricao...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --retries 1 --timeout 15 -r requirements-transcricao.txt >>"%LOG%" 2>&1
    if errorlevel 1 echo Aviso: transcricao indisponivel. O aplicativo continua funcionando. Tente Instalar.bat novamente mais tarde.
 )
 echo Instalado! Abra o arquivo Abrir.bat.
 if /i not "%~1"=="/auto" pause
 exit /b 0
:manual
 echo.
 echo Instalacao manual do Python:
 echo 1. Abra https://www.python.org/downloads/windows/
 echo 2. Escolha Python 3.12 ou outra versao compativel 3.10 ou superior.
 echo 3. Baixe Windows installer para a arquitetura do seu computador.
 echo 4. Marque Add python.exe to PATH. Mantenha Tcl/Tk e pip instalados.
 echo 5. Clique em Install Now. Depois feche esta janela e abra Instalar.bat.
 choice /C SN /N /M "Abrir o site oficial agora? [S] Sim / [N] Nao: "
 if not errorlevel 2 start "" "https://www.python.org/downloads/windows/"
 goto fail
:fail
 echo.
 echo Nao foi possivel concluir a instalacao. Log: %LOG%
 if exist "%LOG%" type "%LOG%"
 if /i not "%~1"=="/auto" pause
 exit /b 1
:detect
 set "PY_EXE="
 set "PY_ARGS="
 if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" call :probe "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
 for /f "delims=" %%P in ('where py.exe 2^>nul ^| findstr /I /L /V "WindowsApps"') do if not defined PY_EXE call :probe "%%P" -3
 for /f "delims=" %%P in ('where python.exe 2^>nul ^| findstr /I /L /V "WindowsApps"') do if not defined PY_EXE call :probe "%%P"
 exit /b 0
:probe
 "%~1" %~2 -c "import sys, tkinter, venv, ensurepip; assert sys.version_info >= (3,10)" >nul 2>&1
 if errorlevel 1 exit /b 0
 set "PY_EXE=%~1"
 set "PY_ARGS=%~2"
 exit /b 0
