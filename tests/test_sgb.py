from src.ingest import sgb

PAYLOAD = (
    r'new Highcharts.Chart({\"yAxis\":[{\"plotLines\":[{\"zIndex\":7,\"label\":{\"text\":\"Cota de aten\u00E7\u00E3o\",'
    r'\"style\":{\"font\":\"normal 9px\"}},\"value\":800.0},{\"zIndex\":7,\"label\":{\"text\":\"Cota de alerta\",'
    r'\"style\":{\"font\":\"normal 9px\"}},\"value\":950.0}],\"title\":{\"text\":\"Cota (cm)\"}}],'
    r'\"series\":[{\"yAxis\":0,\"data\":[[1794015000000,985.0],[1794015900000,984.0]],\"name\":\"Cota (cm)\"},'
    r'{\"yAxis\":1,\"data\":[[1794015000000,0.2]],\"name\":\"Precipita\u00E7\u00E3o (mm)\"}]})'
)


def test_thresholds_are_read_from_plot_lines():
    assert sgb.thresholds(PAYLOAD) == {"Cota de atenção": 800.0, "Cota de alerta": 950.0}


def test_stage_series_uses_epoch_ms_utc():
    s = sgb.stage_series(PAYLOAD)
    assert list(s) == [985.0, 984.0]
    assert str(s.index[0]) == "2026-11-07 01:30:00+00:00"
