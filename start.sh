#!/bin/bash
cd "$(dirname "$0")"
source venv/bin/activate
echo "[$(date)] Starting Karim..." >> logs/startup.log
mkdir -p logs
python main.py
