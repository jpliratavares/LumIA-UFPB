# Estado atual das intervencoes pedagogicas da LumIA

## Visao geral

A LumIA ja possui um mecanismo operacional para transformar duvidas recorrentes dos estudantes em sugestoes de intervencao pedagogica para o docente. A implementacao atual fica em `apps/api/app/services/innovation_service.py` e e consumida pela rota `/admin/analytics/innovation`.

O foco atual nao e apenas gerar uma recomendacao generica. O sistema tenta identificar a situacao pedagogica por tras da duvida e escolher uma intervencao coerente com o tipo de dificuldade observada, usando como referencia o mapeamento baseado em Active Learning e Peer Instruction.

## O que ja esta implementado

### 1. Entrada de dados

As intervencoes sao geradas a partir dos dados de analytics da disciplina:

- total de perguntas no periodo;
- principais duvidas agrupadas;
- topico inferido para cada duvida;
- categoria da duvida, como definicao, conceito, calculo, exercicio, exemplos, teoria ou outros;
- resposta representativa, quando disponivel;
- materiais ja existentes na disciplina.

### 2. Catalogo de situacoes pedagogicas

O servico possui um catalogo explicito com 8 situacoes:

| Situacao detectada | Intervencao recomendada | Forca da evidencia atual |
| --- | --- | --- |
| Duvida conceitual simples | Aprendizagem ativa com explicacao guiada | Alta |
| Duvida conceitual com compreensao parcial | Peer Instruction adaptada | Alta |
| Duvida conceitual recorrente na turma | Intervencao coletiva orientada por dados | Alta |
| Baixa compreensao conceitual | Revisitacao do conceito com nova abordagem | Alta |
| Compreensao intermediaria da turma | Discussao em pequenos grupos | Alta |
| Alta compreensao da turma | Fechamento conceitual breve e avanco | Alta |
| Duvida procedimental ou de resolucao de exercicio | Pratica guiada ativa | Media |
| Possivel lacuna de pre-requisito | Retomada diagnostica de pre-requisito | Media/baixa |

### 3. Regra decisoria atual

A escolha da intervencao e feita por heuristicas deterministicas em `_choose_intervention_profile`. A regra considera:

- texto da pergunta;
- topico inferido;
- categoria da duvida;
- resposta representativa;
- contexto inferido, por exemplo diferenciar "funcoes" em programacao de "funcoes" em matematica;
- quantidade absoluta de ocorrencias;
- proporcao da duvida em relacao ao total de perguntas do periodo.

Hoje a regra segue esta prioridade:

1. Sinais de lacuna de pre-requisito.
2. Sinais de baixa compreensao.
3. Sinais de compreensao parcial.
4. Duvida procedimental, exercicio, calculo ou contexto de programacao.
5. Recorrencia coletiva alta.
6. Recorrencia moderada, tratada como compreensao intermediaria.
7. Duvida pontual em turma com muitas perguntas, tratada como alta compreensao geral.
8. Fallback para duvida conceitual simples.

Essa ordem permite que o modelo nao dependa apenas dos exemplos literais do documento. Perguntas diferentes, mas semanticamente compativeis com uma situacao, podem cair na mesma intervencao.

## Como a sugestao aparece para o docente

Cada sugestao gerada contem:

- `title`: situacao pedagogica detectada mais o topico;
- `prompt`: acao recomendada ao docente, com passos praticos;
- `reason`: justificativa com recorrencia, criterio usado, situacao mapeada, base pedagogica e forca da evidencia;
- `priority`: alta, media ou baixa, calculada pela frequencia da duvida;
- `related_topic`: topico associado;
- `category`: categoria da duvida;
- `resources`: recurso sugerido, como roteiro, ciclo de Peer Instruction, pratica guiada ou checklist;
- `teacher_decision`: status de aceite ou recusa pelo professor.

Quando existe material local relacionado ao topico, ele tambem e sugerido junto com o recurso pedagogico.

## Fundamentacao pedagogica atual

A base principal usada na documentacao e no catalogo atual e:

- Freeman et al.: sustenta o uso geral de Active Learning, especialmente pela melhora de desempenho e reducao de reprovacao em STEM.
- Ribeiro et al.: sustenta a aplicacao de Peer Instruction, com ciclos de resposta individual, discussao entre pares, nova resposta e decisao docente conforme o nivel de compreensao.

As intervencoes conceituais estao melhor sustentadas. Isso inclui explicacao ativa, Peer Instruction, discussao em grupos, reexplicacao quando ha baixa compreensao e fechamento quando ha alta compreensao.

## Limitacoes conhecidas

### 1. Ainda nao ha estimativa real de percentual de acerto

O documento usa criterios de Peer Instruction como:

- abaixo de 30%: revisitar o conceito;
- entre 30% e 70%: discutir em pares;
- acima de 70%: fechar e avancar.

No sistema atual, a LumIA ainda nao recebe respostas a uma questao diagnostica com percentual de acerto real. Por isso, ela aproxima esses cenarios usando recorrencia e proporcao das duvidas. Essa aproximacao e util, mas nao substitui dados de desempenho.

### 2. Pratica guiada tem evidencia media

A duvida procedimental esta implementada como pratica guiada ativa. A justificativa atual se apoia parcialmente em Freeman et al., que inclui resolucao de problemas, worksheets e tutoriais no guarda-chuva de Active Learning. Ainda falta adicionar referencias especificas sobre Worked Examples, Cognitive Load Theory e Guided Practice.

### 3. Lacuna de pre-requisito tem evidencia media/baixa

A retomada diagnostica de pre-requisito faz sentido pedagogico e conversa com a ideia de adaptar a intervencao ao nivel de compreensao. Ainda assim, a documentacao atual reconhece que faltam referencias mais especificas sobre prior knowledge, scaffolding e adaptive learning.

### 4. As regras sao heuristicas

A decisao atual e transparente e auditavel, mas ainda baseada em regras. Ela nao usa um classificador treinado nem validacao quantitativa com professores. O feedback do docente ja e armazenado, mas ainda nao retroalimenta automaticamente a escolha da proxima intervencao.

## Estado de maturidade

O modulo esta em estado funcional para demonstracao e uso inicial por docentes:

- gera intervencoes especificas, nao apenas genericas;
- explica por que escolheu a intervencao;
- diferencia situacoes conceituais, procedimentais e de pre-requisito;
- registra aceite ou recusa do professor;
- possui testes cobrindo os principais tipos de intervencao.

Ainda nao esta em estado de validacao pedagogica completa, porque falta:

- coletar dados reais de aplicacao;
- medir aceite dos docentes por tipo de intervencao;
- comparar recomendacao sugerida com intervencao efetivamente aplicada;
- adicionar percentual de acerto em questoes diagnosticas;
- ampliar a base bibliografica para as intervencoes com evidencia media ou media/baixa.

## Proximos passos recomendados

1. Adicionar referencias especificas para pratica guiada, worked examples, cognitive load, prior knowledge, scaffolding e adaptive learning.
2. Criar campos estruturados para `evidence_strength`, `intervention_type` e `situation` no schema da API, em vez de deixar essas informacoes apenas no texto da justificativa.
3. Registrar feedback docente por tipo de intervencao, nao apenas por sugestao aceita ou recusada.
4. Integrar questoes diagnosticas simples para estimar baixo, medio ou alto entendimento com dados reais.
5. Criar relatorio de desempenho das intervencoes por disciplina, topico e periodo.

