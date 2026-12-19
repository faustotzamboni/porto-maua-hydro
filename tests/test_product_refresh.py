"""Tempo de cada fonte na previsão ao vivo.

A execução 48444643542 (10/12/2026 01:00 UTC) foi cancelada aos 25 min. Estes testes
não vão à rede: o orçamento, o corte da thread e a troca para a reserva.
"""

import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.backtest import config, data
from src.features import table
from src.ingest import ana
from src.ingest.http import FetchError
from src.models import baselines
from src.product import forecast, refresh


def test_call_within_returns_before_a_slow_call_finishes():
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        refresh.call_within(lambda: time.sleep(5), 0.05)
    assert time.monotonic() - started < 1


def test_call_within_returns_the_value():
    assert refresh.call_within(lambda: 7, 1) == 7


def test_budget_skips_a_slow_source_and_keeps_going():
    clock = [0.0]
    limits = {"ana": 10.0, "ons": 10.0, "ecmwf": 10.0, "gfs": 10.0, "solo": 10.0, "pluviometros": 10.0, "qc": 5.0}

    def invoke(group, source, seconds):
        if source == "au":
            clock[0] += seconds
            raise TimeoutError("lento")
        if source == "ons":
            raise RuntimeError("http 500")
        clock[0] += 1
        return f"{source} ok em {seconds:.0f} s"

    notes, skipped = refresh.run_with_budget(
        invoke, total_s=15, limits=limits, clock=lambda: clock[0], log=lambda _message: None,
    )
    assert "au" in skipped
    assert "pluviometros" in skipped
    assert "pm" not in skipped
    assert "ons" not in skipped
    assert any(note.startswith("pulada pm") for note in notes) is False
    assert any("ons erro" in note for note in notes)
    assert any(note == "qc ok em 5 s" for note in notes)
    assert any(note.startswith("pulada au:") for note in notes)


def test_porto_maua_timeout_is_not_a_reserve():
    def invoke(group, source, seconds):
        if source == "pm":
            raise TimeoutError("lento")
        return f"{source} ok"

    _notes, skipped = refresh.run_with_budget(
        invoke, total_s=1000, limits={key: 10.0 for key in refresh.LIMIT_S}, clock=lambda: 0.0, log=lambda _m: None,
    )
    assert "pm" not in skipped
    assert skipped == frozenset()


def test_failed_refresh_keeps_the_previous_file(tmp_path, monkeypatch):
    target = tmp_path / "mes.parquet"
    target.write_bytes(b"old")
    def boom(*_args, **_kwargs):
        raise FetchError("lento")

    monkeypatch.setattr(ana, "partial_path", lambda *args, **kwargs: target)
    monkeypatch.setattr(ana, "closed_path", lambda *args, **kwargs: target)
    monkeypatch.setattr(ana, "fetch", boom)
    with pytest.raises(FetchError):
        ana.fetch_month("74720000", 2026, 12, date(2026, 12, 9), force=True, timeout=1, retries=0)
    assert target.read_bytes() == b"old"
    path, how = ana.fetch_month("74720000", 2026, 12, date(2026, 12, 9), force=False)
    assert (path, how) == (target, "cache")


def test_empty_foz_routing_is_missing():
    idx = pd.DatetimeIndex(["2024-01-01"], tz="UTC")
    full = pd.Series([1000.0], index=idx)
    empty = full.iloc[0:0]
    q0, dq = table.known_foz_routing(empty, idx, (24,))
    assert np.isnan(q0[0]) and np.isnan(dq[0, 0])
    last = data.last_available(empty, idx, 2)
    out = baselines.foz_delta_q(idx, idx, np.array([400.0]), empty, pd.DatetimeIndex(last.hora), (24,))
    assert np.isnan(out[0, 0])


def test_blank_sources_drops_only_the_skipped_ones():
    idx = pd.date_range("2024-01-01", periods=2, freq="h", tz="UTC")
    level = pd.Series([10.0, 11.0], index=idx)
    flow = pd.DataFrame({"q": level, "afl": level})
    rain = pd.DataFrame({"chapeco": [1.0, 2.0]}, index=idx)
    prev = {0: pd.DataFrame({"chapeco": [3.0, 4.0], "acima_foz": [5.0, 6.0]}, index=idx)}
    src = table.Sources(
        ana={"pm": level, "au": level, "ita": level},
        ons={"foz": flow},
        gauge_rain=rain,
        soil=pd.DataFrame(),
        prev={"ecmwf": prev},
        era5=pd.DataFrame(),
        zone_area=pd.Series(dtype=float),
    )
    out = forecast.blank_sources(src, frozenset({"au", "ons", "ecmwf", "pluviometros"}))
    assert len(src.ana["au"]) == 2
    assert out.ana["au"].empty
    assert len(out.ana["pm"]) == 2
    assert out.ons["foz"].q.empty
    assert out.prev["ecmwf"][0].empty
    assert list(out.prev["ecmwf"][0].columns) == ["chapeco", "acima_foz"]
    assert out.gauge_rain.empty


def test_skipped_ons_uses_the_reserve_model():
    bundle, rows = _bundle_with_ons_reserve()
    for lead in config.LEADS:
        rows[lead] = rows[lead].copy()
        rows[lead]["foz_q"] = np.nan
    hours, rain_ok, reserva = forecast.hourly(bundle, rows, 500.0, "estavel", frozenset({"ons"}))
    assert rain_ok is False
    assert reserva == "reserva sem ONS"
    assert hours[24]["p50"] == pytest.approx(600.0)
    assert hours[48]["linha"] == "m1"


def test_skipped_gauges_are_named_on_the_reserve():
    bundle, rows = _bundle_with_ons_reserve()
    _hours, _rain_ok, reserva = forecast.hourly(
        bundle, rows, 500.0, "estavel", frozenset({"pluviometros", "irai"}),
    )
    assert reserva == "reserva sem Iraí e sem pluviômetros"


def test_cache_action_does_not_target_node_20():
    text = Path(".github/workflows/forecast.yml").read_text(encoding="utf-8")
    assert "actions/cache@v4" not in text
    assert "actions/cache@v6" in text


def _bundle_with_ons_reserve():
    from tests.test_product_forecast import _bundle

    bundle, rows = _bundle()
    base_cols = ("au_h", "ita_h")
    for lead in config.LEADS:
        bundle.fitted[("sem_ons", lead, "au_ita")] = forecast.model.Fitted(
            "sem_ons", lead, "au_ita", base_cols, np.zeros(2), np.ones(2),
            _intercept(2, 100.0), np.zeros(2),
        )
        bundle.conformal[("sem_ons", lead)] = {None: np.zeros(len(config.QUANTILES))}
    return bundle, rows


def _intercept(n_columns: int, value: float) -> np.ndarray:
    coef = np.zeros((n_columns + 1, len(config.QUANTILES)))
    coef[-1, :] = value
    return coef


def test_update_time_is_marked_only_when_every_batch_arrived(monkeypatch, tmp_path):
    from src.features import rain
    from src.ingest import openmeteo

    monkeypatch.setattr(rain, "CACHE_DIR", tmp_path)

    def failing(url, timeout=None, retries=None):
        raise FetchError("handshake")

    monkeypatch.setattr(refresh, "fetch", failing)
    out = refresh.update_recent_zones("prev_gfs_seamless", ("precipitation",), days=1, end_offset_days=1, seconds=None, log=lambda _m: None)
    assert out == "prev_gfs_seamless sem atualização"
    assert rain.last_update("prev_gfs_seamless") is None

    def parse(payload, points):
        times = pd.date_range("2026-12-10", periods=2, freq="h")
        return pd.DataFrame([{"point_id": p, "time": t, "precipitation": 1.0} for p in points.point_id for t in times])

    monkeypatch.setattr(refresh, "fetch", lambda url, timeout=None, retries=None: b"{}")
    monkeypatch.setattr(openmeteo, "parse", parse)
    out = refresh.update_recent_zones("prev_gfs_seamless", ("precipitation",), days=1, end_offset_days=1, seconds=None, log=lambda _m: None)
    assert out.startswith("prev_gfs_seamless ")
    assert rain.last_update("prev_gfs_seamless") is not None
    assert (tmp_path / "chuva_zona_prev_gfs_seamless_precipitation.parquet").exists()


# Rota 2 da ANA (HidroWebService), reserva da legada desde 19/12/2026. Sem rede.

def _v2_frame(codes, start="2026-11-20 00:00:00", end="2026-12-19 16:00:00", step="15min"):
    times = pd.date_range(start, end, freq=step).strftime("%Y-%m-%d %H:%M:%S")
    rows = [{"cod_estacao": c, "data_hora": t, "vazao": None, "nivel": 400.0, "chuva": 0.0} for c in codes for t in times]
    return pd.DataFrame(rows, columns=ana.SCHEMA.names).iloc[::-1].reset_index(drop=True)


def test_months_include_the_previous_one_only_at_the_turn():
    assert refresh.ana_months(date(2026, 12, 19)) == [(2026, 12)]
    assert refresh.ana_months(date(2027, 1, 1)) == [(2026, 12), (2027, 1)]
    assert refresh.ana_months(date(2027, 3, 8)) == [(2027, 2), (2027, 3)]
    assert refresh.ana_months(date(2027, 3, 9)) == [(2027, 3)]


def test_legacy_failure_switches_every_station_to_one_route2_query(tmp_path, monkeypatch):
    monkeypatch.setattr(ana, "RAW_DIR", tmp_path)
    legacy_calls, v2_calls = [], []

    def legacy(code, *args, **kwargs):
        legacy_calls.append(code)
        raise FetchError("timeout")

    def v2(codes, **kwargs):
        v2_calls.append(tuple(codes))
        return _v2_frame(codes)

    monkeypatch.setattr(ana, "fetch_month", legacy)
    monkeypatch.setattr(ana, "fetch_recent_hidrowebservice", v2)
    refresh._ana_run.clear()
    today = date(2026, 12, 19)
    notes = [refresh.refresh_station(table.STATIONS[name], today, 30, log=lambda _m: None) for name in refresh.ANA_SOURCES]
    assert legacy_calls == [table.STATIONS["pm"]]
    assert len(v2_calls) == 1 and set(v2_calls[0]) == {table.STATIONS[n] for n in refresh.ANA_SOURCES}
    assert all("rota 2" in note for note in notes)
    for name in refresh.ANA_SOURCES:
        code = table.STATIONS[name]
        df = ana.load_station(code)
        assert df.data_hora.min() == "2026-12-01 00:00:00" and df.data_hora.max() == "2026-12-19 16:00:00"


def test_route2_failure_is_not_retried_for_each_station(tmp_path, monkeypatch):
    monkeypatch.setattr(ana, "RAW_DIR", tmp_path)
    calls = []
    monkeypatch.setattr(ana, "fetch_month", lambda *a, **k: (_ for _ in ()).throw(FetchError("legada fora")))

    def v2(codes, **kwargs):
        calls.append(1)
        raise FetchError("rota 2 fora")

    monkeypatch.setattr(ana, "fetch_recent_hidrowebservice", v2)
    refresh._ana_run.clear()
    for name in refresh.ANA_SOURCES:
        with pytest.raises(FetchError):
            refresh.refresh_station(table.STATIONS[name], date(2026, 12, 19), 30, log=lambda _m: None)
    assert len(calls) == 1


def test_route2_keeps_the_start_of_the_month_and_never_touches_a_closed_month(tmp_path, monkeypatch):
    monkeypatch.setattr(ana, "RAW_DIR", tmp_path)
    code = "74720000"
    old = _v2_frame([code], start="2027-01-01 00:00:00", end="2027-01-20 00:00:00", step="1h")
    ana._write(old, ana.partial_path(code, 2027, 1, date(2027, 1, 20)), {"route": "legado"})
    window = _v2_frame([code], start="2027-01-02 00:00:00", end="2027-01-31 12:00:00", step="1h")
    path, rows = ana.write_month_hidrowebservice(window, code, 2027, 1, date(2027, 1, 31))
    df = ana.load_station(code)
    assert path.name.endswith("_parcial_20270131.parquet")
    assert df.data_hora.min() == "2027-01-01 00:00:00" and df.data_hora.max() == "2027-01-31 12:00:00"
    assert df.data_hora.is_unique and rows == len(df)
    closed = ana.closed_path(code, 2026, 12)
    ana._write(_v2_frame([code], start="2026-12-01", end="2026-12-31 23:00:00", step="1h"), closed, {"route": "legado"})
    before = closed.read_bytes()
    kept, n = ana.write_month_hidrowebservice(_v2_frame([code]), code, 2026, 12, date(2027, 1, 7))
    assert (kept, n) == (closed, 0) and closed.read_bytes() == before


def test_route2_payload_maps_to_the_raw_schema():
    payload = (b'{"items": [{"codigoestacao": "74720000", "Data_Hora_Medicao": "2026-12-19 13:30:00.0",'
               b' "Cota_Adotada": "766.00", "Vazao_Adotada": null, "Chuva_Adotada": "0.20"},'
               b' {"codigoestacao": "74720000", "Data_Hora_Medicao": "2026-12-19 13:45:00.0",'
               b' "Cota_Adotada": null, "Vazao_Adotada": "4511.03", "Chuva_Adotada": "0.00"}]}')
    df = ana.parse_hidrowebservice(payload)
    assert list(df.columns) == ana.SCHEMA.names
    assert df.data_hora.tolist() == ["2026-12-19 13:45:00", "2026-12-19 13:30:00"]
    assert df.nivel.isna().tolist() == [True, False] and df.nivel.iloc[1] == 766.0
    assert df.vazao.iloc[0] == 4511.03 and df.chuva.iloc[1] == pytest.approx(0.2)


def test_credentials_go_in_headers_never_in_the_url():
    seen = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return b"{}"

    def opener(request, timeout=None):
        seen["url"], seen["headers"] = request.full_url, dict(request.header_items())
        return Response()

    from src.ingest import http
    http.fetch("https://example.test/x", retries=0, opener=opener, min_interval=0,
               extra_headers={"Identificador": "id-x", "Senha": "senha-x"})
    assert "senha-x" not in seen["url"] and seen["headers"].get("Senha") == "senha-x"
