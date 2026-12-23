@echo off
cd /d "%~dp0"
py -m pip install -r requirements.txt
py -m PyInstaller --noconfirm --onefile --windowed --name TransportBillingPro main.py
echo.
echo EXE created at dist\TransportBillingPro.exe
echo Keep the data folder beside the EXE for your company database.
pause
