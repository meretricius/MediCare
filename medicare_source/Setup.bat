@echo off
cd /d "%~dp0"
echo ============================================
echo   MediCare - first time setup (2-3 minutes)
echo ============================================
set PY=py
%PY% --version >nul 2>nul || set PY=python

if not exist "venv\Scripts\python.exe" (
  echo Creating the environment...
  %PY% -m venv venv || goto fail
)
echo Installing libraries...
"venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail

echo Creating the MediCare shortcut on your Desktop...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\MediCare.lnk'); $s.TargetPath='%~dp0venv\Scripts\pythonw.exe'; $s.Arguments='\"%~dp0desktop.pyw\"'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0static\logo.ico'; $s.Description='MediCare'; $s.Save()" || echo (The shortcut could not be created. You can start the program with MediCare.bat instead.)

echo.
echo Done! Start MediCare with the "MediCare" icon on your Desktop
echo (or double-click MediCare.bat in this folder).
pause
exit /b 0

:fail
echo.
echo Something went wrong. Please take a screenshot of this window.
pause
exit /b 1
