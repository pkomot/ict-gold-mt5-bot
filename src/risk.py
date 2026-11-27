import logging
from dataclasses import dataclass
from typing import Optional
import numpy as np


@dataclass
class TradeSetup:
    direction: str          # "BUY" or "SELL"
    entry: float
    stop_loss: float
    take_profit: float
    rr: float
    lots: float
    reason: str


def compute_lots_from_tick_specs(
    risk_dollars: float,
    sl_distance: float,
    tick_size: float,
    tick_value: float,
    volume_min: float,
    volume_max: float,
    volume_step: float,
) -> float:
    """Computes normalized lot size for an exact dollar risk and stop-loss distance."""
    if sl_distance <= 0 or tick_size <= 0 or tick_value <= 0:
        return 0.0

    dollars_per_point_per_lot = tick_value / tick_size
    raw_lots = risk_dollars / (sl_distance * dollars_per_point_per_lot)
    stepped_lots = np.floor(raw_lots / volume_step) * volume_step
    clamped_lots = max(volume_min, min(volume_max, stepped_lots))
    return round(float(clamped_lots), 2)


def validate_trade_setup(
    direction: str,
    entry: float,
    stop_loss: float,
    take_profit: float,
    min_rr: float,
    lots: float,
    reason: str,
) -> Optional[TradeSetup]:
    """Validates directional geometry and enforces minimum Risk-to-Reward ratio."""
    if direction == "BUY":
        risk = entry - stop_loss
        reward = take_profit - entry
    elif direction == "SELL":
        risk = stop_loss - entry
        reward = entry - take_profit
    else:
        return None

    if risk <= 0 or reward <= 0:
        return None

    rr = reward / risk
    if rr < min_rr:
        logging.info(
            f"SKIPPED {direction}: RR={rr:.2f} < {min_rr:.2f} "
            f"(Entry={entry:.2f}, SL={stop_loss:.2f}, TP={take_profit:.2f})"
        )
        return None

    if lots <= 0:
        logging.warning("SKIPPED setup: calculated lot size <= 0.")
        return None

    return TradeSetup(
        direction=direction,
        entry=round(entry, 2),
        stop_loss=round(stop_loss, 2),
        take_profit=round(take_profit, 2),
        rr=round(rr, 2),
        lots=lots,
        reason=reason,
    )
