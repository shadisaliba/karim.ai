/* ══════════════════════════════════════════════════
   KARIM — Trading Terminal JS
   WebSocket chat + dashboard, command history,
   autocomplete, keyboard shortcuts, animated updates
   ══════════════════════════════════════════════════ */

const WS_BASE = `ws://${window.location.host}`;
let chatWs = null;
let dashWs = null;
let lastPnl = null;

// ─── Command System ───
const COMMANDS = [
    { cmd: '/status',      desc: 'Market state, position, session' },
    { cmd: '/explain',     desc: 'Full reasoning explanation' },
    { cmd: '/state',       desc: 'Layer 1 analysis output' },
    { cmd: '/levels',      desc: 'Liquidity levels by weight' },
    { cmd: '/fvgs',        desc: 'Active fair value gaps' },
    { cmd: '/risk',        desc: 'P&L, losses, cooldown' },
    { cmd: '/position',    desc: 'Current open position' },
    { cmd: '/config',      desc: 'Show/update config' },
    { cmd: '/teach',       desc: 'Teach level/rule/bias/avoid/pattern' },
    { cmd: '/forget',      desc: 'Deactivate KB entry' },
    { cmd: '/knowledge',   desc: 'List all KB entries' },
    { cmd: '/history',     desc: 'Recent trade log' },
    { cmd: '/why',         desc: 'Trade reasoning chain' },
    { cmd: '/performance', desc: 'Aggregated metrics' },
    { cmd: '/halt',        desc: 'Emergency halt' },
    { cmd: '/resume',      desc: 'Resume trading' },
    { cmd: '/reconcile',   desc: 'Force reconciliation' },
    { cmd: '/alerts',      desc: 'Toggle notifications' },
    { cmd: '/backtest',    desc: 'Run backtest' },
    { cmd: '/help',        desc: 'List all commands' },
];

const cmdHistory = [];
let historyIdx = -1;
let acIdx = -1;

// ─── Clock ───
function updateClock() {
    const now = new Date();
    const h = String(now.getUTCHours()).padStart(2, '0');
    const m = String(now.getUTCMinutes()).padStart(2, '0');
    const s = String(now.getUTCSeconds()).padStart(2, '0');
    const el = document.getElementById('clock');
    if (el) el.textContent = h + ':' + m + ':' + s + ' UTC';
}
setInterval(updateClock, 1000);
updateClock();

// ─── WebSocket: Chat ───
function connectChat() {
    chatWs = new WebSocket(WS_BASE + '/ws/chat');

    chatWs.onopen = function() {
        setConnStatus('conn-ws', true);
        bootSequence();
    };

    chatWs.onmessage = function(e) {
        const data = JSON.parse(e.data);
        if (data.type === 'response') {
            addMessage('karim', 'Karim', data.content);
        }
    };

    chatWs.onclose = function() {
        setConnStatus('conn-ws', false);
        addMessage('system', 'System', 'Connection lost. Reconnecting...');
        setTimeout(connectChat, 3000);
    };

    chatWs.onerror = function() {
        setConnStatus('conn-ws', false);
    };
}

// ─── WebSocket: Dashboard ───
function connectDashboard() {
    dashWs = new WebSocket(WS_BASE + '/ws/dashboard');

    dashWs.onmessage = function(e) {
        const data = JSON.parse(e.data);
        if (data.type === 'state_update') {
            updateDashboard(data.data);
        }
    };

    dashWs.onclose = function() {
        setTimeout(connectDashboard, 3000);
    };
}

// ─── Boot Sequence ───
function bootSequence() {
    const lines = [
        { delay: 0,    type: 'boot', content: 'Connecting to Karim...' },
        { delay: 400,  type: 'boot', content: 'Data feeds online' },
        { delay: 700,  type: 'boot', content: 'Analysis engine ready' },
        { delay: 1000, type: 'karim', content: "Hey — I'm online and watching the market.\nTalk to me naturally or use /commands. Try asking \"what's your read?\"" },
    ];
    lines.forEach(function(l) {
        setTimeout(function() {
            addMessage(l.type, l.type === 'karim' ? 'Karim' : '', l.content);
        }, l.delay);
    });
}

// ─── Chat Messages ───
function addMessage(type, sender, content) {
    const el = document.getElementById('chat-messages');
    const div = document.createElement('div');
    div.className = 'chat-msg msg-' + type;

    const now = new Date();

    // Boot messages are minimal
    if (type === 'boot') {
        const dot = document.createElement('span');
        dot.className = 'boot-dot';
        dot.textContent = '\u2713';
        const txt = document.createElement('span');
        txt.className = 'boot-text';
        txt.textContent = content;
        div.appendChild(dot);
        div.appendChild(txt);
        el.appendChild(div);
        el.scrollTop = el.scrollHeight;
        return;
    }

    // Activity messages (from dashboard feed)
    if (type === 'activity') {
        const icon = document.createElement('span');
        icon.className = 'activity-icon';
        icon.textContent = sender; // emoji
        const txt = document.createElement('span');
        txt.className = 'activity-text';
        txt.textContent = content;
        div.appendChild(icon);
        div.appendChild(txt);
        el.appendChild(div);
        el.scrollTop = el.scrollHeight;
        return;
    }

    // Timestamp
    const ts = document.createElement('span');
    ts.className = 'ts';
    ts.textContent = String(now.getHours()).padStart(2,'0') + ':' + String(now.getMinutes()).padStart(2,'0');

    // Sender badge
    const senderEl = document.createElement('span');
    senderEl.className = 'sender ' + type;
    senderEl.textContent = sender;

    // Content — render with simple formatting
    const pre = document.createElement('pre');
    pre.innerHTML = formatContent(content, type);

    div.appendChild(ts);
    div.appendChild(senderEl);
    div.appendChild(pre);
    el.appendChild(div);

    // Keep last 200 messages
    while (el.children.length > 200) {
        el.removeChild(el.firstChild);
    }
    el.scrollTop = el.scrollHeight;
}

function formatContent(text, type) {
    // Escape HTML
    let s = text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    // Bold **text**
    s = s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    // Highlight numbers with $ prefix
    s = s.replace(/(\$[\d,]+\.?\d*)/g, '<span class="hl-money">$1</span>');
    // Highlight positive/negative
    s = s.replace(/(\+\$[\d,]+\.?\d*)/g, '<span class="hl-pos">$1</span>');
    s = s.replace(/(-\$[\d,]+\.?\d*)/g, '<span class="hl-neg">$1</span>');
    // Highlight key labels
    s = s.replace(/(Mode|Session|Position|Market State|Data Feed|Exchange|Daily P&L|Cooldown|Consecutive Losses|Trades):/g,
                  '<span class="hl-label">$1:</span>');
    return s;
}

function clearChat() {
    document.getElementById('chat-messages').textContent = '';
    addMessage('system', 'System', 'Chat cleared.');
}

// ─── Activity Feed ───
// Push contextual activity messages into chat when state changes
let lastMarketState = null;
let lastMode = null;
let lastPosition = null;
let activityCooldown = 0;

function checkActivityUpdates(d) {
    if (activityCooldown > 0) { activityCooldown--; return; }

    // Market state change
    if (d.market_state && d.market_state !== lastMarketState && lastMarketState !== null) {
        const nice = (d.market_state || '').replace(/_/g, ' ');
        addMessage('activity', '\u26a1', 'Market state shifted to ' + nice);
        activityCooldown = 5;
    }
    lastMarketState = d.market_state;

    // Mode change
    if (d.mode && d.mode !== lastMode && lastMode !== null) {
        addMessage('activity', '\u2699', 'Mode changed to ' + d.mode.replace(/_/g, ' ').toUpperCase());
        activityCooldown = 3;
    }
    lastMode = d.mode;

    // Position opened/closed
    const posKeys = Object.keys(d.open_positions || {});
    const hasPos = posKeys.length > 0;
    if (hasPos && !lastPosition) {
        const p = d.open_positions[posKeys[0]];
        addMessage('activity', '\u25b6', (p.side || '').toUpperCase() + ' position opened @ ' + (p.entry_price || '?'));
        activityCooldown = 5;
    } else if (!hasPos && lastPosition) {
        addMessage('activity', '\u25a0', 'Position closed. P&L: $' + (d.daily_pnl || 0).toFixed(2));
        activityCooldown = 5;
    }
    lastPosition = hasPos;
}

// ─── Send Message ───
function sendMessage(text) {
    if (!text) return;
    addMessage('you', 'You', text);
    cmdHistory.unshift(text);
    if (cmdHistory.length > 50) cmdHistory.pop();
    historyIdx = -1;

    if (chatWs && chatWs.readyState === WebSocket.OPEN) {
        chatWs.send(JSON.stringify({ type: 'message', content: text }));
    }
}

// ─── Dashboard Update ───
function updateDashboard(d) {
    // Header
    const price = d.current_prices ? (d.current_prices.BTCUSDT || d.current_prices.btcusdt) : null;
    if (price) {
        setText('h-price', '$' + Number(price).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}));
    }
    var sessionEl = document.getElementById('h-session');
    if (sessionEl) {
        sessionEl.textContent = formatSession(d.current_session);
        sessionEl.style.color = (d.current_session === 'off_hours_learning' || d.current_session === 'london_session_observe')
            ? 'var(--purple)' : 'var(--text-bright)';
    }
    setText('h-state', formatState(d.market_state));

    const pnl = d.daily_pnl || 0;
    const pnlEl = document.getElementById('h-pnl');
    if (pnlEl) {
        const sign = pnl >= 0 ? '+' : '';
        pnlEl.textContent = sign + '$' + pnl.toFixed(2);
        pnlEl.style.color = pnl >= 0 ? 'var(--emerald)' : 'var(--red)';
    }

    // Flash P&L on change
    if (lastPnl !== null && lastPnl !== pnl) {
        const card = document.getElementById('d-pnl');
        if (card) {
            const parent = card.closest('.dash-card');
            if (parent) {
                parent.classList.remove('flash-pos', 'flash-neg');
                void parent.offsetWidth; // Force reflow
                parent.classList.add(pnl > lastPnl ? 'flash-pos' : 'flash-neg');
            }
        }
    }
    lastPnl = pnl;

    // Mode badge
    const badge = document.getElementById('mode-badge');
    if (badge) {
        const mode = (d.mode || 'signal_only').toUpperCase().replace('_', ' ');
        badge.textContent = mode;
        badge.className = 'mode-badge';
        if (d.mode === 'paper') badge.classList.add('paper');
        else if (d.mode === 'live_small' || d.mode === 'live_full') badge.classList.add('live');
    }

    // Dashboard cards
    const stateEl = document.getElementById('d-state');
    if (stateEl) {
        stateEl.textContent = formatState(d.market_state);
        stateEl.className = 'dc-value state-chip';
        if (d.market_state && d.market_state.includes('down') || d.market_state && d.market_state.includes('distribution')) stateEl.classList.add('bearish');
        else if (d.market_state && d.market_state.includes('up') || d.market_state && d.market_state.includes('accumulation')) stateEl.classList.add('bullish');
        else stateEl.classList.add('neutral');
    }

    // Position
    const pos = d.open_positions || {};
    const posKeys = Object.keys(pos);
    const posEl = document.getElementById('d-position');
    if (posEl) {
        if (posKeys.length > 0) {
            const p = pos[posKeys[0]];
            posEl.textContent = (p.side || '').toUpperCase() + ' @ ' + (p.entry_price || '--');
            posEl.style.color = p.side === 'long' ? 'var(--emerald)' : 'var(--red)';
        } else {
            posEl.textContent = 'FLAT';
            posEl.style.color = 'var(--text-dim)';
        }
    }

    // P&L card
    const dpnl = document.getElementById('d-pnl');
    if (dpnl) {
        const sign = pnl >= 0 ? '+' : '';
        dpnl.textContent = sign + '$' + pnl.toFixed(2);
        dpnl.style.color = pnl >= 0 ? 'var(--emerald)' : 'var(--red)';
    }

    setText('d-trades', (d.daily_trades_won || 0) + ' / ' + (d.daily_trades_lost || 0));
    setText('d-losses', String(d.consecutive_losses || 0));
    setText('d-cooldown', d.cooldown_until || 'inactive');

    // Connection indicators
    setConnStatus('conn-exch', d.exchange_connected);
    setConnStatus('conn-feed', d.data_feed_healthy);

    // FVG + Levels counts
    setText('fvg-count', String(d.active_fvgs_count || 0));
    setText('levels-count', String(d.liquidity_levels_count || 0));

    // Activity feed — push notable changes into chat
    checkActivityUpdates(d);

    // Update status line
    updateStatusLine(d);

    // Store for chart overlays and trade panel
    lastDashboardData = d;
    syncSignalsFromDashboard(d);
    updateTradePanel(d);
}

// ─── Helpers ───
function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
}

function setConnStatus(id, ok) {
    const el = document.getElementById(id);
    if (el) {
        el.className = 'conn-indicator ' + (ok ? 'ok' : 'err');
    }
}

function formatSession(s) {
    if (!s || s === 'unknown') return '--';
    var map = {
        'asia_session': 'ASIA',
        'us_session': 'US',
        'london_session_observe': 'LONDON (observe)',
        'off_hours_learning': 'OFF-HOURS (learning)',
    };
    return map[s] || s.replace(/_/g, ' ').toUpperCase();
}

function formatState(s) {
    if (!s || s === 'unknown') return '--';
    return s.replace(/_/g, ' ');
}

// ─── Autocomplete ───
function showAutocomplete(query) {
    const ac = document.getElementById('autocomplete');
    if (!query.startsWith('/')) {
        ac.classList.add('hidden');
        return;
    }
    const q = query.toLowerCase();
    const matches = COMMANDS.filter(function(c) { return c.cmd.startsWith(q); });
    if (matches.length === 0 || (matches.length === 1 && matches[0].cmd === q)) {
        ac.classList.add('hidden');
        return;
    }

    ac.textContent = '';
    ac.classList.remove('hidden');
    acIdx = -1;

    matches.forEach(function(m, i) {
        const div = document.createElement('div');
        div.className = 'ac-item';
        const cmdSpan = document.createElement('span');
        cmdSpan.className = 'ac-cmd';
        cmdSpan.textContent = m.cmd;
        const descSpan = document.createElement('span');
        descSpan.className = 'ac-desc';
        descSpan.textContent = m.desc;
        div.appendChild(cmdSpan);
        div.appendChild(descSpan);
        div.addEventListener('mousedown', function(e) {
            e.preventDefault();
            document.getElementById('chat-input').value = m.cmd + ' ';
            ac.classList.add('hidden');
            document.getElementById('chat-input').focus();
        });
        ac.appendChild(div);
    });
}

// ─── Quick Commands ───
document.querySelectorAll('.qcmd').forEach(function(btn) {
    btn.addEventListener('click', function() {
        const cmd = btn.getAttribute('data-cmd');
        sendMessage(cmd);
        document.getElementById('chat-input').focus();
    });
});

// ─── Input Handling ───
const chatInput = document.getElementById('chat-input');

chatInput.addEventListener('input', function() {
    showAutocomplete(chatInput.value.trim());
});

chatInput.addEventListener('keydown', function(e) {
    const ac = document.getElementById('autocomplete');
    const items = ac.querySelectorAll('.ac-item');

    if (e.key === 'Enter') {
        e.preventDefault();
        if (!ac.classList.contains('hidden') && acIdx >= 0 && items[acIdx]) {
            const cmd = items[acIdx].querySelector('.ac-cmd').textContent;
            chatInput.value = cmd + ' ';
            ac.classList.add('hidden');
        } else {
            const text = chatInput.value.trim();
            if (text) {
                sendMessage(text);
                chatInput.value = '';
                ac.classList.add('hidden');
            }
        }
        return;
    }

    if (e.key === 'Tab') {
        e.preventDefault();
        if (!ac.classList.contains('hidden') && items.length > 0) {
            acIdx = (acIdx + 1) % items.length;
            items.forEach(function(it, i) { it.classList.toggle('active', i === acIdx); });
        }
        return;
    }

    if (e.key === 'Escape') {
        ac.classList.add('hidden');
        return;
    }

    // Command history
    if (e.key === 'ArrowUp') {
        e.preventDefault();
        if (cmdHistory.length > 0) {
            historyIdx = Math.min(historyIdx + 1, cmdHistory.length - 1);
            chatInput.value = cmdHistory[historyIdx];
            ac.classList.add('hidden');
        }
        return;
    }
    if (e.key === 'ArrowDown') {
        e.preventDefault();
        if (historyIdx > 0) {
            historyIdx--;
            chatInput.value = cmdHistory[historyIdx];
        } else {
            historyIdx = -1;
            chatInput.value = '';
        }
        ac.classList.add('hidden');
        return;
    }
});

chatInput.addEventListener('blur', function() {
    setTimeout(function() {
        document.getElementById('autocomplete').classList.add('hidden');
    }, 200);
});

// ─── Global Keyboard Shortcuts ───
document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape' && document.activeElement !== chatInput) {
        chatInput.focus();
    }
});

// ─── Trade Log ───
let tradeLogExpanded = false;

function toggleTradeLog() {
    const panel = document.getElementById('trade-log-panel');
    tradeLogExpanded = !tradeLogExpanded;
    panel.classList.toggle('expanded', tradeLogExpanded);
}

async function loadTradeLog() {
    try {
        const resp = await fetch('/api/trades?limit=15');
        const trades = await resp.json();
        const el = document.getElementById('trade-log-content');
        const countEl = document.getElementById('trade-count');
        if (countEl) countEl.textContent = String(trades.length);

        el.textContent = '';

        if (!trades.length) {
            const empty = document.createElement('div');
            empty.className = 'empty-state';
            empty.textContent = 'No trades recorded';
            el.appendChild(empty);
            return;
        }

        trades.forEach(function(t) {
            const row = document.createElement('div');
            row.className = 'trade-row';

            const tid = document.createElement('span');
            tid.className = 'tid';
            tid.textContent = t.trade_id || '?';

            const setup = document.createElement('span');
            setup.className = 'tsetup';
            setup.textContent = t.setup_type || '?';

            const entry = document.createElement('span');
            entry.className = 'tentry mono';
            entry.textContent = t.entry_price ? '$' + Number(t.entry_price).toFixed(2) : '--';

            const reason = document.createElement('span');
            reason.className = 'treason';
            reason.textContent = t.exit_reason || (t.trade_taken ? 'open' : t.skip_reason || 'signal');

            const pnlVal = t.pnl_usd || 0;
            const pnlSpan = document.createElement('span');
            pnlSpan.className = 'tpnl ' + (pnlVal >= 0 ? 'win' : 'loss');
            pnlSpan.textContent = (pnlVal >= 0 ? '+' : '') + '$' + pnlVal.toFixed(2);

            const dur = document.createElement('span');
            dur.className = 'tdur';
            dur.textContent = t.duration_minutes ? t.duration_minutes + 'm' : '--';

            row.appendChild(tid);
            row.appendChild(setup);
            row.appendChild(entry);
            row.appendChild(reason);
            row.appendChild(pnlSpan);
            row.appendChild(dur);

            // Click trade row to show thesis in chat
            row.style.cursor = 'pointer';
            row.addEventListener('click', (function(trade) {
                return function() {
                    var id = trade.trade_id || '?';
                    sendMessage('/why ' + id);
                };
            })(t));

            el.appendChild(row);
        });
    } catch (e) { /* API not running yet */ }
}

// ─── Load FVGs (clickable) ───
async function loadFVGs() {
    try {
        var resp = await fetch('/api/fvgs');
        var fvgs = await resp.json();
        cachedFvgs = fvgs;
        var el = document.getElementById('fvg-list');
        var countEl = document.getElementById('fvg-count');
        if (countEl) countEl.textContent = String(fvgs.length);
        el.textContent = '';

        if (!fvgs.length) {
            var empty = document.createElement('div');
            empty.className = 'empty-state';
            empty.textContent = 'Scanning for gaps...';
            el.appendChild(empty);
            updateChartOverlays();
            return;
        }

        fvgs.forEach(function(f, idx) {
            var item = document.createElement('div');
            item.className = 'fvg-item ' + (f.direction || '');
            if (idx === selectedFvgIndex) item.classList.add('selected');
            item.style.cursor = 'pointer';
            item.addEventListener('click', (function(i) {
                return function() { selectFvg(i); };
            })(idx));

            var dir = document.createElement('span');
            dir.className = 'fvg-dir ' + (f.direction || '');
            dir.textContent = (f.direction || '?').substring(0, 4).toUpperCase();

            var range = document.createElement('span');
            range.className = 'fvg-range mono';
            range.textContent = Number(f.bottom || 0).toFixed(0) + ' - ' + Number(f.top || 0).toFixed(0);

            var meta = document.createElement('span');
            meta.className = 'fvg-meta';
            meta.textContent = (f.timeframe || '') + ' | ' + (f.state || '') + ' | ' + Number(f.quality_score || 0).toFixed(2);

            item.appendChild(dir);
            item.appendChild(range);
            item.appendChild(meta);
            el.appendChild(item);
        });
        updateChartOverlays();
    } catch (e) {}
}

async function loadLevels() {
    try {
        var resp = await fetch('/api/levels');
        var levels = await resp.json();
        cachedLevels = levels;
        var el = document.getElementById('levels-list');
        var countEl = document.getElementById('levels-count');
        if (countEl) countEl.textContent = String(levels.length);
        el.textContent = '';

        if (!levels.length) {
            var empty = document.createElement('div');
            empty.className = 'empty-state';
            empty.textContent = 'Building level map...';
            el.appendChild(empty);
            updateChartOverlays();
            return;
        }

        levels.slice(0, 20).forEach(function(l) {
            var item = document.createElement('div');
            item.className = 'level-item';

            var price = document.createElement('span');
            price.className = 'level-price mono';
            price.textContent = Number(l.price || 0).toLocaleString('en-US', {minimumFractionDigits: 0});

            var type = document.createElement('span');
            type.className = 'level-type';
            type.textContent = (l.type || '').replace(/_/g, ' ');

            var weight = document.createElement('span');
            weight.className = 'level-weight';
            weight.textContent = 'w' + Number(l.weight || 0).toFixed(1);

            item.appendChild(price);
            item.appendChild(type);
            item.appendChild(weight);

            if (l.swept) {
                var swept = document.createElement('span');
                swept.className = 'level-swept';
                swept.textContent = 'SWEPT';
                item.appendChild(swept);
            }

            el.appendChild(item);
        });
        updateChartOverlays();
    } catch (e) {}
}

// ─── Status Line ───
function updateStatusLine(d) {
    const el = document.getElementById('status-line');
    if (!el) return;

    const state = (d.market_state || 'unknown').replace(/_/g, ' ');
    const fvgs = d.active_fvgs_count || 0;
    const levels = d.liquidity_levels_count || 0;
    const posKeys = Object.keys(d.open_positions || {});

    var session = d.current_session || '';
    var isLearning = session === 'off_hours_learning';
    var isObserving = session === 'london_session_observe';
    var sigCount = (d.signal_markers || []).length;

    let text = '';
    if (d.is_halted) {
        text = 'HALTED — trading paused';
        el.className = 'status-line status-warn';
    } else if (isLearning) {
        text = 'Learning mode — analyzing structure, mapping levels, simulating signals (' + sigCount + ' signals logged)';
        el.className = 'status-line status-learning';
    } else if (isObserving) {
        text = 'London session — observing only, logging signals without execution';
        el.className = 'status-line status-learning';
    } else if (posKeys.length > 0) {
        var p = d.open_positions[posKeys[0]];
        text = (p.side || '').toUpperCase() + ' position open — managing trade';
        el.className = 'status-line status-active';
    } else if (state === 'no trade') {
        text = 'Scanning for setups — ' + fvgs + ' FVGs, ' + levels + ' levels tracked';
        el.className = 'status-line';
    } else {
        text = 'Market: ' + state + ' — watching ' + fvgs + ' FVGs across ' + levels + ' levels';
        el.className = 'status-line';
    }
    el.textContent = text;
}

// ══════════════════════════════════════════════════
//   CHART MODULE — TradingView Lightweight Charts
// ══════════════════════════════════════════════════

let chart = null;
let candleSeries = null;
let volumeSeries = null;
let currentTF = '5m';
let candleWs = null;
let levelPriceLines = [];
let positionPriceLines = [];
let overlayFlags = { fvg: true, levels: true, pos: true };
let cachedFvgs = [];
let cachedLevels = [];
let cachedSignals = [];

function initChart() {
    const container = document.getElementById('chart-container');
    if (!container || typeof LightweightCharts === 'undefined') return;

    chart = LightweightCharts.createChart(container, {
        width: container.clientWidth,
        height: container.clientHeight,
        layout: {
            background: { type: 'solid', color: '#1a1a1f' },
            textColor: '#6a6a75',
            fontSize: 11,
            fontFamily: "'JetBrains Mono', monospace",
        },
        grid: {
            vertLines: { color: '#1a1b2a' },
            horzLines: { color: '#1a1b2a' },
        },
        crosshair: {
            mode: LightweightCharts.CrosshairMode.Normal,
            vertLine: { color: '#2a2c4a', labelBackgroundColor: '#1a1b2a' },
            horzLine: { color: '#2a2c4a', labelBackgroundColor: '#1a1b2a' },
        },
        timeScale: {
            borderColor: '#1f2137',
            timeVisible: true,
            secondsVisible: false,
        },
        rightPriceScale: {
            borderColor: '#1f2137',
            scaleMargins: { top: 0.1, bottom: 0.2 },
        },
    });

    candleSeries = chart.addCandlestickSeries({
        upColor: '#00e5a0',
        downColor: '#ff3860',
        borderUpColor: '#00e5a0',
        borderDownColor: '#ff3860',
        wickUpColor: '#00e5a088',
        wickDownColor: '#ff386088',
    });

    volumeSeries = chart.addHistogramSeries({
        priceFormat: { type: 'volume' },
        priceScaleId: 'volume',
        scaleMargins: { top: 0.85, bottom: 0 },
    });

    chart.priceScale('volume').applyOptions({
        scaleMargins: { top: 0.85, bottom: 0 },
    });

    // Resize observer
    const ro = new ResizeObserver(function() {
        if (chart) {
            chart.applyOptions({ width: container.clientWidth, height: container.clientHeight });
        }
    });
    ro.observe(container);

    loadCandles(currentTF);
    connectCandleWs(currentTF);
}

async function loadCandles(tf) {
    try {
        const resp = await fetch('/api/candles/' + tf + '?limit=300');
        const data = await resp.json();
        if (!Array.isArray(data) || data.length === 0) return;

        candleSeries.setData(data);
        volumeSeries.setData(data.map(function(c) {
            return {
                time: c.time,
                value: c.volume,
                color: c.close >= c.open ? '#00e5a030' : '#ff386030',
            };
        }));

        chart.timeScale().fitContent();
        updateChartOverlays();
    } catch (e) {
        console.warn('loadCandles error:', e);
    }
}

function switchTimeframe(tf) {
    currentTF = tf;
    document.querySelectorAll('.tf-btn').forEach(function(b) {
        b.classList.toggle('active', b.getAttribute('data-tf') === tf);
    });
    loadCandles(tf);
    // Reconnect candle WS for new timeframe
    if (candleWs && candleWs.readyState === WebSocket.OPEN) {
        candleWs.send(JSON.stringify({ action: 'subscribe', timeframe: tf }));
    }
}

// TF button clicks
document.querySelectorAll('.tf-btn').forEach(function(btn) {
    btn.addEventListener('click', function() {
        switchTimeframe(btn.getAttribute('data-tf'));
    });
});

// Overlay toggles
document.getElementById('toggle-fvg').addEventListener('click', function() {
    overlayFlags.fvg = !overlayFlags.fvg;
    this.classList.toggle('active', overlayFlags.fvg);
    updateChartOverlays();
});
document.getElementById('toggle-levels').addEventListener('click', function() {
    overlayFlags.levels = !overlayFlags.levels;
    this.classList.toggle('active', overlayFlags.levels);
    updateChartOverlays();
});
document.getElementById('toggle-pos').addEventListener('click', function() {
    overlayFlags.pos = !overlayFlags.pos;
    this.classList.toggle('active', overlayFlags.pos);
    updateChartOverlays();
});

// ─── Candle WebSocket ───
function connectCandleWs(tf) {
    if (candleWs) { try { candleWs.close(); } catch(e){} }
    candleWs = new WebSocket(WS_BASE + '/ws/candles');

    candleWs.onopen = function() {
        candleWs.send(JSON.stringify({ action: 'subscribe', timeframe: tf }));
    };

    candleWs.onmessage = function(e) {
        var msg = JSON.parse(e.data);
        if (msg.type === 'candle_update' && msg.data) {
            var d = msg.data;
            if (candleSeries) {
                candleSeries.update({ time: d.time, open: d.open, high: d.high, low: d.low, close: d.close });
            }
            if (volumeSeries) {
                volumeSeries.update({
                    time: d.time, value: d.volume,
                    color: d.close >= d.open ? '#00e5a030' : '#ff386030',
                });
            }
        }
    };

    candleWs.onclose = function() {
        setTimeout(function() { connectCandleWs(currentTF); }, 3000);
    };
}

// ─── Chart Overlays ───
function updateChartOverlays() {
    if (!candleSeries) return;
    clearOverlays();
    if (overlayFlags.levels) drawLevelOverlays();
    if (overlayFlags.fvg) drawFVGOverlays();
    if (overlayFlags.pos) drawPositionOverlays();
    drawSignalMarkers();
}

function clearOverlays() {
    levelPriceLines.forEach(function(l) {
        try { candleSeries.removePriceLine(l); } catch(e){}
    });
    levelPriceLines = [];
    positionPriceLines.forEach(function(l) {
        try { candleSeries.removePriceLine(l); } catch(e){}
    });
    positionPriceLines = [];
}

// Only draw the selected FVG (clicked from sidebar), not all of them
var selectedFvgIndex = -1;

function drawFVGOverlays() {
    // Only draw the selected FVG, not all — prevents chart clutter
    if (selectedFvgIndex < 0 || selectedFvgIndex >= cachedFvgs.length) return;
    var f = cachedFvgs[selectedFvgIndex];
    var color = f.direction === 'bullish' ? 'rgba(0,229,160,0.35)' : 'rgba(255,56,96,0.35)';
    var topLine = candleSeries.createPriceLine({
        price: f.top || 0, color: color, lineWidth: 2,
        lineStyle: LightweightCharts.LineStyle.Solid,
        axisLabelVisible: true,
        title: (f.direction || '').toUpperCase() + ' FVG top',
    });
    var botLine = candleSeries.createPriceLine({
        price: f.bottom || 0, color: color, lineWidth: 2,
        lineStyle: LightweightCharts.LineStyle.Solid,
        axisLabelVisible: true,
        title: (f.direction || '').toUpperCase() + ' FVG bottom',
    });
    levelPriceLines.push(topLine, botLine);
}

function selectFvg(index) {
    selectedFvgIndex = (selectedFvgIndex === index) ? -1 : index; // Toggle
    // Highlight in sidebar
    document.querySelectorAll('.fvg-item').forEach(function(el, i) {
        el.classList.toggle('selected', i === selectedFvgIndex);
    });
    updateChartOverlays();
}

function drawLevelOverlays() {
    // Only draw top 5 levels by weight to keep chart clean
    var sorted = cachedLevels.slice().sort(function(a, b) {
        return (b.weight || 0) - (a.weight || 0);
    });
    sorted.slice(0, 5).forEach(function(l) {
        var color = l.swept ? '#ffb80088' : '#5a5e7855';
        var line = candleSeries.createPriceLine({
            price: l.price || 0, color: color, lineWidth: 1,
            lineStyle: LightweightCharts.LineStyle.Dashed,
            title: '',
            axisLabelVisible: false,
        });
        levelPriceLines.push(line);
    });
}

function drawPositionOverlays() {
    var d = lastDashboardData;
    if (!d || !d.open_positions) return;
    var posKeys = Object.keys(d.open_positions);
    if (posKeys.length === 0) return;

    var p = d.open_positions[posKeys[0]];
    if (p.entry_price) {
        positionPriceLines.push(candleSeries.createPriceLine({
            price: p.entry_price, color: '#4a8eff', lineWidth: 2,
            lineStyle: LightweightCharts.LineStyle.Solid,
            title: 'Entry', axisLabelVisible: true,
        }));
    }
    if (p.stop_price) {
        positionPriceLines.push(candleSeries.createPriceLine({
            price: p.stop_price, color: '#ff3860', lineWidth: 1,
            lineStyle: LightweightCharts.LineStyle.Dashed,
            title: 'Stop', axisLabelVisible: true,
        }));
    }
    if (p.tp1_price) {
        positionPriceLines.push(candleSeries.createPriceLine({
            price: p.tp1_price, color: '#00e5a0', lineWidth: 1,
            lineStyle: LightweightCharts.LineStyle.Dashed,
            title: 'TP1', axisLabelVisible: true,
        }));
    }
    if (p.tp2_price) {
        positionPriceLines.push(candleSeries.createPriceLine({
            price: p.tp2_price, color: '#00e5a0', lineWidth: 1,
            lineStyle: LightweightCharts.LineStyle.Dashed,
            title: 'TP2', axisLabelVisible: true,
        }));
    }
}

// (loadFVGs and loadLevels are defined above with click handlers and caching built in)

// ─── Signal Markers on Chart ───
function drawSignalMarkers() {
    if (!candleSeries || !cachedSignals.length) return;

    var markers = cachedSignals.map(function(s) {
        var isLong = s.direction === 'long';
        var taken = s.taken;
        var outside = s.outside_window;
        var color;
        if (taken) color = isLong ? '#00e5a0' : '#ff3860';
        else if (outside) color = '#5a5e78';  // dim for outside-window
        else color = '#ffb800';  // amber for signal not taken
        var label = s.setup + ' ' + s.score;
        if (taken) label += ' FILLED';
        else if (outside) label += ' (off-hours)';
        else label += ' (signal)';
        return {
            time: s.time,
            position: isLong ? 'belowBar' : 'aboveBar',
            color: color,
            shape: isLong ? 'arrowUp' : 'arrowDown',
            text: label,
        };
    });

    // Sort by time (required by lightweight-charts)
    markers.sort(function(a, b) { return a.time - b.time; });
    candleSeries.setMarkers(markers);
}

async function loadSignals() {
    try {
        var resp = await fetch('/api/signals');
        var signals = await resp.json();
        if (Array.isArray(signals)) {
            cachedSignals = signals;
            drawSignalMarkers();
        }
    } catch(e) {}
}

// Also pull from dashboard push — show new signals in chat
var lastSignalCount = 0;
function syncSignalsFromDashboard(d) {
    if (d.signal_markers && Array.isArray(d.signal_markers)) {
        // Detect new signals and show thesis in chat
        if (d.signal_markers.length > lastSignalCount && lastSignalCount > 0) {
            var newSignals = d.signal_markers.slice(lastSignalCount);
            newSignals.forEach(function(s) {
                var icon = s.direction === 'long' ? '\u25b2' : '\u25bc';
                var label = s.taken ? 'TRADE' : 'SIGNAL';
                addMessage('karim', 'Karim',
                    icon + ' ' + label + ': ' + s.direction.toUpperCase() + ' ' + s.setup +
                    ' (score: ' + s.score + ')\n' +
                    (s.thesis || 'No thesis available.'));
            });
        }
        lastSignalCount = d.signal_markers.length;
        cachedSignals = d.signal_markers;
    }
}

// Store last dashboard data for overlay access
var lastDashboardData = null;

// ══════════════════════════════════════════════════
//   TRADE PANEL
// ══════════════════════════════════════════════════

function initTradePanel() {
    var levSlider = document.getElementById('trade-leverage');
    var levDisplay = document.getElementById('lev-display');
    if (levSlider && levDisplay) {
        levSlider.addEventListener('input', function() {
            levDisplay.textContent = levSlider.value + 'x';
            updateRiskPreview();
        });
    }

    // Risk preview on input change
    ['trade-size', 'trade-stop', 'trade-tp1'].forEach(function(id) {
        var el = document.getElementById(id);
        if (el) el.addEventListener('input', updateRiskPreview);
    });

    // Long button
    document.getElementById('btn-long').addEventListener('click', function() {
        executeTrade('long');
    });

    // Short button
    document.getElementById('btn-short').addEventListener('click', function() {
        executeTrade('short');
    });

    // Close button
    document.getElementById('btn-close').addEventListener('click', function() {
        closeTrade();
    });
}

function updateRiskPreview() {
    var size = parseFloat(document.getElementById('trade-size').value) || 0;
    var stop = parseFloat(document.getElementById('trade-stop').value) || 0;
    var price = lastDashboardData ? (lastDashboardData.current_prices || {}).BTCUSDT || 0 : 0;
    var el = document.getElementById('rp-amount');
    if (!el) return;

    if (size > 0 && stop > 0 && price > 0) {
        var riskPerCoin = Math.abs(price - stop);
        var riskUsd = riskPerCoin * size;
        var tp1 = parseFloat(document.getElementById('trade-tp1').value) || 0;
        var rr = tp1 > 0 ? (Math.abs(tp1 - price) / riskPerCoin).toFixed(1) : '--';
        el.textContent = '$' + riskUsd.toFixed(2) + ' risk | ' + rr + 'R';
        el.style.color = riskUsd > 50 ? '#ff3860' : '#c5c9d6';
    } else {
        el.textContent = 'Enter size & stop to calculate';
        el.style.color = '#5a5e78';
    }
}

async function executeTrade(direction) {
    var size = parseFloat(document.getElementById('trade-size').value) || 0;
    var stop = parseFloat(document.getElementById('trade-stop').value) || 0;
    var tp1 = parseFloat(document.getElementById('trade-tp1').value) || 0;
    var tp2 = parseFloat(document.getElementById('trade-tp2').value) || 0;
    var lev = parseInt(document.getElementById('trade-leverage').value) || 5;

    if (size <= 0) { addMessage('system', 'System', 'Enter a position size.'); return; }
    if (stop <= 0) { addMessage('system', 'System', 'Enter a stop price.'); return; }

    addMessage('you', 'You', direction.toUpperCase() + ' ' + size + ' BTC | Stop: ' + stop +
               (tp1 ? ' | TP1: ' + tp1 : '') + (tp2 ? ' | TP2: ' + tp2 : '') + ' | ' + lev + 'x');

    try {
        var resp = await fetch('/api/trade/' + direction, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                size_coins: size, stop_price: stop,
                tp1_price: tp1, tp2_price: tp2, leverage: lev,
            }),
        });
        var result = await resp.json();

        if (result.error) {
            addMessage('system', 'System', result.message || result.error);
        } else if (result.confirm_required) {
            addMessage('karim', 'Karim', 'LIVE MODE — confirm: ' + result.summary +
                       '\nSend /confirm ' + result.token + ' within 30s.');
        } else if (result.status === 'filled') {
            addMessage('karim', 'Karim',
                       'Filled: ' + result.direction.toUpperCase() + ' ' + result.size + ' BTC @ $' +
                       Number(result.fill_price).toLocaleString('en-US', {minimumFractionDigits:2}) +
                       '\nStop: $' + result.stop + (result.tp1 ? ' | TP1: $' + result.tp1 : ''));
        }
    } catch (e) {
        addMessage('system', 'System', 'Trade error: ' + e.message);
    }
}

async function closeTrade() {
    try {
        var resp = await fetch('/api/trade/close', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ticker: 'BTCUSDT', pct: 1.0 }),
        });
        var result = await resp.json();
        if (result.error) {
            addMessage('system', 'System', result.message || result.error);
        } else {
            addMessage('karim', 'Karim', 'Position closed @ $' +
                       Number(result.fill_price || 0).toLocaleString('en-US', {minimumFractionDigits:2}));
        }
    } catch (e) {
        addMessage('system', 'System', 'Close error: ' + e.message);
    }
}

// Update trade panel mode badge
function updateTradePanel(d) {
    var badge = document.getElementById('trade-mode-badge');
    var disabledMsg = document.getElementById('trade-disabled-msg');
    var btns = document.querySelectorAll('.trade-btn');
    var inputs = document.querySelectorAll('.trade-inputs input');

    if (badge) {
        var mode = (d.mode || 'signal_only').toUpperCase().replace(/_/g, ' ');
        badge.textContent = mode;
        badge.className = 'mode-badge-sm';
        if (d.mode === 'paper') badge.classList.add('paper');
        else if (d.mode === 'live_small' || d.mode === 'live_full') badge.classList.add('live');
    }

    var disabled = d.mode === 'signal_only';
    btns.forEach(function(b) { b.disabled = disabled; b.style.opacity = disabled ? '0.3' : '1'; });
    inputs.forEach(function(i) { i.disabled = disabled; });
    if (disabledMsg) disabledMsg.classList.toggle('hidden', !disabled);
}

// Hook into dashboard updates
// (updateTradePanel and syncSignalsFromDashboard hooked inline in updateDashboard)

// ─── Init ───
connectChat();
connectDashboard();
loadTradeLog();
loadFVGs();
loadLevels();
setInterval(loadTradeLog, 10000);
setInterval(loadFVGs, 5000);
setInterval(loadLevels, 5000);
loadSignals();
setInterval(loadSignals, 10000);

// Init chart + trade panel after DOM ready
setTimeout(function() {
    initChart();
    initTradePanel();
    chatInput.focus();
}, 300);

// ─── Theme Switcher ───
var currentTheme = localStorage.getItem('karim-theme') || 'modern';
var themeBtn = document.getElementById('theme-toggle');

function toggleTheme() {
    currentTheme = currentTheme === 'modern' ? 'terminal' : 'modern';
    localStorage.setItem('karim-theme', currentTheme);
    applyTheme(currentTheme);
}

function applyTheme(theme) {
    var link = document.getElementById('theme-css');
    if (!link) {
        link = document.createElement('link');
        link.id = 'theme-css';
        link.rel = 'stylesheet';
        document.head.appendChild(link);
    }
    if (theme === 'terminal') {
        link.href = '/static/theme-terminal.css';
        if (themeBtn) themeBtn.textContent = 'Modern';
    } else {
        link.href = '/static/style.css';
        if (themeBtn) themeBtn.textContent = 'Terminal';
    }
}

// Apply saved theme on load
if (currentTheme === 'terminal') {
    applyTheme('terminal');
}
