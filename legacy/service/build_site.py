"""Gera o site estático em dist/ a partir da última previsão."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

def _load_status() -> dict:
    path = ROOT / "data" / "processed" / "forecast_status.json"
    if not path.exists():
        raise SystemExit("rode python legacy/forecast.py antes de compilar o site")
    return json.loads(path.read_text(encoding="utf-8"))


def _card(probability: float) -> tuple[str, str]:
    if probability >= 0.60:
        return "#9b1c1c", "TRAVESSIA INVIÁVEL - Balsa paralisada ou risco iminente"
    if probability >= 0.15:
        return "#b58105", "ALERTA - Risco de interrupção nas próximas 48h"
    return "#1b7f3a", "TRAVESSIA SEGURA - Balsa operando normalmente"


def _rows(status: dict) -> str:
    lines = []
    for row in status["rows"]:
        lines.append(
            "<tr>"
            f"<td>+{row['horizon']} h</td>"
            f"<td>{row['p50']:.0f} cm</td>"
            f"<td>{row['p10']:.0f}–{row['p90']:.0f} cm</td>"
            f"<td>{row['probability']:.0%}</td>"
            f"<td>{row.get('crossed', row['probability']):.0%}</td>"
            "</tr>"
        )
    return "\n".join(lines)


def _observations() -> list[tuple[datetime, float]]:
    from datetime import datetime

    from legacy.data.series_io import read_stage_csv

    rows: list[tuple[datetime, float]] = []
    for path in (ROOT / "data" / "raw").glob("ana_74720000_stage*.csv"):
        rows.extend(read_stage_csv(path))
    rows.sort()
    return rows


def _audit(status: dict) -> str:
    from legacy.evaluation.forecast_tracker import reconcile

    observations = _observations()
    preface = (
        "Maio de 2024 é o período em que a curva-chave e o tempo de pico foram ajustados. "
        "Em setembro de 2026, com a vazão da Foz observada, o pico saiu 110 cm baixo e 10 h atrasado. "
    )
    if not observations:
        return preface + "Ainda não há cota observada para auditar o livro."
    latest = max(stamp for stamp, _value in observations)
    summary = reconcile(ROOT, observations, latest)
    if not summary or not any(key in summary for key in ("24", "48", "72")):
        return (
            preface
            + "Ainda não há previsão vencida com cota da ANA na hora alvo. "
            "O erro entra quando a primeira previsão completar 24 h e a régua dessa hora estiver no arquivo."
        )
    parts = []
    for horizon in ("24", "48", "72"):
        if horizon in summary:
            parts.append(f"Erro médio em {horizon}h = ±{summary[horizon]:.0f} cm")
    return preface + "Acurácia medida neste livro: " + " | ".join(parts) + f" (Base: {int(summary['n'])} previsões auditadas)."


def build() -> Path:
    status = _load_status()
    dist = ROOT / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "reports" / "latest_forecast.png", dist / "latest_forecast.png")
    color, message = _card(float(status["decision_probability"]))
    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Porto Mauá — previsão da balsa</title>
<style>
  :root {{ color-scheme: dark; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Segoe UI", sans-serif; background: #121418; color: #e8eaed; }}
  header, main, footer {{ padding: 1rem 1.1rem; }}
  header h1 {{ font-size: 1.25rem; line-height: 1.35; margin: 0; }}
  .card {{ border-radius: 14px; padding: 1.1rem; margin: 0 0 1rem; }}
  .metrics {{ display: grid; grid-template-columns: 1fr 1fr; gap: 0.7rem; }}
  .metric {{ background: #1c2128; border-radius: 12px; padding: 0.8rem; }}
  .metric span {{ display: block; color: #9aa0a6; font-size: 0.78rem; }}
  .metric strong {{ font-size: 1.15rem; }}
  table {{ width: 100%; border-collapse: collapse; background: #1c2128; border-radius: 12px; overflow: hidden; }}
  th, td {{ text-align: left; padding: 0.65rem 0.7rem; border-bottom: 1px solid #2a313a; font-size: 0.92rem; }}
  img {{ width: 100%; height: auto; border-radius: 12px; background: #0e1116; }}
  footer {{ color: #b0b6bd; font-size: 0.82rem; line-height: 1.45; }}
  h2 {{ font-size: 1rem; margin: 1.2rem 0 0.5rem; }}
  @media (min-width: 800px) {{
    main {{ max-width: 980px; margin: 0 auto; }}
    header, footer {{ max-width: 980px; margin: 0 auto; }}
  }}
</style>
</head>
<body>
<header>
  <h1>Monitor e Previsão Hidrológica do Rio Uruguai — Porto Mauá (RS) / Alba Posse (Misiones)</h1>
</header>
<main>
  <section class="card" style="background:{color}">
    <strong>{message}</strong>
    <p style="margin:0.4rem 0 0">Chance de ainda estar acima de 8,00 m em 48 h: {status['probabilities']['48']:.0%}</p>
    <p style="margin:0.2rem 0 0">Simulação sem ajuste: {status.get('residual_cm', 0):+.0f} cm em relação à régua. O ajuste de {status.get('nudge_tau_h', 6):.0f} h some ao longo do primeiro dia.</p>
  </section>
  <section class="metrics">
    <div class="metric"><span>Cota atual</span><strong>{status['stage_cm']:.0f} cm ({status['stage_m']:.2f} m)</strong></div>
    <div class="metric"><span>Variação</span><strong>{status['rate_cm_h']:+.1f} cm/h</strong></div>
    <div class="metric"><span>Defluência Foz do Chapecó</span><strong>{status['foz_m3s']:.0f} m³/s</strong></div>
    <div class="metric"><span>Última medição ANA/SGB</span><strong>{status['observed_at']}</strong></div>
  </section>
  <h2>Projeção</h2>
  <table>
    <thead><tr><th>Horizonte</th><th>Mediana</th><th>P10–P90</th><th>P(ainda acima)</th><th>P(já cruzou)</th></tr></thead>
    <tbody>
    {_rows(status)}
    </tbody>
  </table>
  <h2>Gráfico</h2>
  <a href="latest_forecast.png" target="_blank" rel="noopener"><img src="latest_forecast.png" alt="Previsão de 120 horas da cota em Porto Mauá"></a>
  <h2>Auditoria</h2>
  <p>{_audit(status)}</p>
</main>
<footer>
  <p>Projeto e Desenvolvimento: Fausto Thomas Zamboni</p>
  <p>Contato: </p>
  <p>Aviso Legal: Modelo experimental independente para suporte à decisão pessoal de travessia. O autor não possui graduação na área de engenharia de recursos hídricos ou hidrologia. As informações não substituem os alertas e medições oficiais da Defesa Civil, Capitania dos Portos e das administrações portuárias locais.</p>
</footer>
</body>
</html>
"""
    (dist / "index.html").write_text(html, encoding="utf-8")
    print(f"site: {dist / 'index.html'}")
    return dist


if __name__ == "__main__":
    build()
