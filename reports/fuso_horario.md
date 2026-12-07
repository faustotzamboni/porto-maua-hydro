# Teste empírico de fuso (Fase 1, tarefa 2)

Gerado por `python -m src.qc.timezone_check`.

## Conclusão

- **ANA (serviço legado):** UTC-3 fixo, sem horário de verão. Conversão: somar 3 h.
- **ONS (dados abertos horários):** hora civil de Brasília **com horário de verão** até fev/2019, rotulada pelo fim da hora;
  a 24ª hora vem como `23:59`. Conversão pelo início da hora com `America/Sao_Paulo`; a hora que não existe (entrada) e a
  que se repete (saída) ficam sem hora UTC e fora da série limpa.
- **Open-Meteo:** pedido com `timezone=GMT`, já em UTC.

Cadeia de evidências: (1) a ANA está no relógio de Brasília, não em UTC; (2) o ONS tem a assinatura do horário de verão
(hora 01:00 defeituosa em 6 de 7 dias de entrada, contra 0.9% dos dias comuns); (3) dentro do horário
de verão a ANA fica 1 h atrás do ONS na Foz e até Iraí, enquanto Foz -> Iraí só com ANA não muda. Logo a ANA não muda de
relógio. As falhas da ANA nas noites de transição (seção 4) são registros perdidos, não hora civil. (4) Nos dias recentes
em que o SGB mostra o mesmo sensor, a cota com epoch UTC do SGB é idêntica à da ANA convertida com UTC-3 (seção 6).

## 1. ANA contra ERA5 (UTC)

Chuva horária dos postos (soma em (H-1, H] no relógio da ANA), meses de mar a out, contra o ERA5 na célula mais próxima.
`r_kh` = correlação com o ERA5 k horas depois. Pico em 3-4 h descarta UTC (pico seria 0 h). A hora a mais em alguns postos
é compatível com a convenção de acumulação do ERA5 e com o atraso conhecido da convecção na reanálise; não é fuso.

| posto | horas | lag_pico_h | r_0h | r_1h | r_2h | r_3h | r_4h | r_5h | r_6h |
|---|---|---|---|---|---|---|---|---|---|
| 74720000 | 40840 | 3 | 0.253 | 0.295 | 0.335 | 0.369 | 0.364 | 0.335 | 0.303 |
| 74329000 | 44427 | 4 | 0.252 | 0.295 | 0.343 | 0.375 | 0.386 | 0.351 | 0.31 |
| 74500000 | 41773 | 3 | 0.267 | 0.316 | 0.366 | 0.39 | 0.382 | 0.359 | 0.33 |
| 74100000 | 109225 | 4 | 0.267 | 0.31 | 0.34 | 0.365 | 0.374 | 0.36 | 0.325 |
| 73960000 | 56531 | 4 | 0.224 | 0.263 | 0.304 | 0.348 | 0.369 | 0.359 | 0.324 |

## 2. Assinatura do horário de verão no ONS

Na entrada, o relógio civil pula de 00:00 para 01:00: a hora rotulada 01:00 (que cobre 00:00-01:00) não existe.
Um relógio fixo não teria motivo para falhar justo nessa hora e nesses dias.

| dia de entrada | hora 01:00 |
|---|---|
| 2012-10-21 | normal |
| 2013-10-20 | parcial (76 m³/s; vizinhas 1614) |
| 2014-10-19 | parcial (76 m³/s; vizinhas 1794) |
| 2015-10-18 | ausente |
| 2016-10-16 | ausente |
| 2017-10-15 | parcial (75 m³/s; vizinhas 912) |
| 2018-11-04 | parcial (126 m³/s; vizinhas 2048) |

Dias comuns: 53 de 5900 com a hora 01:00 ausente ou parcial (0.9%).

## 3. ONS contra ANA (relógios como as fontes dão)

Degraus de defluência maiores que 800 m³/s na Foz do Chapecó (ONS) e a hora do maior degrau de cota em 74050000 (ANA, jusante
imediata) entre -3 h e +4 h. Cotas fora de 1-3000 cm e variações acima de 100 cm/h ficam fora (a série bruta tem valores de até 65 m).
Fora do horário de verão o degrau cai na mesma hora; dentro, 1 h antes no relógio da ANA: o ONS adianta 1 h e a ANA não.

| período | eventos | -3 h | -2 h | -1 h | +0 h | +1 h | +2 h | +3 h | +4 h |
|---|---|---|---|---|---|---|---|---|---|
| fora do horário de verão | 634 | 13 | 13 | 16 | 416 | 108 | 49 | 12 | 7 |
| horário de verão | 97 | 2 | 0 | 78 | 7 | 7 | 2 | 1 | 0 |

Defasagem até Iraí (74100000, ANA), correlação das variações horárias. Só a partir do ONS a defasagem muda no horário de verão:

| par (relógios das fontes) | período | lag_pico_h | pico_fracionário_h | r_pico |
|---|---|---|---|---|
| ANA 74050000 -> ANA Iraí | fora do horário de verão | 3 | 2.9 | 0.504 |
| ANA 74050000 -> ANA Iraí | horário de verão | 3 | 2.6 | 0.361 |
| ONS Foz -> ANA Iraí | fora do horário de verão | 3 | 3.1 | 0.457 |
| ONS Foz -> ANA Iraí | horário de verão | 2 | 1.9 | 0.394 |

## 4. Falhas da ANA nas noites de transição

Passos diferentes de 15 min entre registros. Não há hora repetida nem registro duplicado nas saídas, e a cota segue contínua:
são registros perdidos (o sistema da ANA descarta as horas que não existem ou se repetem no relógio civil), não troca de relógio.

| posto | data | transição | registros em 4 h | passos diferentes de 15 min |
|---|---|---|---|---|
| 74329000 | 2016-10-16 | entrada | 13 | 01:00: 75 min |
| 74329000 | 2017-02-19 | saída | 15 | 23:00: 45 min |
| 74329000 | 2017-10-15 | entrada | 13 | 01:00: 75 min |
| 74329000 | 2018-02-18 | saída | 15 | 23:00: 45 min |
| 74329000 | 2018-11-04 | entrada | 13 | 01:00: 75 min |
| 74100000 | 2015-10-18 | entrada | 13 | 01:00: 75 min |
| 74100000 | 2016-02-21 | saída | 14 | 23:00: 60 min |
| 74100000 | 2016-10-16 | entrada | 13 | 01:00: 75 min |
| 74100000 | 2017-02-19 | saída | 14 | 23:00: 60 min |
| 74100000 | 2017-10-15 | entrada | 13 | 01:00: 75 min |
| 74100000 | 2018-02-18 | saída | 14 | 23:00: 60 min |
| 74100000 | 2018-11-04 | entrada | 13 | 01:00: 75 min |
| 74100000 | 2019-02-17 | saída | 14 | 23:00: 60 min |
| 74720000 | 2019-02-17 | saída | 13 | 23:30: 75 min |

## 5. Consistência depois da conversão (séries em UTC)

Com as duas fontes em UTC, a defasagem de cada par deve ser a mesma dentro e fora do horário de verão. Diferenças menores
que 1 h no pico fracionário são física (vazão de verão), não relógio. Itapiranga -> Porto Mauá no horário de verão só tem
dez/2018-fev/2019 e correlação fraca.

| par (séries em UTC) | período | lag_pico_h | pico_fracionário_h | r_pico |
|---|---|---|---|---|
| Foz ONS -> Foz ANA 74050000 | fora | 0 | 0.2 | 0.826 |
| Foz ONS -> Foz ANA 74050000 | horário de verão | 0 | 0.2 | 0.72 |
| Foz ONS -> Iraí ANA | fora | 3 | 3.1 | 0.564 |
| Foz ONS -> Iraí ANA | horário de verão | 3 | 2.8 | 0.447 |
| Foz ANA -> Iraí ANA | fora | 3 | 2.8 | 0.767 |
| Foz ANA -> Iraí ANA | horário de verão | 2 | 2.4 | 0.643 |
| Itapiranga -> Porto Mauá (ANA x ANA) | fora | 20 | 20.2 | 0.565 |
| Itapiranga -> Porto Mauá (ANA x ANA) | horário de verão | 21 | 20.7 | 0.226 |
| Foz ONS -> Itapiranga ANA | fora | 14 | 14 | 0.444 |
| Foz ONS -> Itapiranga ANA | horário de verão | 14 | 13.8 | 0.521 |

## 6. Âncora absoluta recente: gráfico do SGB

O gráfico de Porto Mauá no SACE do SGB (`python -m src.ingest.sgb`, arquivo bruto mais recente em `data/raw/sgb/`) traz
a cota com epoch em UTC verdadeiro. Fração de leituras idênticas à série da ANA convertida com UTC-3, deslocada de -1, 0 e
+1 h. Nos dias em que o SGB mostra o mesmo sensor da ANA, 100% das leituras batem com deslocamento 0. Nos outros dias nenhum
deslocamento bate em todas as leituras (o gráfico do SGB tem dois sensores: WEB, que vem da ANA, e DIR, via GOES; a
coincidência parcial com +1 h nesses dias fica para conferir quando o SGB entrar como fonte).

| dia (UTC) | leituras | idênticas, ANA -1 h | idênticas, ANA +0 h | idênticas, ANA +1 h |
|---|---|---|---|---|
| 2026-11-07 | 60 | 0 | 0 | 0.02 |
| 2026-11-08 | 69 | 0 | 0.03 | 0.13 |
| 2026-11-09 | 69 | 0.01 | 0.01 | 0.41 |
| 2026-11-10 | 66 | 0 | 0 | 0.17 |
| 2026-11-11 | 69 | 0 | 0 | 0.13 |
| 2026-11-12 | 63 | 0.13 | 0.21 | 0.7 |
| 2026-11-13 | 63 | 0.15 | 0.19 | 0.73 |
| 2026-11-14 | 66 | 0.13 | 0.24 | 0.68 |
| 2026-11-15 | 63 | 0 | 0 | 0.29 |
| 2026-11-16 | 69 | 0 | 0 | 0 |
| 2026-11-17 | 69 | 0.01 | 0.03 | 0.2 |
| 2026-11-18 | 69 | 0.02 | 0.01 | 0.3 |
| 2026-11-19 | 63 | 0.03 | 0.02 | 0.48 |
| 2026-11-20 | 69 | 0.01 | 0.07 | 0.39 |
| 2026-11-21 | 69 | 0.01 | 0.06 | 0.46 |
| 2026-11-22 | 69 | 0.19 | 0.25 | 0.42 |
| 2026-11-23 | 48 | 0 | 0 | 0 |
| 2026-11-27 | 92 | 0 | 1 | 0 |
| 2026-11-28 | 92 | 0.1 | 1 | 0.1 |
| 2026-11-29 | 96 | 0.14 | 1 | 0.14 |
| 2026-11-30 | 92 | 0 | 1 | 0 |
| 2026-12-01 | 96 | 0.12 | 1 | 0.09 |
| 2026-12-02 | 96 | 0.13 | 1 | 0.16 |
| 2026-12-03 | 92 | 0.22 | 1 | 0.22 |
| 2026-12-04 | 96 | 0.1 | 1 | 0.1 |
| 2026-12-05 | 96 | 0.11 | 1 | 0.11 |
| 2026-12-06 | 96 | 0.17 | 1 | 0.17 |
| 2026-12-07 | 3 |  | 1 | 0 |
