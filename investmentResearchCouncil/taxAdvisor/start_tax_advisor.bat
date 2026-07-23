@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
echo Starting Tax Advisor from local source:
python -c "import investment_tax_advisor, investment_tax_advisor.api; print('version=' + investment_tax_advisor.__version__); print('loaded_from=' + investment_tax_advisor.api.__file__)"
python -m uvicorn investment_tax_advisor.api:app --host 127.0.0.1 --port 8011 --reload
endlocal
