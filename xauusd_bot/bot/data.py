"""Sources de données OHLC pour XAUUSD.

- CryptoComFeed : API publique de Crypto.com Exchange (XAUUSD-PERP), sans clé.
- CSVFeed       : n'importe quel export CSV (MetaTrader, Dukascopy, TradingView…).
- synthetic_gold: série simulée, pour tester la mécanique du bot hors ligne.

Format commun : DataFrame indexé par datetime UTC, colonnes open/high/low/close/volume.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = ["open", "high", "low", "close", "volume"]

TIMEFRAME_SECONDS = {
    "1m": 60, "5m": 300, "15m": 900, "30m": 1800,
    "1h": 3600, "2h": 7200, "4h": 14400, "12h": 43200, "1D": 86400,
}


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [c.lower() for c in df.columns]
    if "time" in df.columns:
        df["time"] = pd.to_datetime(df["time"], utc=True)
        df = df.set_index("time")
    if "volume" not in df.columns:
        df["volume"] = 0.0
    df = df[COLUMNS].astype(float)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


class CSVFeed:
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def load(self) -> pd.DataFrame:
        return normalize(pd.read_csv(self.path))


class CryptoComFeed:
    """Bougies publiques de Crypto.com Exchange (aucune authentification)."""

    URL = "https://api.crypto.com/exchange/v1/public/get-candlestick"
    MAX_COUNT = 300

    def __init__(self, instrument: str = "XAUUSD-PERP", timeframe: str = "1h", timeout: float = 15):
        if timeframe not in TIMEFRAME_SECONDS:
            raise ValueError(f"Timeframe non supporté : {timeframe}")
        self.instrument = instrument
        self.timeframe = timeframe
        self.timeout = timeout

    def _request(self, count: int, end_ts_ms: int | None) -> list[dict]:
        params = {"instrument_name": self.instrument, "timeframe": self.timeframe, "count": count}
        if end_ts_ms is not None:
            params["end_ts"] = end_ts_ms
        url = f"{self.URL}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={"User-Agent": "xauusd-bot/0.1"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            payload = json.load(resp)
        if payload.get("code", 0) != 0:
            raise RuntimeError(f"Erreur API Crypto.com : {payload}")
        return payload["result"]["data"]

    @staticmethod
    def _parse(rows: list[dict]) -> pd.DataFrame:
        if not rows:
            return pd.DataFrame(columns=COLUMNS)
        recs = []
        for r in rows:
            ts = r.get("t", r.get("timestamp"))
            recs.append({
                "time": pd.to_datetime(ts, unit="ms", utc=True) if isinstance(ts, (int, float))
                else pd.to_datetime(ts, utc=True),
                "open": r.get("o", r.get("open")),
                "high": r.get("h", r.get("high")),
                "low": r.get("l", r.get("low")),
                "close": r.get("c", r.get("close")),
                "volume": r.get("v", r.get("volume", 0)),
            })
        return normalize(pd.DataFrame(recs))

    def fetch(self, bars: int = 1000, pause: float = 0.2) -> pd.DataFrame:
        """Récupère les `bars` dernières bougies en paginant vers le passé."""
        frames, end_ts, remaining = [], None, bars
        while remaining > 0:
            rows = self._request(min(self.MAX_COUNT, remaining), end_ts)
            chunk = self._parse(rows)
            if chunk.empty:
                break
            frames.append(chunk)
            remaining -= len(chunk)
            new_end = int(chunk.index[0].timestamp() * 1000) - 1
            if end_ts is not None and new_end >= end_ts:
                break
            end_ts = new_end
            time.sleep(pause)
        if not frames:
            return pd.DataFrame(columns=COLUMNS)
        return normalize(pd.concat(frames).reset_index()).iloc[-bars:]

    def closed_bars(self, bars: int = 300) -> pd.DataFrame:
        """Ne garde que les bougies clôturées (la dernière est souvent en cours)."""
        df = self.fetch(bars + 1)
        step = pd.Timedelta(seconds=TIMEFRAME_SECONDS[self.timeframe])
        now = pd.Timestamp.now(tz="UTC")
        return df[df.index + step <= now]


def synthetic_gold(bars: int = 12_000, start_price: float = 2000.0, seed: int = 7,
                   freq: str = "1h") -> pd.DataFrame:
    """Série horaire simulée avec des régimes de tendance et de volatilité.

    Sert uniquement à valider la mécanique (ordres, risque, métriques).
    Un résultat obtenu dessus ne dit RIEN de la rentabilité réelle.
    """
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=bars, freq=freq, tz="UTC")
    drift = np.zeros(bars)
    vol = np.zeros(bars)
    i = 0
    while i < bars:
        length = int(rng.integers(150, 900))
        drift[i:i + length] = rng.normal(0, 0.00012)
        vol[i:i + length] = rng.uniform(0.0015, 0.0045)
        i += length
    hours = idx.hour.to_numpy()
    session = np.where((hours >= 7) & (hours < 20), 1.3, 0.6)  # plus de volatilité en séance
    rets = drift + vol * session * rng.standard_t(5, bars) / np.sqrt(5 / 3)
    close = start_price * np.exp(np.cumsum(rets))
    open_ = np.concatenate([[start_price], close[:-1]])
    wick = np.abs(rng.normal(0, 1, bars)) * vol * session * close * 0.6
    high = np.maximum(open_, close) + wick
    low = np.minimum(open_, close) - np.abs(rng.normal(0, 1, bars)) * vol * session * close * 0.6
    volume = rng.gamma(2.0, 50.0, bars) * session
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume}, index=idx
    )
