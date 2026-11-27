from datetime import datetime
import pandas as pd
import pytz

from src.news_filter import get_active_killzone, is_news_blackout
from src.risk import compute_lots_from_tick_specs, validate_trade_setup
from src.structure import detect_bearish_fvg, detect_bullish_fvg


def test_killzone_window():
    tz = pytz.timezone("Africa/Nairobi")
    killzones = [
        {"name": "London", "start": "10:00", "end": "13:00"},
        {"name": "NewYork", "start": "15:00", "end": "18:00"},
    ]
    assert get_active_killzone(tz.localize(datetime(2026, 11, 26, 10, 5)), killzones) == "London"
    assert get_active_killzone(tz.localize(datetime(2026, 11, 26, 14, 15)), killzones) is None
    assert get_active_killzone(tz.localize(datetime(2026, 11, 26, 16, 50)), killzones) == "NewYork"


def test_news_blackout():
    tz = pytz.timezone("Africa/Nairobi")
    news = [tz.localize(datetime(2026, 11, 26, 16, 30))]

    blocked, _ = is_news_blackout(tz.localize(datetime(2026, 11, 26, 16, 20)), news, 15)
    assert blocked is True

    clear, _ = is_news_blackout(tz.localize(datetime(2026, 11, 26, 16, 50)), news, 15)
    assert clear is False


def test_lot_sizing_and_2r_guardrail():
    # $500 risk, 25 points SL, $1 per 1.0 point per 0.01 lot ($100 per lot per point)
    lots = compute_lots_from_tick_specs(
        risk_dollars=500.0,
        sl_distance=25.0,
        tick_size=0.01,
        tick_value=1.0,
        volume_min=0.01,
        volume_max=50.0,
        volume_step=0.01,
    )
    assert lots == 0.20

    # Valid 2.0R setup (Entry 3555, SL 3580, TP 3505)
    valid = validate_trade_setup("SELL", 3555.0, 3580.0, 3505.0, min_rr=2.0, lots=lots, reason="Test")
    assert valid is not None
    assert valid.rr == 2.0

    # Rejected <2.0R setup (Entry 3528, SL 3550, TP 3505 -> RR ~1.05)
    invalid = validate_trade_setup("SELL", 3528.0, 3550.0, 3505.0, min_rr=2.0, lots=lots, reason="Late")
    assert invalid is None


def test_fvg_detection():
    bull_df = pd.DataFrame({
        "high": [3510.0, 3522.0, 3530.0],
        "low": [3502.0, 3508.0, 3515.0],
    })
    assert detect_bullish_fvg(bull_df) == (3510.0, 3515.0)

    bear_df = pd.DataFrame({
        "high": [3560.0, 3552.0, 3542.0],
        "low": [3550.0, 3540.0, 3532.0],
    })
    assert detect_bearish_fvg(bear_df) == (3542.0, 3550.0)
