"""Correlação cruzada defasada para estimar um atraso empírico.

Definição
---------
Sejam duas séries já amostradas no mesmo relógio, com valores faltantes
permitidos:

- ``x_t``: sinal de montante (cota em cm ou vazão em m³/s);
- ``y_t``: cota em Porto Mauá.

O atraso candidato ``k`` é um inteiro de passos (horas, se o relógio for
horário). Ele desloca o montante para trás em relação à resposta de jusante:

    r_xy(k) = corr( x_t , y_{t+k} )

sobre os instantes ``t`` em que ``x_t`` e ``y_{t+k}`` existem. A correlação é
a de Pearson, com médias calculadas só nessa interseção:

    r_xy(k) = Σ_t (x_t - x̄_k) (y_{t+k} - ȳ_k)
              / sqrt( Σ_t (x_t - x̄_k)² · Σ_t (y_{t+k} - ȳ_k)² )

``k* = argmax_k r_xy(k)`` é o atraso de maior associação linear na amostra.
Isso só vira tempo de viagem da água depois de três checagens que este módulo
não faz sozinho:

1. ``r_xy(k*)`` estável em eventos separados, não num único trecho contínuo;
2. o pico sobrevive quando a série é separada em cheia e em recessão;
3. a distância ``L`` é medida ao longo da calha. A celeridade ``c = L / (k* Δt)``
   fica indefinida enquanto ``L`` não for medida.

Estrutura de dados
------------------
A entrada desta função é um par de sequências alinhadas, não um arquivo bruto.
O quadro longo que a alimenta tem uma linha por medição:

    timestamp | station_id | variable | value | quality

``variable`` ∈ {stage_cm, discharge_m3s, rain_mm}. Antes da correlação, as
séries viram duas colunas no mesmo índice horário. Buracos permanecem vazios.
Não se imputa antes de calcular ``r_xy(k)``: interpolar um pico cria um atraso
artificial. Cada ``k`` usa apenas pares completos e devolve também ``n``, o
tamanho da interseção.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class LagCorrelation:
    lag_steps: int
    r: float
    n: int


def pearson(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or len(left) < 3:
        return None
    n = len(left)
    mean_left = sum(left) / n
    mean_right = sum(right) / n
    cov = sum((a - mean_left) * (b - mean_right) for a, b in zip(left, right))
    var_left = sum((a - mean_left) ** 2 for a in left)
    var_right = sum((b - mean_right) ** 2 for b in right)
    if var_left == 0 or var_right == 0:
        return None
    return cov / math.sqrt(var_left * var_right)


def lagged_pearson(
    upstream: list[float | None],
    downstream: list[float | None],
    lags: range | list[int],
    min_pairs: int = 3,
) -> list[LagCorrelation]:
    """Calcula ``r_xy(k)`` para cada atraso candidato.

    ``upstream[i]`` e ``downstream[i]`` referem-se ao mesmo instante.
    Um atraso ``k > 0`` compara o montante com a cota de jusante ``k`` passos
    depois. Atrasos negativos são rejeitados: jusante não antecipa montante
    neste estimador.
    """
    if len(upstream) != len(downstream):
        raise ValueError("as séries precisam compartilhar o mesmo índice temporal")
    results: list[LagCorrelation] = []
    n_times = len(upstream)
    for lag in lags:
        if lag < 0:
            raise ValueError("atraso negativo não é tempo de viagem de montante para jusante")
        left: list[float] = []
        right: list[float] = []
        for index in range(n_times - lag):
            x_value = upstream[index]
            y_value = downstream[index + lag]
            if x_value is None or y_value is None:
                continue
            left.append(x_value)
            right.append(y_value)
        if len(left) < min_pairs:
            continue
        coefficient = pearson(left, right)
        if coefficient is None:
            continue
        results.append(LagCorrelation(lag_steps=lag, r=coefficient, n=len(left)))
    return results


def best_lag(results: list[LagCorrelation]) -> LagCorrelation | None:
    if not results:
        return None
    return max(results, key=lambda item: (item.r, -item.lag_steps))
