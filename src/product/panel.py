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


WIDTH, HEIGHT = 360, 230
LEFT, RIGHT, TOP, BOTTOM = 34, 8, 10, 22
TABLE_HOURS = (6, 12, 24, 48, 72)


def _chart(doc: dict) -> str:
    """SVG só com o que o Python escreve: 7 dias observados e 72 h à frente."""
    hours = doc.get("horas") or []
    observed = doc.get("observado") or []
    if not hours and not observed:
        return ""
    levels = [item["cm"] for item in observed]
    levels += [item["p10"] for item in hours] + [item["p90"] for item in hours]
    levels += [720.0, 800.0]
    lo = min(levels) - 12
    hi = max(levels) + 12
    inner_w = WIDTH - LEFT - RIGHT
    inner_h = HEIGHT - TOP - BOTTOM
    x0, x1 = -168.0, 72.0

    def x(hour: float) -> float:
        return LEFT + inner_w * (hour - x0) / (x1 - x0)

    def y(level: float) -> float:
        return TOP + inner_h * (hi - level) / (hi - lo)

    issued = pd.Timestamp(doc["emitido_em"])
    obs = []
    for item in observed:
        hour = (pd.Timestamp(item["t"]) - issued) / pd.Timedelta(hours=1)
        if -168 <= hour <= 1:
            obs.append((hour, item["cm"]))
    obs_line = " ".join(f"{x(hour):.1f},{y(level):.1f}" for hour, level in obs)
    future = [item for item in hours if item["h"] >= 0]
    band = ""
    median = ""
    dry = ""
    if future:
        band = " ".join(f"{x(item['h']):.1f},{y(item['p90']):.1f}" for item in future)
        band += " " + " ".join(f"{x(item['h']):.1f},{y(item['p10']):.1f}" for item in reversed(future))
        median = " ".join(f"{x(item['h']):.1f},{y(item['p50']):.1f}" for item in future)
        dry_pts = [item for item in future if item.get("sem_chuva")]
        dry = " ".join(f"{x(item['h']):.1f},{y(item['sem_chuva']['p50']):.1f}" for item in dry_pts)
    guides = []
    for level, color in ((800, "#9b1c1c"), (720, "#9a6b12")):
        guides.append(
            f'<line x1="{LEFT}" y1="{y(level):.1f}" x2="{WIDTH - RIGHT}" y2="{y(level):.1f}" '
            f'stroke="{color}" stroke-dasharray="3 3" stroke-width="1"/>'
            f'<text x="{LEFT}" y="{y(level) - 2:.1f}" font-size="10" fill="{color}">{level}</text>'
        )
    labels = []
    for hour, text in ((-168, "7 dias"), (-72, "3 d"), (0, "agora"), (24, "+24"), (48, "+48"), (72, "+72")):
        labels.append(f'<text x="{x(hour):.1f}" y="{HEIGHT - 4}" text-anchor="middle" font-size="10" fill="#444">{text}</text>')
    parts = [f'<svg viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="Cota dos últimos 7 dias e das próximas 72 horas">']
    if band:
        parts.append(f'<polygon fill="#d6e4f5" points="{band}"/>')
    if obs_line:
        parts.append(f'<polyline fill="none" stroke="#5c6b7a" stroke-width="1.5" points="{obs_line}"/>')
    if median:
        parts.append(f'<polyline fill="none" stroke="#1d4e89" stroke-width="2" points="{median}"/>')
    if dry:
        parts.append(f'<polyline fill="none" stroke="#9a6b12" stroke-width="1.5" stroke-dasharray="5 3" points="{dry}"/>')
    parts.extend(guides)
    parts.extend(labels)
    parts.append("</svg>")
    legend = "Cinza: cota observada. Azul: mediana e faixa P10–P90."
    if dry:
        legend += " Tracejado, de 48 a 72 h: sem chuva. Cheio: com a chuva prevista."
    elif doc.get("reserva"):
        legend += " " + doc["reserva"] + "."
    return "\n".join(parts) + f'\n<p class="legend">{html.escape(legend)}</p>'


def _row(label: str, item: dict) -> str:
    return (
        "<tr>"
        f"<td>{html.escape(label)}</td>"
        f"<td>{item['p50']:.0f}</td>"
        f"<td>{item['p10']:.0f}–{item['p90']:.0f}</td>"
        f"<td>{_pct(item['p800'])}</td>"
        "</tr>"
    )


def _table(hours: list[dict]) -> str:
    by_h = {item["h"]: item for item in hours}
    rows = []
    for hour in TABLE_HOURS:
        item = by_h.get(hour)
        if item is None:
            continue
        rows.append(_row(f"+{hour} h", item))
        if item.get("sem_chuva"):
            rows.append(_row(f"+{hour} h sem chuva", item["sem_chuva"]))
    if not rows:
        return ""
    return (
        "<table><thead><tr><th>Hora</th><th>Mediana</th><th>P10–P90</th><th>P(≥ 800)</th></tr></thead><tbody>"
        + "\n".join(rows) + "</tbody></table>"
    )


def _alerts(doc: dict) -> str:
    items = doc.get("alertas") or []
    if not items:
        return "<p class=\"meta\">Nenhum alerta oficial ativo da Defesa Civil para Porto Mauá.</p>"
    rows = []
    for item in items:
        text = item.get("titulo") or "Alerta"
        if item.get("detalhe"):
            text += " — " + item["detalhe"]
        if item.get("quando"):
            text += " (" + item["quando"] + ")"
        rows.append(f"<li>{html.escape(text)}</li>")
    return "<ul>" + "".join(rows) + "</ul>"


def _conference(doc: dict) -> str:
    conf = doc.get("conferencia") or {}
    if conf.get("ana_cm") is None and conf.get("climars_cm") is None:
        return ""
    parts = []
    if conf.get("climars_cm") is not None:
        parts.append(f"ClimaRS {conf['climars_cm']:.0f} cm às {_br(conf.get('climars_lida_em'))}")
    if conf.get("ana_cm") is not None:
        parts.append(f"ANA {conf['ana_cm']:.0f} cm às {_br(conf.get('ana_lida_em'))}")
    diff = conf.get("diferenca_cm")
    extra = f" Diferença {diff:+.0f} cm." if diff is not None else ""
    return f"<p class=\"meta\">Conferência da mesma régua 74720000: {html.escape('; '.join(parts))}.{html.escape(extra)}</p>"


def html_page(doc: dict) -> str:
    cota = "—" if doc.get("cota_cm") is None else f"{doc['cota_cm']:.0f} cm"
    fonte = html.escape(doc.get("cota_fonte") or "ANA")
    travessia = html.escape(doc.get("travessia") or "Travessia incerta nas próximas 24 h")
    word = "incerta"
    for name in ("provável", "improvável", "incerta"):
        if name in (doc.get("travessia") or ""):
            word = name
            break
    css_word = {"provável": "provavel", "improvável": "improvavel", "incerta": "incerta"}[word]
    reserva = ""
    if doc.get("reserva"):
        reserva = f"<p class=\"meta\">Modelo em uso: {html.escape(doc['reserva'])}.</p>"
    skill = doc.get("desempenho_publicado") or {"mae_faixa_cm": {"24": "—"}, "mae_faixa_persistencia_cm": {"24": "—"}}
    limits = "".join(f"<li>{html.escape(text)}</li>" for text in doc.get("limitacoes") or [])
    porque = (
        "A cota da ANA que o modelo usa só entra com 2 h de margem. "
        "Na rodada anterior o arquivo já gravado parecia novo e não era baixado de novo, "
        "então a régua ficava horas atrás do ClimaRS, que é a mesma estação pela SEMA."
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
h2 {{ font-size: 1.05rem; margin: 1rem 0 0.3rem; }}
.banner {{ background: #1d4e89; color: #fff; padding: 0.7rem; border-radius: 8px; font-weight: 700; }}
.cota {{ font-size: 2.4rem; font-weight: 700; margin: 0.2rem 0; }}
.alert {{ background: #9b1c1c; color: #fff; padding: 0.8rem; border-radius: 8px; font-weight: 700; }}
.travessia {{ font-size: 1.25rem; font-weight: 700; margin: 0.4rem 0; }}
.provavel {{ color: #1b7f3a; }}
.incerta {{ color: #8a5a00; }}
.improvavel {{ color: #9b1c1c; }}
svg {{ width: 100%; height: auto; display: block; }}
.legend, .meta, .skill {{ color: #333; font-size: 0.95rem; }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.95rem; }}
th, td {{ text-align: right; padding: 0.35rem 0.3rem; border-bottom: 1px solid #ddd; }}
th:first-child, td:first-child {{ text-align: left; }}
ul {{ padding-left: 1.1rem; }}
a {{ color: #1d4e89; }}
</style>
</head>
<body>
<main>
<p class="banner">Experimental, não oficial. Ferramenta complementar; a referência oficial é o SGB e a Defesa Civil.</p>
<h1>Balsa Porto Mauá–Alba Posse</h1>
<p class="travessia {css_word}">{travessia}</p>
<p id="aviso-atraso" class="alert" role="alert" hidden>Dados atrasados. A previsão abaixo continua visível.</p>
<p class="cota">{html.escape(cota)}</p>
<p id="idade" class="meta" data-lido="{html.escape(doc.get("cota_lida_em") or "")}">Leitura de {_br(doc.get("cota_lida_em"))}, fonte {fonte}.</p>
<p class="meta">Previsão emitida às {_br(doc.get("emitido_em"))} (horário de Brasília).</p>
{_conference(doc)}
{reserva}
<p class="meta">{html.escape(porque)}</p>
{_chart(doc)}
{_table(doc.get("horas") or [])}
<p class="skill">No teste de dez/2025 a dez/2026, o erro típico em 24 h na faixa de decisão foi {skill["mae_faixa_cm"]["24"]} cm, contra {skill["mae_faixa_persistencia_cm"]["24"]} cm se a cota ficasse igual. De 36 a 72 h a faixa cobre menos que o alvo.</p>
<h2>Alertas da Defesa Civil</h2>
{_alerts(doc)}
<h2>Limitações</h2>
<ul>{limits}</ul>
<h2>Fontes</h2>
<ul>
<li><a href="https://clima.rs.gov.br">ClimaRS</a>, portal oficial do RS</li>
<li><a href="https://sace.sgb.gov.br/uruguai/">SGB SACE Uruguai</a></li>
<li>Alertas por SMS da Defesa Civil: envie o CEP para 40199</li>
<li><a href="verificacao.html">Verificação das previsões já emitidas</a></li>
</ul>
</main>
<script>
(function () {{
  var el = document.getElementById("idade");
  var aviso = document.getElementById("aviso-atraso");
  var iso = el.getAttribute("data-lido");
  if (!iso) return;
  var horas = (Date.now() - new Date(iso).getTime()) / 3600000;
  var texto = (Math.round(horas * 10) / 10).toFixed(1).replace(".", ",");
  el.textContent = el.textContent + " Há " + texto + " h, contadas ao abrir a página.";
  if (horas > 3) aviso.hidden = false;
}})();
</script>
</body>
</html>
"""


def write(doc: dict, path: Path = PAGE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_page(doc), encoding="utf-8")
    return path

