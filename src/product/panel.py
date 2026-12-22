"""Painel estático, legível no celular, a partir do JSON da previsão."""

from __future__ import annotations

import html
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.product import model

PAGE = model.ROOT / "site" / "index.html"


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


TABLE_HOURS = (6, 12, 24, 48, 72)
TZ = "America/Sao_Paulo"
DAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
PAST_H, AHEAD_H = 72, 72
STOP_CM, ATTENTION_CM = 800, 720
# Abaixo disso a escala não vai até 800 cm e o rio observado não fica achatado no fundo.
SHOW_STOP_FROM_CM = 600
MIN_SPAN_CM = 200

# Um SVG por largura de tela: num viewBox só, o texto sai minúsculo no celular ou enorme no PC.
LAYOUTS = {
    "estreito": {"width": 360, "left": 32, "right": 8, "top": 12, "bottom": 34, "unit_per_cm": 0.42,
                 "min_h": 180, "max_h": 300, "font": 11, "tick_font": 9.5, "hour_step": 12, "day": "%a %d"},
    "largo": {"width": 600, "left": 40, "right": 10, "top": 14, "bottom": 38, "unit_per_cm": 0.55,
              "min_h": 220, "max_h": 380, "font": 12, "tick_font": 10.5, "hour_step": 6, "day": "%a %d/%m"},
}
COLORS = {"obs": "#4a5663", "median": "#1d4e89", "band": "#cfe0f3", "dry": "#9a6b12", "stop": "#9b1c1c",
          "stop_zone": "#fbe5e5", "attention": "#b07d1a", "grid": "#e4e7eb", "day": "#c4cad1", "text": "#3a3a3a"}


def _local(ts: pd.Timestamp) -> pd.Timestamp:
    return pd.Timestamp(ts).tz_convert(TZ)


def _day_label(ts: pd.Timestamp, fmt: str) -> str:
    local = _local(ts)
    return fmt.replace("%a", DAYS[local.weekday()]).replace("%d", f"{local.day:02d}").replace("%m", f"{local.month:02d}")


def _when_label(ts: pd.Timestamp) -> str:
    local = _local(ts)
    return f"{DAYS[local.weekday()]} {local:%d/%m}, {local.hour}h" + (f"{local.minute:02d}" if local.minute else "")


def _series(doc: dict) -> dict:
    """Pontos do gráfico em horas desde a emissão: observado, faixa, mediana e sem chuva."""
    issued = pd.Timestamp(doc["emitido_em"])
    obs = []
    for item in doc.get("observado") or []:
        t = pd.Timestamp(item["t"])
        hour = (t - issued) / pd.Timedelta(hours=1)
        if -PAST_H <= hour <= 0.5:
            obs.append((hour, float(item["cm"]), t))
    future = [item for item in doc.get("horas") or [] if 0 <= item["h"] <= AHEAD_H]
    dry = [(item["h"], item["sem_chuva"]) for item in future if item.get("sem_chuva")]
    if dry:
        start = next((item for item in future if item["h"] == dry[0][0] - 1), None)
        if start is not None:
            dry.insert(0, (start["h"], start))
    now = None
    if doc.get("cota_cm") is not None and doc.get("cota_lida_em"):
        t = pd.Timestamp(doc["cota_lida_em"])
        now = ((t - issued) / pd.Timedelta(hours=1), float(doc["cota_cm"]), t)
    return {"issued": issued, "obs": obs, "future": future, "dry": dry, "now": now}


def _scale(series: dict) -> tuple[float, float, bool]:
    levels = [level for _h, level, _t in series["obs"]]
    levels += [item["p10"] for item in series["future"]] + [item["p90"] for item in series["future"]]
    levels += [item["p50"] for _h, item in series["dry"]]
    if series["now"]:
        levels.append(series["now"][1])
    lo = max(0.0, np.floor((min(levels) - 25) / 50) * 50)
    hi = max(levels)
    show_stop = hi >= SHOW_STOP_FROM_CM
    top = np.ceil((hi + 25) / 50) * 50
    if show_stop:
        top = max(top, STOP_CM + 50)
    if top - lo < MIN_SPAN_CM:
        lo = max(0.0, top - MIN_SPAN_CM)
        top = max(top, lo + MIN_SPAN_CM)
    return float(lo), float(top), show_stop


def _halo(text: str, x: float, y: float, size: float, color: str, anchor: str = "start", weight: str = "400",
          css: str = "") -> str:
    cls = f' class="{css}"' if css else ""
    return (f'<text{cls} x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}" '
            f'font-weight="{weight}" stroke="#fff" stroke-width="3" stroke-linejoin="round" paint-order="stroke">'
            f'{html.escape(text)}</text>')


def _svg(doc: dict, series: dict, name: str, lay: dict) -> tuple[str, list]:
    lo, top, show_stop = _scale(series)
    font, tick = lay["font"], lay["tick_font"]
    extra_top = 0 if show_stop else font + 6
    inner_h = float(np.clip((top - lo) * lay["unit_per_cm"], lay["min_h"], lay["max_h"]))
    y_top = lay["top"] + extra_top
    width = lay["width"]
    height = y_top + inner_h + lay["bottom"]
    x_left, x_right = lay["left"], width - lay["right"]
    issued = series["issued"]

    def x(hour: float) -> float:
        return x_left + (x_right - x_left) * (hour + PAST_H) / (PAST_H + AHEAD_H)

    def y(level: float) -> float:
        return y_top + inner_h * (top - level) / (top - lo)

    def pts(pairs) -> str:
        return " ".join(f"{x(h):.1f},{y(v):.1f}" for h, v in pairs)

    out = [f'<svg class="grafico" data-layout="{name}" viewBox="0 0 {width} {height:.0f}" role="img" '
           f'aria-label="Cota observada nos últimos 3 dias e prevista nas próximas 72 horas" '
           f'data-t0="{int((issued - pd.Timedelta(hours=PAST_H)).timestamp() * 1000)}" '
           f'data-t1="{int((issued + pd.Timedelta(hours=AHEAD_H)).timestamp() * 1000)}" '
           f'data-x0="{x_left}" data-x1="{x_right}">']
    if show_stop:
        out.append(f'<rect x="{x_left}" y="{y_top:.1f}" width="{x_right - x_left}" height="{y(STOP_CM) - y_top:.1f}" '
                   f'fill="{COLORS["stop_zone"]}"/>')
    level = np.ceil(lo / 100) * 100
    while level <= top:
        color = COLORS["stop"] if level == STOP_CM else COLORS["text"]
        weight = "700" if level == STOP_CM else "400"
        if level != STOP_CM:
            out.append(f'<line x1="{x_left}" x2="{x_right}" y1="{y(level):.1f}" y2="{y(level):.1f}" stroke="{COLORS["grid"]}"/>')
        out.append(f'<text x="{x_left - 4}" y="{y(level) + tick * 0.35:.1f}" font-size="{tick}" fill="{color}" '
                   f'text-anchor="end" font-weight="{weight}">{int(level)}</text>')
        level += 100
    out.append(f'<text x="{x_left - 4}" y="{y_top - 3:.1f}" font-size="{tick}" fill="{COLORS["text"]}" text-anchor="end">cm</text>')
    if not show_stop:
        out.append(f'<text x="{x_left - 4}" y="{lay["top"] + font * 0.4:.1f}" font-size="{tick}" fill="{COLORS["stop"]}" '
                   f'text-anchor="end" font-weight="700">800</text>')
        out.append(_halo("↑ paralisação, acima da escala", x_left + 4, lay["top"] + font * 0.4, tick, COLORS["stop"]))
    # Eixo do tempo, na hora de Brasília: marca a cada hour_step e o dia embaixo, no meio-dia.
    t0 = issued - pd.Timedelta(hours=PAST_H)
    t1 = issued + pd.Timedelta(hours=AHEAD_H)
    tick_t = _local(t0).ceil("h")
    while tick_t.hour % lay["hour_step"]:
        tick_t += pd.Timedelta(hours=1)
    base_y = y_top + inner_h
    while tick_t <= _local(t1):
        hour = (tick_t - issued) / pd.Timedelta(hours=1)
        xx = x(hour)
        midnight = tick_t.hour == 0
        out.append(f'<line x1="{xx:.1f}" x2="{xx:.1f}" y1="{y_top:.1f}" y2="{base_y + (5 if midnight else 3):.1f}" '
                   f'stroke="{COLORS["day"] if midnight else COLORS["grid"]}"/>')
        out.append(f'<text x="{xx:.1f}" y="{base_y + tick + 4:.1f}" font-size="{tick}" fill="{COLORS["text"]}" '
                   f'text-anchor="middle">{tick_t.hour}h</text>')
        if tick_t.hour == 12:
            out.append(f'<text x="{xx:.1f}" y="{base_y + 2 * tick + 9:.1f}" font-size="{tick}" fill="{COLORS["text"]}" '
                       f'text-anchor="middle" font-weight="700">{_day_label(tick_t, lay["day"])}</text>')
        tick_t += pd.Timedelta(hours=lay["hour_step"])
    if show_stop:
        out.append(f'<line x1="{x_left}" x2="{x_right}" y1="{y(STOP_CM):.1f}" y2="{y(STOP_CM):.1f}" '
                   f'stroke="{COLORS["stop"]}" stroke-width="1.2"/>')
        out.append(_halo("paralisação", x_left + 4, y(STOP_CM) - 4, tick, COLORS["stop"]))
    if lo < ATTENTION_CM < top:
        out.append(f'<line x1="{x_left}" x2="{x_right}" y1="{y(ATTENTION_CM):.1f}" y2="{y(ATTENTION_CM):.1f}" '
                   f'stroke="{COLORS["attention"]}" stroke-dasharray="4 3"/>')
        out.append(_halo("atenção 720", x_left + 4, y(ATTENTION_CM) - 4, tick, COLORS["attention"]))
    future = series["future"]
    if future:
        upper = [(item["h"], item["p90"]) for item in future]
        lower = [(item["h"], item["p10"]) for item in reversed(future)]
        out.append(f'<polygon fill="{COLORS["band"]}" fill-opacity="0.85" points="{pts(upper + lower)}"/>')
    obs_pairs = [(h, v) for h, v, _t in series["obs"]]
    if series["now"] and (not obs_pairs or series["now"][0] > obs_pairs[-1][0]):
        obs_pairs.append(series["now"][:2])
    if obs_pairs:
        out.append(f'<polyline fill="none" stroke="{COLORS["obs"]}" stroke-width="2" stroke-linejoin="round" '
                   f'points="{pts(obs_pairs)}"/>')
    if series["dry"]:
        out.append(f'<polyline fill="none" stroke="{COLORS["dry"]}" stroke-width="2" stroke-dasharray="6 4" '
                   f'points="{pts([(h, item["p50"]) for h, item in series["dry"]])}"/>')
    if future:
        out.append(f'<polyline fill="none" stroke="{COLORS["median"]}" stroke-width="2.4" stroke-linejoin="round" '
                   f'points="{pts([(item["h"], item["p50"]) for item in future])}"/>')
    out.append(f'<line class="agora" x1="{x(0):.1f}" x2="{x(0):.1f}" y1="{y_top:.1f}" y2="{base_y:.1f}" '
               f'stroke="#111" stroke-width="1.2" stroke-dasharray="2 2"/>')
    out.append(_halo("agora", x(0), y_top + font, tick, "#111", "middle", "700", "agora-rotulo"))
    if series["now"]:
        hour, level, _t = series["now"]
        out.append(f'<circle cx="{x(hour):.1f}" cy="{y(level):.1f}" r="4" fill="{COLORS["obs"]}" stroke="#fff" stroke-width="1.5"/>')
        out.append(_halo(f"{level:.0f} cm", x(hour) - 7, y(level) - 8, font, "#111", "end", "700"))
    if future:
        last = future[-1]
        rain_name = "chuva" if name == "estreito" else "com chuva prevista"
        ends = [(rain_name if doc.get("chuva_prevista") else "mediana", last["p50"], COLORS["median"])]
        if series["dry"]:
            ends.append(("sem chuva", series["dry"][-1][1]["p50"], COLORS["dry"]))
        ends.sort(key=lambda item: -item[1])
        gap = font + 3
        y_end = [y(level) for _label, level, _c in ends]
        if len(ends) == 1:
            ys = [y_end[0] - (font + 2)]
        else:
            ys = [y_end[0] - (font + 4), y_end[1] + font + 4]
            if ys[1] - ys[0] < gap:
                mid = (ys[0] + ys[1]) / 2
                ys = [mid - gap / 2, mid + gap / 2]
        for (label, level, color), yy in zip(ends, ys):
            yy = float(np.clip(yy, y_top + font, base_y - 3))
            out.append(_halo(f"{label}: {level:.0f} cm", x_right - 2, yy, font, color, "end", "700"))
    out.append(f'<line class="cursor" x1="0" x2="0" y1="{y_top:.1f}" y2="{base_y:.1f}" stroke="#111" '
               f'stroke-width="1" style="display:none"/>')
    out.append('<circle class="cursor-ponto" r="4.5" fill="#fff" stroke="#111" stroke-width="2" style="display:none"/>')
    out.append(f'<rect x="{x_left}" y="{y_top:.1f}" width="{x_right - x_left}" height="{inner_h:.1f}" fill="transparent"/>')
    out.append("</svg>")
    points = []
    for hour, level, t in series["obs"]:
        points.append([round(x(hour), 1), round(y(level), 1), _when_label(t), f"Observado: {level:.0f} cm"])
    for item in future:
        t = issued + pd.Timedelta(hours=item["h"])
        lines = [f"{_when_label(t)} (+{item['h']} h)", f"Mediana: {item['p50']:.0f} cm",
                 f"Faixa P10–P90: {item['p10']:.0f}–{item['p90']:.0f} cm",
                 f"Chance de passar de 800 cm: {_pct(item['p800'])}"]
        if item.get("sem_chuva"):
            lines.append(f"Sem chuva: {item['sem_chuva']['p50']:.0f} cm")
        points.append([round(x(item["h"]), 1), round(y(item["p50"]), 1), *lines])
    return "\n".join(out), points


def _chart(doc: dict) -> str:
    """Dois SVG escritos aqui (celular e PC) e os pontos da dica, lidos pelo script da página."""
    series = _series(doc)
    if not series["future"] and not series["obs"]:
        return ""
    blocks, data = [], {}
    for name, lay in LAYOUTS.items():
        svg, points = _svg(doc, series, name, lay)
        data[name] = points
        blocks.append(f'<div class="grafico-caixa {name}">\n{svg}\n<div class="dica" hidden></div>\n</div>')
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    legend = "Cinza: a régua até agora. Azul: o previsto. Toque para ver o valor."
    if series["dry"]:
        legend += " Tracejado: se não chover."
    return ("\n".join(blocks) + f'\n<script type="application/json" id="dados-grafico">{payload}</script>'
            + f'\n<p class="legend">{html.escape(legend)}</p>')


def _row(label: str, item: dict) -> str:
    return (
        "<tr>"
        f"<td>{html.escape(label)}</td>"
        f"<td>{item['p50']:.0f}</td>"
        f"<td>{item['p10']:.0f}–{item['p90']:.0f}</td>"
        f"<td>{_pct(item['p800'])}</td>"
        "</tr>"
    )


def _plain_chance(hours: list[dict]) -> str:
    window = [item for item in hours if 1 <= item["h"] <= 24]
    if not window:
        return ""
    top = max(window, key=lambda item: item["p800"])
    if top["p800"] < 0.005:
        return "Nas próximas 24 h, a chance de passar de 800 cm fica abaixo de 1%."
    return (
        f"Nas próximas 24 h, a chance de passar de 800 cm chega a {_pct(top['p800'])}, "
        f"por volta de +{top['h']} h."
    )


def _plain_table(hours: list[dict]) -> str:
    by_h = {item["h"]: item for item in hours}
    rows = []
    for hour in TABLE_HOURS:
        item = by_h.get(hour)
        if item is None:
            continue
        rows.append(
            "<tr>"
            f"<td>Em {hour} h</td>"
            f"<td>{item['p50']:.0f} cm</td>"
            f"<td>{_pct(item['p800'])}</td>"
            "</tr>"
        )
    if not rows:
        return ""
    return (
        "<table class=\"simples\"><thead><tr><th>Quando</th><th>Cota</th><th>Passar de 800</th></tr></thead><tbody>"
        + "\n".join(rows) + "</tbody></table>"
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
    return f"<p class=\"meta\">Mesma régua: {html.escape('; '.join(parts))}.{html.escape(extra)}</p>"


def html_page(doc: dict) -> str:
    cota = "—" if doc.get("cota_cm") is None else f"{doc['cota_cm']:.0f} cm"
    fonte = html.escape(doc.get("cota_fonte") or "ANA")
    sem_previsao = not doc.get("horas")
    travessia = html.escape(doc.get("travessia") or "Travessia incerta nas próximas 24 h")
    word = "incerta"
    for name in ("provável", "improvável", "incerta"):
        if name in (doc.get("travessia") or ""):
            word = name
            break
    css_word = {"provável": "provavel", "improvável": "improvavel", "incerta": "incerta"}[word]
    sem_previsao_html = ""
    if sem_previsao:
        # Em 19/12/2026 a página saiu sem horas e dizia "incerta", como se fosse uma previsão.
        travessia, css_word = "Sem previsão nesta hora", "sem"
        sem_previsao_html = (
            '<p class="meta">As réguas da ANA que a previsão usa não responderam nesta hora. '
            "A cota abaixo é a última leitura disponível. A previsão volta sozinha quando a ANA responder; "
            "o painel tenta de novo a cada hora.</p>"
        )
    if doc.get("previsao_de"):
        sem_previsao_html = (
            f'<p class="meta">Previsão feita em {_br(doc["previsao_de"])}. A ANA não respondeu desde então, '
            "e o painel tenta de novo a cada hora.</p>"
        )
    reserva = ""
    if doc.get("reserva"):
        reserva = f"<p class=\"meta\">Modelo em uso: {html.escape(doc['reserva'])}.</p>"
    skill = doc.get("desempenho_publicado") or {"mae_faixa_cm": {"24": "—"}, "mae_faixa_persistencia_cm": {"24": "—"}}
    limits = "".join(f"<li>{html.escape(text)}</li>" for text in doc.get("limitacoes") or [])
    chance = _plain_chance(doc.get("horas") or [])
    chance_html = f'<p class="chance">{html.escape(chance)}</p>' if chance else ""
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
.sem {{ color: #555; }}
.improvavel {{ color: #9b1c1c; }}
svg {{ width: 100%; height: auto; display: block; font-family: inherit; }}
.grafico-caixa {{ position: relative; margin: 0.6rem 0 0.2rem; touch-action: pan-y; user-select: none; -webkit-user-select: none; }}
.grafico-caixa.largo {{ display: none; }}
@media (min-width: 560px) {{ .grafico-caixa.estreito {{ display: none; }} .grafico-caixa.largo {{ display: block; }} }}
.dica {{ position: absolute; top: 0.4rem; background: rgba(255,255,255,0.96); border: 1px solid #9aa5b1; border-radius: 6px;
  padding: 0.35rem 0.5rem; font-size: 0.85rem; line-height: 1.3; pointer-events: none; box-shadow: 0 1px 4px rgba(0,0,0,0.15); max-width: 62%; }}
.dica b {{ display: block; }}
.legend, .meta, .skill {{ color: #333; font-size: 0.95rem; }}
.chance {{ font-size: 1.05rem; margin: 0.8rem 0 0.4rem; }}
details.mais {{ margin-top: 1.4rem; border-top: 1px solid #ddd; }}
details.mais > summary {{ font-weight: 700; font-size: 1.05rem; cursor: pointer; padding: 0.7rem 0; }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.95rem; }}
th, td {{ text-align: right; padding: 0.35rem 0.3rem; border-bottom: 1px solid #ddd; }}
th:first-child, td:first-child {{ text-align: left; }}
@media (max-width: 559px) {{
  table {{ font-size: 0.82rem; }}
  th, td {{ padding: 0.3rem 0.12rem; }}
  td:nth-child(n+2) {{ white-space: nowrap; }}
}}
ul {{ padding-left: 1.1rem; }}
a {{ color: #1d4e89; }}
</style>
</head>
<body>
<main>
<p class="banner">Experimental, não oficial. Ferramenta complementar; a referência oficial é o SGB e a Defesa Civil.</p>
<h1>Balsa Porto Mauá–Alba Posse</h1>
<p class="travessia {css_word}">{travessia}</p>
{sem_previsao_html}
<p id="aviso-atraso" class="alert" role="alert" hidden>Dados atrasados. A previsão abaixo continua visível.</p>
<p class="cota">{html.escape(cota)}</p>
<p id="idade" class="meta" data-lido="{html.escape(doc.get("cota_lida_em") or "")}">Leitura de {_br(doc.get("cota_lida_em"))}, {fonte}.</p>
{_chart(doc)}
{chance_html}
{_plain_table(doc.get("horas") or [])}
<details class="mais">
<summary>Mais detalhes</summary>
<p class="meta">Previsão emitida às {_br(doc.get("emitido_em"))} (horário de Brasília).</p>
{_conference(doc)}
{reserva}
<p class="meta">A faixa azul clara é o intervalo em que a cota cai na maior parte das vezes. A linha vermelha em 800 cm é a paralisação da balsa. A tracejada, quando aparece, é o previsto se não chover, a partir de 36 h.</p>
{_table(doc.get("horas") or [])}
<p class="skill">No teste de dez/2025 a dez/2026, o erro típico em 24 h na faixa de decisão foi {skill["mae_faixa_cm"]["24"]} cm, contra {skill["mae_faixa_persistencia_cm"]["24"]} cm se a cota ficasse igual. De 36 a 72 h a faixa cobre menos que o alvo.</p>
<p class="meta"><a href="verificacao.html">Comparar com a cota que a régua mostrou depois</a></p>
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
</details>
</main>
<script>
(function () {{
  var el = document.getElementById("idade");
  var aviso = document.getElementById("aviso-atraso");
  var iso = el.getAttribute("data-lido");
  if (!iso) return;
  var horas = (Date.now() - new Date(iso).getTime()) / 3600000;
  var texto = (Math.round(horas * 10) / 10).toFixed(1).replace(".", ",");
  el.textContent = el.textContent + " Há " + texto + " h.";
  if (horas > 3) aviso.hidden = false;
}})();
(function () {{
  var fonte = document.getElementById("dados-grafico");
  if (!fonte) return;
  var dados = JSON.parse(fonte.textContent);
  document.querySelectorAll("svg.grafico").forEach(function (svg) {{
    var pontos = dados[svg.getAttribute("data-layout")] || [];
    var caixa = svg.parentNode, dica = caixa.querySelector(".dica");
    var cursor = svg.querySelector(".cursor"), ponto = svg.querySelector(".cursor-ponto");
    var largura = svg.viewBox.baseVal.width;
    var t0 = +svg.dataset.t0, t1 = +svg.dataset.t1, x0 = +svg.dataset.x0, x1 = +svg.dataset.x1;
    var agora = Date.now();
    if (agora > t0 && agora < t1) {{
      var xa = (x0 + (x1 - x0) * (agora - t0) / (t1 - t0)).toFixed(1);
      svg.querySelectorAll(".agora").forEach(function (l) {{ l.setAttribute("x1", xa); l.setAttribute("x2", xa); }});
      svg.querySelectorAll(".agora-rotulo").forEach(function (t) {{ t.setAttribute("x", xa); }});
    }}
    function mostra(ev) {{
      if (!pontos.length) return;
      var p = svg.createSVGPoint();
      p.x = ev.clientX; p.y = ev.clientY;
      var v = p.matrixTransform(svg.getScreenCTM().inverse());
      var melhor = pontos[0];
      pontos.forEach(function (q) {{ if (Math.abs(q[0] - v.x) < Math.abs(melhor[0] - v.x)) melhor = q; }});
      cursor.setAttribute("x1", melhor[0]); cursor.setAttribute("x2", melhor[0]);
      ponto.setAttribute("cx", melhor[0]); ponto.setAttribute("cy", melhor[1]);
      cursor.style.display = ""; ponto.style.display = "";
      dica.textContent = "";
      melhor.slice(2).forEach(function (linha, i) {{
        var el = document.createElement(i ? "span" : "b");
        el.textContent = linha;
        dica.appendChild(el);
        if (i) dica.appendChild(document.createElement("br"));
      }});
      dica.hidden = false;
      var frac = melhor[0] / largura;
      if (frac > 0.5) {{ dica.style.left = ""; dica.style.right = (100 - frac * 100 + 2) + "%"; }}
      else {{ dica.style.right = ""; dica.style.left = (frac * 100 + 2) + "%"; }}
    }}
    function esconde() {{ dica.hidden = true; cursor.style.display = "none"; ponto.style.display = "none"; }}
    svg.addEventListener("pointermove", mostra);
    svg.addEventListener("pointerdown", mostra);
    svg.addEventListener("pointerleave", function (ev) {{ if (ev.pointerType === "mouse") esconde(); }});
    document.addEventListener("pointerdown", function (ev) {{ if (!svg.contains(ev.target)) esconde(); }});
  }});
}})();
</script>
</body>
</html>
"""


def write(doc: dict, path: Path = PAGE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_page(doc), encoding="utf-8")
    return path

