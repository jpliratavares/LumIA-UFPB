# Analytics de Dúvidas - Texto para Entrega

## Objetivo

O módulo de analytics do LumIA organiza as dúvidas dos estudantes por disciplina para apoiar o professor na identificação de temas recorrentes, evolução temporal das perguntas e possíveis lacunas de aprendizagem.

## Como as dúvidas são agrupadas

As perguntas são salvas na coleção `lumia_questions` do ChromaDB, que funciona como a tabela de analytics do sistema. Cada registro armazena:

- Pergunta.
- Disciplina.
- Data/hora da pergunta.
- Resposta gerada.
- Usuário.
- Identificador do chat.

Para evitar que variações superficiais sejam contadas como dúvidas diferentes, o sistema agrupa perguntas semanticamente próximas.

O fluxo atual é:

1. Buscar as perguntas da disciplina no período selecionado.
2. Normalizar e contar perguntas frequentes.
3. Gerar embeddings das perguntas.
4. Agrupar perguntas similares com HDBSCAN.
5. Usar AgglomerativeClustering como fallback quando necessário.
6. Escolher a pergunta mais frequente de cada cluster como representante.
7. Gerar um tópico curto para cada cluster.
8. Classificar a pergunta em categorias como definição, exercício, cálculo, conceito, exemplos, teoria ou outros.

## Decisões técnicas

- Armazenamento: coleção `lumia_questions` no ChromaDB, com documento igual ao texto da pergunta e metadados para disciplina, timestamp, resposta, usuário e chat.
- Modelo padrão: `sentence-transformers/all-MiniLM-L6-v2`, configurável por `EMBEDDING_MODEL`.
- Alternativa recomendada para português: `sentence-transformers/paraphrase-multilingual-MiniLM-L6-v2`.
- Similaridade: cosine similarity com vetores normalizados.
- Clusterização principal: HDBSCAN, pois detecta automaticamente o número de grupos e lida melhor com ruído.
- Fallback: AgglomerativeClustering, com número de clusters limitado para manter a visualização objetiva.

## Evolução no tempo

O endpoint de analytics retorna duas visões temporais:

- Perguntas por dia: mostra o volume diário de dúvidas e a dúvida mais frequente em cada dia.
- Perguntas por semana: agrega o mesmo período em semanas iniciadas na segunda-feira, reduzindo ruído e facilitando leitura de tendência.

O filtro de período suporta 7, 30 e 90 dias. As duas visões usam o mesmo filtro, permitindo comparar curto e médio prazo.

## Perguntas por dia

Cada ponto diário inclui:

- Data.
- Total de perguntas.
- Dúvida mais frequente do dia.
- Quantidade de ocorrências da dúvida mais frequente.

Essa visão ajuda a identificar picos logo após aulas, avaliações ou liberação de materiais.

## Perguntas por semana

Cada ponto semanal inclui:

- Início da semana.
- Fim da semana.
- Total de perguntas.
- Dúvida mais frequente da semana.
- Quantidade de ocorrências da dúvida mais frequente.

Essa visão é mais adequada para observar tendência, recorrência e evolução de temas ao longo do tempo.

## Demonstração 20x20

Foi criado um script de demonstração com 20 perguntas fixas por disciplina. O script gera:

- CSV com matriz 20x20 de cosine similarity.
- PNG com heatmap da matriz.
- Markdown com análise dos pares mais similares.

Artefatos gerados:

- `docs/reports/demo_similarity_calculo_i.csv`
- `docs/reports/demo_similarity_calculo_i.png`
- `docs/reports/demo_similarity_calculo_i.md`
- `docs/reports/demo_similarity_algoritmos.csv`
- `docs/reports/demo_similarity_algoritmos.png`
- `docs/reports/demo_similarity_algoritmos.md`

## Interpretação da matriz

A diagonal da matriz tem valor 1.0 porque cada pergunta é comparada com ela mesma. Células mais escuras no heatmap indicam maior proximidade semântica entre duas perguntas. Isso permite demonstrar visualmente por que perguntas parecidas devem ser agrupadas em um mesmo tema.

## Estado atual

O backend já salva pergunta, disciplina, data e resposta; gera embeddings; expõe métricas por disciplina, categoria, período diário, período semanal e top dúvidas clusterizadas. O frontend mostra top dúvidas, distribuição por tipo, perguntas por dia, perguntas por semana e lista detalhada de dúvidas.

## Pendências recomendadas

- Capturar screenshots finais dos gráficos diário e semanal com a aplicação rodando.
- Validar manualmente a qualidade da categorização em uma amostra real de perguntas.
- Ajustar palavras-chave por categoria com base nessa amostra.
