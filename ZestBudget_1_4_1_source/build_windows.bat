@echo off
cd /d "%~dp0"
py -m venv .venv || exit /b 1
call .venv\Scripts\activate
pip install -r requirements.txt || exit /b 1
pyinstaller --noconfirm --clean --onedir --windowed --name ZestBudget --icon zestbudget.ico --add-data "zestbudget.png:." --add-data "langues:langues" main.py || exit /b 1
echo Ouvrez ZestBudget.iss dans Inno Setup puis Compiler.
pause
