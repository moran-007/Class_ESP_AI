@echo off
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "LAB_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%LAB_PYTHON%" (
  echo Please run the project Python setup first.
  pause
  exit /b 1
)
"%LAB_PYTHON%" -I "%~dp0scripts\check_ai_labs.py" >nul 2>&1
if not errorlevel 1 goto launch
"%LAB_PYTHON%" -I "%~dp0scripts\retire_legacy_labs.py"
if errorlevel 1 exit /b 1
if not defined AI_MAKER_PIP_INDEX set "AI_MAKER_PIP_INDEX=https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple"
"%LAB_PYTHON%" -I -m pip install --disable-pip-version-check --index-url "%AI_MAKER_PIP_INDEX%" -e "%~dp0sdk\python"
if errorlevel 1 exit /b 1
"%LAB_PYTHON%" -I "%~dp0scripts\check_ai_labs.py"
if errorlevel 1 exit /b 1
:launch
if "%~1"=="" goto select_lab
"%LAB_PYTHON%" -I -X utf8 -m ai_maker_labs %*
exit /b %errorlevel%
:select_lab
"%LAB_PYTHON%" -I -X utf8 -m ai_maker_labs --list
set /p "LAB_NAME=Lab [knn/image/evaluation/vision/gesture/sound/text/multimodal/knowledge/robot/agent/hardware]: "
"%LAB_PYTHON%" -I -X utf8 -m ai_maker_labs "%LAB_NAME%"
