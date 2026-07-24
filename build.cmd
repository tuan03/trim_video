@echo off
REM ============================================================
REM  Build VeoTrimTool.exe (one-file, khong can cai Python)
REM  Chay: double-click file nay hoac go  build.cmd  trong CMD
REM ============================================================
setlocal
cd /d "%~dp0"

echo === [1/2] Cai/cap nhat thu vien can de build ===
python -m pip install --upgrade pyinstaller tkinterdnd2 numpy pillow scikit-image
if errorlevel 1 goto :err

echo.
echo === [2/2] Dong goi thanh VeoTrimTool.exe ===
REM Dong exe cu neu dang chay (tranh loi "Access is denied")
taskkill /IM VeoTrimTool.exe /F >nul 2>&1
python -m PyInstaller --noconfirm --clean --onefile --windowed --name VeoTrimTool --collect-all tkinterdnd2 --exclude-module torch --exclude-module matplotlib --exclude-module tensorboard --exclude-module pandas --exclude-module IPython --exclude-module PyQt5 --exclude-module PySide2 --distpath . --workpath build --specpath build trim_ui.py
if errorlevel 1 goto :err

echo.
echo === XONG ===
echo File: %~dp0VeoTrimTool.exe
echo.
echo LUU Y: exe van can ffmpeg.exe va ffprobe.exe.
echo   - Neu may da co ffmpeg trong PATH thi chay duoc luon.
echo   - Neu khong, dat ffmpeg.exe va ffprobe.exe canh VeoTrimTool.exe.
echo.
pause
exit /b 0

:err
echo.
echo *** BUILD THAT BAI - xem loi o tren. ***
pause
exit /b 1
