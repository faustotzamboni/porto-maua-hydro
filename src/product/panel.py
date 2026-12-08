"""Painel estático, legível no celular, a partir do JSON da previsão."""

from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

from src.product import model

PAGE = model.ROOT / "site" / "index.html"
WIDTH, HEIGHT = 360, 210
LEFT, RIGHT, TOP, BOTTOM = 38, 8, 12, 24


def _br(iso: str | None) -> str:
    if not iso:
        return "—"
    return pd.Timestamp(iso).tz_convert("America/Sao_Paulo").strftime("%d/%m %H:%M")


def _pct(value: float) -> str:
    if value < 0.005:
        return "abaixo de 1%"
    return f"{value * 100:.0f}%"


def _one_chance(value: float, hour: int, level: int) -> str:
    if value < 0.005:
        return f"a chance de passar de {level} cm fica abaixo de 1%"
    return f"a maior chance de passar de {level} cm é {_pct(value)}, por volta de +{hour} h"


def _chance(hours: list[dict]) -> str:
    window = [item for item in hours if 1 <= item["h"] <= 24]
    if not window:
        return ""
    top = max(window, key=lambda item: item["p800"])
    attention = max(window, key=lambda item: item["p720"])
    return (
        f"Nas próximas 24 h, {_one_chance(top['p800'], top['h'], 800)}. "
        f"{_one_chance(attention['p720'], attention['h'], 720).capitalize()}."
    )


def _chart(hours: list[dict], rain: bool) -> str:
    levels = [item["p10"] for item in hours] + [item["p90"] for item in hours]
    lo = min(levels) - 15
    hi = max(levels) + 15
    if hi - lo < 40:
        mid = (hi + lo) / 2
        lo, hi = mid - 20, mid + 20
    inner_w = WIDTH - LEFT - RIGHT
    inner_h = HEIGHT - TOP - BOTTOM

    def x(hour: int) -> float:
        return LEFT + inner_w * hour / 72

    def y(level: float) -> float:
        return TOP + inner_h * (hi - level) / (hi - lo)

    band = " ".join(f"{x(item['h']):.1f},{y(item['p90']):.1f}" for item in hours)
    band += " " + " ".join(f"{x(item['h']):.1f},{y(item['p10']):.1f}" for item in reversed(hours))
    median = " ".join(f"{x(item['h']):.1f},{y(item['p50']):.1f}" for item in hours)
    dry = [item for item in hours if item["sem_chuva"]]
    dry_line = " ".join(f"{x(item['h']):.1f},{y(item['sem_chuva']['p50']):.1f}" for item in dry)
    guides = []
    for level, color in ((800, "#9b1c1c"), (720, "#9a6b12")):
        if lo < level < hi:
            guides.append(
                f'<line x1="{LEFT}" y1="{y(level):.1f}" x2="{WIDTH - RIGHT}" y2="{y(level):.1f}" '
                f'stroke="{color}" stroke-dasharray="3 3" stroke-width="1"/>'
                f'<text x="{WIDTH - RIGHT}" y="{y(level) - 2:.1f}" text-anchor="end" font-size="10" fill="{color}">{level}</text>'
            )
    labels = []
    for hour in (0, 24, 48, 72):
        labels.append(f'<text x="{x(hour):.1f}" y="{HEIGHT - 6}" text-anchor="middle" font-size="10" fill="#444">{hour}h</text>')
    y_labels = []
    for level in (lo, (lo + hi) / 2, hi):
        y_labels.append(
            f'<text x="{LEFT - 4}" y="{y(level) + 3:.1f}" text-anchor="end" font-size="10" fill="#444">{level:.0f}</text>'
        )
    dry_svg = ""
    if dry_line:
        dry_svg = f'<polyline fill="none" stroke="#9a6b12" stroke-width="1.5" stroke-dasharray="5 3" points="{dry_line}"/>'
    legend = "Faixa P10–P90 e mediana."
    if rain:
        legend += " A linha tracejada, de 48 a 72 h, é sem chuva."
    elif dry:
        legend += " Chuva prevista indisponível: a linha cheia não a usa. A tracejada é o cenário sem chuva."
    return (
        f'<svg viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="Cota prevista nas próximas 72 horas">\n'
        f'<polygon fill="#d6e4f5" points="{band}"/>\n'
        f'<polyline fill="none" stroke="#1d4e89" stroke-width="2" points="{median}"/>\n'
        f"{dry_svg}\n" + "\n".join(guides) + "\n" + "\n".join(labels) + "\n" + "\n".join(y_labels) + "\n</svg>\n"
        f'<p class="legend">{html.escape(legend)}</p>'
    )


def _table(hours: list[dict]) -> str:
    rows = []
    for item in hours:
        if item["h"] % 6 != 0:
            continue
        dry = "—"
        if item["sem_chuva"]:
            dry = f"{item['sem_chuva']['p50']:.0f} ({item['sem_chuva']['p10']:.0f}–{item['sem_chuva']['p90']:.0f})"
        rows.append(
            "<tr>"
            f"<td>+{item['h']} h</td>"
            f"<td>{item['p50']:.0f}</td>"
            f"<td>{item['p10']:.0f}–{item['p90']:.0f}</td>"
            f"<td>{_pct(item['p800'])}</td>"
            f"<td>{dry}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>Hora</th><th>Mediana</th><th>P10–P90</th><th>P(≥ 800)</th>"
        "<th>Sem chuva</th></tr></thead><tbody>"
        + "\n".join(rows) + "</tbody></table>"
    )


def html_page(doc: dict) -> str:
    cota = "—" if doc["cota_cm"] is None else f"{doc['cota_cm']:.0f} cm"
    banner = ""
    if not doc["veredito"]:
        banner = (
            '<p class="alert" role="alert">Dados atrasados. Sem veredito. '
            f'A última leitura usada tem {doc["idade_horas"] if doc["idade_horas"] is not None else "mais de 3"} h.</p>'
        )
    body = ""
    if doc["veredito"] and doc["horas"]:
        body = _chance(doc["horas"]) 
        body = f"<p class=\"chance\">{html.escape(body)}</p>\n" + _chart(doc["horas"], doc["chuva_prevista"]) + _table(doc["horas"])
    skill = doc["desempenho_publicado"]
    limits = "".join(f"<li>{html.escape(text)}</li>" for text in doc["limitacoes"])
    gauge_note = ""
    gauge_end = doc.get("chuva_observada_ate_utc")
    if gauge_end and doc.get("emitido_em"):
        late = pd.Timestamp(doc["emitido_em"]) - pd.Timestamp(gauge_end, tz="UTC")
        if late > pd.Timedelta(hours=24):
            gauge_note = (
                f'<p class="meta">Chuva observada nos postos só até {_br(pd.Timestamp(gauge_end, tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ"))}. '
                "Nas horas seguintes o modelo usa a mediana do treino.</p>"
            )
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Balsa Porto Mauá</title>
<style>
body {{ font: 16px/1.4 system-ui, sans-serif; margin: 0; color: #1a1a1a; background: #fff; }}
main {{ max-width: 40rem; margin: 0 auto; padding: 1rem; }}
h1 {{ font-size: 1.15rem; margin: 0 0 0.4rem; }}
.banner {{ background: #1d4e89; color: #fff; padding: 0.7rem; border-radius: 8px; font-weight: 700; }}
.cota {{ font-size: 2.4rem; font-weight: 700; margin: 0.2rem 0; }}
.alert {{ background: #9b1c1c; color: #fff; padding: 0.8rem; border-radius: 8px; font-weight: 700; }}
.chance {{ font-size: 1.05rem; }}
svg {{ width: 100%; height: auto; }}
.legend, .meta, .skill {{ color: #333; font-size: 0.95rem; }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
th, td {{ text-align: right; padding: 0.25rem 0.3rem; border-bottom: 1px solid #ddd; }}
th:first-child, td:first-child {{ text-align: left; }}
ul {{ padding-left: 1.1rem; }}
a {{ color: #1d4e89; }}
</style>
</head>
<body>
<main>
<p class="banner">Experimental, não oficial. Ferramenta complementar; a referência oficial é o SGB e a Defesa Civil.</p>
<h1>Balsa Porto Mauá–Alba Posse</h1>
{banner}
<p class="cota">{html.escape(cota)}</p>
<p class="meta">Leitura de {_br(doc["cota_lida_em"])} (horário de Brasília).
Atualização da previsão: {_br(doc["emitido_em"])}.</p>
{body}
{gauge_note}
<p class="skill">No teste de dez/2025 a dez/2026, o erro típico em 24 h na faixa de decisão foi {skill["mae_faixa_cm"]["24"]} cm, contra {skill["mae_faixa_persistencia_cm"]["24"]} cm se a cota ficasse igual. De 36 a 72 h a faixa cobre menos que o alvo.</p>
<h2>Limitações</h2>
<ul>{limits}</ul>
<p><a href="verificacao.html">Verificação das previsões já emitidas</a></p>
</main>
</body>
</html>
"""


def write(doc: dict, path: Path = PAGE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_page(doc), encoding="utf-8")
    return path
