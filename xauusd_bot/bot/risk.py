"""Gestion du risque : taille de position, perte journalière max, coupe-circuit."""
from __future__ import annotations

import math

import pandas as pd

from .config import RiskConfig


def position_size(equity: float, stop_distance: float, cfg: RiskConfig) -> float:
    """Lots tels que toucher le stop coûte `risk_per_trade` du capital.

    perte au stop = lots x contract_size x stop_distance
    """
    if equity <= 0 or stop_distance <= 0:
        return 0.0
    risk_amount = equity * cfg.risk_per_trade
    raw = risk_amount / (stop_distance * cfg.contract_size)
    lots = math.floor(raw / cfg.lot_step + 1e-9) * cfg.lot_step
    lots = min(lots, cfg.max_lot)
    if lots < cfg.min_lot:
        return 0.0  # stop trop large pour le capital : on ne force pas une taille minimale
    return round(lots, 8)


class RiskManager:
    def __init__(self, cfg: RiskConfig, initial_equity: float):
        self.cfg = cfg
        self.peak_equity = initial_equity
        self.day: pd.Timestamp | None = None
        self.day_start_equity = initial_equity
        self.halted = False
        self.halt_reason = ""

    def update(self, now: pd.Timestamp, equity: float) -> None:
        day = now.normalize()
        if self.day is None or day != self.day:
            self.day = day
            self.day_start_equity = equity
        self.peak_equity = max(self.peak_equity, equity)
        drawdown = 1 - equity / self.peak_equity
        if drawdown >= self.cfg.max_drawdown and not self.halted:
            self.halted = True
            self.halt_reason = f"drawdown max atteint ({drawdown:.1%})"

    def can_open(self, equity: float, open_positions: int) -> tuple[bool, str]:
        if self.halted:
            return False, f"coupe-circuit : {self.halt_reason}"
        if open_positions >= self.cfg.max_open_positions:
            return False, "nombre max de positions atteint"
        daily = equity / self.day_start_equity - 1
        if daily <= -self.cfg.max_daily_loss:
            return False, f"perte journalière max atteinte ({daily:.1%})"
        return True, ""
