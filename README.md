# Karim — Market Structure Decision Engine

Standalone crypto trading agent built on ICT/SMC principles. Liquidity sweep detection, displacement analysis, FVG tracking, and automated trade management with full reasoning transparency.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # Fill in API keys
python database/init_db.py
python main.py
```

## Chat UI

Open `http://localhost:7777` after starting.
