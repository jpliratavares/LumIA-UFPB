# Benchmark DOK v1 Methodology

O Benchmark DOK v1 implementa a infraestrutura para avaliar objetivamente o
classificador DOK da LumIA. O dataset atual e um seed sintetico de validacao de
infraestrutura, nao um gold standard humano validado.

## Unidade de Avaliacao

Cada caso representa uma pergunta pedagogica com contexto suficiente para
permitir julgamento humano. Casos ambiguos, compostos, insuficientes e
adversariais permanecem no dataset, mas sao marcados por `classification_status`
para auditoria separada.

## Campos do Caso

- `case_id`: identificador unico e estavel.
- `question`: pergunta avaliada.
- `subject`: disciplina ou componente curricular.
- `topic`: conteudo curricular.
- `context`: contexto pedagogico de uso da pergunta.
- `expected_dok`: DOK esperado, ou `null` quando inconclusivo.
- `expected_rationale`: motivo pedagogico da classificacao esperada.
- `classification_status`: `classifiable`, `ambiguous`, `compound`, `insufficient_context` ou `adversarial`.
- `source`: origem do caso; seeds sinteticos devem declarar `Synthetic Benchmark Case`.
- `synthetic`: indica se o caso foi gerado para validar infraestrutura.
- `human_validated`: indica se o caso passou por anotacao humana validada.
- `observations`: limitacoes e notas de curadoria.
- `difficulty`: `low`, `medium` ou `high`.
- `tags`: marcadores para filtragem e analise.

## Categorias

O dataset e particionado em `dok1`, `dok2`, `dok3`, `dok4`, `ambiguous`,
`compound`, `insufficient_context` e `adversarial`.

## Comparacao

Para cada resultado classificado, o runner calcula se o DOK produzido e exato,
subestimado ou superestimado em relacao ao valor esperado do caso. Metricas
principais usam apenas `classification_status = "classifiable"`; categorias
especiais ficam disponiveis para analise de robustez separada.
