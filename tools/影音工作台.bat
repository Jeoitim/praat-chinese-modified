@echo off
setlocal DisableDelayedExpansion
"%~dp0runtime\x64\python\python.exe" -I -B -X utf8 "%~dp0assets\platform\launcher.py" open "%~dp0data" "%~dp0runtime\x64\packages\share\ffpyplayer\ffmpeg\bin\ffmpeg.exe"
if errorlevel 1 (
    echo Please extract the complete package to a writable folder.
    pause
    exit /b 1
)
