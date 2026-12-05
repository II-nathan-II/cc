"""Broker simulé : spread, commission, slippage, stops et objectifs intrabougie.

Hypothèses prudentes :
- les prix OHLC sont des prix moyens ; on paie un demi-spread + slippage à chaque passage d'ordre ;
- si le stop ET l'objectif sont touchés dans la même bougie, on suppose que le STOP l'a été d'abord ;
- en cas de gap au-delà du stop, l'exécution se fait à l'ouverture (pire que le stop).
"""
from __future__ import annotations

import itertools
import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from ..config import CostConfig, RiskConfig
from .base import Broker, Position, Trade


class PaperBroker(Broker):
    def __init__(self, initial_equity: float, costs: CostConfig, risk: RiskConfig):
        self.balance = initial_equity
        self.costs = costs
        self.contract_size = risk.contract_size
        self._positions: dict[str, Position] = {}
        self.trades: list[Trade] = []
        self._ids = itertools.count(1)

    # ---------- état ----------
    def equity(self, mark_price: float | None = None) -> float:
        eq = self.balance
        if mark_price is not None:
            for p in self._positions.values():
                eq += p.direction * (mark_price - p.entry) * p.lots * self.contract_size
        return eq

    def positions(self) -> list[Position]:
        return list(self._positions.values())

    # ---------- ordres ----------
    def _fill(self, direction: int, mid: float) -> float:
        return mid + direction * (self.costs.spread / 2 + self.costs.slippage)

    def market_order(self, direction, lots, price, sl, tp, time):
        if lots <= 0:
            return None
        entry = self._fill(direction, price)
        risk = abs(entry - sl)
        commission = self.costs.commission_per_lot * lots
        pos = Position(str(next(self._ids)), direction, lots, entry, sl, tp, time, risk, commission)
        self._positions[pos.id] = pos
        return pos

    def modify_sl(self, position_id, new_sl):
        if position_id in self._positions:
            self._positions[position_id].sl = new_sl

    def close(self, position_id, price, time, reason, already_filled=False):
        pos = self._positions.pop(position_id, None)
        if pos is None:
            return None
        exit_price = price if already_filled else self._fill(-pos.direction, price)
        pnl = pos.direction * (exit_price - pos.entry) * pos.lots * self.contract_size - pos.commission
        risk_cash = pos.initial_risk * pos.lots * self.contract_size
        trade = Trade(pos.id, pos.direction, pos.lots, pos.entry, exit_price, pos.open_time, time,
                      pnl, pnl / risk_cash if risk_cash else 0.0, reason)
        self.balance += pnl
        self.trades.append(trade)
        return trade

    # ---------- simulation intrabougie ----------
    def process_bar(self, time: pd.Timestamp, o: float, h: float, l: float) -> list[Trade]:
        closed = []
        half = self.costs.spread / 2
        slip = self.costs.slippage
        for pos in list(self._positions.values()):
            if pos.direction == 1:
                if l - half <= pos.sl:  # le bid touche le stop
                    fill = min(o - half, pos.sl) - slip
                    closed.append(self.close(pos.id, fill, time, "stop", already_filled=True))
                elif h - half >= pos.tp:
                    fill = max(o - half, pos.tp)
                    closed.append(self.close(pos.id, fill, time, "objectif", already_filled=True))
            else:
                if h + half >= pos.sl:  # l'ask touche le stop
                    fill = max(o + half, pos.sl) + slip
                    closed.append(self.close(pos.id, fill, time, "stop", already_filled=True))
                elif l + half <= pos.tp:
                    fill = min(o + half, pos.tp)
                    closed.append(self.close(pos.id, fill, time, "objectif", already_filled=True))
        return closed

    # ---------- persistance (mode papier en continu) ----------
    def save(self, path: str | Path) -> None:
        state = {
            "balance": self.balance,
            "next_id": next(self._ids),
            "positions": [{**asdict(p), "open_time": p.open_time.isoformat()} for p in self._positions.values()],
        }
        Path(path).write_text(json.dumps(state, indent=2), encoding="utf-8")

    def load(self, path: str | Path) -> bool:
        p = Path(path)
        if not p.exists():
            return False
        state = json.loads(p.read_text(encoding="utf-8"))
        self.balance = state["balance"]
        self._ids = itertools.count(state["next_id"])
        self._positions = {}
        for d in state["positions"]:
            d["open_time"] = pd.Timestamp(d["open_time"])
            pos = Position(**d)
            self._positions[pos.id] = pos
        return True
