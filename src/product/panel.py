"""Página pública, a partir do JSON da previsão.

Ordem da página: a resposta (dá para atravessar?), os próximos três dias, o quanto a previsão
acertou, o histórico e as cheias, como funciona, e o autor. O estilo e os gráficos ficam em
``web/painel.css`` e ``web/painel.js`` e entram inteiros no HTML: a página é um arquivo só, e o
celular nunca pega um script velho com dados novos. Só ``historico.json`` é buscado à parte.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.product import history, model

PAGE = model.ROOT / "site" / "index.html"
WEB = Path(__file__).resolve().parent / "web"
URL = "https://faustotzamboni.github.io/porto-maua-hydro/"
REPO = "https://github.com/faustotzamboni/porto-maua-hydro"
AUTHOR = "Fausto Thomas Zamboni"
TZ = "America/Sao_Paulo"
DAYS = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
MONTHS = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
TABLE_HOURS = (6, 12, 24, 48, 72)
STOP_CM, ATTENTION_CM = 800, 720
RECENT_DAYS = 30
FLOODS_SHOWN = 8
OFFICIAL = "Experimental, não oficial. Ferramenta complementar; a referência oficial é o SGB e a Defesa Civil."
ICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Crect width='16' height='16' fill='%2317202a'/%3E"
        "%3Cpath fill='%23fff' d='M5 1h6v14H5z'/%3E%3Cpath fill='%2317202a' d='M5 3h3v2H5zM5 7h3v2H5zM5 11h3v2H5z'/%3E"
        "%3Cpath fill='%23b3261e' d='M3 5.4h10v1.2H3z'/%3E%3C/svg%3E")


def _local(ts) -> pd.Timestamp:
    return pd.Timestamp(ts).tz_convert(TZ)


def _br(iso: str | None) -> str:
    return "—" if not iso else _local(iso).strftime("%d/%m %H:%M")


def _hour(ts) -> str:
    local = _local(ts)
    return f"{local.hour}h" + (f"{local.minute:02d}" if local.minute else "")


def _when(ts) -> str:
    local = _local(ts)
    return f"{DAYS[local.weekday()]} {local:%d/%m}, {_hour(ts)}"


def _date(ts) -> str:
    local = _local(ts)
    return f"{local.day} {MONTHS[local.month - 1]} {local.year}"


def _pct(value: float) -> str:
    return "menos de 1%" if value < 0.005 else f"{value * 100:.0f}%"


def _ms(ts) -> int:
    return int(pd.Timestamp(ts).timestamp() * 1000)


def _css() -> str:
    return (WEB / "painel.css").read_text(encoding="utf-8")


def head(title: str, description: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<meta name="author" content="{AUTHOR}">
<meta property="og:type" content="website">
<meta property="og:locale" content="pt_BR">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:url" content="{URL}">
<link rel="icon" href="{ICON}">
<style>
{_css()}</style>
</head>
"""


def footer() -> str:
    year = pd.Timestamp.now(tz=TZ).year
    return f"""<footer class="rodape"><div class="miolo">
<p class="autor">Criado por {AUTHOR}</p>
<p>Projeto independente e gratuito, feito para quem depende da balsa. © {year} {AUTHOR}.</p>
<p><a href="{REPO}">Código, dados e registro de todas as previsões no GitHub</a></p>
</div></footer>
"""


# ---------- topo: a resposta ----------

def _chance(hours: list[dict], level: float | None) -> str:
    """Maior chance de passar de 800 cm em 24 h e no resto do prazo. Com o rio já acima, a de continuar acima."""
    day = [item for item in hours if 1 <= item["h"] <= 24]
    if not day:
        return ""
    if level is not None and level >= STOP_CM:
        text = f"Chance de o rio ainda estar acima de {STOP_CM} cm: {_pct(day[-1]['p800'])} em {day[-1]['h']} h"
        return text + (f", {_pct(hours[-1]['p800'])} em {hours[-1]['h']} h." if hours[-1]["h"] > 24 else ".")
    first = max(day, key=lambda item: item["p800"])["p800"]
    last_h = max(item["h"] for item in hours)
    whole = max(item["p800"] for item in hours if item["h"] >= 1)
    if last_h <= 24 or _pct(first) == _pct(whole):
        return f"Chance de o rio passar de {STOP_CM} cm nas próximas {last_h} h: {_pct(whole)}."
    return f"Chance de o rio passar de {STOP_CM} cm: {_pct(first)} em 24 h, {_pct(whole)} em {last_h} h."


def _facts(doc: dict) -> str:
    level = doc.get("cota_cm")
    if level is None:
        return ""
    gap = STOP_CM - level
    if gap > 0:
        parts = [f"Faltam {gap:.0f} cm para os {STOP_CM} cm em que a balsa para."]
    else:
        parts = [f"Está {-gap:.0f} cm acima dos {STOP_CM} cm em que a balsa para."]
    read_at = pd.Timestamp(doc["cota_lida_em"]) if doc.get("cota_lida_em") else None
    if read_at is not None:
        target = read_at - pd.Timedelta(hours=24)
        near = [(abs(pd.Timestamp(i["t"]) - target), i["cm"]) for i in doc.get("observado") or []]
        near = [item for item in near if item[0] <= pd.Timedelta(hours=1)]
        if near:
            change = level - min(near, key=lambda item: item[0])[1]
            if abs(change) < 3:
                parts.insert(0, "O rio está parado em relação a ontem.")
            else:
                parts.insert(0, f"O rio {'subiu' if change > 0 else 'desceu'} {abs(change):.0f} cm em 24 h.")
    return " ".join(parts)


def _gauge(level: float | None) -> str:
    """A régua do porto: placa branca com blocos de 20 cm, água até a cota de agora e a marca dos 800 cm."""
    top = max(1000, int(np.ceil(((level or 0) + 60) / 100)) * 100)
    height, y0 = 300, 6

    def y(value: float) -> float:
        return y0 + (height - y0) * (top - value) / top

    out = [f'<svg class="regua" viewBox="0 0 150 {height}" preserveAspectRatio="xMidYMax meet" role="img" '
           f'aria-label="Régua com a cota atual e a cota de parada">',
           f'<rect x="52" y="{y0}" width="40" height="{height - y0}" fill="#fff"/>']
    for value in range(0, top, 40):
        out.append(f'<rect x="52" y="{y(value + 20):.1f}" width="13" height="{y(value) - y(value + 20):.1f}" fill="#17202a"/>')
    for value in range(100, top, 200 if top > 1300 else 100):
        if value != STOP_CM:
            out.append(f'<text x="88" y="{y(value) + 4.5:.1f}" font-size="13" font-weight="700" fill="#17202a" text-anchor="end">{value // 100}</text>')
    if level is not None:
        yy = y(level)
        # A água passa dos lados do desenho e atravessa a faixa inteira, por trás do texto.
        out.append(f'<path d="M-3000 {yy:.1f}q17 -5 34 0' + "t34 0" * 176 + f'V{height + 4}H-3000Z" fill="#0b2c47" fill-opacity="0.5"/>')
    out.append(f'<path d="M46 {y(STOP_CM):.1f}H98" stroke="#d6281e" stroke-width="4"/>')
    out.append(f'<text x="104" y="{y(STOP_CM) + 5:.1f}" font-size="15" font-weight="700" fill="#fff">{STOP_CM}</text>')
    if level is not None and abs(level - STOP_CM) > 45:
        yy = min(max(y(level), 20), height - 8)
        out.append(f'<text x="104" y="{yy + 20 if yy < height - 24 else yy - 8:.1f}" font-size="15" font-weight="700" fill="#fff">{level:.0f}</text>')
    return "".join(out) + "</svg>"


def _hero(doc: dict) -> str:
    hours = doc.get("horas") or []
    title = doc.get("travessia") or "Travessia incerta nas próximas 24 h"
    css = next((c for name, c in (("improvável", "improvavel"), ("provável", "provavel")) if name in title), "incerta")
    note = ""
    if not hours:
        title, css = "Sem previsão nesta hora", "sem"
        note = ("As réguas da ANA que a previsão usa não responderam nesta hora. A cota mostrada é a última leitura "
                "disponível. O painel tenta de novo a cada hora.")
    elif doc.get("previsao_de"):
        note = f"Previsão feita em {_br(doc['previsao_de'])}. A ANA não respondeu desde então, e o painel tenta de novo a cada hora."
    note_html = f'<p class="meta">{html.escape(note)}</p>' if note else ""
    chance = _chance(hours, doc.get("cota_cm"))
    chance_html = f'<p class="chance">{html.escape(chance)}</p>' if chance else ""
    level = doc.get("cota_cm")
    source = html.escape(doc.get("cota_fonte") or "ANA")
    return f"""<section class="placa {css}"><div class="miolo">
<div class="placa-texto">
<div>
<p class="travessia">{html.escape(title)}</p>
{chance_html}
{note_html}
<p id="aviso-atraso" class="alert" role="alert" hidden>Dados atrasados. A última leitura da régua tem mais de 3 horas.</p>
</div>
<div>
<p class="cota">{"—" if level is None else f"{level:.0f} cm"}</p>
<p id="idade" class="meta" data-lido="{html.escape(doc.get("cota_lida_em") or "")}">Leitura de {_br(doc.get("cota_lida_em"))}, {source}.</p>
<p class="fatos">{html.escape(_facts(doc))}</p>
</div>
</div>
{_gauge(level)}
</div></section>
"""


# ---------- próximos três dias ----------

def _table(doc: dict) -> str:
    issued = pd.Timestamp(doc["emitido_em"])
    by_h = {item["h"]: item for item in doc.get("horas") or []}
    wanted = [h for h in TABLE_HOURS if h in by_h]
    if not wanted:
        return ""
    if max(by_h) not in wanted and max(by_h) > 48:
        wanted.append(max(by_h))
    rows = []
    for hour in wanted:
        item = by_h[hour]
        rows.append(
            f"<tr><td>{_when(issued + pd.Timedelta(hours=hour))}<small>em {hour} h</small></td>"
            f"<td class=\"forte\">{item['p50']:.0f} cm</td><td>{item['p10']:.0f} a {item['p90']:.0f}</td><td>{_pct(item['p800'])}</td></tr>"
        )
    return ("<table><thead><tr><th>Quando</th><th>Cota prevista</th><th>Faixa provável</th><th>Chance de estar acima de 800</th></tr></thead><tbody>"
            + "\n".join(rows) + "</tbody></table>")


def _chart_box(name: str, label: str) -> str:
    return (f'<div class="grafico" id="{name}" tabindex="0" role="group" aria-label="{html.escape(label)}">'
            '<div class="tela"></div><div class="dica" role="status" hidden></div></div>')


def _forecast_section(doc: dict) -> str:
    hours = doc.get("horas") or []
    if not hours and not doc.get("observado"):
        return ""
    legend = ["<li><i></i>medido na régua</li>"]
    if hours:
        legend += ['<li><i class="l-prev"></i>previsto</li>', '<li><i class="l-faixa"></i>faixa provável</li>']
    if any(item.get("sem_chuva") for item in hours):
        legend.append('<li><i class="l-seco"></i>se não chover</li>')
    return f"""<section class="parte" id="previsao"><div class="miolo">
<h2>{'Os próximos três dias' if hours else 'Os últimos dias'}</h2>
<div class="dupla">
<div>
<ul class="legenda">{"".join(legend)}</ul>
{_chart_box("g-previsao", "Cota medida nos últimos dias e prevista para os próximos três. Use as setas para ler hora a hora.")}
<noscript><p>O gráfico precisa de JavaScript. Os valores estão na tabela.</p></noscript>
</div>
<div>{_table(doc)}</div>
</div>
</div></section>
"""


# ---------- previsto e real ----------

def _placar_sentence(lead: str, block: dict) -> str:
    """Se o rio passou de 800 cm no período, conta isso primeiro: é o que decide a travessia."""
    peak, cross = block["pico"], block.get("passou")
    if cross:
        text = (f"Quando o rio passou de {STOP_CM} cm, {_when(cross['t'])}, a previsão de {lead} h antes dizia {cross['p50']:.0f} cm. "
                f"O pico foi de {peak['obs']:.0f} cm, e o maior valor previsto, {block['maior_previsto']:.0f} cm. ")
    else:
        text = (f"No ponto mais alto do período, {_when(peak['t'])}, a régua marcou {peak['obs']:.0f} cm. "
                f"A previsão de {lead} h antes dizia {peak['p50']:.0f} cm. ")
    return text + f"A cota ficou dentro da faixa provável em {100 * block['na_faixa']:.0f}% das horas; o esperado é 80%."


def _placar_section(placar: dict | None) -> str:
    if not placar:
        return ""
    first = min(block["pontos"][0][0] for block in placar.values())
    options = []
    for i, (lead, block) in enumerate(placar.items()):
        options.append(
            f'<label><input type="radio" name="antes" value="{lead}"{" checked" if i == 0 else ""}>'
            f"<b>{lead} h antes</b><span>erro médio {block['erro_cm']:.0f}&nbsp;cm</span>"
            f"<span>sem modelo, {block['erro_igual_cm']:.0f}&nbsp;cm</span></label>"
        )
    return f"""<section class="parte" id="acertos"><div class="miolo">
<h2>O que foi previsto e o que o rio fez</h2>
<p>Cada previsão publicada fica gravada e é comparada com a cota que a régua marcou depois. Nenhuma é refeita. “Sem modelo” é o erro de quem só repetisse a cota do dia. Escolha a antecedência (previsões desde {_local(first):%d/%m}):</p>
<fieldset class="escolha"><legend>Antecedência da previsão</legend>{"".join(options)}</fieldset>
<ul class="legenda"><li><i></i>medido na régua</li><li><i class="l-prev"></i>previsto</li><li><i class="l-faixa"></i>faixa provável</li></ul>
{_chart_box("g-placar", "Cota prevista e cota medida, na mesma hora. Use as setas para ler hora a hora.")}
<p id="placar-frase">{html.escape(_placar_sentence(next(iter(placar)), next(iter(placar.values()))))}</p>
<p><a href="verificacao.html">Ver os números da verificação</a></p>
</div></section>
"""


# ---------- histórico ----------

def _flood_rows(floods: list[dict], highest: float) -> str:
    rows = []
    for item in floods:
        width = 100 * (item["pico_cm"] - STOP_CM) / max(1.0, highest - STOP_CM)
        rows.append(
            f'<tr><td><button type="button" data-pico="{_ms(item["pico_em"])}">{_date(item["pico_em"])}</button></td>'
            f"<td class=\"forte\">{item['pico_cm']:.0f} cm</td><td class=\"barra\"><i style=\"width:{max(1.0, width):.0f}%\"></i></td>"
            f"<td>{item['horas']} h</td></tr>"
        )
    return "\n".join(rows)


def _missing_note(series: pd.Series) -> str:
    old = series[(series.index >= "2019-01-01") & (series.index < "2022-01-01")]
    if old.empty:
        return ""
    share = 100 * float(old.isna().mean())
    if share < 10:
        return ""
    return f" De 2019 a 2021 faltam {share:.0f}% das leituras de hora em hora, então pode ter havido mais."


def _history_section(series: pd.Series | None) -> str:
    if series is None or series.dropna().empty:
        return ""
    floods = history.floods(series)
    since = _local(series.index[0]).year
    this_year = _local(series.index[-1]).year
    now = sum(_local(item["pico_em"]).year == this_year for item in floods)
    highest = max((item["pico_cm"] for item in floods), default=float(STOP_CM))
    table = ""
    if floods:
        older = floods[FLOODS_SHOWN:]
        extra = ""
        if older:
            extra = f'<tbody id="cheias-antigas" hidden>{_flood_rows(older, highest)}</tbody>'
        more = f'<button type="button" class="botao" id="cheias-mais">Mostrar todas as {len(floods)}</button>' if older else ""
        table = f"""<h3 style="margin-top:34px">Vezes em que o rio passou de {STOP_CM} cm</h3>
<p>Toque na data para ver a cheia no gráfico.{_missing_note(series)}</p>
<table class="cheias" style="margin-top:10px"><thead><tr><th>Dia do pico</th><th>Pico</th><th class="barra"></th><th>Tempo acima de {STOP_CM}</th></tr></thead>
<tbody>{_flood_rows(floods[:FLOODS_SHOWN], highest)}</tbody>{extra}</table>
{more}"""
    count = f"Pelo menos {len(floods)} vezes acima de {STOP_CM} cm desde {since}" + (f", {now} delas em {this_year}" if now else "") + "."
    return f"""<section class="parte" id="historico"><div class="miolo">
<h2>O rio desde {since}</h2>
<p>{html.escape(count) if floods else ""}</p>
<div class="controles">
<div class="periodos" role="group" aria-label="Período">
<button type="button" data-dias="30" aria-pressed="true">30 dias</button><button type="button" data-dias="365" aria-pressed="false">12 meses</button><button type="button" aria-pressed="false">Tudo</button>
</div>
<div class="andar"><button type="button" id="hist-antes" aria-label="Período anterior">‹</button><span id="hist-janela" aria-live="polite"></span><button type="button" id="hist-depois" aria-label="Período seguinte">›</button></div>
</div>
{_chart_box("g-historico", "Cota medida em Porto Mauá no período escolhido. Use as setas para percorrer.")}
<p id="hist-erro" hidden>O histórico completo não carregou. Atualize a página para tentar de novo.</p>
{table}
</div></section>
"""


# ---------- como funciona ----------

def _alert_items(doc: dict) -> str:
    rows = []
    for item in doc.get("alertas") or []:
        text = item.get("titulo") or "Alerta"
        if item.get("detalhe"):
            text += ": " + item["detalhe"]
        if item.get("quando"):
            text += " (" + item["quando"] + ")"
        rows.append(f"<li>{html.escape(text)}</li>")
    return "<ul>" + "".join(rows) + "</ul>" if rows else ""


def _conference(doc: dict) -> str:
    conf = doc.get("conferencia") or {}
    parts = []
    if conf.get("climars_cm") is not None:
        parts.append(f"ClimaRS {conf['climars_cm']:.0f} cm às {_br(conf.get('climars_lida_em'))}")
    if conf.get("ana_cm") is not None:
        parts.append(f"ANA {conf['ana_cm']:.0f} cm às {_br(conf.get('ana_lida_em'))}")
    return f"<p>Mesma régua: {html.escape('; '.join(parts))}.</p>" if parts else ""


def _about_section(doc: dict) -> str:
    skill = doc.get("desempenho_publicado") or model.PUBLISHED
    mae, same = skill["mae_faixa_cm"], skill["mae_faixa_persistencia_cm"]
    far, far_same = model.LONG_RANGE["mae_faixa_cm"], model.LONG_RANGE["mae_faixa_persistencia_cm"]
    limits = "".join(f"<li>{html.escape(text)}</li>" for text in doc.get("limitacoes") or [])
    model_in_use = f"<p>Modelo em uso: {html.escape(doc['reserva'])}.</p>" if doc.get("reserva") else ""
    no_alert = "" if doc.get("alertas") else "<p>Nenhum alerta oficial ativo da Defesa Civil para Porto Mauá.</p>"
    return f"""<section class="parte" id="sobre"><div class="miolo">
<h2>Como a previsão é feita</h2>
<div class="sobre">
<div>
<p>A cada hora, o sistema lê as réguas de Porto Mauá, Alto Uruguai, Itapiranga, Iraí e Barra do Chapecó, a água que as usinas soltam e a chuva prevista. Com isso, calcula a cota das próximas 72 horas.</p>
<p>No teste com um ano que o modelo não conhecia, de dez/2025 a dez/2026, com o rio entre 600 e 1000 cm, o erro médio em 24 h foi {mae["24"]} cm. Repetir a cota do dia erraria {same["24"]} cm.</p>
<p>De 48 a 72 h, o modelo é outro desde 30/12/2026. Nas cheias de 2024 e 2025, cada ano previsto sem que ele entrasse no treino, o erro médio foi {far["48"]} cm em 48 h e {far["72"]} cm em 72 h. Repetir a cota do dia erraria {far_same["48"]} e {far_same["72"]} cm.</p>
{model_in_use}
{_conference(doc)}
</div>
<div>
<h3>Onde ela falha</h3>
<ul>{limits}<li>Com mais de 24 h de antecedência, cheias fortes podem ser subestimadas.</li><li>Nas previsões de 2 e 3 dias, a cheia costuma chegar cerca de 1 dia antes do que a linha mostra.</li></ul>
</div>
<div>
<h3>Alertas oficiais</h3>
{no_alert}
<p>Para receber alertas da Defesa Civil por SMS, envie o CEP para 40199. Emergência: 199.</p>
</div>
<div>
<h3>Fontes</h3>
<ul>
<li>ANA, telemetria das réguas</li>
<li><a href="https://clima.rs.gov.br">ClimaRS</a>, portal oficial do RS</li>
<li><a href="https://sace.sgb.gov.br/uruguai/">SGB, sistema de alerta do rio Uruguai</a></li>
<li>ONS, vazão das usinas</li>
<li>ECMWF, chuva prevista, via Open-Meteo</li>
</ul>
</div>
</div>
</div></section>
"""


# ---------- dados dos gráficos ----------

def _payload(doc: dict, series: pd.Series, placar: dict | None) -> dict:
    issued = pd.Timestamp(doc["emitido_em"])
    data: dict = {"emitido": _ms(issued), "para": STOP_CM, "atencao": ATTENTION_CM, "obs": None, "agora": None, "prev": []}
    recent = series[series.index >= issued - pd.Timedelta(days=RECENT_DAYS)] if len(series) else series
    if len(recent.dropna()):
        recent = recent.loc[recent.first_valid_index():recent.last_valid_index()]
        data["obs"] = {"t0": _ms(recent.index[0]), "v": [None if not np.isfinite(v) else int(round(v)) for v in recent]}
        data["hist_ini"] = data["obs"]["t0"]
    if doc.get("cota_cm") is not None and doc.get("cota_lida_em"):
        data["agora"] = [_ms(doc["cota_lida_em"]), doc["cota_cm"]]
    for item in doc.get("horas") or []:
        dry = item.get("sem_chuva")
        data["prev"].append([item["h"], round(item["p10"]), round(item["p50"]), round(item["p90"]), item["p800"],
                             None if not dry else round(dry["p50"])])
    if placar:
        points = [p[0] for block in placar.values() for p in block["pontos"]]
        data["placar_ini"], data["placar_fim"] = _ms(min(points)), _ms(max(points))
        data["placar"] = {
            lead: {"frase": _placar_sentence(lead, block),
                   "pts": [[_ms(t) // 3600000, round(m), round(lo), round(hi)] for t, m, lo, hi in block["pontos"]]}
            for lead, block in placar.items()
        }
    return data


def html_page(doc: dict, series: pd.Series | None = None, placar: dict | None = None) -> str:
    """``series`` (histórico) e ``placar`` (``verify.placar``) são opcionais: sem eles a parte some, e o resto fica."""
    hist = history.with_observed(series if series is not None else history._empty(), doc.get("observado") or [])
    payload = json.dumps(_payload(doc, hist, placar), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    alerts = _alert_items(doc)
    alerts_html = f'<div class="miolo"><div class="alertas-ativos"><h3>Alerta da Defesa Civil</h3>{alerts}</div></div>' if alerts else ""
    links = ['<a href="#previsao">Previsão</a>']
    if placar:
        links.append('<a href="#acertos">Acertos</a>')
    if series is not None:
        links.append('<a href="#historico">Histórico</a>')
    links.append('<a href="#sobre">Como funciona</a>')
    script = (WEB / "painel.js").read_text(encoding="utf-8")
    return head(
        "Balsa Porto Mauá–Alba Posse",
        "Cota do rio Uruguai em Porto Mauá agora e nos próximos três dias, e a chance de a balsa parar. Atualizado a cada hora.",
    ) + f"""<body>
<header class="topo"><div class="miolo">
<h1>Balsa Porto Mauá–Alba Posse</h1>
<nav aria-label="Partes da página">{"".join(links)}</nav>
</div></header>
<main>
{_hero(doc)}
<div class="nota-oficial"><div class="miolo">{OFFICIAL} Previsão emitida em {_br(doc.get("emitido_em"))}, horário de Brasília.</div></div>
{alerts_html}
{_forecast_section(doc)}
{_placar_section(placar)}
{_history_section(hist if series is not None else None)}
{_about_section(doc)}
</main>
{footer()}
<script type="application/json" id="dados">{payload}</script>
<script>
{script}</script>
</body>
</html>
"""


def write(doc: dict, path: Path = PAGE, series: pd.Series | None = None, placar: dict | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_page(doc, series, placar), encoding="utf-8")
    return path
