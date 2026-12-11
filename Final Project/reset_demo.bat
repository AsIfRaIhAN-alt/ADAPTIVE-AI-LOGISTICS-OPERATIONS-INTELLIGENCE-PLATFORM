@echo off
rem Deletes the local database so you can start again with a clean system.
rem Your code, Python environment and trained models are kept.
cd /d "%~dp0backend"
echo This deletes ALL organizations, users and data in this copy of ACE ProcureIQ.
echo Close the "ACE backend" window first.
set /p ANSWER=Type YES to continue: 
if /i not "%ANSWER%"=="YES" (
  echo Cancelled.
  pause
  exit /b 0
)
if exist db.sqlite3 del /q db.sqlite3
echo Database deleted. Run start.bat to create a fresh one.
pause
