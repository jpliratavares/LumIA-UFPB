# Evaluation Protocol

1. Curar casos em `evaluation/benchmark/dataset/<categoria>/*.json`.
2. Validar o contrato com `python -m pytest apps/api/test_benchmark_evaluation.py -q`.
3. Executar o runner independente com:

```bash
python -m evaluation.runner.benchmark_runner --lumia-version local-dev
```

4. Revisar os artefatos gerados em `evaluation/reports/runs/<run_id>/`.
5. Abrir o dashboard em `/benchmark` para inspecionar resumo, matriz de confusao,
   casos incorretos e inconclusivos.

## Artefatos de Saida

Cada execucao gera:

- `benchmark_report.json`
- `benchmark_report.md`
- `metrics.json`

O arquivo `evaluation/reports/latest.json` aponta para o ultimo relatorio
persistido e alimenta o dashboard de validacao.
