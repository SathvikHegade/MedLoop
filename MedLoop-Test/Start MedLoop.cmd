@echo off
setlocal
pushd "%~dp0" || exit /b 1
py -3 -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if not errorlevel 1 (
  py -3 setup_local.py start
  goto finish
)
python -c "import sys; sys.exit(sys.version_info < (3,9))" >nul 2>&1
if errorlevel 1 (
  echo Install Python 3.9 or newer and try again.
  popd
  pause
  exit /b 1
)
python setup_local.py start
:finish
set "result=%errorlevel%"
popd
if not "%result%"=="0" pause
exit /b %result%
