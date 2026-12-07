# Inventário de dados (Fase 1, tarefa 5)

Gerado em 2026-12-07 18:53 UTC por `python -m src.qc.inventory`, depois de `python -m src.qc.process`.
Todas as horas em UTC. "Lacuna %" = horas sem valor limpo entre o primeiro e o último valor válido da série.

## 1. Séries hidrológicas (ANA telemetria e ONS)

| série | início (UTC) | fim (UTC) | registros brutos | horas válidas | lacuna % | nota | passo mediano (min) |
|---|---|---|---|---|---|---|---|
| ANA 74720000 PORTO MAUÁ (cota) | 2018-12-21 | 2026-12-07 00:00 | 267191 | 51587 | 26.1 |  | 15 |
| ANA 74500000 ALTO URUGUAI (cota) | 2020-03-04 | 2026-12-07 00:00 | 258416 | 54673 | 7.7 |  | 15 |
| ANA 74329000 ITAPIRANGA (cota) | 2016-07-28 | 2026-12-07 00:00 | 286171 | 63445 | 30.1 |  | 15 |
| ANA 74100000 IRAÍ (cota) | 2005-09-14 | 2026-11-27 21:00 | 464610 | 143371 | 22.9 |  | 15 |
| ANA 74050000 UHE FOZ DO CHAPECÓ JUSANTE (cota) | 2015-02-25 | 2026-12-07 01:00 | 93312 | 91778 | 11.1 |  | 60 |
| ANA 73960000 BARRA DO CHAPECÓ AUX. (cota) | 2016-07-28 | 2026-12-07 01:00 | 362256 | 83191 | 8.4 |  | 15 |
| ANA 74800000 PORTO LUCENA (cota) | 2005-07-17 | 2026-12-07 00:00 | 451591 | 106022 | 43.5 |  | 15 |
| ONS RIUHFC Foz do Chapecó (defluência) | 2010-09-09 | 2026-12-07 00:00 | 140806 | 140994 | 1 |  | 60 |
| ONS RIITÁ Itá (defluência) | 2010-01-01 | 2026-12-07 00:00 | 146991 | 147191 | 0.8 |  | 60 |
| ONS RIUHMA Machadinho (defluência) | 2010-01-01 | 2026-12-07 00:00 | 146844 | 147134 | 0.9 |  | 60 |
| ONS RIUHBG Barra Grande (defluência) | 2010-01-01 | 2026-12-06 23:00 | 146420 | 146736 | 1.1 |  | 60 |
| ONS RIUHCN Campos Novos (defluência) | 2010-01-01 | 2026-12-07 00:00 | 146732 | 147055 | 0.9 |  | 60 |
| ONS RIUQQX Quebra Queixo (defluência) | 2010-01-01 | 2026-12-07 00:00 | 145721 | 146311 | 1.4 |  | 60 |
| ONS PFPFUN Passo Fundo (defluência) | 2010-01-01 | 2026-12-07 00:00 | 146973 | 147214 | 0.8 |  | 60 |
| ONS RIUHMO Monjolinho (defluência) | 2010-01-01 | 2026-12-07 00:00 | 146497 | 146874 | 1 |  | 60 |
| ONS RIUHSR São Roque (defluência) | 2022-05-06 | 2026-12-07 01:00 | 39771 | 39799 | 1 |  | 60 |
| ONS RIGAR Garibaldi (defluência) | 2013-08-02 | 2026-12-06 23:00 | 115504 | 115701 | 1.1 |  | 60 |

## 2. Cobertura por ano (% das horas do ano com valor limpo)

Anos parciais (início e fim de cada série) aparecem com cobertura menor.

| série | 2001 | 2002 | 2003 | 2004 | 2005 | 2006 | 2007 | 2008 | 2009 | 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ANA 74720000 PORTO MAUÁ | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 100 | 41 | 55 | 39 | 88 | 89 | 94 | 87 | 100 |
| ANA 74500000 ALTO URUGUAI | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 83 | 100 | 88 | 99 | 87 | 94 | 78 |
| ANA 74329000 ITAPIRANGA | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 85 | 76 | 98 | 7 | 21 | 35 | 94 | 99 | 76 | 82 | 100 |
| ANA 74100000 IRAÍ | 0 | 0 | 0 | 0 | 19 | 75 | 88 | 90 | 86 | 74 | 74 | 36 | 69 | 56 | 50 | 84 | 69 | 98 | 90 | 58 | 33 | 100 | 100 | 100 | 98 | 95 |
| ANA 74050000 UHE FOZ DO CHAPECÓ JUSANTE | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 56 | 81 | 71 | 98 | 94 | 98 | 100 | 99 | 80 | 86 | 99 | 99 |
| ANA 73960000 BARRA DO CHAPECÓ AUX. | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 43 | 80 | 80 | 100 | 100 | 100 | 100 | 91 | 97 | 77 | 99 |
| ANA 74800000 PORTO LUCENA | 0 | 0 | 0 | 0 | 0 | 0 | 3 | 37 | 64 | 69 | 66 | 71 | 60 | 25 | 0 | 0 | 0 | 84 | 99 | 100 | 91 | 78 | 86 | 100 | 100 | 84 |
| ONS RIUHFC Foz do Chapecó | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 96 | 100 | 96 | 96 | 95 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| ONS RIITÁ Itá | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 100 | 100 | 96 | 96 | 96 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| ONS RIUHMA Machadinho | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 100 | 100 | 96 | 96 | 96 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| ONS RIUHBG Barra Grande | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 100 | 98 | 95 | 95 | 95 | 99 | 99 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| ONS RIUHCN Campos Novos | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 100 | 100 | 95 | 96 | 96 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| ONS RIUQQX Quebra Queixo | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 99 | 99 | 95 | 96 | 95 | 98 | 99 | 100 | 100 | 100 | 100 | 98 | 98 | 99 | 100 | 100 | 100 |
| ONS PFPFUN Passo Fundo | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 100 | 100 | 96 | 96 | 96 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |
| ONS RIUHMO Monjolinho | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 99 | 100 | 96 | 95 | 95 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 99 | 100 | 100 | 100 | 100 |
| ONS RIUHSR São Roque | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 93 | 100 | 100 | 100 | 100 |
| ONS RIGAR Garibaldi | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 83 | 94 | 100 | 100 | 99 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 | 100 |

## 3. Controle de qualidade

Contagens de `data/processed/series/resumo_qc.csv`. `fora_faixa`, `pico_isolado`, `oscilacao` (sensor subindo e descendo
mais de 30 cm em minutos) e `travado_registros` (mesmo valor por mais de 72 h) saem da série limpa;
`parado` (mesmo valor por mais de 12 h) e `degrau` só são marcados. `interp` = horas preenchidas em lacunas de até 2 h fora de subida.
`horas_corrigidas` = horas de Porto Mauá corrigidas pela deriva do sensor contra a cota diária consistida do HidroWeb
(`src/qc/datum.py`; coluna `correcao_cm`, valor original em `nivel_cm_sem_correcao`).

| serie | registros | horas | obs | obs_vizinho | interp | faltante | fora_faixa | pico_isolado | oscilacao | parado_registros | travado_registros | degrau | duplicado_conflito | hora_ambigua | horas_corrigidas |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ana_74720000 | 267191 | 69782 | 51302 | 92 | 193 | 18195 | 0 | 2 | 82 | 1725 | 1117 | 32 | 0 | 0 | 5677 |
| ana_74500000 | 258416 | 67331 | 54385 | 108 | 180 | 12658 | 9 | 1 | 6 | 68 | 0 | 53 | 0 | 0 | 0 |
| ana_74329000 | 286171 | 91443 | 62646 | 619 | 180 | 27998 | 0 | 152 | 265 | 2234 | 0 | 50 | 2727 | 0 | 0 |
| ana_74100000 | 464610 | 221078 | 125056 | 503 | 17812 | 77707 | 2141 | 168 | 379 | 10270 | 5 | 875 | 5937 | 0 | 0 |
| ana_74050000 | 93312 | 103278 | 90841 | 0 | 937 | 11500 | 943 | 229 | 348 | 1440 | 183 | 626 | 0 | 0 | 0 |
| ana_73960000 | 362256 | 93628 | 82911 | 228 | 52 | 10437 | 0 | 0 | 3 | 6863 | 0 | 10 | 0 | 0 | 0 |
| ana_74800000 | 451591 | 197374 | 95845 | 36 | 10141 | 91352 | 2073 | 17 | 23 | 13503 | 0 | 274 | 0 | 0 | 0 |
| ons_PFPFUN | 146973 | 148414 | 146964 | 0 | 250 | 1200 | 0 | 0 |  | 46083 |  | 0 | 0 | 17 |  |
| ons_RIGAR | 115504 | 117000 | 115469 | 0 | 232 | 1299 | 2 | 0 |  | 43165 |  | 0 | 0 | 10 |  |
| ons_RIITÁ | 146991 | 148414 | 146972 | 0 | 219 | 1223 | 0 | 0 |  | 5976 |  | 0 | 0 | 17 |  |
| ons_RIUHBG | 146420 | 148413 | 146381 | 0 | 355 | 1677 | 0 | 0 |  | 24636 |  | 0 | 0 | 17 |  |
| ons_RIUHCN | 146732 | 148414 | 146723 | 0 | 332 | 1359 | 0 | 0 |  | 28412 |  | 0 | 0 | 17 |  |
| ons_RIUHFC | 140806 | 142385 | 140783 | 0 | 211 | 1391 | 0 | 0 |  | 4806 |  | 0 | 0 | 16 |  |
| ons_RIUHMA | 146844 | 148414 | 146826 | 0 | 308 | 1280 | 4 | 0 |  | 11626 |  | 0 | 0 | 17 |  |
| ons_RIUHMO | 146497 | 148414 | 146439 | 0 | 435 | 1540 | 1 | 0 |  | 52021 |  | 0 | 2 | 17 |  |
| ons_RIUHPJ | 129870 | 133713 | 129836 | 0 | 363 | 3514 | 6 | 0 |  | 27763 |  | 0 | 0 | 14 |  |
| ons_RIUHSR | 39771 | 40209 | 39751 | 0 | 48 | 410 | 2 | 0 |  | 3672 |  | 0 | 0 | 0 |  |
| ons_RIUQQX | 145721 | 148414 | 145645 | 0 | 666 | 2103 | 8 | 0 |  | 59059 |  | 0 | 0 | 17 |  |
| ons_RIUSJO | 132525 | 136717 | 132399 | 0 | 990 | 3328 | 0 | 0 |  | 12052 |  | 0 | 1 | 14 |  |

## 4. Eventos em Porto Mauá

Evento = horas com cota limpa >= limiar; trechos separados por até 24 h viram um evento. Completude medida na janela
[início - 72 h, fim]. A cota diária do HidroWeb (consistida até 2023-12) serve de conferência dos anos com lacuna na telemetria.

| limiar (cm) | eventos na telemetria horária | completos (PM + Itapiranga ou Alto Uruguai + Foz, >= 90%) | eventos na cota diária HidroWeb | maior pico horário (cm) |
|---|---|---|---|---|
| 720 | 38 | 33 | 26 | 1695 |
| 800 | 25 | 21 | 17 | 1695 |

### Eventos por ano

| ano | >= 720 cm | >= 800 cm | >= 720 cm (diária) | >= 800 cm (diária) |
|---|---|---|---|---|
| 2019 | 0 | 0 | 2 | 2 |
| 2020 | 1 | 1 | 2 | 1 |
| 2022 | 4 | 3 | 4 | 4 |
| 2023 | 10 | 6 | 8 | 5 |
| 2024 | 7 | 4 | 6 | 2 |
| 2025 | 4 | 2 | 3 | 2 |
| 2026 | 12 | 9 | 1 | 1 |

### Eventos >= 720 cm (telemetria horária)

| inicio_utc | fim_utc | duracao_h | horas_acima | pico_cm | hora_pico_utc | horas_sem_dado | cob_portomaua | cob_itapiranga | cob_altouruguai | cob_foz_ons | completo |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2020-06-11 22:00 | 2020-06-13 11:00 | 38 | 38 | 814 | 2020-06-12 17:00 | 0 | 1 | 0.255 | 1 | 1 | True |
| 2022-05-30 00:00 | 2022-06-02 08:00 | 81 | 81 | 1226 | 2022-05-31 11:00 | 0 | 1 | 0.667 | 0.438 | 1 | False |
| 2022-06-23 10:00 | 2022-06-27 12:00 | 99 | 99 | 1084 | 2022-06-24 23:00 | 0 | 1 | 0.696 | 1 | 0.988 | True |
| 2022-08-19 19:00 | 2022-08-20 11:00 | 17 | 17 | 768 | 2022-08-20 02:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2022-10-12 12:00 | 2022-10-16 03:00 | 88 | 88 | 1189 | 2022-10-13 10:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2023-06-24 21:00 | 2023-06-25 16:00 | 20 | 20 | 803 | 2023-06-25 04:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2023-07-12 20:00 | 2023-07-16 03:00 | 80 | 80 | 1116 | 2023-07-14 05:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2023-09-06 22:00 | 2023-09-07 00:00 | 3 | 3 | 720 | 2023-09-06 22:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2023-09-09 10:00 | 2023-09-11 05:00 | 44 | 44 | 803 | 2023-09-10 07:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2023-10-22 20:00 | 2023-10-23 13:00 | 18 | 18 | 822 | 2023-10-22 20:00 | 0 | 0.2 | 1 | 1 | 1 | False |
| 2023-10-29 07:00 | 2023-11-07 07:00 | 217 | 200 | 1438 | 2023-11-05 01:00 | 17 | 0.941 | 0.82 | 0.817 | 1 | False |
| 2023-11-10 18:00 | 2023-11-12 02:00 | 33 | 33 | 787 | 2023-11-11 06:00 | 0 | 1 | 1 | 0.99 | 1 | True |
| 2023-11-15 15:00 | 2023-11-23 19:00 | 197 | 196 | 1695 | 2023-11-19 05:00 | 1 | 0.996 | 0.989 | 0.993 | 1 | True |
| 2023-11-25 01:00 | 2023-11-25 11:00 | 11 | 11 | 728 | 2023-11-25 06:00 | 0 | 0.964 | 1 | 0.988 | 1 | True |
| 2023-12-08 20:00 | 2023-12-09 19:00 | 24 | 16 | 739 | 2023-12-09 08:00 | 8 | 0.667 | 1 | 0.99 | 1 | False |
| 2024-05-03 09:00 | 2024-05-08 08:00 | 120 | 120 | 1501 | 2024-05-04 19:00 | 0 | 1 | 1 | 0.948 | 1 | True |
| 2024-06-19 17:00 | 2024-06-20 23:00 | 31 | 31 | 794 | 2024-06-20 03:00 | 0 | 1 | 1 | 0.835 | 1 | True |
| 2024-06-28 06:00 | 2024-06-28 12:00 | 7 | 7 | 723 | 2024-06-28 08:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2024-07-08 23:00 | 2024-07-10 20:00 | 46 | 46 | 894 | 2024-07-09 18:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2024-07-13 22:00 | 2024-07-16 11:00 | 62 | 45 | 761 | 2024-07-16 00:00 | 0 | 1 | 1 | 0.679 | 1 | True |
| 2024-10-12 05:00 | 2024-10-13 07:00 | 27 | 27 | 809 | 2024-10-12 13:00 | 0 | 1 | 0.081 | 0.939 | 1 | True |
| 2024-12-09 01:00 | 2024-12-09 20:00 | 20 | 20 | 803 | 2024-12-09 09:00 | 0 | 0.978 | 0.043 | 0.859 | 1 | False |
| 2025-06-21 11:00 | 2025-06-22 06:00 | 20 | 20 | 775 | 2025-06-21 20:00 | 0 | 1 | 1 | 0.935 | 1 | True |
| 2025-06-24 08:00 | 2025-06-25 10:00 | 27 | 27 | 801 | 2025-06-24 19:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2025-06-29 13:00 | 2025-07-02 19:00 | 79 | 71 | 1203 | 2025-07-01 01:00 | 8 | 0.947 | 1 | 1 | 1 | True |
| 2025-10-19 02:00 | 2025-10-19 14:00 | 13 | 13 | 748 | 2025-10-19 10:00 | 0 | 0.929 | 0.988 | 0.859 | 1 | True |
| 2026-06-29 22:00 | 2026-07-01 10:00 | 37 | 37 | 808 | 2026-06-30 17:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2026-07-03 00:00 | 2026-07-05 03:00 | 52 | 52 | 930 | 2026-07-03 22:00 | 0 | 1 | 1 | 0.734 | 1 | True |
| 2026-07-23 02:00 | 2026-07-26 12:00 | 83 | 83 | 1270 | 2026-07-24 06:00 | 0 | 1 | 1 | 0.194 | 1 | True |
| 2026-07-31 05:00 | 2026-08-01 14:00 | 34 | 34 | 778 | 2026-07-31 22:00 | 0 | 1 | 1 | 0.321 | 1 | True |
| 2026-09-02 01:00 | 2026-09-03 15:00 | 39 | 39 | 880 | 2026-09-02 13:00 | 0 | 1 | 1 | 0.081 | 1 | True |
| 2026-09-12 11:00 | 2026-09-15 04:00 | 66 | 64 | 1058 | 2026-09-13 10:00 | 2 | 0.986 | 1 | 0.072 | 1 | True |
| 2026-09-24 00:00 | 2026-09-24 14:00 | 15 | 15 | 753 | 2026-09-24 07:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2026-10-01 04:00 | 2026-10-03 21:00 | 66 | 66 | 944 | 2026-10-02 12:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2026-10-10 21:00 | 2026-10-16 02:00 | 126 | 101 | 783 | 2026-10-12 10:00 | 0 | 1 | 1 | 0.929 | 1 | True |
| 2026-10-24 17:00 | 2026-10-27 07:00 | 63 | 63 | 1022 | 2026-10-25 23:00 | 0 | 1 | 1 | 0.933 | 1 | True |
| 2026-11-05 23:00 | 2026-11-10 21:00 | 119 | 119 | 1007 | 2026-11-06 17:00 | 0 | 1 | 0.979 | 0.869 | 1 | True |
| 2026-11-25 07:00 | 2026-11-27 21:00 | 63 | 63 | 1031 | 2026-11-26 10:00 | 0 | 1 | 1 | 0.933 | 1 | True |

### Eventos >= 800 cm (telemetria horária)

| inicio_utc | fim_utc | duracao_h | horas_acima | pico_cm | hora_pico_utc | horas_sem_dado | cob_portomaua | cob_itapiranga | cob_altouruguai | cob_foz_ons | completo |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 2020-06-12 08:00 | 2020-06-13 01:00 | 18 | 18 | 814 | 2020-06-12 17:00 | 0 | 1 | 0.3 | 1 | 1 | True |
| 2022-05-30 04:00 | 2022-06-02 00:00 | 69 | 69 | 1226 | 2022-05-31 11:00 | 0 | 1 | 0.695 | 0.418 | 1 | False |
| 2022-06-23 14:00 | 2022-06-26 20:00 | 79 | 79 | 1084 | 2022-06-24 23:00 | 0 | 1 | 0.675 | 1 | 0.993 | True |
| 2022-10-12 14:00 | 2022-10-15 00:00 | 59 | 59 | 1189 | 2022-10-13 10:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2023-06-25 03:00 | 2023-06-25 06:00 | 4 | 4 | 803 | 2023-06-25 04:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2023-07-12 23:00 | 2023-07-15 22:00 | 72 | 72 | 1116 | 2023-07-14 05:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2023-09-10 04:00 | 2023-09-10 12:00 | 9 | 9 | 803 | 2023-09-10 07:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2023-10-22 20:00 | 2023-10-23 01:00 | 6 | 6 | 822 | 2023-10-22 20:00 | 0 | 0.077 | 1 | 1 | 1 | False |
| 2023-10-29 13:00 | 2023-11-07 01:00 | 205 | 188 | 1438 | 2023-11-05 01:00 | 17 | 0.939 | 0.812 | 0.809 | 1 | False |
| 2023-11-15 23:00 | 2023-11-23 02:00 | 172 | 171 | 1695 | 2023-11-19 05:00 | 1 | 0.996 | 0.988 | 0.992 | 1 | True |
| 2024-05-03 13:00 | 2024-05-08 00:00 | 108 | 108 | 1501 | 2024-05-04 19:00 | 0 | 1 | 1 | 0.944 | 1 | True |
| 2024-07-09 03:00 | 2024-07-10 14:00 | 36 | 36 | 894 | 2024-07-09 18:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2024-10-12 11:00 | 2024-10-12 17:00 | 7 | 7 | 809 | 2024-10-12 13:00 | 0 | 1 | 0.076 | 0.924 | 1 | True |
| 2024-12-09 08:00 | 2024-12-09 11:00 | 4 | 4 | 803 | 2024-12-09 09:00 | 0 | 0.974 | 0.039 | 0.829 | 1 | False |
| 2025-06-24 19:00 | 2025-06-24 21:00 | 3 | 3 | 801 | 2025-06-24 19:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2025-06-29 17:00 | 2025-07-02 13:00 | 69 | 61 | 1203 | 2025-07-01 01:00 | 8 | 0.943 | 1 | 1 | 1 | True |
| 2026-06-30 12:00 | 2026-06-30 22:00 | 11 | 11 | 808 | 2026-06-30 17:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2026-07-03 05:00 | 2026-07-04 19:00 | 39 | 39 | 930 | 2026-07-03 22:00 | 0 | 1 | 1 | 0.703 | 1 | True |
| 2026-07-23 06:00 | 2026-07-25 22:00 | 65 | 65 | 1270 | 2026-07-24 06:00 | 0 | 1 | 1 | 0.212 | 1 | True |
| 2026-09-02 05:00 | 2026-09-03 03:00 | 23 | 23 | 880 | 2026-09-02 13:00 | 0 | 1 | 1 | 0.084 | 1 | True |
| 2026-09-12 15:00 | 2026-09-14 18:00 | 52 | 50 | 1058 | 2026-09-13 10:00 | 2 | 0.984 | 1 | 0.073 | 1 | True |
| 2026-10-01 12:00 | 2026-10-03 13:00 | 50 | 50 | 944 | 2026-10-02 12:00 | 0 | 1 | 1 | 1 | 1 | True |
| 2026-10-24 22:00 | 2026-10-26 23:00 | 50 | 50 | 1022 | 2026-10-25 23:00 | 0 | 1 | 1 | 0.926 | 1 | True |
| 2026-11-06 02:00 | 2026-11-10 16:00 | 111 | 111 | 1007 | 2026-11-06 17:00 | 0 | 1 | 0.978 | 0.863 | 1 | True |
| 2026-11-25 14:00 | 2026-11-27 09:00 | 44 | 44 | 1031 | 2026-11-26 10:00 | 0 | 1 | 1 | 0.922 | 1 | True |

## 5. Chuva e umidade do solo (Open-Meteo, grade de 77 pontos)

| produto | variável | pontos | início (UTC) | fim (UTC) | valores não nulos % | arquivos |
|---|---|---|---|---|---|---|
| era5 | precipitation | 77/77 | 2016-01-01 | 2026-12-01 23:00 | 100 | 88 |
| era5_land | soil_moisture_0_to_7cm | 77/77 | 2016-01-01 | 2026-12-01 23:00 | 100 | 88 |
| era5_land | soil_moisture_7_to_28cm | 77/77 | 2016-01-01 | 2026-12-01 23:00 | 100 | 88 |
| prev_ecmwf_ifs025 | precipitation_previous_day1 | 77/77 | 2024-02-03 | 2026-12-06 23:00 | 96.8 | 24 |
| prev_gfs_seamless | precipitation_previous_day1 | 77/77 | 2024-01-19 | 2026-12-06 23:00 | 98.3 | 24 |

## 6. Previsões de chuva arquivadas ao vivo (branch `archive`)

| modelo | rodadas | primeira | última | MB | perdidas |
|---|---|---|---|---|---|
| ecmwf_ifs025 | 3 | ecmwf_ifs025_20261206T12Z.parquet | ecmwf_ifs025_20261207T06Z.parquet | 0.6 | 2026-12-07 00Z |
| ncep_gefs025 | 3 | ncep_gefs025_20261206T18Z.parquet | ncep_gefs025_20261207T06Z.parquet | 0.4 | nenhuma |

## 7. Pluviômetros telemétricos da ANA na área incremental

Plataformas fluviométricas telemétricas dentro dos polígonos (`python -m src.ingest.ana_gauges --download`). `postos` = sondadas
(mês 2026-10 no cache bruto); `com_chuva` = com algum registro de chuva, baixadas desde 2018-09. Inclui as estações principais.

| zona | postos | com_chuva |
|---|---|---|
| altouruguai_portomaua | 14 | 8 |
| chapeco | 62 | 32 |
| foz_irai | 4 | 3 |
| guarita | 15 | 8 |
| irai_itapiranga | 20 | 14 |
| itapiranga_altouruguai | 1 | 1 |
| peperi | 8 | 4 |
| turvo | 10 | 6 |
| varzea | 7 | 6 |

## 8. Séries da tabela do plano

| série do plano | situação | detalhe |
|---|---|---|
| Cota de Porto Mauá 74720000 (ANA telemetria) | baixada | seções 1-4; desde 2018-12-21 |
| Cota e vazão consistidas de Porto Mauá (HidroWeb) | baixada (cota e vazão diárias) | HidroSerieHistorica: consistido 2018-12..2023-12, bruto até 2026-06 (`src/ingest/ana_hidroserie.py`) |
| Medições de descarga e curva-chave de Porto Mauá | pendente: credencial | a API de documentos do HidroWeb devolve 401 sem login; o HidroWebService exige ANA_HIDRO_ID/ANA_HIDRO_SENHA |
| Alto Uruguai, Itapiranga, Iraí, Foz Jusante, Barra do Chapecó (ANA) | baixadas | seções 1-3 |
| Porto Lucena 74800000 (ANA) | baixada | seções 1-3 |
| ONS: Foz do Chapecó, Itá, Machadinho, Barra Grande, Campos Novos (e demais da bacia) | baixadas | 2010-01..hoje, seções 1-3 |
| Chuva horária em grade (ERA5) e umidade do solo (ERA5-Land) | baixadas | seção 5; a chuva do ERA5-Land vem nula, por isso a chuva é do ERA5 |
| Pluviômetros telemétricos da ANA | 141 plataformas sondadas, 82 com chuva | seção 7; na rota legada a chuva sai pelo código fluviométrico da plataforma (os códigos pluviométricos respondem 'Sem dados'); só a área incremental (acima da Foz a afluência já vem do ONS), desde 2018-09 |
| Previsões de chuva arquivadas (Previous Runs) | baixadas | prev_ecmwf_ifs025 2024-02..2026-12; prev_gfs_seamless 2024-01..2026-12. A Historical Forecast API não foi baixada: costura só os primeiros prazos de cada rodada |
| Previsões ao vivo do ensemble (tarefa 6) | arquivando: 6 rodadas | seção 6; workflow `archive_live.yml` de 3 em 3 h, branch `archive`; rodadas perdidas na coluna `perdidas` |
| Cotas de alerta do SGB e previsões oficiais | cotas lidas: atenção 800 cm, alerta 950 cm, inundação 1050 cm | gráfico do SACE (`python -m src.ingest.sgb`); o SGB não publica previsão numérica para Porto Mauá no painel público |
| Datas reais de paralisação da balsa | pendente: sem fonte pública estruturada | precisa do operador, da prefeitura ou de registro próprio |
