@echo off
echo Building QLAD-Midi-Learner v2...

py -3.12 -m PyInstaller --noconsole --onefile --icon="src/app_icon.ico" --add-data "src/app_icon.ico;." -n "QLAD_Midi_Learner_v2" --distpath "dist/v2" --hidden-import="mido.backends.rtmidi" --collect-all mido src/midi_learner_v2.py

if errorlevel 1 (
    echo Build FAILED. See the messages above.
    pause
    exit /b 1
)

if exist "build" rmdir /s /q "build"
if exist "QLAD_Midi_Learner_v2.spec" del "QLAD_Midi_Learner_v2.spec"

echo Build complete! v2 is in dist\v2
pause
