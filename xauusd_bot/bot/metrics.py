"""Statistiques de performance."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .brokers.base import Trade


def compute_metrics(equity: pd.Series, trades: list[Trade], initial: float) -> dict:
    eq = equity.dropna()
    total_return = eq.iloc[-1] / initial - 1 if len(eq) else 0.0
    years = max((eq.index[-1] - eq.index[0]).total_seconds() / (365.25 * 86400), 1e-9) if len(eq) > 1 else 1e-9
    cagr = (eq.iloc[-1] / initial) ** (1 / years) - 1 if len(eq) and eq.iloc[-1] > 0 else -1.0
    drawdown = eq / eq.cummax() - 1
    daily = eq.resample("1D").last().dropna().pct_change().dropna()
    daily = daily[daily != 0] if len(daily[daily != 0]) > 5 else daily
    sharpe = float(np.sqrt(252) * daily.mean() / daily.std()) if len(daily) > 2 and daily.std() > 0 else 0.0

    pnls = np.array([t.pnl for t in trades]) if trades else np.array([])
    wins, losses = pnls[pnls > 0], pnls[pnls <= 0]
    rs = np.array([t.r_multiple for t in trades]) if trades else np.array([])
    return {
        "capital_final": round(float(eq.iloc[-1]), 2) if len(eq) else initial,
        "rendement_total_%": round(100 * total_return, 2),
        "rendement_annualise_%": round(100 * cagr, 2),
        "drawdown_max_%": round(100 * float(drawdown.min()), 2) if len(eq) else 0.0,
        "sharpe": round(sharpe, 2),
        "nb_trades": int(len(trades)),
        "taux_reussite_%": round(100 * len(wins) / len(pnls), 1) if len(pnls) else 0.0,
        "profit_factor": round(float(wins.sum() / -losses.sum()), 2) if len(losses) and losses.sum() < 0 else float("inf") if len(wins) else 0.0,
        "gain_moyen": round(float(wins.mean()), 2) if len(wins) else 0.0,
        "perte_moyenne": round(float(losses.mean()), 2) if len(losses) else 0.0,
        "esperance_R": round(float(rs.mean()), 3) if len(rs) else 0.0,
    }


def trades_frame(trades: list[Trade]) -> pd.DataFrame:
    return pd.DataFrame([t.__dict__ for t in trades])
