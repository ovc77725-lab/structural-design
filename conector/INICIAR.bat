@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul && (set PY=python) || (set PY=py)
%PY% -c "import comtypes" 2>nul || %PY% -m pip install --user comtypes
%PY% conector_etabs.py
pause
