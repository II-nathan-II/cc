"""Configuration centrale du bot.

Toutes les valeurs ont un défaut raisonnable pour XAUUSD et peuvent être
surchargées par un fichier JSON (voir config.example.json).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


@dataclass
class StrategyConfig:
    ema_fast: int = 50
    ema_slow: int = 200
    rsi_period: int = 14
    rsi_long_trigger: float = 40.0   # long : le RSI repasse au-dessus après un repli
    rsi_short_trigger: float = 60.0  # short : le RSI repasse en dessous après un rebond
    adx_period: int = 14
    adx_min: float = 20.0            # pas de trade si le marché n'a pas de tendance
    atr_period: int = 14
    sl_atr_mult: float = 1.5
    tp_atr_mult: float = 3.0
    breakeven_at_r: float = 1.0      # stop ramené au prix d'entrée à +1R (0 = désactivé)
    session_start_utc: int = 7       # Londres + New York : liquidité maximale sur l'or
    session_end_utc: int = 20
    allow_short: bool = True


@dataclass
class RiskConfig:
    risk_per_trade: float = 0.01     # 1 % du capital risqué par trade
    max_daily_loss: float = 0.03     # arrêt des nouvelles entrées à -3 % sur la journée
    max_drawdown: float = 0.15       # coupe-circuit : plus aucune entrée à -15 % du pic
    max_open_positions: int = 1
    contract_size: float = 100.0     # 1 lot XAUUSD = 100 onces (à adapter au broker)
    min_lot: float = 0.01
    lot_step: float = 0.01
    max_lot: float = 5.0


@dataclass
class CostConfig:
    spread: float = 0.30             # en dollars par once
    commission_per_lot: float = 7.0  # aller-retour, en dollars
    slippage: float = 0.10           # en dollars par once


@dataclass
class BotConfig:
    symbol: str = "XAUUSD"
    data_instrument: str = "XAUUSD-PERP"  # instrument Crypto.com pour les données
    timeframe: str = "1h"
    initial_equity: float = 10_000.0
    warmup_bars: int = 250
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    costs: CostConfig = field(default_factory=CostConfig)

    def to_dict(self) -> dict:
        return asdict(self)


def _merge(dc, values: dict):
    known = {f.name: f for f in fields(dc)}
    for key, value in values.items():
        if key not in known:
            raise KeyError(f"Paramètre de configuration inconnu : {key}")
        current = getattr(dc, key)
        if hasattr(current, "__dataclass_fields__") and isinstance(value, dict):
            _merge(current, value)
        else:
            setattr(dc, key, value)
    return dc


def load_config(path: str | Path | None = None) -> BotConfig:
    cfg = BotConfig()
    if path:
        with open(path, encoding="utf-8") as fh:
            _merge(cfg, json.load(fh))
    return cfg
