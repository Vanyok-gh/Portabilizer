@echo off
chcp 65001 >nul
rem Новое окно Portabilizer на Qt. Старое окно: Portabilizer-py.bat
cd /d "%~dp0"
python -c "import PySide6" 2>nul
if errorlevel 1 (
  echo Устанавливаю PySide6 для вашего пользователя, это может занять несколько минут...
  python -m pip install --user PySide6
)
python portabilizer_qt.py
if errorlevel 1 pause
