@echo off
chcp 65001 >nul
cd /d "C:\Users\hp\Desktop\nvidia_bio_agent_v1"

set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
set PYTHONIOENCODING=utf-8

echo Starting Nvidia Bio Agent v1 (Offline)...
"C:\Users\hp\Desktop\nvidia_bio_agent_v1\.venv\Scripts\python.exe" "C:\Users\hp\Desktop\nvidia_bio_agent_v1\app_ui.py"
pause