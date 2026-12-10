import json
from datetime import datetime, timezone

from src.product import sombra_semanal as ss


def _write(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def _shadow_line():
    return {
        "emitido_em": "2026-12-01T00:00:00Z",
        "h0_cm": 300.0,
        "prazos_cm": {"ecmwf": {"48": 320.0, "96": 330.0, "120": 340.0}, "gfs": {"48": 310.0}},
        "motivos": {"solo": None, "ecmwf": None, "gfs": "prev_gfs_seamless sem atualização"},
    }


def _ledger():
    return [
        {"emitido_em": "2026-12-01T00:00:00Z", "reserva": "", "horas": [{"h": 48, "p50": 315.0}],
         "observado": [{"t": "2026-12-01T00:00:00Z", "cm": 300.0}]},
        {"emitido_em": "2026-12-03T01:00:00Z", "horas": [],
         "observado": [{"t": "2026-12-03T00:00:00Z", "cm": 999.0}]},
        # A emissão mais recente corrige a mesma hora; a leitura de :30 não é hora cheia.
        {"emitido_em": "2026-12-05T02:00:00Z", "horas": [],
         "observado": [{"t": "2026-12-03T00:00:00Z", "cm": 318.0}, {"t": "2026-12-05T00:00:00Z", "cm": 325.0},
                       {"t": "2026-12-05T00:30:00Z", "cm": 900.0}]},
    ]


def test_pairs_use_the_expired_leads_and_the_latest_reading():
    rows, last = ss.pairs([_shadow_line()], _ledger())
    assert last == datetime(2026, 12, 5, 0, tzinfo=timezone.utc)
    got = {(r["modelo"], r["prazo"]): r for r in rows}
    # 120 h vence em 2026-12-06 00h, depois da última leitura: fica de fora.
    assert set(got) == {("ecmwf", 48), ("ecmwf", 96), ("gfs", 48)}
    assert got[("ecmwf", 48)]["obs"] == 318.0
    assert got[("ecmwf", 48)]["m1"] == 315.0
    assert got[("ecmwf", 96)]["m1"] is None
    assert got[("gfs", 48)]["gfs_atualizado"] is False


def test_summary_compares_on_the_same_emissions():
    rows, _ = ss.pairs([_shadow_line()], _ledger())
    ecmwf48 = ss.summary([r for r in rows if r["modelo"] == "ecmwf" and r["prazo"] == 48])
    assert (ecmwf48["n"], ecmwf48["sombra"], ecmwf48["m1"], ecmwf48["persistencia"]) == (1, 2.0, 3.0, 18.0)
    ecmwf96 = ss.summary([r for r in rows if r["prazo"] == 96])
    assert ecmwf96["m1"] is None and ecmwf96["sombra"] == 5.0 and ecmwf96["persistencia"] == 25.0


def test_gfs_age_beats_the_old_note():
    line = _shadow_line()
    assert ss.gfs_fresh(line) is False
    line["fontes"] = {"gfs": {"idade_h": 0.2}}
    assert ss.gfs_fresh(line) is True
    line["fontes"] = {"gfs": {"idade_h": 30.0}}
    assert ss.gfs_fresh(line) is False


def test_report_is_written_and_not_rewritten_within_the_guard(tmp_path):
    shadow, ledger, out = tmp_path / "s.jsonl", tmp_path / "l.jsonl", tmp_path / "r" / "sombra_semanal.md"
    _write(shadow, [_shadow_line()])
    _write(ledger, _ledger())
    assert ss.main(["--sombra", str(shadow), "--livro", str(ledger), "--saida", str(out), "--agora", "2026-12-07T12:00:00Z"]) == 0
    text = out.read_text(encoding="utf-8")
    assert text.startswith("<!-- gerado_em: 2026-12-07T12:00Z -->")
    assert "| ecmwf | 96 h | 1 | 5 |" in text
    assert "gfs do cache" in text
    ss.main(["--sombra", str(shadow), "--livro", str(ledger), "--saida", str(out), "--agora", "2026-12-09T12:00:00Z",
             "--se-mais-velho-que-dias", "3"])
    assert out.read_text(encoding="utf-8") == text
    ss.main(["--sombra", str(shadow), "--livro", str(ledger), "--saida", str(out), "--agora", "2026-12-14T12:00:00Z",
             "--se-mais-velho-que-dias", "3"])
    assert out.read_text(encoding="utf-8").startswith("<!-- gerado_em: 2026-12-14T12:00Z -->")
