# ICT Gold (XAU/USD) MT5 Execution Bot

An automated MetaTrader 5 trading bot written in Python that enforces **ICT / Smart Money Concepts** (Liquidity Sweeps, M5 Change of Character, Fair Value Gaps, Premium/Discount Zones, and Session Killzones) alongside strict risk management and economic news blackouts.

## Features

- **Session Killzones (`Africa/Nairobi` / EAT):** Only evaluates and executes setups during the **London (`10:00–13:00 EAT`)** and **New York (`15:00–18:00 EAT`)** killzones.
- **High-Impact USD News Blackout:** Automatically fetches weekly high-impact USD releases (e.g., PCE, GDP, NFP, CPI) and enforces a **±15-minute flat window** around each release, with manual override support.
- **Higher-Timeframe (HTF) & Dealing Range Alignment:** Checks `H4` and `D1` trend alignment and enforces **Premium** entries for shorts and **Discount** entries for longs.
- **Two-Scenario Execution Engine:**
  - **Scenario A (Sweep + Bullish CHoCH Buy):** Requires a confirmed sweep below Sell-Side Liquidity (`SSL`) *and* an M5 bullish CHoCH before entering at the resulting M5 bullish Fair Value Gap (FVG).
  - **Scenario B (Premium + Bearish CHoCH Sell):** Requires price to retrace into the designated premium sell zone *and* print an M5 bearish CHoCH before entering at the bearish FVG / pullback.
- **Strict 2R Minimum & Position Sizing:** Dynamically calculates exact lot sizes for `0.5%` equity risk and automatically rejects any setup below a `2.0` Risk-to-Reward ratio.
- **Safe Dry-Run Mode:** Enabled by default (`dry_run: true`) so you can verify signals and order payloads on a demo terminal before live execution.

## Repository Structure

```text
ict-gold-mt5-bot/
├── config/
│   └── strategy.json          # Session levels, killzones, risk limits, and news overrides
├── src/
│   ├── __init__.py
│   ├── config_loader.py       # Loads strategy parameters and environment variables
│   ├── news_filter.py         # Killzone clock & Forex Factory USD news blackout filter
│   ├── structure.py           # HTF bias, swing fractals, and M5 Fair Value Gap detection
│   ├── risk.py                # Dynamic lot sizing and minimum 2R trade validation
│   └── bot.py                 # Main MetaTrader 5 execution loop and scenario state machine
├── tests/
│   └── test_strategy.py       # Unit tests for 2R filtering, FVG detection, and killzones
├── .env.example               # Template for optional MT5 login credentials
├── .gitignore                 # Excludes secrets, virtual environments, and trade logs
├── requirements.txt           # Python dependencies
└── README.md                  # Setup and usage documentation
```

## Quick Start

### 1. Prerequisites
- **Windows OS** with the **MetaTrader 5 Desktop Terminal** installed and logged into your broker account (the official `MetaTrader5` Python API communicates via IPC with the local desktop terminal rather than `web.metatrader.app`).
- **Python 3.10+**
- Enable **Algo Trading** in MT5 (`Tools -> Options -> Expert Advisors -> Allow algorithmic trading`).

### 2. Installation

```bash
git clone https://github.com/<your-username>/ict-gold-mt5-bot.git
cd ict-gold-mt5-bot
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configuration
1. Copy `.env.example` to `.env` if you want the bot to initialize MT5 with explicit credentials (otherwise it attaches to your already-open MT5 terminal session).
2. Edit `config/strategy.json` before each session to update:
   - `symbol` (e.g., `XAUUSD`, `XAUUSDm`, or `GOLD`)
   - `sell_side_liquidity`, `range_high`, `range_low`, and `sell_zone`
   - `manual_news_eat` for holiday-shifted or custom releases

### 4. Running the Bot

```bash
python -m src.bot
```

Leave `"dry_run": true` in `config/strategy.json` during initial testing to inspect logs in `logs/bot.log` without placing live orders.

## Running Tests

```bash
pytest
```

## Disclaimer
This software is provided for educational and research purposes only. Algorithmic trading carries substantial financial risk. Always validate strategies in dry-run and demo environments before risking live capital.
