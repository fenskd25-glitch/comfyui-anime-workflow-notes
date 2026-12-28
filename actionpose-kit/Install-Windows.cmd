@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "PYTHONUTF8=1"
set "ROOT=%~1"
if not defined ROOT if exist "%~dp0..\python_embeded\python.exe" set "ROOT=%~dp0.."
if not defined ROOT if exist "%~dp0..\main.py" set "ROOT=%~dp0.."
if not defined ROOT if exist "%~dp0..\ComfyUI\main.py" set "ROOT=%~dp0.."
if not defined ROOT (
    echo 将 ComfyUI 便携版根目录拖进窗口，或输入 S 只安装识别功能。
    echo Drop your ComfyUI folder here, or type S for standalone recognition.
    set /p "ROOT=> "
)
if not defined ROOT exit /b 2
if /i "%ROOT%"=="S" goto standalone
set "ROOT=%ROOT:"=%"
for %%D in ("%ROOT%\.") do set "ROOT=%%~fD"
set "PY="
if exist "%ROOT%\.venv\Scripts\python.exe" set "PY=%ROOT%\.venv\Scripts\python.exe"
if exist "%ROOT%\venv\Scripts\python.exe" set "PY=%ROOT%\venv\Scripts\python.exe"
if exist "%ROOT%\ComfyUI\.venv\Scripts\python.exe" set "PY=%ROOT%\ComfyUI\.venv\Scripts\python.exe"
if exist "%ROOT%\ComfyUI\venv\Scripts\python.exe" set "PY=%ROOT%\ComfyUI\venv\Scripts\python.exe"
if exist "%ROOT%\..\python_embeded\python.exe" set "PY=%ROOT%\..\python_embeded\python.exe"
if exist "%ROOT%\python_embeded\python.exe" set "PY=%ROOT%\python_embeded\python.exe"
if not defined PY goto missing
"%PY%" -s "%~dp0install.py" --comfy "%ROOT%" --python "%PY%" --wizard
goto finish
:standalone
where py >nul 2>nul
if errorlevel 1 goto fallback
py -3 -s "%~dp0install.py" --standalone --wizard
goto finish
:fallback
where python >nul 2>nul
if errorlevel 1 goto missing
python -s "%~dp0install.py" --standalone --wizard
:finish
set "CODE=%ERRORLEVEL%"
if "%CODE%"=="0" echo 双击 Start-ActionPose.cmd 启动工作台。
pause
exit /b %CODE%
:missing
echo 未找到 Python。请确认你的 ComfyUI 目录，或按 README 里的命令指定解释器。
pause
exit /b 1
