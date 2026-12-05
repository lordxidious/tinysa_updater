@echo off
rem tinySA Updater builder (admin menu). Double-click, or run from a console.
setlocal
cd /d "%~dp0"
py -3.15 -c "import sys" >nul 2>&1
if %errorlevel%==0 ( set "PY=py -3.15" & goto run )
echo PYTHON 3.15 WAS NOT FOUND.
where winget >nul 2>&1
if errorlevel 1 ( echo INSTALL PYTHON 3.15 FROM PYTHON.ORG, THEN START BUILD.BAT AGAIN. & pause & exit /b 1 )
choice /c YN /m "INSTALL PYTHON 3.15 WITH WINGET NOW"
if errorlevel 2 exit /b 1
winget install --id Python.Python.3.15 -e --accept-source-agreements --accept-package-agreements
echo CLOSE THIS WINDOW AND START BUILD.BAT AGAIN.
pause
exit /b 0
:run
%PY% tools\builder.py %*
