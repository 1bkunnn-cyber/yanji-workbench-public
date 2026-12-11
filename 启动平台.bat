@echo off
chcp 65001 >nul
setlocal
pushd "%~dp0platform"
if defined HAIER_PYTHON (
  set "PLATFORM_PYTHON=%HAIER_PYTHON%"
) else if exist "D:\Anaconda\python.exe" (
  set "PLATFORM_PYTHON=D:\Anaconda\python.exe"
) else (
  set "PLATFORM_PYTHON=python"
)
"%PLATFORM_PYTHON%" -c "import flask, werkzeug, waitress, PIL, pymupdf, openpyxl" >nul 2>&1
if errorlevel 1 (
  echo 当前Python缺少平台依赖，请先参照 platform\README.md 安装 requirements.txt。
  echo 可设置环境变量 HAIER_PYTHON 指定Python解释器完整路径。
  pause
  popd
  exit /b 1
)
if not defined ENABLE_SUPPLY_V04 set "ENABLE_SUPPLY_V04=1"
echo 正在启动海尔资料与知识采集平台 V0.6.2，请保留此窗口。停止服务请按 Ctrl+C。
"%PLATFORM_PYTHON%" -X utf8 -B app.py --open --import-case
if errorlevel 1 pause
popd
endlocal
