# Adequação pedagógica de perguntas geradas pela LumIA

## Registro de descoberta — 17/12/2026

**Proposição de pesquisa:** similaridade semântica e fundamentação documental não são, por si sós, garantias de adequação pedagógica em relação a um objetivo de aprendizagem declarado.

A observação surgiu durante os testes ao vivo do laboratório de avaliação categorial. Inicialmente, o objetivo "Entender produto vetorial" recebeu perguntas adjacentes sobre vetores. Após a implementação da abstenção por insuficiência de referências, foi investigado um falso negativo de recuperação para o objetivo "Entender o que é uma função". O PDF de Java fornecido continha uma definição de métodos, mas um trecho relevante estava situado após o limite de truncamento empregado pelo laboratório. A busca por terminologia equivalente e por janelas internas aos chunks foi corrigida (commit `c77ccbcd91c5dc667d01fcd92941ba1c46ee9139`).

A nova recuperação retornou uma pergunta sobre a definição de método em POO e sua relação com função. Embora a pergunta fosse semanticamente relacionada e pudesse ser fundamentada em material da disciplina, a comparação acrescentava uma tarefa cognitiva que não estava explicitamente solicitada no objetivo introdutório. Isso motivou a distinção entre três dimensões: relevância semântica, fundamentação documental e escopo pedagógico. A hipótese operacional é que a avaliação separada desses critérios pode reduzir a aceitação de perguntas fundamentadas que extrapolam o objetivo original. O critério pedagógico e os rótulos ainda exigem validação humana; a observação não constitui uma comprovação de eficácia educacional ou de novidade científica.

## Histórico exploratório

- Revisor V3, regressão original (`788708d390385ba7812ee6e16f5a3a88152dcfcc`): 1/2 casos aprovados pelo teste; a pergunta composta foi aceita indevidamente no objetivo introdutório, segundo a expectativa definida para a regressão.
- Revisor V4 (`cef55aec3abd8d1969266b49d1caa1166c4d7d0d`): três julgamentos booleanos na mesma inferência e combinação determinística ("e"). Regressão original após a migração do dataset: 2/2 casos aprovados.
- Piloto do dataset 1.0.0 (`96a08e37fd9c207d1703fdcb5a2142d08c7644e0`): GPT-OSS 20B, uma repetição, dez disciplinas, 28 cenários e 42 decisões candidatas. Foram observados 24/28 cenários exatamente corretos, 24 verdadeiros positivos, 14 verdadeiros negativos, dois falsos positivos, um falso negativo e uma decisão não resolvida por erro técnico. Acurácia entre decisões resolvidas: 38/41 = 92,68%. Dois de 12 negativos exclusivos de escopo foram aceitos indevidamente. Os rótulos eram provisórios, produzidos por IA, não um padrão-ouro humano. A execução original não salvou as decisões individuais em arquivo; os resultados acima foram registrados a partir da saída de terminal fornecida pelo pesquisador.

## Limitação identificada e correção do delineamento

A revisão do dataset 1.0.0 mostrou que os pares contrastivos possuíam duas condições com conjuntos de candidatos diferentes: a condição introdutória continha uma pergunta direta de controle e uma pergunta composta; a condição expandida continha apenas a composta. Assim, variavam simultaneamente o objetivo e a composição do conjunto apresentado ao revisor. Os dados históricos permanecem úteis para depuração e descrição exploratória, mas não sustentam uma atribuição causal isolada da mudança de decisão ao objetivo de aprendizagem.

No dataset 2.0.0, os pares preservam disciplina, fontes, citações e o conjunto completo e ordenado de candidatos, incluindo metadados. A única diferença na entrada enviada ao revisor é o objetivo de aprendizagem de nível superior. Os rótulos de cobertura, relevância e fundamentação permanecem constantes em cada par; somente o rótulo de escopo pedagógico pode variar. O controle positivo de definição é avaliado em uma solicitação separada. Essa alteração mantém as perguntas e seus rótulos prévios, mas altera a unidade de cenário: a regressão passa de dois para três casos e o piloto de 28 para 38 cenários, conservando 42 decisões candidatas. Este é um novo delineamento, e não uma repetição idêntica do piloto anterior.

A nova versão dos dados não modifica os prompts nem a lógica do revisor V4. Para reproduzir o piloto histórico, consultar a versão e o commit originais; para comparar intervenções entre versões de revisor, executar ambas com o mesmo dataset corrigido e modelo configurado, mantendo as condições fixas e repetindo as chamadas. Antes de inferir generalização, validar as anotações de forma independente, documentar concordância e separar casos de ajuste de uma avaliação reservada. O procedimento mede decisões do revisor, não aprendizagem discente ou classificação DOK. Os resultados da versão 2.0.0 ainda não foram observados neste registro.

[Dataset e protocolo de anotação](../../apps/api/benchmarks/pedagogical_scope/README.md).
