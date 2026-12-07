# Porto Mauá — auditoria de estações

Catálogo lido em 05/11/2026 do inventário ANA (`HidroInventario`) e do CSV horário do ONS de novembro de 2026. Os códigos estão em `config/stations.yaml`.

O código `75780000` não é Porto Mauá. O inventário da ANA, em 05/11/2026, devolveu esse código como Passo São Borja. Porto Mauá é `74720000`.

## Telemetria

```text
python scripts/test_porto_maua_connection.py
```

O script relê o inventário de `74720000` e pede os últimos 7 dias em `DadosHidrometeorologicos`. Na execução de 05/11/2026 a série de Porto Mauá veio em passo de 15 minutos, com cota em todos os 731 pontos e vazão em nenhum. O último ponto foi 601 cm às 15:30. Essa rota legada não exige senha. A API nova (HidroWebService) exige credencial pedida a `hidro@ana.gov.br`.

## Atraso

```text
python scripts/download_lag_series.py
python scripts/estimate_travel_lag.py
```

O cálculo está em `scripts/estimate_travel_lag.py`. Ele usa só horas observadas, sem spline. Na cheia de 26/04 a 16/05/2024 o atraso de maior correlação foi 14 h entre Itapiranga e Porto Mauá (r = 0,968) e 25 h entre a defluência da Foz do Chapecó e Porto Mauá (r = 0,901). Os dois picos são largos. A janela de 29/10 a 05/11/2026 não repete o mesmo k*.
