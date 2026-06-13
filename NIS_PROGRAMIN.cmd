@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Parser QKB
color 0A

echo ==================================================
echo            PARSER I EKSTRAKTEVE TE QKB
echo ==================================================
echo.

REM ----- Kontrollo qe Python eshte i instaluar -----
python --version >nul 2>&1
if errorlevel 1 (
    echo [GABIM] Python nuk u gjet.
    echo Instalo Python nga https://python.org dhe shenoje
    echo kutizen "Add Python to PATH" gjate instalimit.
    echo.
    pause
    exit /b
)

REM ----- Instalo bibliotekat vetem heren e pare -----
if not exist ".deps_ok" (
    echo Po instalohen bibliotekat per here te pare...
    echo Kjo zgjat pak. Prit derisa te mbaroje.
    echo.
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    python -m pip install --upgrade starlette streamlit
    if errorlevel 1 (
        echo.
        echo [GABIM] Instalimi deshtoi. Sigurohu qe e nise
        echo kete skedar me "Run as administrator" dhe ke internet.
        echo.
        pause
        exit /b
    )
    echo ok> .deps_ok
    echo.
    echo Instalimi perfundoi me sukses.
    echo.
)

echo Po niset programi... Shfletuesi hapet vetvetiu.
echo Per ta NDALUR programin, thjesht mbylle kete dritare.
echo.
python -m streamlit run app.py

pause
