@echo off
rem Starts NKFI Attendance and opens it in the browser.
rem Data is kept in the "data" folder next to this file.
cd /d "%~dp0"

if exist "python\python.exe" (
    rem Release zip: embedded Python bundled next to this file.
    "python\python.exe" -m nkfi_attendance
) else if exist ".venv\Scripts\python.exe" (
    rem Developer checkout.
    ".venv\Scripts\python.exe" -m nkfi_attendance
) else (
    echo Could not find Python for NKFI Attendance.
    echo Download the release zip from GitHub, or see README.md to set up a developer copy.
    pause
    exit /b 1
)

if errorlevel 1 pause
