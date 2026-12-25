@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "PYTHONUTF8=1"
set "ROOT=%~1"
if not defined ROOT if exist "%~dp0..\python_embeded\python.exe" set "ROOT=%~dp0.."
if not defined ROOT if exist "%~dp0..\main.py" set "ROOT=%~dp0.."
if not defined ROOT if exist "%~dp0..\ComfyUI\main.py" set "ROOT=%~dp0.."
if not defined ROOT (
    echo Drag your ComfyUI portable folder here or paste its path, then press Enter.
    set /p "ROOT=ComfyUI folder: "
)
if not defined ROOT goto missing
set "ROOT=%ROOT:"=%"
for %%D in ("%ROOT%\.") do set "ROOT=%%~fD"
set "PY="
if exist "%ROOT%\.venv\Scripts\python.exe" set "PY=%ROOT%\.venv\Scripts\python.exe"
if exist "%ROOT%\venv\Scripts\python.exe" set "PY=%ROOT%\venv\Scripts\python.exe"
if exist "%ROOT%\ComfyUI\.venv\Scripts\python.exe" set "PY=%ROOT%\ComfyUI\.venv\Scripts\python.exe"
if exist "%ROOT%\..\python_embeded\python.exe" set "PY=%ROOT%\..\python_embeded\python.exe"
if exist "%ROOT%\python_embeded\python.exe" set "PY=%ROOT%\python_embeded\python.exe"
if not defined PY goto missing
"%PY%" -s "%~dp0install.py" --comfy "%ROOT%" --python "%PY%" --wizard
set "CODE=%ERRORLEVEL%"
echo.
pause
exit /b %CODE%
:missing
echo Could not find the ComfyUI Python. See README.md for manual setup using --python.
pause
exit /b 1
