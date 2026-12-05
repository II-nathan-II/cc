"""Décisions de trading, partagées par le backtest et le mode temps réel.

Une seule fonction décide : le backtest teste donc exactement le code qui tourne en direct.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .brokers.base import Position
from .config import BotConfig
from .risk import RiskManager, position_size
from .strategy import FLAT, Signal, TrendPullbackStrategy


@dataclass
class Action:
    kind: str                       # "open" | "close" | "modify_sl" | "skip"
    position_id: str | None = None
    signal: Signal | None = None
    lots: float = 0.0
    new_sl: float = 0.0
    reason: str = ""


def decide(ind: pd.DataFrame, i: int, positions: list[Position], equity: float,
           strategy: TrendPullbackStrategy, risk: RiskManager, cfg: BotConfig) -> list[Action]:
    """Décisions prises à la clôture de la bougie i, à exécuter au prix suivant."""
    row = ind.iloc[i]
    close = float(row["close"])
    actions: list[Action] = []
    remaining = list(positions)

    for pos in positions:
        # 1. Sortie si la tendance s'est retournée contre la position
        if row["trend"] != FLAT and row["trend"] == -pos.direction:
            actions.append(Action("close", pos.id, reason="retournement de tendance"))
            remaining.remove(pos)
            continue
        # 2. Stop ramené au point mort une fois le gain de +X R atteint
        be = cfg.strategy.breakeven_at_r
        if be > 0 and pos.initial_risk > 0:
            gained = pos.direction * (close - pos.entry)
            not_yet = (pos.sl < pos.entry) if pos.direction == 1 else (pos.sl > pos.entry)
            if not_yet and gained >= be * pos.initial_risk:
                actions.append(Action("modify_sl", pos.id, new_sl=pos.entry, reason="point mort"))

    signal = strategy.signal_at(ind, i)
    if signal is None:
        return actions
    if any(p.direction == signal.direction for p in remaining):
        return actions
    ok, why = risk.can_open(equity, len(remaining))
    if not ok:
        actions.append(Action("skip", signal=signal, reason=why))
        return actions
    lots = position_size(equity, signal.stop_distance, cfg.risk)
    if lots <= 0:
        actions.append(Action("skip", signal=signal, reason="taille de position nulle (stop trop large)"))
        return actions
    actions.append(Action("open", signal=signal, lots=lots, reason=signal.reason))
    return actions


def stops_for(direction: int, fill_ref: float, signal: Signal) -> tuple[float, float]:
    """Stop et objectif placés à partir du prix d'exécution réel."""
    sl = fill_ref - direction * signal.stop_distance
    tp = fill_ref + direction * signal.tp_distance
    return round(sl, 2), round(tp, 2)
