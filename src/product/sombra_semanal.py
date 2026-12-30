"""Relatório semanal da sombra: sombra, M1 e cota observada nos prazos que já venceram.

``python -m src.product.sombra_semanal --sombra sombra.jsonl --livro ledger.jsonl --saida reports/sombra_semanal.md``

Só biblioteca padrão: o job do Actions não instala nada. Não publica em lugar nenhum.

- Sombra: ``data/archive/log/sombra.jsonl`` do branch ``archive``, uma linha por emissão.
- M1: a mediana que o painel publicou na mesma emissão e no mesmo prazo (``ledger.jsonl`` do
  branch ``previsao``), seja a linha com chuva prevista, seja a reserva. Não existe em 96 e 120 h.
- Persistência: a cota da emissão (``h0_cm`` da linha da sombra).
- Cota observada: as leituras de Porto Mauá que cada emissão gravou no livro (``observado``),
  só na hora cheia. Para a mesma hora vale a da emissão mais recente.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

BAND = (600.0, 1000.0)
FRESH_H = 1.5
WINDOW_DAYS = 7
STAMP = re.compile(r"<!-- gerado_em: (\S+) -->")


def parse_time(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def observed(ledger: list[dict]) -> dict[datetime, float]:
    """Hora cheia → cota. As emissões vêm em ordem; a mais recente sobrescreve."""
    obs: dict[datetime, float] = {}
    for doc in sorted(ledger, key=lambda d: d.get("emitido_em", "")):
        for item in doc.get("observado") or []:
            try:
                moment = parse_time(item["t"])
                value = float(item["cm"])
            except (KeyError, TypeError, ValueError):
                continue
            if moment.minute == 0 and moment.second == 0:
                obs[moment] = value
    return obs


def m1_medians(ledger: list[dict]) -> dict[str, dict]:
    out = {}
    for doc in ledger:
        hours = {int(item["h"]): item for item in doc.get("horas") or [] if item.get("p50") is not None}
        if hours:
            out[doc["emitido_em"]] = {"horas": hours, "reserva": doc.get("reserva") or ""}
    return out


def gfs_fresh(line: dict) -> bool:
    """GFS desta emissão ou do cache. Sem idade gravada (linhas antigas), vale o motivo."""
    age = ((line.get("fontes") or {}).get("gfs") or {}).get("idade_h")
    if age is not None:
        return float(age) <= FRESH_H
    note = (line.get("motivos") or {}).get("gfs") or ""
    return "sem atualização" not in note


def pairs(shadow: list[dict], ledger: list[dict]) -> tuple[list[dict], datetime | None]:
    obs = observed(ledger)
    if not obs:
        return [], None
    last_obs = max(obs)
    m1 = m1_medians(ledger)
    out = []
    for line in shadow:
        try:
            emitted = parse_time(line["emitido_em"])
            h0 = float(line["h0_cm"])
        except (KeyError, TypeError, ValueError):
            continue
        published = m1.get(line["emitido_em"])
        for model, leads in (line.get("prazos_cm") or {}).items():
            for lead_text, value in (leads or {}).items():
                if value is None:
                    continue
                lead = int(lead_text)
                target = emitted + timedelta(hours=lead)
                if target > last_obs or target not in obs:
                    continue
                item = (published or {}).get("horas", {}).get(lead)
                # Desde 30/12/2026 o painel usa a água gerada em 48 e 72 h; o M1 com ECMWF vem gravado na linha.
                before = (line.get("m1_anterior_cm") or {}).get(lead_text)
                m1_value = before if before is not None else None if item is None else item["p50"]
                out.append({
                    "modelo": model,
                    "prazo": lead,
                    "emitido_em": emitted,
                    "alvo": target,
                    "h0": h0,
                    "sombra": float(value),
                    "m1": None if m1_value is None else float(m1_value),
                    "reserva": None if published is None else published["reserva"],
                    "obs": obs[target],
                    "gfs_atualizado": gfs_fresh(line),
                })
    return out, last_obs


def _mae(values: list[float]) -> float | None:
    return None if not values else sum(abs(v) for v in values) / len(values)


def _f(value: float | None, signed: bool = False) -> str:
    if value is None:
        return "—"
    return f"{value:+.0f}" if signed else f"{value:.0f}"


def summary(rows: list[dict]) -> dict:
    """MAE da sombra, do M1 e da persistência nas mesmas linhas. Sem M1 no prazo, só a persistência."""
    with_m1 = [r for r in rows if r["m1"] is not None]
    base = with_m1 if with_m1 else rows
    return {
        "n": len(base),
        "sombra": _mae([r["sombra"] - r["obs"] for r in base]),
        "vies": None if not base else sum(r["sombra"] - r["obs"] for r in base) / len(base),
        "m1": _mae([r["m1"] - r["obs"] for r in with_m1]) if with_m1 else None,
        "persistencia": _mae([r["h0"] - r["obs"] for r in base]),
        "reserva": sum(1 for r in with_m1 if r["reserva"]),
    }


def in_band(row: dict) -> bool:
    lo, hi = BAND
    values = [row["obs"], row["h0"]] + ([row["m1"]] if row["m1"] is not None else [])
    return any(lo <= v <= hi for v in values)


def table(rows: list[dict]) -> list[str]:
    lines = [
        "| modelo | prazo | n | sombra | viés da sombra | M1 | persistência | M1 em reserva |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        groups.setdefault((row["modelo"], row["prazo"]), []).append(row)
        if row["modelo"] == "gfs":
            tag = "gfs atualizado" if row["gfs_atualizado"] else "gfs do cache"
            groups.setdefault((tag, row["prazo"]), []).append(row)
    order = {"ecmwf": 0, "gfs": 1, "gfs atualizado": 2, "gfs do cache": 3}
    for (model, lead), items in sorted(groups.items(), key=lambda kv: (order.get(kv[0][0], 9), kv[0][1])):
        s = summary(items)
        m1 = _f(s["m1"]) if s["m1"] is not None else ("sem M1" if lead > 72 else "—")
        lines.append(
            f"| {model} | {lead} h | {s['n']} | {_f(s['sombra'])} | {_f(s['vies'], True)} | {m1} | "
            f"{_f(s['persistencia'])} | {s['reserva']} |"
        )
    return lines


def render(rows: list[dict], last_obs: datetime | None, now: datetime, n_lines: int, n_ledger: int) -> str:
    stamp = now.strftime("%Y-%m-%dT%H:%MZ")
    inputs = (
        f"Entradas: {n_lines} linhas de `data/archive/log/sombra.jsonl` (branch `archive`) e {n_ledger} emissões "
        "do livro (`data/product/ledger.jsonl`, branch `previsao`). "
    )
    inputs += (f"Última cota observada no livro: {last_obs:%Y-%m-%d %H:%M} UTC." if last_obs
               else "Ainda não há cota observada no livro.")
    lines = [
        f"<!-- gerado_em: {stamp} -->",
        "# Sombra: relatório semanal",
        "",
        f"Gerado em {now:%Y-%m-%d %H:%M} UTC por `python -m src.product.sombra_semanal`, no Actions "
        "(`.github/workflows/sombra_semanal.yml`). Não vai ao painel.",
        "",
        inputs,
        "",
        "MAE em cm, sobre os prazos que já venceram e têm cota observada na hora cheia. Em 48 e 72 h, sombra, "
        "M1 e persistência são medidos nas mesmas emissões (as que têm M1 no livro). Em 96 e 120 h não há M1: "
        "a referência é a persistência. \"gfs do cache\" são as emissões em que o GFS não atualizou e a sombra "
        f"usou o cache (idade acima de {str(FRESH_H).replace('.', ',')} h, ou motivo \"sem atualização\" nas linhas sem idade). "
        "\"M1 em reserva\" conta as emissões em que o painel publicou uma reserva.",
        "",
    ]
    if not rows:
        lines += ["Nenhum prazo vencido com cota observada ainda.", ""]
        return "\n".join(lines)
    start = now - timedelta(days=WINDOW_DAYS)
    recent = [r for r in rows if r["alvo"] >= start]
    first = min(r["emitido_em"] for r in rows)
    lines += [f"## Últimos {WINDOW_DAYS} dias (hora alvo desde {start:%Y-%m-%d %H:%M} UTC)", ""]
    lines += table(recent) if recent else ["Nenhum prazo venceu nesta janela."]
    lines += ["", f"## Desde a primeira emissão da sombra ({first:%Y-%m-%d %H:%M} UTC)", ""]
    lines += table(rows)
    band = [r for r in rows if in_band(r)]
    lines += ["", "## Faixa 600–1000 cm (observada, cota da emissão ou M1), desde o início", ""]
    lines += table(band) if band else ["Nenhum par na faixa até agora: o rio ficou abaixo de 600 cm."]
    lines += [
        "",
        "Amostra pequena e rio baixo não dizem nada sobre a faixa de decisão. Desde 30/12/2026 o painel usa a água "
        "gerada com ECMWF em 48 a 72 h (`docs/STATUS.md`); a coluna M1 é o modelo anterior, gravado em cada emissão.",
        "",
    ]
    return "\n".join(lines)


def recent_enough(path: Path, now: datetime, days: float) -> bool:
    if not path.exists():
        return False
    match = STAMP.search(path.read_text(encoding="utf-8")[:200])
    if not match:
        return False
    made = datetime.strptime(match.group(1), "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
    return now - made < timedelta(days=days)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sombra", type=Path, required=True)
    parser.add_argument("--livro", type=Path, required=True)
    parser.add_argument("--saida", type=Path, required=True)
    parser.add_argument("--se-mais-velho-que-dias", type=float, default=None,
                        help="não regrava se o relatório na saída foi gerado há menos que isso")
    parser.add_argument("--agora", help="hora UTC (AAAA-MM-DDTHH:MM:SSZ), para testes")
    args = parser.parse_args(argv)
    now = parse_time(args.agora) if args.agora else datetime.now(timezone.utc).replace(microsecond=0)
    if args.se_mais_velho_que_dias is not None and recent_enough(args.saida, now, args.se_mais_velho_que_dias):
        print(f"{args.saida} foi gerado há menos de {args.se_mais_velho_que_dias:g} dias; nada a fazer")
        return 0
    shadow = read_jsonl(args.sombra)
    ledger = read_jsonl(args.livro)
    rows, last_obs = pairs(shadow, ledger)
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(render(rows, last_obs, now, len(shadow), len(ledger)), encoding="utf-8")
    print(f"gravado {args.saida}: {len(rows)} pares vencidos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
