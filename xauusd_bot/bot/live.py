"""Boucle temps réel : papier (simulation sur prix réels) ou MetaTrader 5.

À chaque nouvelle bougie clôturée :
  1. (papier) vérifie si stops/objectifs ont été touchés pendant la bougie ;
  2. calcule les indicateurs et le signal ;
  3. exécute les décisions (fermeture, point mort, ouverture) ;
  4. écrit chaque événement dans le journal CSV et sauvegarde l'état.
"""
from __future__ import annotations

import csv
import json
import logging
import time
from pathlib import Path

import pandas as pd

from .brokers.paper import PaperBroker
from .config import BotConfig
from .engine import decide, stops_for
from .risk import RiskManager
from .strategy import TrendPullbackStrategy

log = logging.getLogger("xauusd")


class Journal:
    FIELDS = ["time", "event", "direction", "lots", "price", "sl", "tp", "pnl", "equity", "detail"]

    def __init__(self, path: Path):
        self.path = path
        if not path.exists():
            with path.open("w", newline="", encoding="utf-8") as fh:
                csv.DictWriter(fh, self.FIELDS).writeheader()

    def write(self, **row):
        with self.path.open("a", newline="", encoding="utf-8") as fh:
            csv.DictWriter(fh, self.FIELDS).writerow({k: row.get(k, "") for k in self.FIELDS})
        log.info("%s", " | ".join(f"{k}={v}" for k, v in row.items() if v not in ("", None)))


class LiveRunner:
    def __init__(self, cfg: BotConfig, broker, fetch_bars, state_dir: str | Path = "state"):
        """`fetch_bars(n)` doit renvoyer les n dernières bougies CLÔTURÉES."""
        self.cfg = cfg
        self.broker = broker
        self.fetch_bars = fetch_bars
        self.strategy = TrendPullbackStrategy(cfg.strategy)
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.journal = Journal(self.state_dir / "journal.csv")
        self.is_paper = isinstance(broker, PaperBroker)
        self.risk = RiskManager(cfg.risk, cfg.initial_equity)
        self.last_bar: pd.Timestamp | None = None
        self._load_state()

    # ---------- état ----------
    @property
    def _state_file(self) -> Path:
        return self.state_dir / "runner_state.json"

    def _load_state(self):
        if self.is_paper and self.broker.load(self.state_dir / "paper_broker.json"):
            log.info("État papier restauré : solde %.2f, %d position(s)",
                     self.broker.balance, len(self.broker.positions()))
        if self._state_file.exists():
            s = json.loads(self._state_file.read_text(encoding="utf-8"))
            self.last_bar = pd.Timestamp(s["last_bar"]) if s.get("last_bar") else None
            self.risk.peak_equity = s.get("peak_equity", self.risk.peak_equity)
            self.risk.halted = s.get("halted", False)
            self.risk.halt_reason = s.get("halt_reason", "")

    def _save_state(self):
        if self.is_paper:
            self.broker.save(self.state_dir / "paper_broker.json")
        self._state_file.write_text(json.dumps({
            "last_bar": self.last_bar.isoformat() if self.last_bar is not None else None,
            "peak_equity": self.risk.peak_equity, "halted": self.risk.halted,
            "halt_reason": self.risk.halt_reason,
        }, indent=2), encoding="utf-8")

    # ---------- cycle ----------
    def step(self) -> bool:
        """Traite la dernière bougie clôturée si elle est nouvelle. Renvoie True si traitée."""
        need = max(self.cfg.warmup_bars, self.strategy.warmup) + 50
        df = self.fetch_bars(need)
        if len(df) < self.strategy.warmup + 2:
            log.warning("Seulement %d bougies reçues, il en faut %d.", len(df), self.strategy.warmup + 2)
            return False
        bar_time = df.index[-1]
        if self.last_bar is not None and bar_time <= self.last_bar:
            return False

        if self.is_paper:
            new_bars = df[df.index > self.last_bar] if self.last_bar is not None else df.iloc[-1:]
            for t, bar in new_bars.iterrows():
                for tr in self.broker.process_bar(t, bar["open"], bar["high"], bar["low"]):
                    self.journal.write(time=t, event="sortie", direction=tr.direction, lots=tr.lots,
                                       price=round(tr.exit, 2), pnl=round(tr.pnl, 2),
                                       equity=round(self.broker.equity(), 2), detail=tr.reason)

        ind = self.strategy.compute(df)
        close = float(df["close"].iloc[-1])
        price = self.broker.mid_price() if hasattr(self.broker, "mid_price") else close
        equity = self.broker.equity(close)
        self.risk.update(bar_time, equity)
        actions = decide(ind, len(ind) - 1, self.broker.positions(), equity, self.strategy, self.risk, self.cfg)
        now = pd.Timestamp.now(tz="UTC")

        for a in actions:
            if a.kind == "close":
                tr = self.broker.close(a.position_id, price, now, a.reason)
                if tr:
                    self.journal.write(time=now, event="sortie", direction=tr.direction, lots=tr.lots,
                                       price=round(tr.exit, 2), pnl=round(tr.pnl, 2),
                                       equity=round(self.broker.equity(price), 2), detail=a.reason)
            elif a.kind == "modify_sl":
                self.broker.modify_sl(a.position_id, a.new_sl)
                self.journal.write(time=now, event="stop_deplace", sl=round(a.new_sl, 2), detail=a.reason)
            elif a.kind == "open":
                d = a.signal.direction
                sl, tp = stops_for(d, price, a.signal)
                pos = self.broker.market_order(d, a.lots, price, sl, tp, now)
                if pos:
                    self.journal.write(time=now, event="entree", direction=d, lots=a.lots,
                                       price=round(pos.entry, 2), sl=sl, tp=tp,
                                       equity=round(self.broker.equity(price), 2), detail=a.reason)
            elif a.kind == "skip":
                self.journal.write(time=now, event="signal_ignore", detail=f"{a.signal.reason} — {a.reason}")

        row = ind.iloc[-1]
        log.info("Bougie %s close=%.2f RSI=%.1f ADX=%.1f tendance=%+d positions=%d capital=%.2f",
                 bar_time, close, row["rsi"], row["adx"], row["trend"],
                 len(self.broker.positions()), self.broker.equity(price))
        self.last_bar = bar_time
        self._save_state()
        return True

    def run(self, poll_seconds: int = 30, once: bool = False):
        log.info("Démarrage : %s %s, broker=%s", self.cfg.symbol, self.cfg.timeframe,
                 type(self.broker).__name__)
        while True:
            try:
                self.step()
            except KeyboardInterrupt:
                raise
            except Exception:  # on ne laisse pas une erreur réseau tuer le bot
                log.exception("Erreur pendant le cycle, nouvel essai au prochain passage")
            if once:
                return
            time.sleep(poll_seconds)
