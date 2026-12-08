# Fase 5: o produto

Gerado em 08/12/2026. Comandos: `python -m src.product.train`, `python -m src.product.forecast --sem-atualizar` e `python -m pytest -q` (123 passed). O desempenho citado é o do holdout (`reports/holdout.md`), não o do ajuste novo.

O modelo em produção é o M1 congelado, retreinado com todos os dados até 2026-12-08 15:00 UTC (52.572 emissões). Até 36 h ele não usa chuva prevista. De 48 a 72 h há duas linhas: com a chuva prevista do ECMWF e sem chuva (o mesmo modelo, com acumulado zero). A faixa entre 36 e 48 h é interpolada. Nada em `src/models`, `src/backtest` ou `src/features` foi mudado.

Na emissão das 18:00 UTC de 08/12, a cota usada foi 349 cm (leitura das 15:00, 3 h de idade, rio descendo). Em 24 h a mediana é 356 cm, entre 331 e 372, e a chance de passar de 800 cm fica abaixo de 1%. Em 72 h, com a chuva prevista a mediana é 432 cm (307–578); sem chuva, 300 cm (263–366).

O painel está em `site/index.html`, com o aviso "Experimental, não oficial" no topo. Se a leitura tiver mais de 3 h, ele avisa e não dá veredito. Estão escritas as duas limitações que o holdout mostrou: o pico de cheia tende a sair alto, e uma subida repentina por chuva forte pode chegar sem aviso. O erro publicado, na faixa de decisão, continua 43 cm em 24 h, contra 153 cm da persistência.

Cada previsão entra em `data/product/ledger.jsonl`. A página de verificação ainda não tem o que comparar: a primeira emissão é de hoje.

A previsão roda no GitHub Actions, a cada 3 h, sem usar este PC. Workers e o cálculo no navegador ficaram de fora: o cron grátis da Cloudflare tem 10 ms de CPU, e o celular não busca a ANA com o aparelho fechado. O agendamento está no repositório e só começa quando o `main` for enviado. O painel não vai para a internet: no plano grátis, o GitHub Pages exige repositório público.
