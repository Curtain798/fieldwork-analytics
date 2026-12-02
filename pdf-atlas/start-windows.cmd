@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\pdf-atlas.exe" goto launch
echo Preparing PDF Atlas. The first launch downloads its Python dependencies.
where py >nul 2>nul
if errorlevel 1 goto usepython
py -3 -m venv .venv
if not errorlevel 1 goto install
:usepython
python -m venv .venv
if errorlevel 1 goto failed
:install
".venv\Scripts\python.exe" -m pip install -e .
if errorlevel 1 goto failed
:launch
".venv\Scripts\python.exe" -m pdfatlas serve --open
if errorlevel 1 goto failed
exit /b 0
:failed
echo Could not start PDF Atlas. Check the message above and the Windows section of README.zh-CN.md.
pause
exit /b 1
