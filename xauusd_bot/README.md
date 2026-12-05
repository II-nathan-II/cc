# Bot de trading XAUUSD (or)

Bot complet en Python pour l'or : stratégie, gestion du risque, backtest, simulation
en temps réel (paper trading) et exécution sur MetaTrader 5.

> ⚠️ **Avertissement.** Ce code est un outil, pas une promesse de gains. Aucune stratégie
> n'a été validée comme rentable sur de vraies données. Le trading de l'or à effet de levier
> (CFD) peut faire perdre plus que la mise initiale. Commencez par le backtest, puis le
> paper trading pendant plusieurs semaines, puis un compte **démo**, avant d'envisager de l'argent réel.

## Installation

```bash
cd xauusd_bot
python -m venv .venv && source .venv/bin/activate   # Windows : .venv\Scripts\activate
pip install -r requirements.txt
# Pour MetaTrader 5 (Windows uniquement) :
pip install MetaTrader5
```

## Utilisation

```bash
# 1. Vérifier que tout fonctionne, hors ligne (données simulées)
python main.py backtest --synthetic --plot
python -m pytest -q tests

# 2. Télécharger l'historique réel (Crypto.com, XAUUSD-PERP, sans clé API)
python main.py fetch --bars 8000 --out data/xauusd_1h.csv

# 3. Backtester sur les vraies données, avec découpage en périodes
python main.py backtest --csv data/xauusd_1h.csv --walk-forward 4 --plot

# 4. Paper trading : prix réels, ordres simulés, journal dans state/paper/journal.csv
python main.py paper

# 5. MetaTrader 5 (compte démo) : identifiants pris du terminal ouvert, ou passés en option
python main.py live --login 12345678 --password "..." --server "Broker-Demo"
```

Tout CSV au format `time,open,high,low,close[,volume]` fonctionne aussi (export MT5,
Dukascopy, TradingView…). Un historique long (3 ans et plus) donne des résultats plus fiables :
l'API Crypto.com n'a que l'historique du contrat perpétuel.

## Stratégie : tendance + entrée sur repli (bougies 1 h)

| Étape | Règle |
|---|---|
| Tendance | EMA 50 > EMA 200 et prix > EMA 200 → seulement des achats (inverse pour les ventes) |
| Force | ADX(14) > 20, sinon pas de trade (marché sans direction) |
| Déclencheur | le RSI(14) repasse au-dessus de 40 (fin d'un repli) / en dessous de 60 pour un short |
| Horaires | 7 h à 20 h UTC (Londres + New York, liquidité maximale sur l'or) |
| Stop / objectif | 1,5 × ATR / 3 × ATR (gain visé = 2 fois le risque) |
| Gestion | stop ramené au prix d'entrée à +1R ; sortie si la tendance se retourne |

Les signaux sont calculés sur la bougie **clôturée** et exécutés à l'ouverture suivante.
Les tests vérifient qu'aucun indicateur n'utilise de données futures.

## Gestion du risque

- **1 % du capital** risqué par trade : la taille est calculée à partir de la distance du stop.
- **-3 % sur la journée** : plus aucune nouvelle entrée jusqu'au lendemain.
- **-15 % depuis le plus haut** : coupe-circuit définitif (à réarmer à la main en supprimant `runner_state.json`).
- Une seule position à la fois ; si le stop est trop large pour le capital, le trade est ignoré.

Avec MetaTrader 5, le stop et l'objectif sont envoyés au serveur du broker avec l'ordre :
ils restent actifs même si le bot ou le PC s'arrête.

## Réalisme du backtest

Le simulateur facture le spread (0,30 $), le slippage (0,10 $) et la commission (7 $ par lot).
Si le stop et l'objectif sont touchés dans la même bougie, il compte le stop. En cas de gap,
l'exécution se fait au prix d'ouverture. Ajustez `costs` dans la config selon votre broker.

## Configuration

Copiez `config.example.json`, modifiez-le, puis `python main.py --config ma_config.json backtest ...`.
Vérifiez `contract_size` chez votre broker (100 onces par lot en général) ; en mode `live`, il est lu
automatiquement depuis MT5.

## Structure

```
bot/
  config.py      paramètres (stratégie, risque, coûts)
  indicators.py  EMA, RSI, ATR, ADX
  strategy.py    règles d'entrée / de stop
  risk.py        taille de position, limites de perte
  engine.py      décisions, communes au backtest et au temps réel
  backtest.py    simulation bougie par bougie + walk-forward
  metrics.py     rendement, drawdown, Sharpe, profit factor, espérance en R
  live.py        boucle temps réel, journal CSV, reprise après redémarrage
  data.py        Crypto.com, CSV, données simulées
  brokers/       paper.py (simulé), mt5.py (MetaTrader 5)
main.py          ligne de commande
tests/           tests automatiques (pytest)
```

## Pour aller plus loin

1. Lancer le backtest sur plusieurs années de vraies données et regarder **chaque période** du walk-forward,
   pas seulement le total.
2. Optimiser un paramètre à la fois sur une partie des données, valider sur une autre.
3. Laisser tourner `paper` plusieurs semaines et comparer au backtest de la même période.
4. Filtres possibles : éviter les annonces macro (NFP, CPI, décisions de la Fed), confirmer la tendance en 4 h,
   ajouter un modèle de machine learning qui filtre les signaux.
