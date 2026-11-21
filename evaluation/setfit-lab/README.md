# Laboratório contextual DOK da LumIA

Este laboratório investiga se é possível classificar, em quatro níveis inspirados em Webb DOK, a profundidade do raciocínio que o estudante demonstra em um episódio. Webb DOK foi formulado para descrever a demanda cognitiva de tarefas. Uma tarefa complexa, uma resposta do assistente e uma demonstração do estudante representam construtos diferentes. Delegação e insuficiência levam à abstenção. O laboratório fica em `evaluation/setfit-lab` e opera isolado do serviço de produção.

## Execução em CPU

```bash
cd evaluation/setfit-lab
python -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch==2.6.0+cpu'
python -m pip install -c constraints.txt -e '.[dev]'
python -m pytest -q
```

O teste padrão treina e recarrega um SetFit com um encoder mínimo local. A integração opcional usa `DOK_LAB_SMOKE_ENCODER=/caminho/do/snapshot`, `DOK_LAB_SMOKE_MODE=hybrid` e `DOK_LAB_SMOKE_BGE=1` com os pesos em cache. Para habilitar BGE, instale `python -m pip install -c constraints.txt FlagEmbedding peft`. Os encoders multilíngues e o BGE usam revisões fixadas.

## Representação e guardrail

O formato `context-provenance-v2` é um JSON serializado pelo mesmo caminho no treino, na avaliação e na inferência. O histórico registra papel, sequência, posição do chunk, dependências e texto informativo. As evidências ficam em campos próprios com origem, sequência e trechos atribuídos ao estudante. O turno atual registra seu texto e seus trechos candidatos. Checkpoints v1 e de smoke isolado precisam de novo treino contextual para usar este formato. A escolha do modo de recuperação, os limites e a revisão do reranker são gravados no manifesto.

A política usa padrões de cláusulas, inferências, equações e marcas de raciocínio em português. Trata negação de uma ação, negação dentro de um argumento, discurso atribuído, citações, referências e pedidos de resolução de formas distintas. Uma referência elíptica precisa de âncora recente íntegra. Dependências ausentes, futuras ou de outra conversa invalidam o conjunto correspondente. Uma evidência de outro tópico pode ser recusada por distância ou falta de relação. Se a shortlist não contiver evidência, a recuperação pode consultar candidatos complementares. Trechos incompletos podem aparecer como informação, mas a passagem só fornece evidência quando o turno inteiro foi recuperado. A classificação ocorre após autorização e checagem de tokens sem truncamento.

O guardrail não comprova autoria ou aprendizagem. Sua utilidade depende de metadados confiáveis e da avaliação dos falsos positivos e negativos. Paráfrases de delegação, citações indiretas, raciocínio matemático muito curto, argumentos misturados a conteúdo de terceiros e mudanças sutis de tema continuam desafiadores. Marcadores de papel e tentativas explícitas de manipular o rótulo são tratados por padrões, sem promessa de cobertura exaustiva.

Para inferir, forneça um histórico JSON como este:

```json
[
  {"id":"s1","text":"A derivada não é positiva porque a inclinação ficou negativa.","role":"student","thread_id":"aula","sequence":1},
  {"id":"p2","text":"Considere apenas o intervalo fechado.","role":"teacher","thread_id":"aula","sequence":2,"depends_on":["s1"]}
]
```

```bash
python scripts/predict_contextual.py --history-json history.json --thread-id aula \
  --before-sequence 3 --text 'Por que isso acontece?' --model-dir models/contextual
```

`--before-sequence` exclui o turno atual e os posteriores. Use `--use-bge-reranker` no treino e na inferência quando o checkpoint foi produzido com BGE. A avaliação segue o manifesto. Os identificadores de interação permanecem no diagnóstico, enquanto a entrada neural usa posição e autoria.

## Recuperação e uso de memória

Selecione `--retrieval-mode lexical|vector|hybrid` no treino. O modo lexical usa listas invertidas. O vetorial usa busca cosseno exata em blocos float32 por conversa. O híbrido combina rankings por fusão recíproca. A ordenação favorece a proximidade em empates e a etapa de cobertura considera autoria, idade, dependências e completude. O BGE reordena apenas os primeiros candidatos e usa lotes de quatro pares. O recuperador pode consultar candidatos extras sem expandir o lote do reranker.

O índice adiciona texto incrementalmente e materializa somente vetores pendentes na primeira consulta à conversa. Cada consulta vetorial percorre os blocos da conversa. Em CSVs de treino e avaliação, um cache LRU de trechos reaproveita embeddings idênticos entre casos. Os limites na seção `retrieval` de uma configuração YAML incluem candidatos, complemento, chunks selecionados, caracteres, chunks indexados, orçamento estimado do índice, cache e similaridade mínima. A soma de vetores é medida em bytes. O orçamento de estruturas Python é estimado e o RSS do processo inclui bibliotecas, modelo e alocador. Um índice que ultrapassa seu orçamento produz erro explícito.

A seção `train` configura o máximo de tokens, threads e batch. Por padrão, o treino mantém congelada a matriz de embeddings de entrada do MiniLM para reduzir a memória do otimizador. As demais camadas seguem o treino contrastivo do SetFit. A preparação de lotes usa um processo separado quando envolve modelos de recuperação para devolver a memória ao sistema antes de carregar o SetFit.

## Benchmarks técnicos reproduzíveis

```bash
for mode in lexical vector hybrid; do
  HF_HUB_OFFLINE=1 python scripts/benchmark_contextual.py --mode "$mode" --turns 100 --repetitions 10
done
HF_HUB_OFFLINE=1 python scripts/benchmark_contextual.py --mode hybrid --bge \
  --checkpoint /caminho/checkpoint-smoke-hybrid-bge --turns 100 --repetitions 10
python scripts/benchmark_retrieval.py --turns 10000 --queries 200
```

Os modos neurais exigem pesos previamente em cache para rodar offline. O benchmark contextual Linux registra inicialização, custos de indexação e atualização, latência, RSS, cobertura de evidências esperadas e abstenções em casos controlados. O benchmark legado mede carga lexical com histórico maior. A cobertura do benchmark contextual usa três temas com consulta literal e reformulada. As repetições medem tempo e estabilidade. Elas não aumentam a diversidade do corpus. A execução opcional com checkpoint mede inferência individual e em lote. A execução técnica gera métricas de sistemas e recuperação, sem calcular acurácia DOK.

## Protocolo científico

1. Defina a unidade de anotação como episódio anterior ao turno atual mais a mensagem em análise. Colete somente dados autorizados, anonimize textos e atribua identificadores persistentes e pseudonimizados aos estudantes. Registre fonte, papel, posição, dependências e grupos de reformulações.
2. Publique uma rubrica que separe demanda da tarefa, raciocínio mostrado, delegação e insuficiência. Inclua exemplos e contracasos para cada nível, para autoria ambígua e para abstenção. O rótulo DOK deve referir-se aos trechos demonstrados conforme a rubrica. Registre a demanda da tarefa separadamente quando for objeto de estudo.
   A rubrica pode partir destas distinções e deve ser pilotada com exemplos da disciplina.

   | Nível | Evidência a procurar |
   | --- | --- |
   | DOK 1 | O estudante recupera um fato, reconhece uma relação direta ou executa um passo rotineiro de forma atribuível. |
   | DOK 2 | O estudante aplica um conceito em mais de um passo, organiza informações ou explica uma relação simples. |
   | DOK 3 | O estudante escolhe uma estratégia com justificativa, compara alternativas ou sustenta uma conclusão usando evidências e restrições. |
   | DOK 4 | O estudante documenta investigação prolongada, integra fontes ou estratégias e revisa conclusões ao longo de etapas verificáveis. O corpus precisa preservar esses episódios. |

3. Faça dupla anotação independente. Meça concordância antes da adjudicação, com kappa ponderado nos quatro níveis, medida separada para a decisão de abster e intervalos de incerteza. Registre discordâncias, adjudicação e versão da rubrica. Preserve as anotações anteriores à adjudicação.
4. Prepare um CSV com `case_id,text,thread_id,student_id,equivalence_id,history_json,task_family,human_validated,synthetic,classification_status,label`. Use `[]` sem histórico, `current_sequence` se houver um corte temporal, `classifiable` com `dok1` a `dok4`, ou `abstain` com rótulo vazio. Declare `human_validated=true` e `synthetic=false` somente quando correspondam à origem e à revisão efetivas.
5. Crie partições fixas. A divisão agrupa vínculos transitivos de família, conversa, estudante, reformulação identificada e histórico compartilhado. As verificações comparam impressões textuais normalizadas, históricos exatos e turnos de pelo menos oito palavras. `equivalence_id` requer identificação prévia das paráfrases, e os identificadores de estudante ausentes não podem ser inferidos automaticamente. Faça auditoria humana de candidatos semânticos a duplicata antes de congelar o corpus. Quando a dependência entre grupos impedir holdout, informe o bloqueio e amplie a coleta. A divisão preserva arquivos já existentes.
6. Compare lexical, vetor e híbrido, com e sem BGE e com ablações de contexto. Mantenha partições e orçamento fixos, ajuste limiares na validação e reserve o teste independente para a rodada final. Fixe revisões, sementes e parâmetros e registre cobertura global e por classe, erros de atribuição, abstenção incorreta e desempenho por classe. Estime incerteza respeitando os grupos. O avaliador registra a abstenção como quinto desfecho.

```bash
python scripts/split_data.py --input data/raw/annotated.csv --output-dir data/processed/sprint2
python scripts/train_setfit.py --retrieval-mode hybrid \
  --train-csv data/processed/sprint2/train.csv --output-dir models/contextual
python scripts/evaluate.py --model-dir models/contextual \
  --test-csv data/processed/sprint2/test.csv --report runs/contextual-test.json
```

Os 40 exemplos sintéticos e os fixtures dos testes são exclusivos de verificações técnicas. A validação científica está pendente de corpus contextual independente, anotação confiável e aplicação do protocolo.
