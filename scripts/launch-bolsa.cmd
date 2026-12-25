@echo off
cd /d "%~dp0\.."
node scripts\launch-bolsa.mjs
if errorlevel 1 pause
