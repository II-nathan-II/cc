"""Stratégie : suivi de tendance avec entrée sur repli (trend pullback).

Logique (calculée sur bougies CLÔTURÉES, exécutée à l'ouverture suivante) :
  1. Tendance : EMA50 > EMA200 et clôture > EMA200 (long), inverse pour le short.
  2. Force : ADX > seuil, pour éviter les marchés sans direction.
  3. Déclencheur : le RSI repasse au-dessus de 40 (long) / en dessous de 60 (short),
     c'est-à-dire la fin d'un repli dans le sens de la tendance.
  4. Séance : uniquement entre 7 h et 20 h UTC (Londres + New York).
  5. Stop = 1,5 x ATR, objectif = 3 x ATR (ratio gain/risque de 2).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import StrategyConfig
from .indicators import adx, atr, ema, rsi

LONG, FLAT, SHORT = 1, 0, -1


@dataclass
class Signal:
    time: pd.Timestamp
    direction: int          # LONG / SHORT
    ref_price: float        # clôture de la bougie signal
    stop_distance: float    # en dollars par once
    tp_distance: float
    reason: str


class TrendPullbackStrategy:
    def __init__(self, cfg: StrategyConfig):
        self.cfg = cfg

    @property
    def warmup(self) -> int:
        return max(self.cfg.ema_slow, self.cfg.adx_period * 3, self.cfg.atr_period) + 5

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        c = self.cfg
        out = df.copy()
        out["ema_fast"] = ema(out["close"], c.ema_fast)
        out["ema_slow"] = ema(out["close"], c.ema_slow)
        out["rsi"] = rsi(out["close"], c.rsi_period)
        out["adx"] = adx(out, c.adx_period)
        out["atr"] = atr(out, c.atr_period)

        trend_up = (out["ema_fast"] > out["ema_slow"]) & (out["close"] > out["ema_slow"])
        trend_dn = (out["ema_fast"] < out["ema_slow"]) & (out["close"] < out["ema_slow"])
        strong = out["adx"] > c.adx_min
        prev_rsi = out["rsi"].shift(1)
        long_trig = (prev_rsi < c.rsi_long_trigger) & (out["rsi"] >= c.rsi_long_trigger)
        short_trig = (prev_rsi > c.rsi_short_trigger) & (out["rsi"] <= c.rsi_short_trigger)
        hours = out.index.hour
        in_session = (hours >= c.session_start_utc) & (hours < c.session_end_utc)

        sig = np.where(trend_up & strong & long_trig & in_session, LONG, FLAT)
        if c.allow_short:
            sig = np.where(trend_dn & strong & short_trig & in_session, SHORT, sig)
        out["signal"] = sig
        out["trend"] = np.where(trend_up, LONG, np.where(trend_dn, SHORT, FLAT))
        return out

    def signal_at(self, ind: pd.DataFrame, i: int) -> Signal | None:
        row = ind.iloc[i]
        if row["signal"] == FLAT or not np.isfinite(row["atr"]) or row["atr"] <= 0:
            return None
        direction = int(row["signal"])
        return Signal(
            time=ind.index[i],
            direction=direction,
            ref_price=float(row["close"]),
            stop_distance=float(row["atr"] * self.cfg.sl_atr_mult),
            tp_distance=float(row["atr"] * self.cfg.tp_atr_mult),
            reason=f"{'LONG' if direction == LONG else 'SHORT'} RSI={row['rsi']:.1f} ADX={row['adx']:.1f}",
        )

    def latest_signal(self, df: pd.DataFrame) -> tuple[Signal | None, pd.DataFrame]:
        ind = self.compute(df)
        return self.signal_at(ind, len(ind) - 1), ind
