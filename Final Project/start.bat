@echo off
setlocal EnableDelayedExpansion
title ACE ProcureIQ - setup
echo.
echo  ===========================================
echo    ACE ProcureIQ - starting up
echo  ===========================================
echo.

cd /d "%~dp0backend"

rem ---------------------------------------------------------------
rem 1. Python environment (created once, in backend\venv)
rem ---------------------------------------------------------------
if exist "venv\Scripts\python.exe" goto have_venv
echo [1/6] Creating the Python environment...
set "PYCMD="
for %%V in (3.12 3.13 3.11 3.14 3.15) do (
  if not defined PYCMD (
    py -%%V -c "import sys" >nul 2>&1 && set "PYCMD=py -%%V"
  )
)
if not defined PYCMD (
  py -c "import sys" >nul 2>&1 && set "PYCMD=py"
)
if not defined PYCMD (
  python -c "import sys" >nul 2>&1 && set "PYCMD=python"
)
if not defined PYCMD (
  echo.
  echo  Python was not found.
  echo  Install Python 3.12 from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" in the installer, then run start.bat again.
  pause
  exit /b 1
)
echo       using !PYCMD!
!PYCMD! -m venv venv
if errorlevel 1 (
  echo  Could not create the Python environment.
  pause
  exit /b 1
)
:have_venv
echo [1/6] Python environment ready.
set "PY=venv\Scripts\python.exe"

rem ---------------------------------------------------------------
rem 2. Packages (only when requirements.txt changed)
rem ---------------------------------------------------------------
fc /b requirements.txt venv\installed-requirements.txt >nul 2>&1
if not errorlevel 1 goto packages_ok
echo [2/6] Installing Python packages - first run takes a few minutes...
"%PY%" -m pip install --upgrade pip >nul 2>&1
"%PY%" -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo  Package installation failed. Read the red messages above.
  echo  If they mention numpy or scikit-learn, your Python is too new:
  echo  install Python 3.12, delete the backend\venv folder and run start.bat again.
  pause
  exit /b 1
)
copy /y requirements.txt venv\installed-requirements.txt >nul
:packages_ok
echo [2/6] Python packages ready.

rem ---------------------------------------------------------------
rem 3. Database (safe to run every time; only applies what is missing)
rem ---------------------------------------------------------------
echo [3/6] Preparing the database...
"%PY%" manage.py makemigrations accounts inventory sales intelligence --noinput >nul
if errorlevel 1 goto db_error
"%PY%" manage.py migrate --noinput >nul
if errorlevel 1 goto db_error
echo [3/6] Database ready.

rem ---------------------------------------------------------------
rem 4. Machine-learning models (trained once, saved in backend\ml_store)
rem ---------------------------------------------------------------
if exist "ml_store\model_card.json" goto models_ok
echo [4/6] Training the forecasting models on synthetic data - about 30 seconds...
"%PY%" manage.py train_models
if errorlevel 1 (
  echo  Model training failed. Read the messages above.
  pause
  exit /b 1
)
:models_ok
echo [4/6] Forecasting models ready.

rem ---------------------------------------------------------------
rem 5. Frontend packages (installed once, in frontend\node_modules)
rem ---------------------------------------------------------------
where npm >nul 2>&1
if errorlevel 1 (
  echo.
  echo  Node.js was not found. Install the LTS version from https://nodejs.org/
  echo  then run start.bat again.
  pause
  exit /b 1
)
cd /d "%~dp0frontend"
if exist "node_modules\vite" goto node_ok
echo [5/6] Installing frontend packages - first run takes a minute...
call npm install
if errorlevel 1 (
  echo  npm install failed. Read the messages above.
  pause
  exit /b 1
)
:node_ok
echo [5/6] Frontend packages ready.

rem ---------------------------------------------------------------
rem 6. Start both servers in their own windows and open the browser
rem ---------------------------------------------------------------
echo [6/6] Starting the servers...
start "ACE backend - keep open" /d "%~dp0backend" cmd /k venv\Scripts\python.exe manage.py runserver
start "ACE frontend - keep open" /d "%~dp0frontend" cmd /k npm run dev
timeout /t 6 /nobreak >nul
start "" http://localhost:5173

echo.
echo  ACE ProcureIQ is running at http://localhost:5173
echo  Two windows were opened: "ACE backend" and "ACE frontend". Keep them open.
echo  To stop the app, close those two windows.
echo.
pause
exit /b 0

:db_error
echo.
echo  The database could not be prepared. Read the messages above, or run:
echo     cd backend
echo     venv\Scripts\python.exe manage.py migrate
pause
exit /b 1
