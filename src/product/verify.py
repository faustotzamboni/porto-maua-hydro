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
from src.product import model, panel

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


PLACAR_LEADS = (24, 48, 72)
PLACAR_DAYS = 30
STOP_CM = panel.STOP_CM


def placar(records: list[dict], obs: pd.Series, as_of: pd.Timestamp | None = None) -> dict:
    """Previsto contra o que a régua mostrou, para 24, 48 e 72 h antes. Só emissões publicadas, sem refazer nenhuma."""
    obs = obs.dropna()
    if obs.empty:
        return {}
    as_of = obs.index.max() if as_of is None else pd.Timestamp(as_of)
    out = {}
    for lead in PLACAR_LEADS:
        by_target = {}
        for row in _pairs(records, obs, as_of, lead, PLACAR_DAYS):
            by_target[pd.Timestamp(row["emitido_em"]) + pd.Timedelta(hours=lead)] = row
        if not by_target:
            continue
        rows = [by_target[t] for t in sorted(by_target)]
        times = sorted(by_target)
        peak_at = max(times, key=lambda t: by_target[t]["obs"])
        # Última vez em que o rio passou da cota de parada: é o que decide a travessia.
        crossings = [b for a, b in zip(times, times[1:]) if by_target[a]["obs"] < STOP_CM <= by_target[b]["obs"]]
        cross_at = crossings[-1] if crossings else None
        out[str(lead)] = {
            "n": len(rows),
            "erro_cm": _mae(rows, "erro"),
            "erro_igual_cm": _mae(rows, "erro_persistencia"),
            "na_faixa": sum(row["cobre"] for row in rows) / len(rows),
            "pico": {"t": peak_at, "obs": by_target[peak_at]["obs"], "p50": by_target[peak_at]["p50"]},
            "maior_previsto": max(row["p50"] for row in rows),
            "passou": None if cross_at is None else {"t": cross_at, "p50": by_target[cross_at]["p50"]},
            "pontos": [(t, by_target[t]["p50"], by_target[t]["p10"], by_target[t]["p90"]) for t in sorted(by_target)],
        }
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
        if value is None:
            return "—"
        return f"{100 * value:.0f}%" if key == "cobertura_p10_p90" else f"{value:.0f}"

    rows = []
    for days in ("30", "90"):
        for lead in ("24", "48"):
            rows.append(
                "<tr>"
                f"<td>Últimos {days} dias<small>{lead} h antes</small></td>"
                f"<td>{cell(days, lead, 'n')}</td>"
                f"<td class=\"forte\">{cell(days, lead, 'mae_cm')}</td>"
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
    ate = pd.Timestamp(summary["ate_utc"], tz="UTC").tz_convert("America/Sao_Paulo").strftime("%d/%m/%Y, %Hh")
    inicio = ""
    if summary.get("primeira_emissao"):
        inicio = f" A primeira emissão gravada é de {html.escape(summary['primeira_emissao'])}."
    curto = " 30 e 90 dias ainda são o mesmo período." if summary.get("livro_curto") else ""
    return panel.head(
        "Verificação das previsões, balsa Porto Mauá",
        "Quanto cada previsão da cota em Porto Mauá errou, comparada com o que a régua marcou depois.",
    ) + f"""<body>
<header class="topo"><div class="miolo">
<h1>Balsa Porto Mauá–Alba Posse</h1>
<nav><a href="index.html">Voltar ao painel</a></nav>
</div></header>
<div class="nota-oficial"><div class="miolo">{panel.OFFICIAL}</div></div>
<main>
<section class="parte"><div class="miolo">
<h2>Verificação das previsões</h2>
<p>Cada previsão emitida fica gravada e é comparada com a cota que a régua mostrou depois. O erro é a distância média entre as duas, em cm. A coluna “cota igual” mostra quanto erraria quem só repetisse a cota do dia. Contas até {ate}.</p>
<p>Estas contas reúnem todas as cotas já comparadas.{inicio}{curto} Na faixa de 600 a 1000 cm, o teste de dez/2025 a dez/2026 deu {published['mae_faixa_cm']['24']} cm em 24 h, contra {published['mae_faixa_persistencia_cm']['24']} cm se a cota ficasse igual.</p>
<table style="margin-top:20px">
<thead><tr><th>Período</th><th>Previsões</th><th>Erro (cm)</th><th>Cota igual (cm)</th><th>Dentro da faixa provável</th></tr></thead>
<tbody>
{"".join(rows)}
</tbody>
</table>
</div></section>
<section class="parte"><div class="miolo">
<h2>As últimas, feitas 24 h antes</h2>
<table style="margin-top:14px">
<thead><tr><th>Feita em</th><th>Cota na hora</th><th>Previsto</th><th>Régua marcou</th><th>Erro</th></tr></thead>
<tbody>
{recent}
</tbody>
</table>
</div></section>
</main>
{panel.footer()}</body>
</html>
"""


def write_page(path: Path = PAGE, ledger: Path = LEDGER, obs: pd.Series | None = None) -> Path:
    """``obs``: o histórico guardado. Sem ele vale o disco, que no Actions não tem os meses fechados depois do último envio."""
    obs = data.ana_observed("74720000") if obs is None else obs
    summary = score(_read(ledger), obs)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_page(summary), encoding="utf-8")
    return path
