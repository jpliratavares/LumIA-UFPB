# SetFit lab — Webb DOK

Laboratório no monorepo LumIA (`evaluation/setfit-lab`) para experimentar classificação **Webb Depth of Knowledge (DOK 1–4)** com **SetFit** e encoder **sentence-transformers multilíngue**.

Objetivo: treinar e medir um classificador local reprodutível, comparar checkpoints com o benchmark em `evaluation/benchmark` e só então propor integração ao `apps/api/app/services/dok_service.py` — **sem duplicar** lógica de produção aqui.

Dependências (**torch**, **setfit**) são instaladas só neste pacote; não entram no runtime padrão da API.

## Estrutura

```
evaluation/setfit-lab/
  config/default.yaml
  data/raw/                # anotações novas
  data/processed/          # train.csv (gitignored)
  models/checkpoints/      # artefatos SetFit (gitignored)
  scripts/                 # prepare → train → evaluate
  src/dok_lab/
  runs/                    # relatórios locais (gitignored)
```

Dataset de referência: `../benchmark/dataset/**/*_seed.json`.

## Setup

```powershell
cd evaluation\setfit-lab
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## Fluxo

```powershell
python scripts/prepare_data.py
python scripts/train_setfit.py
python scripts/evaluate.py
```

`prepare_data.py` usa por padrão `evaluation/benchmark/dataset` (path relativo ao monorepo).

## Encoder padrão

`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` em `config/default.yaml`. Alternativas comentadas no arquivo.

## Integração futura

- Metadados alinhados a `DOK_METHODOLOGY_VERSION` / `dok_source` no `dok_service`.
- Validar com `evaluation.runner.benchmark_runner` quando existir adaptador SetFit.

## Limitações

- Seeds atuais são majoritariamente sintéticos (`HANDOFF.md`); expandir ouro humano antes de conclusões científicas.
- SetFit precisa de volume por classe para generalizar em contexto acadêmico real.