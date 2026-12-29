@echo off
cd /d "C:\Users\muttu\Telegram_AI_Organizer"
echo ==== %DATE% %TIME% ==== >> sync_run.log
".venv\Scripts\python.exe" sync_folders.py --auto >> sync_run.log 2>&1