@echo off
cd /d "%~dp0backend"
python -m pip install -r requirements.txt
start "Smart Krishi Backend" cmd /k python -m uvicorn main:app --reload
cd /d "%~dp0frontend"
start "Smart Krishi Frontend" cmd /k python -m http.server 5173
timeout /t 5 >nul
start http://localhost:5173/index.html
