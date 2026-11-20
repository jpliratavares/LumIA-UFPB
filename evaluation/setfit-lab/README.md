# SetFit Lab — classificação Webb DOK (LumIA)

Laboratório experimental dentro do monorepo em `evaluation/setfit-lab`. O objetivo é comparar um classificador SetFit multilíngue com os baselines do benchmark LumIA. O laboratório **não altera o serviço DOK de produção**.

## Fluxo científico

```text
Seeds do benchmark -> data/raw/seed_candidates.csv  [candidatos, NÃO gold]
Anotação e revisão humana -> data/raw/annotated.csv
                            -> scripts/split_data.py
                              |-- data/processed/train.csv      -> treino
                              |-- data/processed/validation.csv -> seleção de parâmetros, futura
                              |-- data/processed/test.csv       -> avaliação FINAL
Train -> checkpoint + dok_lab_manifest.json -> Evaluate (test.csv)
```

**Não treine o modelo definitivo com os quatro seeds atuais**: são sintéticos e não validados por humanos. O pipeline deve falhar com poucos exemplos revisados, em vez de reportar métricas sem significado.

## Preparação do ambiente

```powershell
cd evaluation\setfit-lab
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## Preparação dos dados

```powershell
python scripts/prepare_data.py
# Revisar/anotar candidatos em data/raw/annotated.csv;
# campos obrigatórios: text,label,case_id,task_family,human_validated
python scripts/split_data.py --input data/raw/annotated.csv
```

Cada entrada elegível precisa ter `human_validated=true`, nível `dok1`–`dok4`, texto não vazio e `task_family` preenchida. Famílias de tarefas representam exercícios e reformulações semanticamente dependentes: **não devem cruzar splits**. Casos com contexto insuficiente não entram no classificador de quatro classes e devem ser avaliados separadamente.

O split exige ao menos **três famílias independentes e revisadas por classe** para gerar treino, validação e teste. Esse mínimo apenas permite executar a divisão, **não comprova suficiência estatística**. Duplicatas textuais entre famílias diferentes e famílias misturando níveis DOK são rejeitadas para revisão manual.

## Treino e avaliação

```powershell
python scripts/train_setfit.py
python scripts/evaluate.py --test-csv data/processed/test.csv
python -m pytest tests -q
```

O treinamento lê **somente** `train.csv`, registra hash SHA-256, classes, textos e famílias de treino no manifesto e bloqueia entradas sem revisão humana. A avaliação lê **somente** `test.csv`, recusa checkpoints de smoke test, verifica sobreposição entre textos e famílias e padroniza predições numéricas ou textuais nas quatro classes antes de calcular as métricas.

Os resultados de avaliação incluem relatório por classe, matriz de confusão e macro-F1 em `runs/`. A validação é reservada a decisões sobre parâmetros/seleção de modelos e não deve ser confundida com teste final.

### Smoke test técnico (não é benchmark)

Para apenas verificar execução dos quatro seeds originais, é possível produzir manualmente um CSV de treino com `--output` e usar `--smoke-test`:

```powershell
python scripts/prepare_data.py --output data/processed/train.csv
python scripts/train_setfit.py --smoke-test
```

O manifesto marca `evaluation_eligible=false` e `evaluate.py` impede que esse checkpoint seja apresentado como resultado científico. **Esse procedimento sobrescreve o treino local e o checkpoint atual**; para um experimento real, refaça o split e treinamento.

## Configuração e limites

- Encoder padrão: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, configurado em `config/default.yaml`.
- Dependências `torch` e `setfit` são locais ao laboratório.
- Os splits não devem conter dados pessoais identificáveis; revise e anonimimize prompts reais antes de disponibilizá-los.
- A versão atual não implementa calibração probabilística nem abstention; ambos requerem protocolos de avaliação separados.
- Para futura integração: validar o checkpoint no benchmark LumIA e só então discutir adaptador do `apps/api/app/services/dok_service.py`.

## Limitação conhecida

Não foi implementado mecanismo de revisão humana colaborativa neste laboratório. O valor de `human_validated` é fornecido pelo processo de anotação e requer governança externa; não comprova, isoladamente, qualidade interavaliadores.
