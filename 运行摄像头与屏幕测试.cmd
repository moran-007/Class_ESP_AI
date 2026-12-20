@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "VISION_PYTHON=%~dp0output\pc_vision_screen\env\Scripts\python.exe"
set "VISION_MODULE=%~dp0tests\modules\pc_vision_screen"
if not exist "%VISION_PYTHON%" (
  echo Run the vision module preparation first.
  pause
  exit /b 1
)
echo 7P ST7789：SCL4 SDA5 CS15 DC7 RES6，无SD卡。串口在hardware_defaults.py中修改。
echo 1. 手势识别 - 屏幕文字
echo 2. 手势识别 - 屏幕手部图
echo 3. 摄像头空格拍照分类 - 屏幕文字
echo 4. 摄像头空格拍照分类 - 屏幕图片
echo 5. 只在电脑预览手势
echo 6. 只在电脑预览图片分类
echo 7. 仅检查依赖和模型，不打开设备
choice /c 1234567 /n /m "请选择1-7："
set "VISION_CHOICE=%errorlevel%"
if "%VISION_CHOICE%"=="1" "%VISION_PYTHON%" -I -X utf8 "%VISION_MODULE%\gesture_screen.py" --run --mode text
if "%VISION_CHOICE%"=="2" "%VISION_PYTHON%" -I -X utf8 "%VISION_MODULE%\gesture_screen.py" --run --mode image
if "%VISION_CHOICE%"=="3" "%VISION_PYTHON%" -I -X utf8 "%VISION_MODULE%\image_screen.py" --run --mode text
if "%VISION_CHOICE%"=="4" "%VISION_PYTHON%" -I -X utf8 "%VISION_MODULE%\image_screen.py" --run --mode image
if "%VISION_CHOICE%"=="5" "%VISION_PYTHON%" -I -X utf8 "%VISION_MODULE%\gesture_screen.py" --preview
if "%VISION_CHOICE%"=="6" "%VISION_PYTHON%" -I -X utf8 "%VISION_MODULE%\image_screen.py" --preview
if not "%VISION_CHOICE%"=="7" goto end
"%VISION_PYTHON%" -I -X utf8 "%VISION_MODULE%\prepare_models.py" --check
if errorlevel 1 goto end
"%VISION_PYTHON%" -I -X utf8 "%VISION_MODULE%\gesture_screen.py" --check
if errorlevel 1 goto end
"%VISION_PYTHON%" -I -X utf8 "%VISION_MODULE%\image_screen.py" --check
:end
set "VISION_EXIT=%errorlevel%"
pause
exit /b %VISION_EXIT%
