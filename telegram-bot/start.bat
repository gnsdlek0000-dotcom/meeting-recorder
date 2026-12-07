@echo off
rem Windows: 이 파일을 더블클릭
chcp 65001 >nul
cd /d "%~dp0"
if not exist venv (
  py -3 -m venv venv || python -m venv venv
  venv\Scripts\pip install -q -r requirements.txt
)
venv\Scripts\python bot.py
pause
