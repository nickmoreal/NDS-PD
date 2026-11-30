@echo off
title CatalogPulse Product Extractor
cd /d "%~dp0"
echo ========================================================
echo   Running CatalogPulse Product Extractor...
echo ========================================================
echo.
python run.py
echo.
echo ========================================================
echo   Finished! Press any key to exit.
echo ========================================================
pause
