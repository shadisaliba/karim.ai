# KARIM — SUPPLEMENTARY BUILD PACKAGE
## Everything the spec and playbook don't cover
### Date: 2026-03-24

---

## TABLE OF CONTENTS

1. API Account Setup Guide (Gap 1)
2. Capital Allocation (Gap 2)
3. Economic Calendar — 2026 Central Bank Dates + API Integration (Gap 3)
4. Trader Study Guide — @Permabearxbt & @saiyanpxbt Ingestion (Gap 4)
5. Remote Access Setup (Gap 5)
6. Production Process Management (Gap 6)
7. Pinned Requirements (Gap 7)

---

## 1. API ACCOUNT SETUP GUIDE

Complete this BEFORE starting Phase 3 of the playbook. Phases 1-2 work without API keys.

### 1.1 Bybit (Primary Exchange)

**Testnet (start here):**
1. Go to `https://testnet.bybit.com`
2. Create account (separate from mainnet)
3. Navigate: Account → API Management → Create New Key
4. Permissions: enable "Trade" and "Position" (read + write)
5. IP restriction: leave open for development, restrict later for production
6. Copy API Key and Secret → paste into `~/karim/.env`:
   ```
   BYBIT_API_KEY=your_testnet_key_here
   BYBIT_API_SECRET=your_testnet_secret_here
   BYBIT_TESTNET=true
   ```
7. Get testnet funds: Bybit testnet gives free USDT. Navigate to Assets → click "Get Testnet Funds"

**Mainnet (when ready for live):**
1. Go to `https://www.bybit.com`
2. Create account, complete KYC verification
3. Same API creation process
4. **CRITICAL:** Enable IP whitelisting for your Mac's public IP
5. Update `.env`: change `BYBIT_TESTNET=false`, update keys

### 1.2 Binance (Data + Fallback)

**Data feeds (no auth needed for most):**
- Klines, ticker, bookTicker WebSocket streams: NO auth required
- 24hr stats, klines REST: NO auth required
- Funding rate, open interest: requires free API key

**Create API key:**
1. Go to `https://www.binance.com` → log in
2. Account → API Management → Create API
3. Label: "karim-data"
4. Restrictions: Enable "Reading" only (no trading needed for data)
5. For fallback trading: also enable "Enable Futures"
6. IP restriction: add your Mac's IP
7. Copy to `.env`:
   ```
   BINANCE_API_KEY=your_key
   BINANCE_API_SECRET=your_secret
   ```

**If Binance is restricted in your region:**
- Kline/ticker data works without auth from most regions
- Use a VPN if needed for the API key creation
- Or use Bybit for everything (data + execution) — adjust config.yaml `fallback_exchange` accordingly

### 1.3 Telegram Bot (Notifications)

1. Open Telegram, search for `@BotFather`
2. Send `/newbot`
3. Name it: "Karim Trading Bot" (or whatever you want)
4. Username: `karim_trading_bot` (must be unique, add numbers if taken)
5. BotFather gives you a token like `7123456789:AAH...` → copy to `.env`:
   ```
   TELEGRAM_BOT_TOKEN=7123456789:AAHxxxxxxxxxxxxxxx
   ```
6. Get your Chat ID:
   - Send any message to your new bot
   - Visit `https://api.telegram.org/bot{YOUR_TOKEN}/getUpdates`
   - Find `"chat":{"id":123456789}` → that number is your chat ID
   ```
   TELEGRAM_CHAT_ID=123456789
   ```
7. Test: `curl -s "https://api.telegram.org/bot{TOKEN}/sendMessage?chat_id={CHAT_ID}&text=Karim+is+online"`

### 1.4 Discord Webhook (Optional)

1. Open Discord → go to your server
2. Server Settings → Integrations → Webhooks → New Webhook
3. Name: "Karim Alerts"
4. Choose channel for alerts
5. Copy Webhook URL → paste to `.env`:
   ```
   DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/xxxx/yyyy
   ```

### 1.5 FRED API Key (Economic Calendar)

1. Go to `https://fred.stlouisfed.org/docs/api/api_key.html`
2. Create free account
3. Request API key (instant approval)
4. Add to `.env`:
   ```
   FRED_API_KEY=your_fred_key_here
   ```

---

## 2. CAPITAL ALLOCATION

**Status:** Separate bankroll, independent from Stratton Oakmont $1K fund.

**Current config placeholder:** $500

**When to set the real number:** Before switching from paper to live_small mode (Phase 7, Step 33 of playbook).

**For signal-only and paper trading:** The $500 placeholder works fine. Risk calculations will use whatever value is in config.yaml. Change it anytime via:
- Chat: `/config allocated_capital 1000`
- Or edit config.yaml directly

**Recommendation for initial live deployment:**
- Start with whatever amount you're comfortable losing entirely
- 0.5% risk per trade on $500 = $2.50 per trade
- At 5x leverage on BTC at ~$87,000: position size ~$726 notional, risking $2.50
- At 3 trades per day max (after filters): max daily exposure = $7.50

---

## 3. ECONOMIC CALENDAR — 2026 CENTRAL BANK DATES

### 3.1 Hardcoded Fallback Data

This JSON file should be placed at `data/calendar_2026.json` and loaded as the fallback when API sources are unavailable.

```json
{
  "last_updated": "2026-03-24",
  "note": "Manually compiled from federalreserve.gov, ecb.europa.eu, and pbc.gov.cn. Update quarterly.",
  "events": [
    {
      "institution": "FED",
      "event_type": "monetary_policy",
      "event_name": "FOMC Rate Decision",
      "scheduled_time": "2026-01-28T19:00:00Z",
      "duration_minutes": 90,
      "notes": "2-day meeting Jan 27-28. Decision at 2pm ET (19:00 UTC). Press conference 2:30pm ET."
    },
    {
      "institution": "FED",
      "event_type": "monetary_policy",
      "event_name": "FOMC Rate Decision + SEP",
      "scheduled_time": "2026-03-18T18:00:00Z",
      "duration_minutes": 90,
      "notes": "2-day meeting Mar 17-18. Decision at 2pm ET. Includes Summary of Economic Projections."
    },
    {
      "institution": "FED",
      "event_type": "monetary_policy",
      "event_name": "FOMC Rate Decision",
      "scheduled_time": "2026-04-29T18:00:00Z",
      "duration_minutes": 90,
      "notes": "2-day meeting Apr 28-29."
    },
    {
      "institution": "FED",
      "event_type": "monetary_policy",
      "event_name": "FOMC Rate Decision + SEP",
      "scheduled_time": "2026-06-17T18:00:00Z",
      "duration_minutes": 90,
      "notes": "2-day meeting Jun 16-17. Includes SEP + dot plot."
    },
    {
      "institution": "FED",
      "event_type": "monetary_policy",
      "event_name": "FOMC Rate Decision",
      "scheduled_time": "2026-07-29T18:00:00Z",
      "duration_minutes": 90,
      "notes": "2-day meeting Jul 28-29."
    },
    {
      "institution": "FED",
      "event_type": "monetary_policy",
      "event_name": "FOMC Rate Decision + SEP",
      "scheduled_time": "2026-09-16T18:00:00Z",
      "duration_minutes": 90,
      "notes": "2-day meeting Sep 15-16. Includes SEP."
    },
    {
      "institution": "FED",
      "event_type": "monetary_policy",
      "event_name": "FOMC Rate Decision",
      "scheduled_time": "2026-10-28T18:00:00Z",
      "duration_minutes": 90,
      "notes": "2-day meeting Oct 27-28."
    },
    {
      "institution": "FED",
      "event_type": "monetary_policy",
      "event_name": "FOMC Rate Decision + SEP",
      "scheduled_time": "2026-12-16T19:00:00Z",
      "duration_minutes": 90,
      "notes": "2-day meeting Dec 15-16. Includes SEP."
    },

    {
      "institution": "ECB",
      "event_type": "monetary_policy",
      "event_name": "ECB Rate Decision",
      "scheduled_time": "2026-02-05T13:15:00Z",
      "duration_minutes": 90,
      "notes": "Decision at 14:15 CET (13:15 UTC). Press conference 14:45 CET."
    },
    {
      "institution": "ECB",
      "event_type": "monetary_policy",
      "event_name": "ECB Rate Decision",
      "scheduled_time": "2026-03-19T13:15:00Z",
      "duration_minutes": 90,
      "notes": "Includes staff macroeconomic projections."
    },
    {
      "institution": "ECB",
      "event_type": "monetary_policy",
      "event_name": "ECB Rate Decision",
      "scheduled_time": "2026-04-30T12:15:00Z",
      "duration_minutes": 90,
      "notes": "Decision at 14:15 CEST (12:15 UTC summer time)."
    },
    {
      "institution": "ECB",
      "event_type": "monetary_policy",
      "event_name": "ECB Rate Decision",
      "scheduled_time": "2026-06-11T12:15:00Z",
      "duration_minutes": 90,
      "notes": "Includes staff projections."
    },
    {
      "institution": "ECB",
      "event_type": "monetary_policy",
      "event_name": "ECB Rate Decision",
      "scheduled_time": "2026-07-23T12:15:00Z",
      "duration_minutes": 90,
      "notes": ""
    },
    {
      "institution": "ECB",
      "event_type": "monetary_policy",
      "event_name": "ECB Rate Decision",
      "scheduled_time": "2026-09-10T12:15:00Z",
      "duration_minutes": 90,
      "notes": "Includes staff projections. Hosted by Deutsche Bundesbank."
    },
    {
      "institution": "ECB",
      "event_type": "monetary_policy",
      "event_name": "ECB Rate Decision",
      "scheduled_time": "2026-10-29T13:15:00Z",
      "duration_minutes": 90,
      "notes": "Back to CET (13:15 UTC winter time)."
    },
    {
      "institution": "ECB",
      "event_type": "monetary_policy",
      "event_name": "ECB Rate Decision",
      "scheduled_time": "2026-12-17T13:15:00Z",
      "duration_minutes": 90,
      "notes": "Includes staff projections."
    },

    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-01-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing at 09:30 Beijing time (01:30 UTC). 1yr + 5yr rates."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-02-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-03-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC MPC Quarterly Meeting",
      "scheduled_time": "2026-03-27T04:00:00Z",
      "duration_minutes": 120,
      "notes": "Q1 2026 MPC meeting. Approximate date based on Q1 2025 pattern (late March)."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-04-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-05-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-06-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC MPC Quarterly Meeting",
      "scheduled_time": "2026-06-26T04:00:00Z",
      "duration_minutes": 120,
      "notes": "Q2 2026 MPC meeting. Approximate."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-07-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-08-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-09-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC MPC Quarterly Meeting",
      "scheduled_time": "2026-09-25T04:00:00Z",
      "duration_minutes": 120,
      "notes": "Q3 2026 MPC meeting. Approximate."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-10-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-11-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC LPR Fixing",
      "scheduled_time": "2026-12-20T01:30:00Z",
      "duration_minutes": 15,
      "notes": "Monthly LPR fixing."
    },
    {
      "institution": "PBOC",
      "event_type": "monetary_policy",
      "event_name": "PBOC MPC Quarterly Meeting",
      "scheduled_time": "2026-12-25T04:00:00Z",
      "duration_minutes": 120,
      "notes": "Q4 2026 MPC meeting. Approximate."
    }
  ]
}
```

### 3.2 API Integration Spec for Claude Code

Add this to the playbook Step 8 (Event Calendar) prompt as supplementary context:

**Primary source for FED:** FRED API
- Endpoint: `https://api.stlouisfed.org/fred/releases/dates`
- Params: `release_id=10&api_key={FRED_API_KEY}&file_type=json`
- Release ID 10 = FOMC decisions
- Returns dates of upcoming releases
- Free, reliable, official source

**Primary source for ECB:** ECB website scrape
- URL: `https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html`
- Parse HTML for "monetary policy meeting" entries
- Extract dates and times
- Scrape once daily at 00:00 UTC
- If scrape fails: fall back to `data/calendar_2026.json`

**Primary source for PBOC:** Hardcoded only
- PBOC does not publish a machine-readable calendar API
- LPR fixings are always the 20th of each month at 09:30 Beijing time
- MPC meetings are quarterly, dates announced ~2 weeks prior
- Use `data/calendar_2026.json` with manual quarterly updates
- Set a reminder (via `/teach`) to update PBOC Q2 dates in June

**Fallback for all:** Always load `data/calendar_2026.json` on startup. Overlay with API-fetched data when available. API data takes precedence over hardcoded for FED and ECB.

**Implementation in `data/calendar_fetcher.py`:**
```python
class CalendarFetcher:
    async def fetch_all(self) -> list[EconomicEvent]:
        """Fetch from all sources, merge, return unified list."""
        events = []
        
        # 1. Load hardcoded fallback
        events.extend(self.load_json_calendar("data/calendar_2026.json"))
        
        # 2. Try FRED API for FED events
        try:
            fed_events = await self.fetch_fred_fomc()
            # Replace hardcoded FED events with API-sourced ones
            events = [e for e in events if e.institution != "FED"] + fed_events
        except Exception as e:
            log.warning("fred_fetch_failed", error=str(e))
        
        # 3. Try ECB scrape
        try:
            ecb_events = await self.scrape_ecb_calendar()
            events = [e for e in events if e.institution != "ECB"] + ecb_events
        except Exception as e:
            log.warning("ecb_scrape_failed", error=str(e))
        
        # 4. PBOC stays hardcoded (no reliable API)
        
        return events
```

---

## 4. TRADER STUDY GUIDE — @Permabearxbt & @saiyanpxbt INGESTION

### 4.1 What I Know

**@Permabearxbt:**
- Former top 65 FTX trader by PnL
- 10+ years experience (7+ forex, then crypto)
- Captured most macro tops (publicly documented calls)
- Creates educational FVG content (beginner videos, structured tutorials)
- Style: HTF structure → liquidity sweep identification → FVG-based entries → strict invalidation
- Known for bearish conviction when structure warrants it — not perma-bear by emotion, by data
- Referred to as "Team WOO"
- Uses displacement + FVG as primary entry method

**@saiyanpxbt:**
- Pseudonymous CT structure trader
- Sweep → displacement → continuation framework
- Less public profile than Permabearxbt — content lives primarily in X threads

### 4.2 How to Ingest Their Methodology Into Karim

Once Karim is running (Phase 7+), use the `/teach` system:

**Step 1:** Open @Permabearxbt's Twitter/X profile. Scroll through recent chart posts.

**Step 2:** For each trade idea or educational post, translate it into a `/teach` command:

Example — if Permabear posts a chart showing BTC sweep of $88,000 equal highs followed by bearish FVG:
```
/teach pattern Permabear style: when price sweeps equal highs at a round number and immediately displaces with a bearish FVG leaving the bodies fully outside the prior range, treat this as an A+ setup. Do not require 50% retrace - 38.2% to the FVG CE is enough for this specific pattern.
```

Example — if he posts about a specific level:
```
/teach level 85000 major_support priority=5
```
```
/teach bias bearish Permabear shows 4H distribution from 88k zone, equal highs swept, expects 82k target
```

**Step 3:** Same process for @saiyanpxbt.

**Step 4:** Over time, Karim accumulates their patterns in the knowledge base. Use `/knowledge` to review what you've taught. Use `/forget` to remove anything outdated.

### 4.3 Specific Patterns to Watch For and Teach

When reviewing their content, look for and teach these specific patterns:

| What to look for | How to teach it |
|-----------------|----------------|
| Their key levels (support/resistance they reference) | `/teach level {price} {type} priority=5` |
| Their bias ("I think we're distributing") | `/teach bias {direction} {reasoning}` |
| Their entry criteria ("I need to see X before I short") | `/teach rule layer2 {their criteria}` |
| Their avoidance zones ("this area is chop") | `/teach avoid {low}-{high} {reason}` |
| Their unique patterns ("3 taps = liquidity target") | `/teach pattern {description}` |
| Their risk rules ("never trade against 4H trend") | `/teach rule layer1 {rule}` |

### 4.4 Long-Term: Automated Twitter Monitoring

Future enhancement (not in initial build): Build a Twitter/X scraper that monitors @Permabearxbt and @saiyanpxbt for new posts, extracts chart levels and bias mentions, and auto-suggests `/teach` entries for your review. This would be a Phase 9+ project.

---

## 5. REMOTE ACCESS SETUP

### 5.1 Option A: Tailscale (Recommended — Simplest)

1. Install Tailscale on Mac: `brew install tailscale` or download from `tailscale.com`
2. `tailscale up` → log in with Google/GitHub/etc
3. Install Tailscale on your phone (iOS/Android app)
4. Log in with same account
5. Your Mac gets a Tailscale IP like `100.x.y.z`
6. Access Karim from phone: `http://100.x.y.z:7777`
7. Works from anywhere, encrypted, no port forwarding needed

### 5.2 Option B: ngrok (Quick, No Install on Phone)

1. Install ngrok: `brew install ngrok`
2. Create free account at `ngrok.com` → get auth token
3. `ngrok config add-authtoken {your_token}`
4. Start tunnel: `ngrok http 7777`
5. ngrok gives you a public URL like `https://abc123.ngrok.io`
6. Access from any browser/phone using that URL
7. **Note:** Free tier URL changes every restart. Paid tier gives stable URLs.

### 5.3 Option C: Cloudflare Tunnel (Most Robust, Free)

1. Install cloudflared: `brew install cloudflare/cloudflare/cloudflared`
2. `cloudflared tunnel login` → authenticate with Cloudflare account
3. `cloudflared tunnel create karim`
4. `cloudflared tunnel route dns karim karim.yourdomain.com`
5. Create config file `~/.cloudflared/config.yml`:
   ```yaml
   tunnel: {tunnel-id}
   credentials-file: /Users/{you}/.cloudflared/{tunnel-id}.json
   ingress:
     - hostname: karim.yourdomain.com
       service: http://localhost:7777
     - service: http_status:404
   ```
6. `cloudflared tunnel run karim`
7. Access from anywhere: `https://karim.yourdomain.com`
8. Requires you own a domain on Cloudflare

### 5.4 SSH (CLI Only)

For CLI chat access without web UI:
```bash
ssh user@your-mac-ip "cd ~/karim && source venv/bin/activate && python -m karim.chat.cli"
```
Requires SSH enabled on Mac: System Settings → General → Sharing → Remote Login.

---

## 6. PRODUCTION PROCESS MANAGEMENT

### 6.1 Option A: tmux (Simplest)

```bash
# Install tmux
brew install tmux

# Create a named session
tmux new-session -d -s karim

# Start Karim inside the session
tmux send-keys -t karim "cd ~/karim && source venv/bin/activate && python main.py" Enter

# Detach: Ctrl+B then D (or just close terminal — session persists)

# Reattach later:
tmux attach -t karim

# View logs in another pane:
tmux split-window -t karim
tmux send-keys -t karim "tail -f ~/karim/logs/karim.log" Enter
```

Karim runs even if you close the terminal window. Survives SSH disconnects. Does NOT survive Mac restart.

### 6.2 Option B: launchd (Auto-Restart, Survives Reboot)

Create `~/Library/LaunchAgents/com.karim.trading.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.karim.trading</string>
    
    <key>ProgramArguments</key>
    <array>
        <string>/Users/YOUR_USERNAME/karim/venv/bin/python</string>
        <string>/Users/YOUR_USERNAME/karim/main.py</string>
    </array>
    
    <key>WorkingDirectory</key>
    <string>/Users/YOUR_USERNAME/karim</string>
    
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>/Users/YOUR_USERNAME/karim/venv/bin:/usr/local/bin:/usr/bin:/bin</string>
    </dict>
    
    <key>RunAtLoad</key>
    <true/>
    
    <key>KeepAlive</key>
    <true/>
    
    <key>StandardOutPath</key>
    <string>/Users/YOUR_USERNAME/karim/logs/stdout.log</string>
    
    <key>StandardErrorPath</key>
    <string>/Users/YOUR_USERNAME/karim/logs/stderr.log</string>
    
    <key>ThrottleInterval</key>
    <integer>30</integer>
</dict>
</plist>
```

**Replace `YOUR_USERNAME` with your actual Mac username.**

```bash
# Load (starts Karim and enables auto-restart):
launchctl load ~/Library/LaunchAgents/com.karim.trading.plist

# Check status:
launchctl list | grep karim

# Stop:
launchctl unload ~/Library/LaunchAgents/com.karim.trading.plist

# View logs:
tail -f ~/karim/logs/stdout.log
tail -f ~/karim/logs/stderr.log
```

**What launchd gives you:**
- Karim starts automatically on Mac boot
- If Karim crashes, launchd restarts it after 30 seconds (ThrottleInterval)
- Logs captured to files
- Runs as your user (has access to your .env and venv)

### 6.3 Startup Script (Convenience)

Create `~/karim/start.sh`:
```bash
#!/bin/bash
cd ~/karim
source venv/bin/activate
echo "[$(date)] Starting Karim..." >> logs/startup.log
python main.py >> logs/stdout.log 2>> logs/stderr.log
```
```bash
chmod +x ~/karim/start.sh
```

### 6.4 Monitoring

Create `~/karim/health_check.sh`:
```bash
#!/bin/bash
# Quick health check — run manually or via cron
response=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:7777/api/health)
if [ "$response" == "200" ]; then
    echo "Karim is healthy"
else
    echo "WARNING: Karim health check failed (HTTP $response)"
    # Optional: restart
    # launchctl unload ~/Library/LaunchAgents/com.karim.trading.plist
    # sleep 2
    # launchctl load ~/Library/LaunchAgents/com.karim.trading.plist
fi
```

---

## 7. PINNED REQUIREMENTS

Place this as `requirements.txt` in `~/karim/`. Versions pinned to known-compatible releases as of March 2026.

```
# Core
pydantic==2.10.6
pyyaml==6.0.2
python-dotenv==1.0.1
structlog==24.4.0

# Async
aiohttp==3.11.12
websockets==14.2
aiosqlite==0.21.0

# Web server
fastapi==0.115.8
uvicorn[standard]==0.34.0

# HTTP client
httpx==0.28.1

# Testing
pytest==8.3.4
pytest-asyncio==0.25.3
pytest-cov==6.0.0

# Optional but recommended
orjson==3.10.15
```

**Why pin versions:**
- `pydantic` 2.x and 1.x are incompatible — must be 2.x
- `websockets` 14.x changed API from 13.x
- `fastapi` 0.115+ requires specific `starlette` versions
- `pytest-asyncio` 0.25+ has different default mode settings
- `aiosqlite` 0.21+ has specific API changes

**To update later:**
```bash
pip list --outdated
# Review each package for breaking changes before updating
pip install --upgrade {package}==X.Y.Z
# Run full test suite after any update:
pytest tests/ -v --tb=short
```

---

## FINAL CHECKLIST — BEFORE STARTING CLAUDE CODE

- [ ] `~/karim/` directory created
- [ ] Python 3.11+ venv created and activated
- [ ] Requirements installed: `pip install -r requirements.txt`
- [ ] `.env` file created with at minimum Telegram token + chat ID
- [ ] `KARIM_BUILD_SPEC_V4.md` placed in `~/karim/`
- [ ] `KARIM_BUILD_PLAYBOOK_V2.md` placed in `~/karim/` (your reference, not Claude Code's)
- [ ] `data/calendar_2026.json` placed (copy from Section 3.1 above)
- [ ] Bybit testnet API keys ready (can wait until Phase 3)
- [ ] Binance API key ready (can wait until Phase 3)
- [ ] FRED API key ready (can wait until Phase 2 Step 8)
- [ ] Decided on remote access method (Tailscale recommended)
- [ ] Decided on process management (tmux for now, launchd for production)

**You are now ready to open Claude Code and paste Step 1 from the playbook.**

---

## END OF SUPPLEMENTARY PACKAGE
