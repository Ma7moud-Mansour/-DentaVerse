@echo off
rem Double-click to start DentaVerse.
rem Run "DentaVerse.bat nophone" to start without the phone sign-in (demo without a phone).
title DentaVerse
cd /d "%~dp0"
if /i "%~1"=="nophone" set "DENTAVERSE_PHONE_GATE=0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\start.ps1"
if errorlevel 1 (
  echo.
  echo DentaVerse stopped. If you see an error above, read it, fix it, then run this file again.
  pause
)
