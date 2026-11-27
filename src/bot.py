import logging
import os
import time
from datetime import datetime
from typing import Any, Dict, Optional

import MetaTrader5 as mt5
import pandas as pd
import pytz

from src.config_loader import load_config
from src.news_filter import fetch_high_impact_usd_news, get_active_killzone, is_news_blackout
from src.risk import TradeSetup, compute_lots_from_tick_specs, validate_trade_setup
from src.structure import classify_htf_bias, detect_bearish_fvg, detect_bullish_fvg, find_swings


def setup_logging() -> None:
    os.makedirs("logs", exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler("logs/bot.log", encoding="utf-8"),
        ],
    )


def initialize_mt5(cfg: Dict[str, Any]) -> None:
    creds = cfg.get("mt5_credentials", {})
    init_kwargs: Dict[str, Any] = {}
    if creds.get("path"):
        init_kwargs["path"] = creds["path"]
    if creds.get("login"):
        init_kwargs["login"] = creds["login"]
    if creds.get("password"):
        init_kwargs["password"] = creds["password"]
    if creds.get("server"):
        init_kwargs["server"] = creds["server"]

    if not mt5.initialize(**init_kwargs):
        raise RuntimeError(f"MT5 initialize() failed: {mt5.last_error()}")

    symbol = cfg["symbol"]
    if not mt5.symbol_select(symbol, True):
        raise RuntimeError(f"Failed to select symbol {symbol}: {mt5.last_error()}")


def get_bars(symbol: str, timeframe: int, tz: pytz.BaseTzInfo, count: int = 120) -> pd.DataFrame:
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None or len(rates) == 0:
        raise RuntimeError(f"Failed to fetch rates for {symbol} tf={timeframe}: {mt5.last_error()}")
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True).dt.tz_convert(tz)
    return df


def build_sized_setup(
    cfg: Dict[str, Any],
    direction: str,
    entry: float,
    stop_loss: float,
    take_profit: float,
    reason: str,
) -> Optional[TradeSetup]:
    acct = mt5.account_info()
    sym_info = mt5.symbol_info(cfg["symbol"])
    if acct is None or sym_info is None:
        return None

    risk_dollars = acct.balance * cfg["risk_percent"]
    sl_distance = abs(entry - stop_loss)
    lots = compute_lots_from_tick_specs(
        risk_dollars=risk_dollars,
        sl_distance=sl_distance,
        tick_size=sym_info.trade_tick_size,
        tick_value=sym_info.trade_tick_value,
        volume_min=sym_info.volume_min,
        volume_max=sym_info.volume_max,
        volume_step=sym_info.volume_step,
    )
    return validate_trade_setup(
        direction=direction,
        entry=entry,
        stop_loss=stop_loss,
        take_profit=take_profit,
        min_rr=cfg["min_rr"],
        lots=lots,
        reason=reason,
    )


def evaluate_scenarios(cfg: Dict[str, Any], tz: pytz.BaseTzInfo) -> Optional[TradeSetup]:
    symbol = cfg["symbol"]
    levels = cfg["levels"]

    m5 = get_bars(symbol, mt5.TIMEFRAME_M5, tz, 80)
    h4 = get_bars(symbol, mt5.TIMEFRAME_H4, tz, 60)
    d1 = get_bars(symbol, mt5.TIMEFRAME_D1, tz, 60)

    closed = m5.iloc[:-1]  # Evaluate confirmed closed M5 candles only
    last_close = float(closed["close"].iloc[-1])
    recent_low = float(closed["low"].tail(12).min())
    recent_high = float(closed["high"].tail(12).max())

    htf_bias = classify_htf_bias(h4, d1)
    swing_highs, swing_lows = find_swings(closed, lookback=2)
    valid_sh = swing_highs.dropna()
    valid_sl = swing_lows.dropna()

    if valid_sh.empty or valid_sl.empty:
        return None

    last_lower_high = float(valid_sh.iloc[-1])
    last_higher_low = float(valid_sl.iloc[-1])

    midpoint = (levels["range_high"] + levels["range_low"]) / 2.0
    ssl = levels["sell_side_liquidity"]

    # Macro range high invalidation for bearish bias
    if recent_high > levels["range_high"]:
        logging.info(f"Bearish setup invalidated: price broke above range high {levels['range_high']}.")
        return None

    # Scenario B: With-trend Sell from Premium Zone + M5 Bearish CHoCH
    tapped_sell_zone = (recent_high >= levels["sell_zone_low"]) and (recent_high > midpoint)
    bearish_choch = last_close < last_higher_low

    if tapped_sell_zone and bearish_choch and htf_bias in ("BEARISH", "MIXED"):
        fvg = detect_bearish_fvg(closed)
        entry = fvg[0] if fvg else last_close
        stop_loss = max(recent_high, levels["range_high"]) + levels["sl_buffer"]
        return build_sized_setup(
            cfg=cfg,
            direction="SELL",
            entry=entry,
            stop_loss=stop_loss,
            take_profit=levels["sell_target"],
            reason=f"Scenario B: Premium tap ({recent_high:.2f}) + M5 Bearish CHoCH (< {last_higher_low:.2f})",
        )

    # Scenario A: Reversal Buy ONLY after Sell-Side Liquidity Sweep + M5 Bullish CHoCH
    swept_ssl = recent_low < ssl
    bullish_choch = last_close > last_lower_high

    if bullish_choch and not swept_ssl:
        logging.info(
            f"Bullish CHoCH above {last_lower_high:.2f} detected, but {ssl:.2f} SSL NOT swept "
            f"(recent low={recent_low:.2f}). Holding flat per rules."
        )
        return None

    if swept_ssl and bullish_choch:
        fvg = detect_bullish_fvg(closed)
        entry = fvg[1] if fvg else last_close
        stop_loss = recent_low - levels["sl_buffer"]
        return build_sized_setup(
            cfg=cfg,
            direction="BUY",
            entry=entry,
            stop_loss=stop_loss,
            take_profit=levels["buy_target"],
            reason=f"Scenario A: SSL Sweep ({recent_low:.2f} < {ssl:.2f}) + M5 Bullish CHoCH (> {last_lower_high:.2f})",
        )

    return None


def place_order(cfg: Dict[str, Any], setup: TradeSetup) -> None:
    symbol = cfg["symbol"]
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        logging.error("No tick data available.")
        return

    if setup.direction == "BUY":
        if setup.entry < tick.ask:
            order_type = mt5.ORDER_TYPE_BUY_LIMIT
            action = mt5.TRADE_ACTION_PENDING
            price = setup.entry
        else:
            order_type = mt5.ORDER_TYPE_BUY
            action = mt5.TRADE_ACTION_DEAL
            price = tick.ask
    else:
        if setup.entry > tick.bid:
            order_type = mt5.ORDER_TYPE_SELL_LIMIT
            action = mt5.TRADE_ACTION_PENDING
            price = setup.entry
        else:
            order_type = mt5.ORDER_TYPE_SELL
            action = mt5.TRADE_ACTION_DEAL
            price = tick.bid

    request = {
        "action": action,
        "symbol": symbol,
        "volume": setup.lots,
        "type": order_type,
        "price": price,
        "sl": setup.stop_loss,
        "tp": setup.take_profit,
        "deviation": 20,
        "magic": cfg["magic_number"],
        "comment": setup.reason[:31],
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }

    if cfg.get("dry_run", True):
        logging.info(f"[DRY RUN] Order payload prepared: {request}")
        return

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        logging.error(f"Order failed: retcode={result.retcode}, comment={result.comment}")
    else:
        logging.info(f"ORDER EXECUTED: Ticket={result.order} | {setup}")


def run() -> None:
    setup_logging()
    cfg = load_config()
    tz = pytz.timezone(cfg.get("timezone", "Africa/Nairobi"))

    initialize_mt5(cfg)
    news_times = fetch_high_impact_usd_news(cfg["news"], tz)
    logging.info(
        f"Bot initialized on {cfg['symbol']} | Dry Run={cfg['dry_run']} | "
        f"Loaded {len(news_times)} high-impact USD news events."
    )

    try:
        while True:
            current_dt = datetime.now(tz)
            kz = get_active_killzone(current_dt, cfg["killzones"])

            if not kz:
                time.sleep(30)
                continue

            blackout, news_msg = is_news_blackout(
                current_dt, news_times, cfg["news"]["buffer_minutes"]
            )
            if blackout:
                logging.info(f"[{kz}] NEWS BLACKOUT: {news_msg}. Staying flat.")
                time.sleep(30)
                continue

            symbol = cfg["symbol"]
            magic = cfg["magic_number"]
            positions = mt5.positions_get(symbol=symbol) or []
            orders = mt5.orders_get(symbol=symbol) or []
            bot_active = any(p.magic == magic for p in positions) or any(
                o.magic == magic for o in orders
            )

            if bot_active:
                logging.info(f"[{kz}] Active position or pending order exists. Monitoring...")
                time.sleep(cfg["poll_seconds"])
                continue

            setup = evaluate_scenarios(cfg, tz)
            if setup:
                logging.info(f"[{kz}] TRIGGER FIRED: {setup}")
                place_order(cfg, setup)

            time.sleep(cfg["poll_seconds"])

    except KeyboardInterrupt:
        logging.info("Shutting down bot cleanly...")
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    run()
