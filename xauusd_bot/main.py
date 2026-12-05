"""Point d'entrée en ligne de commande du bot XAUUSD.

Exemples :
  python main.py backtest --synthetic                 # vérifier la mécanique hors ligne
  python main.py fetch --bars 5000 --out data/xau_1h.csv
  python main.py backtest --csv data/xau_1h.csv --plot
  python main.py paper                                # simulation sur prix réels (Crypto.com)
  python main.py live --mt5                           # MetaTrader 5, compte DÉMO conseillé
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

from bot.backtest import run_backtest, walk_forward
from bot.config import load_config
from bot.data import CSVFeed, CryptoComFeed, synthetic_gold
from bot.metrics import trades_frame


def _load_data(args, cfg) -> pd.DataFrame:
    if args.synthetic:
        return synthetic_gold(bars=args.bars or 12_000)
    if args.csv:
        return CSVFeed(args.csv).load()
    return CryptoComFeed(cfg.data_instrument, cfg.timeframe).fetch(args.bars or 5000)


def cmd_fetch(args, cfg):
    df = CryptoComFeed(cfg.data_instrument, cfg.timeframe).fetch(args.bars)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.rename_axis("time").to_csv(out)
    print(f"{len(df)} bougies enregistrées dans {out} ({df.index[0]} → {df.index[-1]})")


def cmd_backtest(args, cfg):
    df = _load_data(args, cfg)
    print(f"Données : {len(df)} bougies, {df.index[0]} → {df.index[-1]}")
    if args.synthetic:
        print("ATTENTION : données SIMULÉES — ce test valide la mécanique, pas la rentabilité.\n")
    res = run_backtest(df, cfg)
    width = max(len(k) for k in res.metrics)
    for k, v in res.metrics.items():
        print(f"  {k:<{width}}  {v}")
    if res.skipped:
        print(f"  signaux ignorés par le risque : {len(res.skipped)}")
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    trades_frame(res.trades).to_csv(out / "trades.csv", index=False)
    res.equity.rename("equity").to_csv(out / "equity.csv")
    print(f"\nDétail des trades : {out / 'trades.csv'}")
    if args.walk_forward:
        print("\nWalk-forward (stabilité par période) :")
        wf = walk_forward(df, cfg, folds=args.walk_forward)
        cols = ["periode", "rendement_total_%", "drawdown_max_%", "nb_trades", "taux_reussite_%", "profit_factor"]
        print(wf[cols].to_string(index=False))
    if args.plot:
        _plot(res, out / "backtest.png")
        print(f"Graphique : {out / 'backtest.png'}")


def _plot(res, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ind = res.indicators.loc[res.equity.index[0]:]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13, 8), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    ax1.plot(ind.index, ind["close"], lw=0.7, color="#444", label="XAUUSD")
    ax1.plot(ind.index, ind["ema_fast"], lw=0.8, color="#d4a017", label="EMA rapide")
    ax1.plot(ind.index, ind["ema_slow"], lw=0.8, color="#3b6ea5", label="EMA lente")
    for t in res.trades:
        color = "#2a9d4b" if t.pnl > 0 else "#c0392b"
        ax1.plot([t.open_time, t.close_time], [t.entry, t.exit], color=color, lw=1.4)
        ax1.scatter(t.open_time, t.entry, marker="^" if t.direction == 1 else "v", color=color, s=18, zorder=3)
    ax1.legend(loc="upper left", fontsize=8)
    ax1.set_title("Prix et trades (vert = gagnant, rouge = perdant)")
    ax2.plot(res.equity.index, res.equity.values, color="#2a6f97")
    ax2.set_title("Capital")
    fig.tight_layout()
    fig.savefig(path, dpi=130)


def cmd_paper(args, cfg):
    from bot.brokers.paper import PaperBroker
    from bot.live import LiveRunner

    feed = CryptoComFeed(cfg.data_instrument, cfg.timeframe)
    broker = PaperBroker(cfg.initial_equity, cfg.costs, cfg.risk)
    LiveRunner(cfg, broker, feed.closed_bars, args.state_dir).run(args.poll, once=args.once)


def cmd_live(args, cfg):
    from bot.brokers.mt5 import MT5Broker
    from bot.live import LiveRunner

    broker = MT5Broker(cfg.symbol, args.login, args.password, args.server)
    if not broker.is_demo and not args.real_money:
        sys.exit("Compte RÉEL détecté. Relancez avec --real-money seulement si vous l'assumez.")
    specs = broker.symbol_specs()
    cfg.risk.contract_size, cfg.risk.min_lot = specs["contract_size"], specs["min_lot"]
    cfg.risk.lot_step, cfg.risk.max_lot = specs["lot_step"], min(cfg.risk.max_lot, specs["max_lot"])
    print(f"MT5 connecté ({'démo' if broker.is_demo else 'RÉEL'}), spécifications : {specs}")
    LiveRunner(cfg, broker, lambda n: broker.rates(cfg.timeframe, n), args.state_dir).run(args.poll, once=args.once)


def main(argv=None):
    p = argparse.ArgumentParser(description="Bot de trading XAUUSD")
    p.add_argument("--config", help="fichier JSON de configuration")
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="télécharger l'historique XAUUSD (Crypto.com)")
    f.add_argument("--bars", type=int, default=5000)
    f.add_argument("--out", default="data/xauusd_1h.csv")

    b = sub.add_parser("backtest", help="tester la stratégie sur l'historique")
    src = b.add_mutually_exclusive_group()
    src.add_argument("--csv", help="fichier CSV time,open,high,low,close[,volume]")
    src.add_argument("--synthetic", action="store_true", help="données simulées (hors ligne)")
    b.add_argument("--bars", type=int)
    b.add_argument("--walk-forward", type=int, metavar="N", help="découper en N périodes")
    b.add_argument("--plot", action="store_true")
    b.add_argument("--out-dir", default="results")

    for name, helptext in (("paper", "simulation en temps réel sur les prix Crypto.com"),
                           ("live", "exécution sur MetaTrader 5")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--poll", type=int, default=30, help="secondes entre deux vérifications")
        s.add_argument("--once", action="store_true", help="un seul cycle puis arrêt")
        s.add_argument("--state-dir", default=f"state/{name}")
        if name == "live":
            s.add_argument("--mt5", action="store_true", help="(par défaut) utiliser MetaTrader 5")
            s.add_argument("--login", type=int)
            s.add_argument("--password")
            s.add_argument("--server")
            s.add_argument("--real-money", action="store_true", help="autoriser un compte réel")

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(args.config)
    try:
        {"fetch": cmd_fetch, "backtest": cmd_backtest, "paper": cmd_paper, "live": cmd_live}[args.cmd](args, cfg)
    except (ValueError, RuntimeError, OSError) as exc:
        sys.exit(f"Erreur : {exc}")


if __name__ == "__main__":
    main()
