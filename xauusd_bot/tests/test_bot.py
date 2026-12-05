import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot.backtest import run_backtest  # noqa: E402
from bot.brokers.paper import PaperBroker  # noqa: E402
from bot.config import BotConfig, RiskConfig, load_config  # noqa: E402
from bot.data import CSVFeed, CryptoComFeed, synthetic_gold  # noqa: E402
from bot.indicators import atr, ema, rsi  # noqa: E402
from bot.live import LiveRunner  # noqa: E402
from bot.risk import RiskManager, position_size  # noqa: E402
from bot.strategy import TrendPullbackStrategy  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def data():
    return synthetic_gold(bars=4000, seed=3)


def zero_cost_cfg():
    cfg = BotConfig()
    cfg.costs.spread = cfg.costs.slippage = cfg.costs.commission_per_lot = 0.0
    return cfg


# ---------- indicateurs ----------
def test_rsi_bounds_and_extremes():
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert rsi(up, 14).dropna().eq(100).all()
    r = rsi(synthetic_gold(500)["close"]).dropna()
    assert r.between(0, 100).all()


def test_indicators_have_no_lookahead(data):
    full = ema(data["close"], 50)
    cut = ema(data["close"].iloc[:1000], 50)
    pd.testing.assert_series_equal(full.iloc[:1000], cut)
    pd.testing.assert_series_equal(atr(data).iloc[:1000], atr(data.iloc[:1000]))


def test_strategy_signals_do_not_depend_on_future(data):
    strat = TrendPullbackStrategy(BotConfig().strategy)
    full = strat.compute(data)["signal"]
    part = strat.compute(data.iloc[:2500])["signal"]
    pd.testing.assert_series_equal(full.iloc[:2500], part)


# ---------- risque ----------
def test_position_size_risks_one_percent():
    cfg = RiskConfig()
    lots = position_size(10_000, stop_distance=10.0, cfg=cfg)  # 100 $ / (10 $ x 100 oz)
    assert lots == pytest.approx(0.10)
    assert lots * cfg.contract_size * 10.0 <= 10_000 * cfg.risk_per_trade + 1e-9


def test_position_size_zero_when_stop_too_wide():
    assert position_size(1_000, stop_distance=50.0, cfg=RiskConfig()) == 0.0


def test_daily_loss_and_drawdown_limits():
    rm = RiskManager(RiskConfig(), 10_000)
    t = pd.Timestamp("2025-01-02 08:00", tz="UTC")
    rm.update(t, 10_000)
    assert rm.can_open(9_650, 0)[0] is False          # -3,5 % sur la journée
    rm.update(t + pd.Timedelta(days=1), 9_650)
    assert rm.can_open(9_650, 0)[0] is True            # nouvelle journée
    rm.update(t + pd.Timedelta(days=2), 8_400)          # -16 % depuis le pic
    assert rm.halted and rm.can_open(8_400, 0)[0] is False


# ---------- broker papier ----------
def test_paper_long_hits_take_profit():
    b = PaperBroker(10_000, zero_cost_cfg().costs, RiskConfig())
    t = pd.Timestamp("2025-01-01", tz="UTC")
    b.market_order(1, 0.10, 2000, sl=1990, tp=2020, time=t)
    trades = b.process_bar(t, 2001, 2025, 1995)
    assert trades[0].reason == "objectif"
    assert trades[0].pnl == pytest.approx(0.10 * 100 * 20)
    assert trades[0].r_multiple == pytest.approx(2.0)


def test_paper_stop_first_when_both_touched():
    b = PaperBroker(10_000, zero_cost_cfg().costs, RiskConfig())
    t = pd.Timestamp("2025-01-01", tz="UTC")
    b.market_order(1, 0.10, 2000, sl=1990, tp=2020, time=t)
    tr = b.process_bar(t, 2000, 2030, 1980)[0]
    assert tr.reason == "stop" and tr.pnl == pytest.approx(-100)


def test_paper_gap_through_stop_fills_at_open():
    b = PaperBroker(10_000, zero_cost_cfg().costs, RiskConfig())
    t = pd.Timestamp("2025-01-01", tz="UTC")
    b.market_order(-1, 0.10, 2000, sl=2010, tp=1980, time=t)
    tr = b.process_bar(t, 2020, 2025, 2015)[0]
    assert tr.exit == pytest.approx(2020) and tr.pnl == pytest.approx(-200)


def test_costs_are_charged():
    cfg = BotConfig()
    b = PaperBroker(10_000, cfg.costs, cfg.risk)
    t = pd.Timestamp("2025-01-01", tz="UTC")
    p = b.market_order(1, 1.0, 2000, sl=1990, tp=2050, time=t)
    tr = b.close(p.id, 2000, t, "test")
    expected = -(cfg.costs.spread + 2 * cfg.costs.slippage) * 100 - cfg.costs.commission_per_lot
    assert tr.pnl == pytest.approx(expected)


def test_paper_state_roundtrip(tmp_path):
    cfg = BotConfig()
    b = PaperBroker(10_000, cfg.costs, cfg.risk)
    b.market_order(1, 0.2, 2000, 1990, 2020, pd.Timestamp("2025-01-01", tz="UTC"))
    b.save(tmp_path / "s.json")
    b2 = PaperBroker(0, cfg.costs, cfg.risk)
    assert b2.load(tmp_path / "s.json")
    assert b2.balance == 10_000 and b2.positions()[0].lots == 0.2


# ---------- backtest ----------
def test_backtest_runs_and_respects_risk(data):
    res = run_backtest(data, BotConfig())
    assert res.metrics["nb_trades"] > 0
    assert res.equity.notna().all()
    # aucune perte ne dépasse largement 1 % du capital (gaps + coûts compris)
    worst_r = min(t.r_multiple for t in res.trades)
    assert worst_r > -1.6
    for t in res.trades:
        assert t.close_time >= t.open_time


def test_backtest_profits_on_clean_trend():
    """Sanity check : sur une tendance haussière régulière avec replis, la stratégie gagne."""
    n = 3000
    idx = pd.date_range("2024-01-01", periods=n, freq="1h", tz="UTC")
    x = np.arange(n)
    close = 2000 + 0.25 * x + 6 * np.sin(x / 6.0)
    df = pd.DataFrame({"open": np.r_[close[0], close[:-1]], "close": close}, index=idx)
    df["high"] = df[["open", "close"]].max(axis=1) + 1
    df["low"] = df[["open", "close"]].min(axis=1) - 1
    df["volume"] = 1.0
    res = run_backtest(df, BotConfig())
    assert res.metrics["nb_trades"] > 5
    assert res.metrics["rendement_total_%"] > 0
    assert all(t.direction == 1 for t in res.trades)


# ---------- données / config ----------
def test_sample_csv_loads():
    df = CSVFeed(ROOT / "data" / "sample_xauusd_1h.csv").load()
    assert len(df) == 49 and df.index.is_monotonic_increasing
    assert (df["high"] >= df[["open", "close"]].max(axis=1)).all()


def test_cryptocom_parser_handles_both_formats():
    short = [{"t": 1764928800000, "o": "1", "h": "2", "l": "0.5", "c": "1.5", "v": "3"}]
    long = [{"timestamp": "2026-12-05T10:00:00Z", "open": "1", "high": "2", "low": "0.5", "close": "1.5", "volume": "3"}]
    for rows in (short, long):
        df = CryptoComFeed._parse(rows)
        assert df["close"].iloc[0] == 1.5


def test_example_config_loads():
    cfg = load_config(ROOT / "config.example.json")
    assert cfg.risk.risk_per_trade == 0.01 and cfg.strategy.ema_slow == 200


# ---------- boucle temps réel (papier, flux simulé) ----------
def test_live_runner_paper_matches_one_bar_at_a_time(tmp_path, data):
    cfg = BotConfig()
    broker = PaperBroker(cfg.initial_equity, cfg.costs, cfg.risk)
    cursor = {"i": 600}
    runner = LiveRunner(cfg, broker, lambda n: data.iloc[max(0, cursor["i"] - n):cursor["i"]], tmp_path)
    for i in range(600, 1600):
        cursor["i"] = i
        runner.step()
    assert runner.step() is False                      # même bougie : rien à faire
    assert (tmp_path / "journal.csv").exists()
    journal = pd.read_csv(tmp_path / "journal.csv")
    assert (journal["event"] == "entree").sum() > 0
    # redémarrage : l'état est restauré
    b2 = PaperBroker(0, cfg.costs, cfg.risk)
    r2 = LiveRunner(cfg, b2, runner.fetch_bars, tmp_path)
    assert b2.balance == pytest.approx(broker.balance) and r2.last_bar == runner.last_bar
