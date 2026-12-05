@echo off
rem tinySA Updater: everything in one double-click. Installs Python 3.15 and the pinned packages if they are
rem missing, runs the tests, builds the app, installs it and puts its shortcut on the Desktop.
setlocal
cd /d "%~dp0"
set "PYL=py"
py -3.15 -c "import sys" >nul 2>&1
if %errorlevel%==0 goto run
if exist "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" (
  "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" -3.15 -c "import sys" >nul 2>&1
  if not errorlevel 1 ( set "PYL=%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" & goto run )
)
echo INSTALLING PYTHON 3.15 WITH WINGET
where winget >nul 2>&1
if errorlevel 1 ( echo FAILED: WINGET IS NOT ON THIS PC. INSTALL PYTHON 3.15 FROM PYTHON.ORG, THEN RUN SETUP AGAIN. & pause & exit /b 1 )
winget install --id Python.Python.3.15 -e --accept-source-agreements --accept-package-agreements
if exist "%LOCALAPPDATA%\Programs\Python\Launcher\py.exe" set "PYL=%LOCALAPPDATA%\Programs\Python\Launcher\py.exe"
"%PYL%" -3.15 -c "import sys" >nul 2>&1
if errorlevel 1 ( echo FAILED: PYTHON 3.15 IS STILL NOT FOUND. CLOSE THIS WINDOW AND RUN SETUP AGAIN. & pause & exit /b 1 )
:run
"%PYL%" -3.15 tools\builder.py --setup
pause
