"""Parâmetros do backtest (Fase 2). Tudo em UTC.

Atrasos de publicação: no log ao vivo (branch ``archive``, 07/12/2026, 2 medições) a última
leitura da ANA tinha 22-67 min e a do ONS 37-97 min no instante da consulta. Na grade horária,
um atraso de até 67 min só garante a hora cheia de 2 h antes; por isso 2 h para as duas fontes.
Revisar quando o log tiver mais medições.
"""

from __future__ import annotations

import os

import pandas as pd

# QC das entradas (features e cota publicada na emissão). "causal" só olha o passado, como ao vivo
# (``src/qc/causal.py``); "completo" é o QC da Fase 1, que segue valendo para o alvo.
# ``PM_FEATURE_QC=completo`` reproduz a Fase 4 de antes; cada modo tem os próprios caches.
FEATURE_QC = os.environ.get("PM_FEATURE_QC", "causal")
assert FEATURE_QC in ("causal", "completo"), FEATURE_QC
CACHE_TAG = "" if FEATURE_QC == "causal" else "_qc_completo"

LEADS = (1, 3, 6, 12, 18, 24, 36, 48, 60, 72)
MAX_LEAD = max(LEADS)
DELAY_H = {"ana": 2, "ons": 2}
# Sem leitura de Porto Mauá há mais de 3 h: o produto diz "dados atrasados" e não emite (Fase 5).
MAX_AGE_H = 3
THRESHOLDS = (800.0, 720.0)
SHUTDOWN_CM = 800.0
DECISION_BAND = (600.0, 1000.0)
QUANTILES = (0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95)
# Quantis densos para o CRPS (média das perdas pinball x 2).
CRPS_QUANTILES = tuple(round(q, 3) for q in [i / 20 for i in range(1, 20)])
# Quantis guardados por método no scorecard: os publicados mais os pontos médios de 20 faixas (CRPS).
ALL_Q = tuple(sorted(set(QUANTILES) | {round((k - 0.5) / 20, 3) for k in range(1, 21)}))

# Ano hidrológico começa em 1º de março: mês de cota mais baixa (mediana diária 194 cm, HidroWeb 2018-2026).
HYDRO_YEAR_START_MONTH = 3
EMBARGO_H = 72
# Holdout: os 12 meses mais recentes, intocados até o fim da Fase 4.
DATA_END = pd.Timestamp("2026-12-07 00:00", tz="UTC")
HOLDOUT_START = DATA_END - pd.DateOffset(months=12)
# A cheia de mai/2024 é extrema e fica num fold próprio, relatado à parte.
MAY2024 = (pd.Timestamp("2024-04-15", tz="UTC"), pd.Timestamp("2024-06-01", tz="UTC"))
# Scorecard (b): primeiro dia com previous_day3 do ECMWF IFS 0,25 no Previous Runs.
FORECAST_RAIN_START = pd.Timestamp("2024-02-06", tz="UTC")
# Latência da previsão determinística no Open-Meteo, para escolher o previous_dayN honesto.
NWP_LATENCY_H = 12

# Prova de sanidade (auditoria de 06/12/2026, scripts/audit_2026_12/hindcast.py): janelas em hora local
# UTC-3, emissão a cada 3 h a partir do início + 6 h; persistência em 12 h = 64 / 65 / 52 cm.
SANITY_WINDOWS = {
    "mai/2024": ("2024-04-26 00:00", "2024-05-16 23:00", 64),
    "set/2026": ("2026-09-08 00:00", "2026-09-22 23:00", 65),
    "out-nov/2026": ("2026-10-29 00:00", "2026-11-09 09:00", 52),
}

# Custo da decisão (configurável): viagem perdida = previsão "opera" e o rio passou de 800;
# adiada à toa = previsão "paralisa" e o rio ficou abaixo.
COST_MISSED_TRIP = 3.0
COST_NEEDLESS_DELAY = 1.0
