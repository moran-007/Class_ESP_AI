@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "VISION_PYTHON=%~dp0output\pc_vision_screen\env\Scripts\python.exe"
if exist "%VISION_PYTHON%" goto install
if not exist "%~dp0.venv\Scripts\python.exe" (
  echo Run the project Python setup first.
  pause
  exit /b 1
)
"%~dp0.venv\Scripts\python.exe" -I -m venv "%~dp0output\pc_vision_screen\env"
if errorlevel 1 exit /b 1
:install
"%VISION_PYTHON%" -I -m pip install -r "%~dp0tests\modules\pc_vision_screen\requirements.txt" -e "%~dp0sdk\python"
if errorlevel 1 exit /b 1
"%VISION_PYTHON%" -I -X utf8 "%~dp0tests\modules\pc_vision_screen\prepare_models.py"
if errorlevel 1 exit /b 1
"%VISION_PYTHON%" -I -m pip check
set "VISION_EXIT=%errorlevel%"
pause
exit /b %VISION_EXIT%
