@echo off
echo ============================================
echo   期末复习系统 - Final Exam Review System
echo ============================================
echo.

REM Start backend
echo [1/2] Starting backend server...
cd /d "%~dp0backend"
start "Backend" cmd /c "python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
echo   Backend started at http://localhost:8000

REM Start frontend
echo [2/2] Starting frontend dev server...
cd /d "%~dp0frontend"
start "Frontend" cmd /c "npx vite --host 0.0.0.0 --port 3000"
echo   Frontend started at http://localhost:3000

echo.
echo ============================================
echo   System is starting up!
echo   Frontend: http://localhost:3000
echo   Backend:  http://localhost:8000/docs
echo   Default login: admin / admin123
echo ============================================
pause
