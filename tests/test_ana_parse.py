import unittest
from datetime import datetime

from src.collectors.ana_collector import (
    _rows,
    fetch_inventory,
    summarize_interval,
)
from src.collectors.ana_collector import TelemetryPoint


INVENTORY_XML = b"""<?xml version="1.0" encoding="utf-8"?>
<DataSet xmlns="http://MRCS/">
  <Table>
    <Codigo>74720000</Codigo>
    <Nome>PORTO MAU\xc3\x81</Nome>
    <RioNome>RIO URUGUAI</RioNome>
    <nmMunicipio>PORTO MAU\xc3\x81</nmMunicipio>
    <nmEstado>RIO GRANDE DO SUL</nmEstado>
    <Latitude>-27.5781</Latitude>
    <Longitude>-54.6831</Longitude>
    <AreaDrenagem>90700</AreaDrenagem>
    <Operando>1</Operando>
    <TipoEstacaoTelemetrica>1</TipoEstacaoTelemetrica>
    <PeriodoTelemetricaInicio>2018-12-01 00:00:00</PeriodoTelemetricaInicio>
    <PeriodoTelemetricaFim></PeriodoTelemetricaFim>
    <OperadoraSigla>SGB-CPRM</OperadoraSigla>
  </Table>
</DataSet>
"""


class InventoryParseTest(unittest.TestCase):
    def test_rows_keep_station_code(self) -> None:
        rows = _rows(INVENTORY_XML)
        self.assertEqual(rows[0]["Codigo"], "74720000")

    def test_interval_median_ignores_a_gap(self) -> None:
        points = [
            TelemetryPoint(datetime(2026, 11, 1, 0), 100, None, 0),
            TelemetryPoint(datetime(2026, 11, 1, 1), 101, None, 0),
            TelemetryPoint(datetime(2026, 11, 1, 2), 102, None, 0),
            TelemetryPoint(datetime(2026, 11, 1, 10), 103, None, 0),
        ]
        report = summarize_interval(points, now=datetime(2026, 11, 1, 12))
        self.assertEqual(report.median_step_hours, 1.0)
        self.assertEqual(report.age_hours, 2.0)
        self.assertEqual(report.count, 4)


class InventoryNetworkGuardTest(unittest.TestCase):
    def test_fetch_inventory_is_callable(self) -> None:
        self.assertTrue(callable(fetch_inventory))


if __name__ == "__main__":
    unittest.main()
