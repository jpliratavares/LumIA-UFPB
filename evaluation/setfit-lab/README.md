# Laboratório contextual DOK da LumIA

O SetFit recebe a mensagem atual e os trechos atribuídos ao estudante. O objetivo experimental é investigar se o sistema pode classificar o nível de raciocínio demonstrado naquele episódio. Webb DOK descreve a profundidade da demanda cognitiva de uma tarefa. Usá-lo para anotar evidências produzidas pelo estudante exige uma rubrica explícita e validação própria. O laboratório roda isoladamente em `evaluation/setfit-lab`.

## Ambiente de referência

Python 3.12, Linux x86-64 e PyTorch para CPU. O encoder padrão é o MiniLM multilíngue, com revisão fixada em `config/default.yaml`.

```bash
cd evaluation/setfit-lab
python -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.6.0+cpu'
python -m pip install -c constraints.txt -e '.[dev]'
python -m pytest -q
python scripts/benchmark_retrieval.py --turns 10000 --queries 200
```

O teste de integração treina e recarrega um SetFit real com um encoder pequeno inicializado localmente, sem rede. O teste verifica a inferência, a abstenção e o bloqueio de avaliação científica para checkpoints de smoke. Para repetir com o MiniLM padrão, use `DOK_LAB_SMOKE_ENCODER=/caminho/do/snapshot python -m pytest -q tests/test_setfit_pipeline.py`. O benchmark mede tempo de indexação, mediana e p95 das consultas e pico de alocações Python na construção do índice. Seu histórico gerado serve para medir custo de recuperação. Tempos dependem da máquina e não incluem SetFit, BGE ou leitura de arquivos.

## Recuperação, cobertura e inferência

O índice incremental usa listas invertidas por conversa e trechos de até 480 caracteres. A recuperação lexical visita as listas dos termos consultados e mantém uma shortlist de oito trechos por padrão. Consultas com termos muito comuns ainda podem percorrer grande parte das listas. A seleção reserva até quatro trechos e 1.800 caracteres, com ordenação cronológica e dependências explícitas. Uma dependência ausente, futura, de outra conversa ou grande demais invalida o conjunto que dela depende.

O guardrail roda antes de carregar o SetFit. Perguntas elípticas exigem uma âncora recente e evidência estudantil vinculada ou lexicalmente relacionada. A inferência também exige indício de tentativa no turno atual ou em um trecho estudantil pertinente. Pedidos de delegação detectados geram abstenção mesmo em mensagens mistas. Trechos de professor e assistente ajudam a recuperar a sequência, mas ficam fora da entrada neural. O modelo também se abstém quando o tokenizador indica que a entrada perderia conteúdo por truncamento. Os retornos incluem `status`, `reason`, `dok`, IDs de contexto e IDs de evidência.

O histórico usa uma lista JSON de turnos anteriores, com autoria e dependências fornecidas pelo sistema de origem. Exemplo:

```json
[
  {"id":"s1","text":"Calculei a derivada e obtive um resultado diferente.","role":"student","thread_id":"aula","sequence":1},
  {"id":"a1","text":"Confira a regra da cadeia.","role":"assistant","thread_id":"aula","sequence":2,"depends_on":["s1"]}
]
```

```bash
python scripts/predict_contextual.py --history-json history.json --thread-id aula \
  --before-sequence 3 --text 'Por que isso acontece?' --model-dir models/contextual
```

`--before-sequence` exclui o turno atual e todos os posteriores quando o arquivo contém uma conversa completa. A inferência aceita checkpoints que declaram o formato contextual e usa o mapeamento de rótulos do manifesto.

### Reranking BGE opcional

```bash
python -m pip install -c constraints.txt FlagEmbedding peft
```

Passe `--use-bge-reranker` no treino e na inferência. A avaliação lê a configuração do manifesto. O BGE-reranker-v2-m3 carrega sob demanda, em CPU, com revisão fixa e lotes de quatro pares. Com os pesos em cache, acrescente `DOK_LAB_SMOKE_BGE=1` ao teste de integração para exercitar o reranker real. Só reordena a shortlist lexical e requer download inicial dos pesos. Compare execuções com e sem BGE usando os mesmos splits, revisões e orçamentos. Treino e inferência usam a mesma configuração para evitar mudar a entrada do classificador entre os estágios.

## Protocolo de avaliação

Prepare um CSV com `case_id,text,thread_id,history_json,task_family,human_validated,synthetic,classification_status,label`. Use `[]` quando não houver histórico. Para cada caso, inclua somente turnos anteriores da mesma conversa. Anote como `classifiable` com `dok1` a `dok4`, ou como `abstain` com rótulo vazio. `human_validated=true` e `synthetic=false` precisam refletir a origem e a revisão efetivas. As sementes e os 40 casos sintéticos ficam restritos a testes técnicos.

```bash
python scripts/split_data.py --input data/raw/annotated.csv --seed 42
python scripts/train_setfit.py --train-csv data/processed/train.csv --output-dir models/contextual
python scripts/evaluate.py --model-dir models/contextual --test-csv data/processed/test.csv \
  --report runs/contextual-test.json
```

O split requer pelo menos três famílias por classe e mantém famílias e conversas juntas. Cada família classificada precisa ter um rótulo único para a divisão estratificada atual. Casos de abstenção da mesma família ficam no conjunto de avaliação dessa família quando ela foi reservada para validação ou teste. Famílias exclusivas de abstenção são alocadas entre validação e teste. Reserve validação para decisões sobre prompts, regras, tamanhos e hiperparâmetros. Preserve o teste até congelar o protocolo. Para evitar vazamento por estudante ou por reformulações entre disciplinas, atribua famílias de split considerando esses vínculos antes de executar a divisão.

O manifesto registra o CSV de treino, hashes, famílias, conversas, versões das dependências principais, parâmetros e revisão do encoder. O treinador bloqueia casos classificados que o guardrail recusaria. A avaliação recusa checkpoints de smoke e verifica sobreposição textual da mensagem atual, famílias e conversas com o treino. Revise similaridade semântica e vazamento pelo histórico no corpus antes da avaliação. O relatório inclui cobertura, motivos de abstenção, matriz de confusão e métricas por classe, tratando abstenção como um quinto resultado. Inclua exemplos revisados de abstenção para medir sua detecção.

## Limitações científicas

As regras de cobertura, autoria e delegação são heurísticas e conservadoras. Dependem dos metadados de origem e podem perder paráfrases, delegação implícita ou evidência legítima. Dependências preservam vínculos entre turnos, mas a seleção por caracteres pode omitir detalhes em mensagens longas. A política atual não mede autenticidade de autoria nem calibra probabilidades.

Antes de tirar conclusões, é necessário obter um corpus contextual anonimizado, publicar a rubrica com critérios e contracasos, medir concordância entre avaliadores, adjudicar divergências e avaliar em teste independente. Reporte cobertura por nível, erros em delegação e autoria, incerteza e ablações sem contexto e sem reranking. Três famílias por classe são o mínimo operacional da divisão. A suficiência estatística depende do tamanho, diversidade e dependência entre os episódios.
