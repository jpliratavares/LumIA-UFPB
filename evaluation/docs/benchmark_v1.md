# Benchmark DOK v1

## Objetivo

Construir uma infraestrutura capaz de avaliar objetivamente o desempenho do
classificador DOK da LumIA, comparando suas classificacoes com um conjunto de
referencia versionado. O seed atual e sintetico e serve para validar pipeline,
persistencia, metricas, dashboard e relatorios.

## Fluxo

Literatura -> Dataset -> Runner -> Classificador LumIA -> Comparacao -> Metricas
-> Dashboard -> Relatorios.

## Versionamento

Cada execucao registra:

- benchmark version
- model
- methodology version
- prompt version
- LumIA version
- timestamp
- duration
- dataset hash
- git commit

Isso permite comparar execucoes entre versoes da LumIA, modelos, prompts e
metodologias.

## Limite Cientifico Atual

A infraestrutura esta operacional, mas o benchmark ainda nao deve ser
apresentado como gold standard cientificamente validado. Para isso faltam
extracao bibliografica pagina-a-pagina, anotacao humana independente,
consenso/adjudicacao e medida de acordo entre anotadores.
