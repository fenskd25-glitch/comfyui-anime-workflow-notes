@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PY="
if not exist "%~dp0local\python.txt" goto missing
set /p "PY=" < "%~dp0local\python.txt"
if not defined PY goto missing
if not exist "%PY%" goto missing
"%PY%" -s "%~dp0run.py" %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" pause
exit /b %CODE%
:missing
echo 请先运行 Install-Windows.cmd 完成配置。Run setup first.
pause
exit /b 1
