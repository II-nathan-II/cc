"""Backtest événementiel, bougie par bougie, sans regard vers le futur.

Chronologie pour chaque bougie i :
  1. ouverture : exécution des ordres décidés à la clôture de i-1 ;
  2. pendant la bougie : stops et objectifs (broker papier) ;
  3. clôture : mise à jour du risque puis décisions pour la bougie i+1.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .brokers.paper import PaperBroker
from .config import BotConfig
from .engine import Action, decide, stops_for
from .metrics import compute_metrics
from .risk import RiskManager
from .strategy import TrendPullbackStrategy


@dataclass
class BacktestResult:
    metrics: dict
    equity: pd.Series
    trades: list
    indicators: pd.DataFrame
    skipped: list


def run_backtest(df: pd.DataFrame, cfg: BotConfig) -> BacktestResult:
    strategy = TrendPullbackStrategy(cfg.strategy)
    ind = strategy.compute(df)
    broker = PaperBroker(cfg.initial_equity, cfg.costs, cfg.risk)
    risk = RiskManager(cfg.risk, cfg.initial_equity)
    start = max(cfg.warmup_bars, strategy.warmup)
    if len(ind) <= start + 1:
        raise ValueError(f"Pas assez de données : {len(ind)} bougies, il en faut plus de {start + 1}.")

    pending: list[Action] = []
    equity_curve, skipped = {}, []
    opens, highs, lows, closes = (ind[c].to_numpy() for c in ("open", "high", "low", "close"))

    for i in range(start, len(ind)):
        t = ind.index[i]
        # 1. exécution à l'ouverture
        for a in pending:
            if a.kind == "close":
                broker.close(a.position_id, opens[i], t, a.reason)
            elif a.kind == "modify_sl":
                broker.modify_sl(a.position_id, a.new_sl)
            elif a.kind == "open":
                d = a.signal.direction
                sl, tp = stops_for(d, opens[i], a.signal)
                broker.market_order(d, a.lots, opens[i], sl, tp, t)
        pending = []
        # 2. stops / objectifs dans la bougie
        broker.process_bar(t, opens[i], highs[i], lows[i])
        # 3. clôture
        eq = broker.equity(closes[i])
        equity_curve[t] = eq
        risk.update(t, eq)
        actions = decide(ind, i, broker.positions(), eq, strategy, risk, cfg)
        skipped += [(t, a.reason) for a in actions if a.kind == "skip"]
        pending = [a for a in actions if a.kind != "skip"]

    # clôture des positions restantes en fin de test
    last_t, last_c = ind.index[-1], closes[-1]
    for p in broker.positions():
        broker.close(p.id, last_c, last_t, "fin du backtest")
    equity_curve[last_t] = broker.equity()

    equity = pd.Series(equity_curve).sort_index()
    return BacktestResult(compute_metrics(equity, broker.trades, cfg.initial_equity),
                          equity, broker.trades, ind, skipped)


def walk_forward(df: pd.DataFrame, cfg: BotConfig, folds: int = 4) -> pd.DataFrame:
    """Découpe l'historique en périodes successives pour vérifier la stabilité des résultats."""
    strategy = TrendPullbackStrategy(cfg.strategy)
    warm = max(cfg.warmup_bars, strategy.warmup)
    usable = len(df) - warm
    size = usable // folds
    rows = []
    for k in range(folds):
        lo = k * size
        hi = warm + (k + 1) * size
        res = run_backtest(df.iloc[lo:hi], cfg)
        rows.append({"periode": f"{df.index[lo + warm]:%Y-%m-%d} → {df.index[hi - 1]:%Y-%m-%d}", **res.metrics})
    return pd.DataFrame(rows)
