# Status do projeto

Atualize este arquivo ao fim de cada tarefa ou fase. As entradas mais novas vão no topo.

## Fase atual: 0 concluída. Próxima: Fase 1 (banco de dados histórico)

## 06/12/2026: Fase 0, recomeço limpo

**Feito:**
- Git próprio em `porto_maua_hydro/`, branch `main`, tag `v0-legacy` no commit `42456cb` (estado da auditoria, 69 arquivos). A pasta-mãe `pessoal- balsa` ignora `porto_maua_hydro/` no `.gitignore` dela.
- Modelo antigo em `legacy/` (commit `27ab6ff`): `forecast.py`, `models/hydrology_physics.py`, `config/calibrated_parameters.yaml`, `scripts/calibrate_may2024.py`, `scripts/run_sensitivity_check.py`, `scripts/run_out_of_sample_test.py` e `tests/test_hydrology_physics.py`. Rodar com `python legacy/forecast.py`.
- Estrutura nova (commit `c46116b`): `src/ingest`, `src/qc`, `src/backtest`, `src/product` (com `src/features` e `src/models`, que já existiam) e `data/archive/`.
- `scripts/audit_2026_12/hindcast.py` com raiz relativa ao arquivo, em vez de caminho absoluto (commit `5bb7647`).
- Repositório privado: https://github.com/faustotzamboni/porto-maua-hydro, com push de `main` e da tag.

**Números:**
- `python -m pytest -q`: 32 passed antes e depois da mudança (19 deles agora em `legacy/tests/`).
- `python hindcast.py` em `scripts/audit_2026_12/`: stdout com o mesmo hash e JSON sem diferenças contra a execução de antes da Fase 0. Persistência em 12 h = 64 / 65 / 52 cm, igual à auditoria.
- `gh repo view`: visibilidade PRIVATE. `gh run list`: nenhuma execução. `gh secret list`: vazio.

**Decisões (aprovadas pelo usuário):**
- O legado é autocontido: `legacy/` tem uma cópia congelada de `src/collectors`, `src/data`, `src/evaluation` e `src/service`, e importa só de `legacy.*`. A Fase 1 pode mudar `src/` sem quebrar o baseline.
- No teste movido, só as 4 linhas de import mudaram (`src.models.hydrology_physics` → `legacy.models.hydrology_physics`). As asserções ficaram intactas.
- `scripts/generate_audit_report.py`, `scripts/audit_2026_12/`, `Consultar_Balsa.bat`, `deploy_netlify.py`, `src/service/build_site.py` e `dist/` ficaram no lugar; só os imports e caminhos que apontavam para arquivos movidos foram ajustados. O `.bat` chama `legacy\forecast.py` e `legacy\service\build_site.py`.
- Workflow `update_forecast.yml` sem `schedule` e sem o passo do Netlify: só `workflow_dispatch`, rodando `legacy/forecast.py`. Os segredos do Netlify ficam para quando a publicação voltar.
- `.gitignore`: `__pycache__/`, `*.pyc`, `.venv/`, `.pytest_cache/`, `dist/*.png`. Os dados atuais (~1 MB em `data/raw/`) estão versionados.

**Para decidir nas próximas fases:**
- Fase 1: o que fazer com `src/collectors`, `src/data`, `src/evaluation` e `src/service`, que o legado não usa mais, ao lado de `src/ingest`. E se os dados brutos de 7 anos ficam no git.
- `requirements.txt` só tem `matplotlib` e `scipy`. Falta pelo menos `pytest`, e a Fase 1 vai precisar de `pandas` e `pyarrow`.
- Fase 3: a função Muskingum a reaproveitar está em `legacy/models/hydrology_physics.py`. Decidir entre importar de `legacy/` ou copiar para `src/features/`.

**Próximo passo:** Fase 1, começando pelo coletor da ANA com cache mensal, testado num único mês de Porto Mauá.

## 06/12/2026: auditoria do modelo legado (Claude)

**Dados disponíveis hoje:**
- Porto Mauá: 26/04–16/05/2024, 08–22/09/2026 e 29/10–09/11/2026. São cerca de 45 dias, em passo de 15 min.
- Itapiranga: 2024 e de 29/10/2026 em diante.
- Defluência da Foz (ONS): horária e contínua desde 04/2024.
- Itá: só desde 01/11/2026.

**Hindcast nas 3 janelas, emissão a cada 3 h** (scripts em `scripts/audit_2026_12/`). MAE em cm, na ordem mai/2024, set/2026, out–nov/2026:

| Antecedência | Persistência | Tendência 6 h amortecida | Legado sem chuva | Legado com chuva perfeita |
|---|---|---|---|---|
| 12 h | 64 / 65 / 52 | 39 / 41 / 46 | 108 / 155 / 71 | 107 / 155 / 71 |
| 24 h | 122 / 121 / 95 | 90 / 97 / 100 | 134 / 179 / 68 | 127 / 179 / 68 |
| 48 h | 227 / 220 / 153 | 201 / 200 / 167 | 161 / 196 / 138 | 126 / 192 / 137 |
| 72 h | 319 / 299 / 217 | 296 / 300 / 223 | 207 / 213 / 195 | 173 / 202 / 183 |

**Acerto do lado de 800 cm,** só nos casos em que a observação ou a previsão estavam entre 650 e 950 cm:

| Antecedência | Legado | Persistência |
|---|---|---|
| 24 h | 82% | 66% |
| 48 h | 72% | 49% |

A propagação da Foz é a parte que tem valor.

**Diagnóstico:**
- O espalhamento do ensemble foi de 2 cm (P10–P90 em 24 h, emissão de 09/11/2026), contra um erro real de 70–180 cm. As probabilidades eram inválidas.
- O nudging com τ = 6 h, somado ao viés de 50–130 cm, faz a previsão despencar. Faltam 49% da área incremental, e a chuva já caída era ignorada (`forecast.py:495`).
- A vazão futura da Foz era só a última vazão repetida, e `k_rec` e `turbine_m3s` nunca eram usados.
- A calibração usou um único evento extremo, com a vazão da Foz observada (contorno perfeito).
- Manning ficou colado no limite de 0,058.
- Os parâmetros da calibração diferem dos da previsão: área do Peperi (3.200 × 2.090 km²), classe de umidade do solo (seca × úmida) e vazão de referência do Muskingum.
- Na cheia de set/2026, a Foz não explicou a cota (correlação ≈ 0): a cheia veio dos afluentes.
- A regressão simples, treinada em 2 cheias e testada na 3ª, ganhou em 12 h (37–49 cm), mas não em 24 h ou mais. **O gargalo é a quantidade de dados.**
- O git não tem commits nem remote, então a Action e o Netlify nunca rodaram. O ledger tem 16 linhas.

**Decisão:** seguir `docs/PLANO_MESTRE.md`. O legado fica congelado como baseline.

## Pendências abertas

- Pedir credencial do HidroWebService à ANA (hidro@ana.gov.br). O serviço legado teve descontinuação anunciada.
- **SGB SAH Uruguai** (verificado em 06/12/2026): Porto Mauá é ponto monitorado no painel https://sace.sgb.gov.br/uruguai/ (id 56, sigla 7472000, fuso GMT-3, status "Normal"). A lista de pontos vem de `https://sace.sgb.gov.br/uruguai/api/geojson/point`, e as classes de alerta de `/uruguai/rest/alertas`.
  - Ainda falta descobrir: os valores das cotas de atenção, alerta e inundação de Porto Mauá, e se o SGB publica previsão numérica para lá.
  - Tarefa para a Fase 1: abrir o painel, clicar em Porto Mauá, olhar as requisições de rede do navegador (DevTools → Network) e documentar o endpoint que devolve a série, os limiares e a previsão.
  - Os boletins em PDF ficam em `sgb.gov.br/sace/boletins/Uruguai/`.
- Começar o registro de paralisações reais da balsa (data, hora, cota e motivo).
