# Sprint 3 — Corpus cognitivo contextual candidato

A auditoria individual está em [seeds.tsv](seeds.tsv). Preserva os 21 enunciados em português e seus rótulos propostos. A mensagem recebida trouxe a versão em português. As versões originais em inglês e todos os anexos citados permanecem indisponíveis. As recomendações são condicionais aos enunciados. São 16 propostas de manutenção e cinco indeterminações (B05, B07, E04, E07 e H07). A investigação estendida depende de etapas de integração, teste e revisão. Previsão de longo horizonte, ensaio longo e uso de várias fontes, isoladamente, não bastam.

O material usado nos episódios foi escrito para o laboratório e está identificado como textual e sintético. Os valores de tabelas, mapas, trechos e experimentos fictícios pertencem aos novos cenários. A leitura dessas representações não verifica interpretação multimodal. Computação acrescenta quatro casos contrastivos independentes do conjunto de 21 sementes.

| Área | Episódios | DOK 1 | DOK 2 | DOK 3 | DOK 4 | Sem rótulo |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Biologia celular | 44 | 7 | 8 | 7 | 1 | 21 |
| Economia e ciência de dados | 44 | 7 | 8 | 7 | 1 | 21 |
| Historiografia e literatura | 44 | 7 | 8 | 7 | 1 | 21 |
| Computação | 4 | 0 | 1 | 1 | 0 | 2 |
| Total | 136 | 21 | 25 | 22 | 3 | 65 |

Os níveis são sugestões de anotação. Os três casos mistos têm evidência procedimental anterior e delegação parcial no turno atual. Os casos estendidos preservam duas sessões e uma revisão motivada por evidência contrária. Há também mudanças de assunto com retomada, citações da IA, histórias vazias e delegação integral. A repetição deliberada de perguntas elípticas ajuda a comparar históricos, mas reduz a diversidade lexical. As 22 famílias contrastivas são unidades dependentes. Qualquer comparação futura deve manter juntos episódios com a mesma família, material, estudante ou equivalência, além de verificar paráfrases. Estes casos estão excluídos do treino e do teste científicos.

## Revisão humana

1. Leia a [rubrica v0.1](rubrica-v0.1.md) e examine a auditoria das tarefas. Discuta com os orientadores as indeterminações e solicite os anexos originais quando necessário.
2. Faça uma cópia do [CSV de revisão](generated/review.csv) por anotador. Na primeira passagem, oculte os rótulos, evidências, delegação, suficiência e justificativas sugeridos. Use o histórico, a mensagem atual e o material textual para preencher decisão, evidência e justificativa independentemente.
3. Registre separadamente demanda da tarefa, raciocínio, delegação e suficiência no campo de decisão, com nível ou abstenção e trecho de apoio. Compare as planilhas antes de adjudicar. Preserve originais, sugestões e decisão final em campos distintos e mantenha a proveniência sintética mesmo depois de eventual revisão humana.

## Auditoria técnica

[Relatório por episódio](generated/technical-audit.json) e [corpus completo](generated/episodes.json).

- Recuperação lexical e guardrail do Sprint 2 em 136 casos. Houve 22 liberações e 114 abstenções. Recuperaram-se 25 dos 77 turnos de evidência candidata. Em 46 casos o guardrail recusou por insuficiência, inclusive todos os 21 casos de leitura direta. Três casos mistos foram recusados por delegação no turno atual. Nos três casos estendidos, a cadeia foi recuperada apenas em parte como evidência cognitiva, embora os turnos da cadeia estivessem no contexto selecionado.
- Nenhum turno com papel de professor ou assistente foi incluído como evidência. Nenhum caso sem evidência candidata foi liberado. Nas 272 reformulações elípticas controladas, o conjunto recuperado e a decisão não mudaram. Isso mede este par de reformulações por caso. Não estabelece robustez ampla.
- O tokenizador MiniLM da revisão fixada em `config/default.yaml` verificou as 22 entradas autorizadas, todas dentro de 384 tokens. O checkpoint técnico pequeno dos testes existentes usou outro tokenizador e limite de 256. Ele recusou sete entradas por tamanho e produziu 15 saídas válidas. As saídas individuais não foram comparadas aos níveis sugeridos. Nenhum dado deste corpus foi usado para treinar o checkpoint.
- O detector de similaridade lexical sinaliza pares entre famílias para revisão. Nenhum par passou o limiar neste conjunto. Duplicação de significado ainda requer revisão humana. O relatório usa regras de cobertura do pipeline existente. As divergências são insumos de engenharia, especialmente para reconhecer evidência de leitura direta e preservar raciocínio composto.

Para reproduzir sem substituir os arquivos versionados:

```bash
cd evaluation/setfit-lab
PYTHONPATH=src:. python -m pytest -q --basetemp /tmp/lumia-s3-test
HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 python corpus/build.py \
  --output /tmp/lumia-s3-review --tokenizer /caminho/minilm/tokenizer.json \
  --smoke-checkpoint /tmp/lumia-s3-test/test_contextual_training_check0/checkpoint
```

Os parâmetros de tokenizador e checkpoint são opcionais e exigem insumos locais. O checkpoint deve ser contextual, lexical, sem reranker e inelegível para avaliação científica. O CSV, os materiais e os episódios são reproduzíveis sem pesos. O modo sintético deixa o rótulo de treino vazio e `human_validated=false`. Os conjuntos científicos existentes ficam separados.
