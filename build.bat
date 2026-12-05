@echo off
rem Builds dist\FeakyDownloader\ - a self-contained app folder with yt-dlp and ffmpeg inside.
cd /d "%~dp0"
if not exist "bin\yt-dlp.exe" goto :fetch
if not exist "bin\ffmpeg.exe" goto :fetch
if not exist "bin\ffprobe.exe" goto :fetch
goto :build
:fetch
python fetch_tools.py || goto :err
:build
python -m pip install --upgrade pyinstaller customtkinter || goto :err
python -m PyInstaller --noconfirm --clean --windowed --name FeakyDownloader --collect-data customtkinter ^
  --add-data "bin\yt-dlp.exe;bin" ^
  --add-data "bin\ffmpeg.exe;bin" ^
  --add-data "bin\ffprobe.exe;bin" ^
  feaky_downloader.py || goto :err
echo.
echo Built: %~dp0dist\FeakyDownloader\FeakyDownloader.exe
pause
exit /b 0
:err
echo Build failed.
pause
exit /b 1
