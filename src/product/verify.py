"""Livro das previsões emitidas e a comparação com a cota que aconteceu.

Cada emissão entra em ``data/product/ledger.jsonl`` e não é reescrita depois que teve
veredito. A página lê esse livro e a cota observada (QC completo, horas ``obs``).
"""

from __future__ import annotations

import html
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.backtest import data
from src.product import model

LEDGER = model.DIR / "ledger.jsonl"
PAGE = model.ROOT / "site" / "verificacao.html"
LEADS = (24, 48)


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def read_records(path: Path = LEDGER) -> list[dict]:
    """O livro inteiro, na ordem das emissões."""
    return _read(path)


def append(doc: dict, path: Path = LEDGER) -> bool:
    """Acrescenta a emissão. Se a mesma hora já teve veredito, fica como foi emitida."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = _read(path)
    for i, old in enumerate(rows):
        if old.get("emitido_em") != doc["emitido_em"]:
            continue
        if old.get("veredito") or not doc.get("veredito"):
            return False
        rows[i] = doc
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        return True
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(doc, ensure_ascii=False) + "\n")
    return True


def _pairs(records: list[dict], obs: pd.Series, as_of: pd.Timestamp, lead: int, window_days: int) -> list[dict]:
    start = as_of - pd.Timedelta(days=window_days)
    out = []
    for doc in records:
        if not doc.get("veredito"):
            continue
        emitted = pd.Timestamp(doc["emitido_em"])
        if emitted < start or emitted > as_of:
            continue
        item = next((row for row in doc.get("horas") or [] if row["h"] == lead), None)
        if item is None:
            continue
        target = emitted + pd.Timedelta(hours=lead)
        if target > as_of:
            continue
        value = obs.reindex([target]).iloc[0]
        if not np.isfinite(value):
            continue
        out.append({
            "emitido_em": doc["emitido_em"],
            "cota_cm": doc["cota_cm"],
            "obs": float(value),
            "p50": item["p50"],
            "p10": item["p10"],
            "p90": item["p90"],
            "erro": item["p50"] - float(value),
            "erro_persistencia": doc["cota_cm"] - float(value),
            "cobre": bool(item["p10"] <= float(value) <= item["p90"]),
        })
    return out


def _mae(pairs: list[dict], key: str) -> float | None:
    if not pairs:
        return None
    return round(float(np.mean([abs(row[key]) for row in pairs])), 1)


def score(records: list[dict], obs: pd.Series, as_of: pd.Timestamp | None = None) -> dict:
    obs = obs.dropna()
    as_of = pd.Timestamp(as_of) if as_of is not None else (obs.index.max() if len(obs) else pd.Timestamp.now(tz="UTC"))
    if as_of.tzinfo is None:
        as_of = as_of.tz_localize("UTC")
    windows = {}
    for days in (30, 90):
        block = {}
        for lead in LEADS:
            pairs = _pairs(records, obs, as_of, lead, days)
            block[str(lead)] = {
                "n": len(pairs),
                "mae_cm": _mae(pairs, "erro"),
                "mae_persistencia_cm": _mae(pairs, "erro_persistencia"),
                "cobertura_p10_p90": None if not pairs else round(float(np.mean([row["cobre"] for row in pairs])), 3),
            }
        windows[str(days)] = block
    recent = _pairs(records, obs, as_of, 24, 90)
    recent = list(reversed(recent[-12:]))
    times = []
    for doc in records:
        if doc.get("emitido_em"):
            stamp = pd.Timestamp(doc["emitido_em"])
            times.append(stamp.tz_localize("UTC") if stamp.tzinfo is None else stamp)
    first = min(times) if times else None
    return {
        "ate_utc": as_of.strftime("%Y-%m-%d %H:%M"),
        "janelas": windows,
        "recentes_24h": recent,
        "primeira_emissao": None if first is None else first.tz_convert("America/Sao_Paulo").strftime("%d/%m/%Y"),
        "livro_curto": bool(first is not None and as_of - first < pd.Timedelta(days=30)),
    }


def html_page(summary: dict) -> str:
    def cell(window: str, lead: str, key: str) -> str:
        value = summary["janelas"][window][lead][key]
        return "—" if value is None else str(value)

    rows = []
    for days in ("30", "90"):
        for lead in ("24", "48"):
            rows.append(
                "<tr>"
                f"<td>{days} dias, +{lead} h</td>"
                f"<td>{cell(days, lead, 'n')}</td>"
                f"<td>{cell(days, lead, 'mae_cm')}</td>"
                f"<td>{cell(days, lead, 'mae_persistencia_cm')}</td>"
                f"<td>{cell(days, lead, 'cobertura_p10_p90')}</td>"
                "</tr>"
            )
    recent_rows = []
    for row in summary["recentes_24h"]:
        when = pd.Timestamp(row["emitido_em"]).tz_convert("America/Sao_Paulo").strftime("%d/%m %H:%M")
        recent_rows.append(
            "<tr>"
            f"<td>{html.escape(when)}</td><td>{row['cota_cm']:.0f}</td><td>{row['p50']:.0f}</td>"
            f"<td>{row['obs']:.0f}</td><td>{row['erro']:+.0f}</td>"
            "</tr>"
        )
    recent = "\n".join(recent_rows) or "<tr><td colspan=\"5\">Ainda não há previsão com a hora alvo já observada.</td></tr>"
    published = model.PUBLISHED
    inicio = ""
    if summary.get("primeira_emissao"):
        inicio = f" A primeira emissão gravada é de {html.escape(summary['primeira_emissao'])}."
    curto = " 30 e 90 dias ainda são o mesmo período." if summary.get("livro_curto") else ""
    contexto = (
        f"<p>Estas contas reúnem todas as cotas já comparadas.{inicio}{curto} "
        f"Na faixa de 600 a 1000 cm, o teste de dez/2025 a dez/2026 deu "
        f"{published['mae_faixa_cm']['24']} cm em 24 h, contra "
        f"{published['mae_faixa_persistencia_cm']['24']} cm se a cota ficasse igual.</p>"
    )
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Verificação — Balsa Porto Mauá</title>
<style>
body {{ font: 16px/1.4 system-ui, sans-serif; margin: 0; color: #1a1a1a; }}
.banner {{ background: #1d4e89; color: #fff; padding: 0.7rem; border-radius: 8px; font-weight: 700; }}
main {{ max-width: 40rem; margin: 0 auto; padding: 1rem; }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
th, td {{ text-align: right; padding: 0.3rem; border-bottom: 1px solid #ddd; }}
th:first-child, td:first-child {{ text-align: left; }}
@media (max-width: 559px) {{
  table {{ font-size: 0.82rem; }}
  th, td {{ padding: 0.28rem 0.1rem; }}
  td:nth-child(n+2) {{ white-space: nowrap; }}
}}
a {{ color: #1d4e89; }}
</style>
</head>
<body>
<main>
<p class="banner">Experimental, não oficial. Ferramenta complementar; a referência oficial é o SGB e a Defesa Civil.</p>
<h1>Verificação</h1>
<p>Cada previsão emitida fica gravada e é comparada com a cota que a régua mostrou depois.
O erro é o da mediana. A persistência é “a cota fica igual”. Até {html.escape(summary["ate_utc"])} UTC.</p>
{contexto}
<table>
<thead><tr><th>Janela</th><th>n</th><th>Erro (cm)</th><th>Persistência (cm)</th><th>Cobertura P10–P90</th></tr></thead>
<tbody>
{"".join(rows)}
</tbody>
</table>
<h2>Últimas com 24 h já observadas</h2>
<table>
<thead><tr><th>Emissão</th><th>Cota</th><th>Previsto</th><th>Observado</th><th>Erro</th></tr></thead>
<tbody>
{recent}
</tbody>
</table>
<p><a href="index.html">Voltar ao painel</a></p>
</main>
</body>
</html>
"""


def write_page(path: Path = PAGE, ledger: Path = LEDGER) -> Path:
    obs = data.ana_observed("74720000")
    summary = score(_read(ledger), obs)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_page(summary), encoding="utf-8")
    return path
