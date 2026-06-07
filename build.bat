@echo off
chcp 65001 >nul
pip install numpy pygame-ce pyinstaller
python build.py
pause
