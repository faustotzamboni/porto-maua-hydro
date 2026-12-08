import json
from datetime import datetime, timezone

import pandas as pd
import pyarrow.parquet as pq

from src.ingest import live_archive as la

GRID = pd.DataFrame({"point_id": ["p000", "p001"], "lat": [-27.0, -27.25], "lon": [-53.0, -53.25], "passo_grau": [0.25, 0.25]})


def _payload():
    def loc(lat, lon, base):
        return {
            "latitude": lat,
            "longitude": lon,
            "hourly": {
                "time": ["2026-12-06T00:00", "2026-12-06T03:00"],
                "precipitation": [base, None],
                "precipitation_member01": [-0.5, base + 1],
            },
        }

    return json.dumps([loc(-27.0, -53.0, 1.0), loc(-27.25, -53.25, 2.0)]).encode()


def test_parse_keeps_values_untouched():
    df = la.parse_ensemble(_payload(), GRID)
    assert len(df) == 2 * 2 * 2
    p0 = df[(df.point_id == "p000") & (df.member == 1)]
    assert p0.precipitation_mm.tolist() == [-0.5, 2.0]
    control = df[(df.point_id == "p000") & (df.member == 0)]
    assert control.precipitation_mm.isna().tolist() == [False, True]
    assert str(df.valid_time.dt.tz) == "UTC"


def test_parse_rejects_wrong_location_count():
    try:
        la.parse_ensemble(_payload(), GRID.iloc[:1])
    except ValueError:
        return
    raise AssertionError("devia recusar número de locais diferente da grade")


def test_archive_skips_run_already_saved(tmp_path, monkeypatch):
    now = datetime(2026, 12, 7, 1, 0, tzinfo=timezone.utc)
    meta = {"last_run_initialisation_time": 1796558400, "last_run_availability_time": 1796597880, "temporal_resolution_seconds": 10800}
    monkeypatch.setattr(la, "read_meta", lambda name: meta)
    calls = []
    monkeypatch.setattr(la, "fetch", lambda url, **k: calls.append(url) or _payload())
    first = la.archive_model("ecmwf_ifs025", "x", GRID, tmp_path, now)
    second = la.archive_model("ecmwf_ifs025", "x", GRID, tmp_path, now)
    assert first["status"] == "gravado"
    assert first["reference_time"] == "2026-12-06T12:00:00Z"
    assert second["status"] == "ja_arquivado"
    assert len(calls) == 1
    path = la.archive_path(tmp_path, "ecmwf_ifs025", datetime(2026, 12, 6, 12, tzinfo=timezone.utc))
    stored = json.loads(pq.read_table(path).schema.metadata[b"archive"])
    assert stored["init_time_utc"] == "2026-12-06T12:00:00Z"
    assert len(stored["sha256_response"]) == 64


def _utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def test_archived_index_comes_from_log_without_files(tmp_path):
    la.append_log(tmp_path, [{"source": "open-meteo:ecmwf_ifs025", "item": "ensemble", "reference_time": "2026-12-06T12:00:00Z",
                              "available_at_utc": "", "status": "gravado", "rows": 1, "bytes": 1, "detail": ""}], _utc(2026, 12, 7))
    assert la.archived_inits(tmp_path, "ecmwf_ifs025") == {_utc(2026, 12, 6, 12)}
    assert la.archived_inits(tmp_path, "ncep_gefs025") == set()


def test_missed_runs_are_logged_lost_once(tmp_path, monkeypatch):
    now = _utc(2026, 12, 7, 18)
    for init in ("2026-12-06T12:00:00Z", "2026-12-07T06:00:00Z"):
        la.append_log(tmp_path, [{"source": "open-meteo:ecmwf_ifs025", "item": "ensemble", "reference_time": init,
                                  "available_at_utc": "", "status": "gravado", "rows": 1, "bytes": 1, "detail": ""}], now)

    def refuse(url, **k):
        assert "run=2026-12-0" in url
        raise la.FetchError(f"HTTP 400 em {url}")

    monkeypatch.setattr(la, "fetch", refuse)
    rows = la.recover_missed("ecmwf_ifs025", GRID, tmp_path, now, _utc(2026, 12, 7, 6))
    assert [(r["reference_time"], r["status"]) for r in rows] == [("2026-12-06T18:00:00Z", "perdida"), ("2026-12-07T00:00:00Z", "perdida")]
    la.append_log(tmp_path, rows, now)
    assert la.recover_missed("ecmwf_ifs025", GRID, tmp_path, now, _utc(2026, 12, 7, 6)) == []


def test_missed_run_is_recovered_when_source_serves_it(tmp_path, monkeypatch):
    now = _utc(2026, 12, 7, 18)
    la.append_log(tmp_path, [{"source": "open-meteo:ncep_gefs025", "item": "ensemble", "reference_time": "2026-12-07T00:00:00Z",
                              "available_at_utc": "", "status": "gravado", "rows": 1, "bytes": 1, "detail": ""}], now)
    monkeypatch.setattr(la, "fetch", lambda url, **k: _payload())
    rows = la.recover_missed("ncep_gefs025", GRID, tmp_path, now, _utc(2026, 12, 7, 12))
    assert [(r["reference_time"], r["status"]) for r in rows] == [("2026-12-07T06:00:00Z", "recuperado")]
    assert la.archive_path(tmp_path, "ncep_gefs025", _utc(2026, 12, 7, 6)).exists()


def test_old_gaps_are_lost_without_asking_the_source(tmp_path, monkeypatch):
    now = _utc(2026, 12, 20)
    la.append_log(tmp_path, [{"source": "open-meteo:ncep_gefs025", "item": "ensemble", "reference_time": "2026-12-07T00:00:00Z",
                              "available_at_utc": "", "status": "gravado", "rows": 1, "bytes": 1, "detail": ""}], now)
    calls = []
    monkeypatch.setattr(la, "fetch", lambda url, **k: calls.append(url) or _payload())
    rows = la.recover_missed("ncep_gefs025", GRID, tmp_path, now, _utc(2026, 12, 7, 18))
    assert [r["status"] for r in rows] == ["perdida", "perdida"]
    assert calls == []


def test_run_logs_errors_without_raising(tmp_path, monkeypatch):
    monkeypatch.setattr(la, "GRID_CSV", tmp_path / "grid.csv")
    GRID.to_csv(tmp_path / "grid.csv", index=False)

    def boom(*a, **k):
        raise la.FetchError("fora do ar")

    monkeypatch.setattr(la, "read_meta", boom)
    rows = la.run(tmp_path, now=datetime(2026, 12, 7, 1, tzinfo=timezone.utc), with_latency=False)
    assert [r["status"] for r in rows] == ["erro", "erro"]
    log = pd.read_csv(tmp_path / "log" / "archive_log_2026.csv")
    assert len(log) == 2


def test_loss_by_month_counts_each_run_once():
    def row(ref, status, model="ecmwf_ifs025"):
        return {"source": f"open-meteo:{model}", "reference_time": ref, "status": status}

    log = [row("2026-12-06T12:00:00Z", "gravado"), row("2026-12-06T12:00:00Z", "ja_arquivado"),
           row("2026-12-07T00:00:00Z", "perdida"), row("2026-12-07T06:00:00Z", "perdida"),
           row("2026-12-07T06:00:00Z", "recuperado"), row("2027-01-01T00:00:00Z", "perdida"),
           {"source": "ana:legado", "reference_time": "2026-12-07 06:30:00", "status": "ok"}]
    table = la.loss_by_month(log).set_index(["modelo", "mês"])
    dec = table.loc[("ecmwf_ifs025", "2026-12")]
    assert (dec["arquivadas"], dec["perdidas"]) == (2, 1)
    assert table.loc[("ecmwf_ifs025", "2027-01"), "fração perdida"] == 1.0
    assert "ncep_gefs025" not in table.index.get_level_values(0)
