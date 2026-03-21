# Clusterização de Dúvidas no LumIA

## Visão Geral

O LumIA agrupa perguntas semanticamente similares para exibir as **Top 10 dúvidas** no Analytics. Em vez de contar apenas perguntas idênticas (ex: "o que são limites?" vs "o que é limite?" seriam tratadas como distintas), usamos **embeddings + clustering** para unificar dúvidas sobre o mesmo tema.

## Por Que Essa Decisão?

- **Problema**: Agrupar só por texto exato subestima a frequência de temas recorrentes. "O que são limites?", "O que é limite?" e "Me explica limites" são a mesma dúvida conceitual.
- **Solução**: Vetorizar perguntas com um modelo de embeddings e aplicar clustering para agrupar por similaridade semântica.
- **Benefício**: Professores veem temas reais (ex: "Cálculo de Limites") em vez de variações superficiais da mesma pergunta.

## Modelo de Embeddings

- **Modelo**: `sentence-transformers/all-MiniLM-L6-v2` (configurável via `EMBEDDING_MODEL`).
- **Alternativa recomendada para português**: `paraphrase-multilingual-MiniLM-L6-v2`.
- **Por quê**: Leve, rápido, suporta múltiplos idiomas e produz vetores normalizados (cosine similarity) adequados para clustering.

## Algoritmo de Clustering

1. **HDBSCAN** (preferido): Detecta o número de clusters automaticamente, sem precisar de `k` fixo. Bom para conjuntos de perguntas variados.
2. **AgglomerativeClustering** (fallback): Usado quando HDBSCAN falha ou não converge. `n_clusters = min(10, n_unique // 2)`.

## Processo Detalhado

1. **Perguntas de entrada**: Top 30 perguntas mais frequentes por matéria (por texto exato).
2. **Embeddings**: Cada pergunta é codificada com o modelo Sentence Transformers.
3. **Clustering**: HDBSCAN ou AgglomerativeClustering agrupa vetores por similaridade.
4. **Representante por cluster**: A pergunta mais frequente dentro de cada cluster é escolhida como representante.
5. **Labels (tópico)**: O LLM (Groq) extrai um tópico amplo para cada cluster (ex: "Cálculo de Limites").
6. **Categorização**: Heurística por keywords (definição, exercício, cálculo, etc.) aplicada à pergunta representante.
7. **Ordenação**: Clusters ordenados por contagem total.
8. **Retorno**: Top 10 clusters com `question`, `topic`, `count`, `category`.

## Ferramentas Escolhidas

| Ferramenta | Motivo |
|------------|--------|
| **Sentence Transformers** | Já usado no RAG; evita dependência extra; embeddings consistentes com o restante do sistema. |
| **HDBSCAN** | Não depende de `k` fixo; lida bem com ruído/outliers. |
| **scikit-learn** | Padrão para clustering; fácil integração e fallback. |
| **Groq (LLM)** | Já integrado; gera labels legíveis para os clusters. |

## Fluxo de Dados

```
Perguntas (ChromaDB) → get_top_questions_by_subject(30) → embeddings
                                                    → HDBSCAN/Agglomerative
                                                    → cluster_data
                                                    → extract_topics_from_questions (LLM)
                                                    → top_questions_with_topic
```

## Código

- **Backend**: `app/services/analytics_service.py` → `_cluster_questions_by_embedding()`
- **Chamada**: `get_analytics_by_subject(subject, days=30)` → `top_questions`, `questions_sample`
