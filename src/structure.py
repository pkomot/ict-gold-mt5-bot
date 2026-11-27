from typing import Optional, Tuple
import numpy as np
import pandas as pd


def classify_htf_bias(h4_df: pd.DataFrame, d1_df: pd.DataFrame) -> str:
    """Determines H4 & D1 directional alignment using EMA-20/50 stack."""
    biases = []
    for df in (h4_df, d1_df):
        ema_fast = df["close"].ewm(span=20).mean().iloc[-1]
        ema_slow = df["close"].ewm(span=50).mean().iloc[-1]
        last_close = df["close"].iloc[-1]
        if last_close < ema_fast < ema_slow:
            biases.append("BEARISH")
        elif last_close > ema_fast > ema_slow:
            biases.append("BULLISH")
        else:
            biases.append("NEUTRAL")

    if biases == ["BEARISH", "BEARISH"]:
        return "BEARISH"
    if biases == ["BULLISH", "BULLISH"]:
        return "BULLISH"
    return "MIXED"


def find_swings(df: pd.DataFrame, lookback: int = 2) -> Tuple[pd.Series, pd.Series]:
    """Identifies confirmed swing highs and swing lows on closed candles."""
    swing_highs = pd.Series(np.nan, index=df.index)
    swing_lows = pd.Series(np.nan, index=df.index)

    for i in range(lookback, len(df) - lookback):
        window_high = df["high"].iloc[i - lookback : i + lookback + 1]
        window_low = df["low"].iloc[i - lookback : i + lookback + 1]
        if df["high"].iloc[i] == window_high.max():
            swing_highs.iloc[i] = df["high"].iloc[i]
        if df["low"].iloc[i] == window_low.min():
            swing_lows.iloc[i] = df["low"].iloc[i]

    return swing_highs, swing_lows


def detect_bullish_fvg(closed_df: pd.DataFrame, search_bars: int = 6) -> Optional[Tuple[float, float]]:
    """Detects the most recent bullish Fair Value Gap (candle[i-2].high < candle[i].low)."""
    start_idx = max(2, len(closed_df) - search_bars)
    for i in range(len(closed_df) - 1, start_idx - 1, -1):
        c1_high = float(closed_df["high"].iloc[i - 2])
        c3_low = float(closed_df["low"].iloc[i])
        if c3_low > c1_high:
            return (c1_high, c3_low)
    return None


def detect_bearish_fvg(closed_df: pd.DataFrame, search_bars: int = 6) -> Optional[Tuple[float, float]]:
    """Detects the most recent bearish Fair Value Gap (candle[i-2].low > candle[i].high)."""
    start_idx = max(2, len(closed_df) - search_bars)
    for i in range(len(closed_df) - 1, start_idx - 1, -1):
        c1_low = float(closed_df["low"].iloc[i - 2])
        c3_high = float(closed_df["high"].iloc[i])
        if c1_low > c3_high:
            return (c3_high, c1_low)
    return None
