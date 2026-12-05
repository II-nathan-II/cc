"""Adaptateur MetaTrader 5 (compte démo ou réel chez un broker CFD).

Prérequis : Windows (ou Wine), terminal MT5 installé et connecté,
`pip install MetaTrader5`. Le paquet n'existe pas sous Linux/macOS natif.

Le stop et l'objectif sont envoyés au serveur du broker avec l'ordre :
ils restent actifs même si le bot s'arrête.
"""
from __future__ import annotations

import pandas as pd

from .base import Broker, Position, Trade

MAGIC = 26_1205  # identifie les ordres de ce bot dans le terminal


def _mt5():
    try:
        import MetaTrader5 as mt5  # type: ignore
    except ImportError as exc:  # pragma: no cover - dépend de la plateforme
        raise RuntimeError("Installez le paquet MetaTrader5 (Windows uniquement).") from exc
    return mt5


class MT5Broker(Broker):
    def __init__(self, symbol: str = "XAUUSD", login: int | None = None, password: str | None = None,
                 server: str | None = None, deviation: int = 20):
        self.mt5 = _mt5()
        kwargs = {k: v for k, v in {"login": login, "password": password, "server": server}.items() if v}
        if not self.mt5.initialize(**kwargs):
            raise RuntimeError(f"Connexion MT5 impossible : {self.mt5.last_error()}")
        self.symbol = symbol
        self.deviation = deviation
        if not self.mt5.symbol_select(symbol, True):
            raise RuntimeError(f"Symbole introuvable chez ce broker : {symbol}")
        info = self.mt5.account_info()
        self.is_demo = info.trade_mode == self.mt5.ACCOUNT_TRADE_MODE_DEMO

    def symbol_specs(self) -> dict:
        s = self.mt5.symbol_info(self.symbol)
        return {"contract_size": s.trade_contract_size, "min_lot": s.volume_min,
                "lot_step": s.volume_step, "max_lot": s.volume_max, "digits": s.digits}

    def rates(self, timeframe: str = "1h", bars: int = 500) -> pd.DataFrame:
        tf = {"1m": "TIMEFRAME_M1", "5m": "TIMEFRAME_M5", "15m": "TIMEFRAME_M15", "30m": "TIMEFRAME_M30",
              "1h": "TIMEFRAME_H1", "4h": "TIMEFRAME_H4", "1D": "TIMEFRAME_D1"}[timeframe]
        # position 1 = on exclut la bougie en cours
        raw = self.mt5.copy_rates_from_pos(self.symbol, getattr(self.mt5, tf), 1, bars)
        df = pd.DataFrame(raw)
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
        df = df.rename(columns={"tick_volume": "volume"}).set_index("time")
        return df[["open", "high", "low", "close", "volume"]].astype(float)

    def mid_price(self) -> float:
        tick = self.mt5.symbol_info_tick(self.symbol)
        return (tick.bid + tick.ask) / 2

    def equity(self, mark_price=None):
        return float(self.mt5.account_info().equity)

    def positions(self):
        out = []
        for p in self.mt5.positions_get(symbol=self.symbol) or []:
            if p.magic != MAGIC:
                continue
            direction = 1 if p.type == self.mt5.POSITION_TYPE_BUY else -1
            out.append(Position(str(p.ticket), direction, p.volume, p.price_open, p.sl, p.tp,
                                pd.Timestamp(p.time, unit="s", tz="UTC"), abs(p.price_open - p.sl)))
        return out

    def _send(self, request: dict):
        result = self.mt5.order_send(request)
        if result is None or result.retcode != self.mt5.TRADE_RETCODE_DONE:
            raise RuntimeError(f"Ordre refusé : {result} / {self.mt5.last_error()}")
        return result

    def market_order(self, direction, lots, price, sl, tp, time):
        tick = self.mt5.symbol_info_tick(self.symbol)
        is_buy = direction == 1
        res = self._send({
            "action": self.mt5.TRADE_ACTION_DEAL, "symbol": self.symbol, "volume": float(lots),
            "type": self.mt5.ORDER_TYPE_BUY if is_buy else self.mt5.ORDER_TYPE_SELL,
            "price": tick.ask if is_buy else tick.bid, "sl": float(sl), "tp": float(tp),
            "deviation": self.deviation, "magic": MAGIC, "comment": "xauusd-bot",
            "type_time": self.mt5.ORDER_TIME_GTC, "type_filling": self.mt5.ORDER_FILLING_IOC,
        })
        return Position(str(res.order), direction, lots, res.price, sl, tp, time, abs(res.price - sl))

    def modify_sl(self, position_id, new_sl):
        pos = next(p for p in self.positions() if p.id == position_id)
        self._send({"action": self.mt5.TRADE_ACTION_SLTP, "symbol": self.symbol,
                    "position": int(position_id), "sl": float(new_sl), "tp": float(pos.tp), "magic": MAGIC})

    def close(self, position_id, price, time, reason):
        pos = next((p for p in self.positions() if p.id == position_id), None)
        if pos is None:
            return None
        tick = self.mt5.symbol_info_tick(self.symbol)
        is_buy = pos.direction == 1
        res = self._send({
            "action": self.mt5.TRADE_ACTION_DEAL, "symbol": self.symbol, "volume": float(pos.lots),
            "type": self.mt5.ORDER_TYPE_SELL if is_buy else self.mt5.ORDER_TYPE_BUY,
            "position": int(position_id), "price": tick.bid if is_buy else tick.ask,
            "deviation": self.deviation, "magic": MAGIC, "comment": f"xauusd-bot {reason}",
            "type_time": self.mt5.ORDER_TIME_GTC, "type_filling": self.mt5.ORDER_FILLING_IOC,
        })
        return Trade(pos.id, pos.direction, pos.lots, pos.entry, res.price, pos.open_time, time,
                     float("nan"), float("nan"), reason)

    def shutdown(self):
        self.mt5.shutdown()
