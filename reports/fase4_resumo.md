# Fase 4: resumo (08/12/2026)

Fontes: `reports/scorecard.md` (folds, `python -m src.backtest.scorecard`) e `reports/holdout.md` (`python -m src.backtest.holdout`, aberto uma vez). O detalhe está em `docs/STATUS.md`.

## O produto congelado (commit `70caa17`)

- Regressão linear por quantis do ΔH, em cascata pelos padrões de disponibilidade do Alto Uruguai e de Itapiranga (M1).
- De 1 a 36 h, só dados observados. Em 48, 60 e 72 h, entra também a chuva prevista do ECMWF.
- Faixas: conformal por quantil, antecedência e grupo. Features com QC causal e alvo com QC completo.
- Ficaram fora: o LightGBM (M2), a calibração isotônica e a regra de cheia.

## Decisões antes do holdout

- **QC causal.** O QC das features olhava o futuro: janela centrada, pico isolado, trecho travado inteiro e correção pela cota consistida. A versão causal muda o MAE do M1 na faixa em no máximo 0,5% (24 h: 45,3 × 45,3 cm; `scratch/causal_compare.py`). Foi adotada porque é o que roda ao vivo.
- **Regra de cheia.** O gatilho é a Foz ou a cota acima do P99 do treino. Nas 756 emissões com gatilho, o MAE em 24 h é de 59 cm no M1, 84 com a mistura com a Foz e 68 com o teto. Nenhuma das duas passou em nenhuma antecedência, então a regra não entra.

## Holdout (2025-12-07 a 2026-12-06, 8.741 emissões)

MAE na faixa de decisão (600-1000 cm), em cm:

| método | 1 h | 6 h | 12 h | 24 h | 36 h | 48 h | 72 h |
|---|---|---|---|---|---|---|---|
| persistência | 21 | 55 | 93 | 153 | 194 | 219 | 247 |
| tendência amortecida | 7 | 28 | 60 | 128 | 180 | 217 | 252 |
| propagação da Foz | 17 | 36 | 54 | 83 | 134 | 180 | 227 |
| legado (produção) | 54 | 95 | 112 | 137 | 154 | 178 | 214 |
| **produto** | **3** | **9** | **19** | **43** | **84** | **110** | **137** |

| critério pré-registrado | resultado |
|---|---|
| MAE e CRPS na faixa < persistência e tendência (1-72 h) | passa |
| MAE na faixa < Foz (1-72 h) | passa |
| BSS de P(H ≥ 800) > 0 em 24 e 48 h | passa (0,78 e 0,33) |
| Cobertura P10-P90 de 75-85% | **falha** em 36-72 h (70-74%); passa de 1 a 24 h (76-77%) |
| Confiabilidade ≤ 0,10 em 24 e 48 h | **falha**: 0,13 em 24 h (P de 0,3 a 0,8 altas demais); 0,103 em 48 h |

**set/2026** (08 a 22/09):
- MAE na faixa em 24 h: 63 cm, contra 115 da Foz e 190 da persistência.
- Na cheia de 13/09 (1.058 cm), o produto errou o pico em +138 cm em 24 h.
- A cobertura ficou entre 59% e 78%.

**out-nov/2026** (29/10 a 09/11):
- MAE na faixa em 24 h: 46 cm, contra 67 da Foz.
- A cobertura ficou entre 74% e 88%.
- A cheia de 25/10 (1.022 cm) chegou com P mediana de 0,03 em 24 h. Depois, o produto errou o pico em +160 cm.

## Pontos fracos conhecidos (não corrigidos)

1. **Subidas inesperadas.** São subidas a partir de menos de 600 cm até 800 cm ou mais:
   - nos folds, P mediana de 0,27 em 24 h; 2023-11-19 (1.695 cm), 2023-06-25 e 2024-12-09 tiveram P de no máximo 0,15;
   - no holdout, 2026-10-25.
2. **O pico sai alto em cheia.** No holdout, o pico em 24 h saiu acima do observado em 9 de 9 eventos, com mediana de +108 cm. Em mai/2024, foi +224 cm.
3. **Faixa estreita em 36-72 h e P intermediárias altas demais em 24 h.** São os critérios 3 e 5 do holdout.

Depois de abrir o holdout, não houve nenhum ajuste. A próxima etapa é a revisão do Claude. A Fase 5 não começou.
