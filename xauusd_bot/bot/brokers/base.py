"""Interface commune à tous les brokers (papier, MetaTrader 5…)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd


@dataclass
class Position:
    id: str
    direction: int          # 1 = long, -1 = short
    lots: float
    entry: float
    sl: float
    tp: float
    open_time: pd.Timestamp
    initial_risk: float     # distance entrée-stop initiale, en dollars par once
    commission: float = 0.0


@dataclass
class Trade:
    id: str
    direction: int
    lots: float
    entry: float
    exit: float
    open_time: pd.Timestamp
    close_time: pd.Timestamp
    pnl: float
    r_multiple: float
    reason: str


class Broker(ABC):
    @abstractmethod
    def equity(self, mark_price: float | None = None) -> float: ...

    @abstractmethod
    def positions(self) -> list[Position]: ...

    @abstractmethod
    def market_order(self, direction: int, lots: float, price: float, sl: float, tp: float,
                     time: pd.Timestamp) -> Position | None: ...

    @abstractmethod
    def modify_sl(self, position_id: str, new_sl: float) -> None: ...

    @abstractmethod
    def close(self, position_id: str, price: float, time: pd.Timestamp, reason: str) -> Trade | None: ...
