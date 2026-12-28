@echo off
chcp 65001 >nul
cd /d "C:\Users\hp\Desktop\nvidia_bio_agent_v1"

set HF_HUB_OFFLINE=1
set TRANSFORMERS_OFFLINE=1
set PYTHONIOENCODING=utf-8

echo === Offline CLI Proof (predict_v1.py) ===
"C:\Users\hp\Desktop\nvidia_bio_agent_v1\.venv\Scripts\python.exe" "C:\Users\hp\Desktop\nvidia_bio_agent_v1\predict_v1.py" "C:\Users\hp\Desktop\nvidia_bio_agent_v1\test_sample.fasta"
echo.
pause