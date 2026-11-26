# LumIA — Knowledge Transfer técnico

**Data:** 26/11/2026 · **Audiência:** novos desenvolvedores e pesquisadores  
**Baseline:** main @ `2a13b407368de8780ff8689416ce0d0f66d9abd0` (merge PR #10).  
**Escopo:** arquitetura, operação, metodologia e onboarding. Este documento é uma fotografia do código consultado, não uma certificação de funcionamento em produção.

## 1. Propósito e fronteiras do sistema

A LumIA é um assistente acadêmico e uma plataforma de inteligência pedagógica da UFPB. O estudante consulta materiais associados às suas disciplinas e conversa com um tutor contextualizado; o docente recebe indicadores coletivos sobre dúvidas, padrões cognitivos e possibilidades de intervenção. O administrador mantém conteúdos, sincronização e recursos operacionais. O laboratório científico avalia classificadores independentemente da experiência de uso.

A premissa é apoiar a aprendizagem, não terceirizar o raciocínio. O sistema não deve interpretar uma tarefa complexa delegada à IA como evidência de que o aluno domina aquela tarefa. DOK não é nota, QI, diagnóstico nem medida direta de aprendizagem. Indicadores são subsídios para julgamento docente. A identificação individual necessária à autenticação e à persistência interna não deve ser exposta indiscriminadamente ao professor.

## 2. Mapa de arquitetura

```mermaid
flowchart TD
    U[Estudante / docente / gestão] --> W[Nuclo + TypeScript + Vite]
    W -->|HTTP JSON / JWT| A[FastAPI]
    A --> S[Integração SIGAA]
    S --> M[Materiais por usuário e disciplina]
    M --> I[Loader / chunking / embeddings]
    I --> V[ChromaDB ou abstrações vetoriais locais]
    A --> P[Chat pipeline]
    P --> Q[Análise da pergunta e contexto]
    Q --> D[Classificação DOK / evidências]
    Q --> R[Classificação de prompt e consulta expandida]
    R -->|RAG quando aplicável| V
    V --> G[Groq: geração contextualizada]
    R -->|Quick| G
    G --> P
    P --> H[Histórico de chats em arquivos]
    P --> L[SQLite: interações e métricas]
    P --> C[Registro de dúvidas]
    L --> T[Analytics pedagógico]
    C --> N[Intervenções pedagógicas]
    T --> W
    N --> W
    E[Laboratório de benchmark] --> A
```

O diagrama é lógico: não implica que todos os serviços são processos independentes. O backend é um monólito modular Python, com armazenamento local e serviço vetorial separado no Compose. O laboratório e intervenções possuem fronteiras próprias; a conectividade de cada tela deve ser confirmada pelos contratos reais.

| Camada | Tecnologia / responsabilidade |
|---|---|
| Interface | Nuclo 0.3.39, TypeScript, Vite 8; CSS próprio |
| API | FastAPI, Uvicorn, schemas e routers Python |
| Autenticação | SIGAA, JWT HS256, autorização de disciplinas |
| Recuperação | Sentence Transformers, ChromaDB, FAISS, rank-bm25; abstrações de vetorização |
| Geração | Groq; padrão configurado openai/gpt-oss-20b |
| Persistência | SQLite para aprendizagem, arquivos para chats e materiais, ChromaDB para coleções |
| Operação | Docker Compose; scripts Python e shell |
| Avaliação | evaluation/reports, armazenamento SQLite do benchmark, endpoints de consulta e comparação |

**Atenção:** README ainda descreve React. O package.json efetivo e src/nuclo/main.ts confirmam migração. Não reinstalar React com base no README antigo. A presença de dependência Python não demonstra que ela está sempre no caminho de execução.

## 3. Orientação no monorepo

| Caminho | Responsabilidade |
|---|---|
| run.py | Entrada local da API a partir da raiz |
| docker-compose.yml | Serviços api, web e chromadb |
| apps/api/app/main.py | Inicialização, CORS, routers, login e fallback SPA |
| apps/api/app/config.py | Parâmetros por ambiente, caminhos, modelos e segurança |
| apps/api/app/security.py | Fronteira de autenticação e autorização |
| apps/api/app/schemas.py | Contratos de dados |
| apps/api/app/routes/ | HTTP e dependências de autorização |
| apps/api/app/services/ | Orquestração e domínio |
| apps/api/app/core/ | Document loader, chunking, vectorstore |
| apps/web/src/nuclo/ | Interface atual, cliente API, estilos e workspaces |
| apps/web/tests/ | Teste do cliente Nuclo previsto no package.json |
| tools/chroma/ | Inspeção, backup, limpeza e clustering |
| docs/architecture/ | Registro de decisões |
| docs/operations/ | Operação e manutenção |
| evaluation/reports/ | Resultados de benchmark |
| data/ e backups/ | Dados locais e backups; tratar como sensíveis |

Rotas incluídas no main.py: health, chat, admin, admin_tokens, sigaa, analytics e benchmark. Não criar dependências entre routers para implementar regras de domínio; concentrar em serviços, mantendo autenticação e validação na fronteira.

## 4. Ambiente de desenvolvimento

Pré-requisitos: Git, Docker com Compose, acesso autorizado ao repositório, credenciais de teste SIGAA ou fluxo dev autorizado, chave Groq quando necessário. Usar Python e Node compatíveis com os Dockerfiles e lockfiles. Não presumir versões ausentes da documentação.

```bash
git clone https://github.com/jpliratavares/LumIA-UFPB.git
cd LumIA-UFPB
git switch main
docker compose config --services
docker compose up -d --build
docker compose ps
curl http://localhost:8001/api/v2/heartbeat
docker compose logs -f api web
```

Web: localhost:8080; API: localhost:8000; Chroma: localhost:8001 (internamente chromadb:8000). FastAPI disponibiliza normalmente /docs e /openapi.json. Inspecionar schemas para payloads não descritos aqui. Para execução sem Compose, criar ambiente virtual, instalar apps/api/requirements.txt e executar python run.py na raiz. Em apps/web, npm ci --workspaces=false e npm run dev. Ajustar os endereços e o proxy conforme ambiente.

Configuração relevante: DATA_DIR, LEARNING_DB_PATH, USE_CHROMADB, CHROMA_HOST, CHROMA_PORT, EMBEDDING_MODEL, EMBEDDING_WORKERS, EMBEDDING_BATCH_SIZE, TOP_K, TOP_K_FINAL, CHUNK_SIZE, CHUNK_OVERLAP, GROQ_API_KEY, GROQ_MODEL, SECRET_KEY, ADMIN_USER, ADMIN_PASSWORD, ALLOWED_ORIGINS, PROFESSOR_DEV_IDS, ADMIN_UPLOADERS e VITE_API_TARGET. Nunca colocar valores reais de credenciais no Git ou nos relatórios.

Padrões no config.py: all-MiniLM-L6-v2, TOP_K=5, TOP_K_FINAL=3, CHUNK_SIZE=1000, CHUNK_OVERLAP=200, MIN_SCORE_THRESHOLD=0.3. Compose define workers=1 e batch=64, diferentes de alguns defaults do Python. Valores são configuração, não resultados de otimização científica. SECRET_KEY de desenvolvimento deve ser substituída fora do ambiente local.

## 5. SIGAA, autorização e ingestão

POST /sigaa/login recebe credenciais; main.py exige que user_id corresponda ao username autenticado, chama run_sigaa_login e emite JWT. A resposta contém token, user_id, profile_id, nome, papel e disciplinas. Para login real, tenta iniciar sincronização em background; falha de sincronização não necessariamente invalida login. O frontend acompanha status e pode atualizar dashboard e solicitar /preindex quando a sincronização termina.

O material pode também ser administrado por fluxos de upload. A camada rag_service resolve pastas compartilhadas e individuais por disciplina, carrega documentos aceitos, constrói ou reutiliza índices e fornece invalidação. document_loader e chunking preparam o corpus; vectorstore encapsula ChromaVectorStore, VectorStore e LazyVectorStore. A dimensão de embeddings deve permanecer compatível com o índice; troca de modelo exige plano de reindexação e validação. Não misturar materiais entre disciplinas ou usuários.

## 6. Caminho de uma mensagem de ponta a ponta

Exemplo: estudante de Cálculo pergunta “Por que isso acontece?” depois de discutir um conceito. O histórico é essencial para interpretar o referente; não se deve inferir raciocínio que apareceu somente na resposta da IA.

1. Frontend obtém disciplinas em GET /subjects e histórico em GET /chats. POST /chat cria conversa associada à disciplina; POST /chat/{chat_id}/message envia mensagem.
2. routes/chat.py delega a process_chat_message(ChatPipelineCommand), com identidade autenticada, chat_id e mensagem.
3. chat_pipeline.py verifica limite de uso, existência do chat e acesso à disciplina (429, 404, 403 respectivamente). Anexa a mensagem do usuário e persiste histórico.
4. question_analysis_service.analyze_question executa assess_evidence, select_dok_history e classify_dok com contexto selecionado. Também categoriza tema, classifica prompt e expande consulta, e determina semântica de interação e elegibilidade pedagógica.
5. Se prompt_type=quick, usa geração sem recuperação documental. Caso contrário, ensure_store e search executam no executor para evitar bloquear diretamente o loop assíncrono.
6. llm_service.answer_with_groq recebe pergunta, hits, histórico e disciplina. A falha de recuperação retorna HTTP 500 e registra observação; erro Groq é devolvido com marca GROQ_ERROR, sem fallback generativo nesse caminho.
7. Para interação elegível não quick, tenta registrar a dúvida. Persiste resposta no histórico e chama learning_recording_service.record_learning_interaction com DOK, confiança, proveniência, tema, semântica, elegibilidade e trace_id.
8. pipeline_observer registra status, tempos por etapa, tokens estimados, modelo e metadados RAG. Falha de persistência analítica pode não impedir a devolução da resposta. Incrementa uso e retorna answer, hits, log, model, dok_level, dok_confidence, theme e trace_id.
9. O cliente Nuclo atual extrai answer para a conversa; o contrato HTTP inclui mais dados do que o frontend necessariamente exibe.

Atenção a consistência: o histórico recebe mensagem antes de inferência. Investigar duplicidade em retries e efeitos de falhas parciais. O histórico passado ao analisador já inclui a mensagem atual e o analisador também a acrescenta ao contexto de classificação; verificar deduplicação efetiva antes de modificar comportamento.

## 7. Dois contextos diferentes

RAG documental recupera conhecimento de materiais acadêmicos para fundamentar respostas. Memória conversacional recupera evidências do diálogo para resolver referências e avaliar a contribuição cognitiva do estudante. Não tratar documentos recuperados nem respostas da IA como autoria intelectual do aluno.

O código principal utiliza context_reranker.select_dok_history e cognitive_evidence_service.assess_evidence. question_analysis_service registra fonte do contexto, quantidade de mensagens, intenção, suficiência, justificativa e estratégia pedagógica. A avaliação de evidência ocorre antes do DOK, mas a função consultada ainda chama classify_dok independentemente desse resultado; isso não comprova abstenção obrigatória. Preservar papéis user/assistant e ordem de turnos. Exemplo de teste: mesma frase final com históricos diferentes deve produzir interpretações justificáveis; troca de autoria deve impedir atribuição indevida.

## 8. Classificação cognitiva e laboratório experimental

DOK (Depth of Knowledge de Webb) caracteriza profundidade cognitiva demandada, não dificuldade percebida ou comprimento da pergunta:

| Nível | Descrição | Exemplo ilustrativo |
|---|---|---|
| 1 | Recuperação e reprodução | Defina pilha |
| 2 | Habilidades e conceitos | Compare pilha e fila usando exemplos |
| 3 | Pensamento estratégico | Justificar uma estratégia de algoritmo diante de restrições |
| 4 | Pensamento estendido | Integrar evidências de investigação prolongada e revisar solução |

Uma frase que pede um estudo DOK 4 inteiro à IA não prova atividade cognitiva DOK 4 do estudante. Verbo isolado também não é rótulo suficiente. Os exemplos acima são didáticos, não dados validados de treinamento.

Baseline: dok_service.classify_dok, fontes Groq e fallback heurístico previstas no armazenamento, com metadados de versão, confiança e rationale. O esquema SQLite exige nível 1–4 e fonte entre groq, heuristic, legacy e test; uma abstenção nativa ou fonte SetFit exigirá revisão explícita do contrato e da migração.

Linha experimental conhecida: feat/add-model-training-lab. Objetivos incluem chunking conversacional, reranking opcional BGE-reranker-v2-m3, guardrail de cobertura/autoria/delegação/abstenção e classificação neural SetFit (ajuste do encoder Sentence Transformers e cabeça classificadora). Não confundir essa linha com código consolidado da main. A branch experimental não foi auditada nesta leitura; confirmar commits, artefatos, dependências, interface e resultados antes de integrar.

Diretriz proposta: separar treinamento/validação/teste por conversa ou grupos de exemplos correlacionados; evitar paráfrases do mesmo exemplo em splits diferentes. Versionar rubrica, anotadores, corpus, modelo base, parâmetros, seed e código. Usar exemplos originais bilíngues com autoria e contexto explícitos, medir variação entre anotadores e resolver conflitos. Reportar matriz de confusão, precision/recall/F1 por classe e macro-F1, cobertura e erro entre casos classificados, latência e memória. Avaliar ambiguidade, delegação, perguntas elípticas e contraste entre autores. Comparar baseline isolado, contextual, reranking e SetFit sob as mesmas condições. Não apresentar exemplos sintéticos de smoke test como evidência de desempenho científico.

## 9. Persistência e observabilidade

learning_store.py utiliza sqlite3, criação de tabelas, verificação estrutural e migração de esquemas legados.

| Estrutura | Finalidade |
|---|---|
| students | Identidade interna, associação ao SIGAA e perfil |
| student_interactions | Pergunta, resposta, DOK, confiança, proveniência e semântica |
| student_learning_profiles | Perfil cognitivo e distribuição de DOK em JSON |
| pipeline_metrics | Rastreamento técnico e observações |
| pedagogical_report_cache | Cache de relatórios pedagógicos |

Chats são armazenados via rag_service em arquivos JSON por usuário. Índices e materiais residem no DATA_DIR. ChromaDB usa volume persistente no Compose. Não assumir atomicidade transacional entre SQLite, arquivos e Chroma: há tratamentos independentes de falha. O trace_id correlaciona a execução e é o primeiro identificador para investigar divergências. Contagens de tokens são estimativas, não necessariamente faturamento do provedor.

Backup deve contemplar todos os armazenamentos relevantes. Não copiar SQLite ativo sem mecanismo consistente; não expor backups docentes, credenciais ou dados de alunos. Testar restauração em ambiente isolado.

## 10. Analytics e intervenções

learning_analytics_service.LearningAnalyticsService resolve disciplinas autorizadas, agrega interações por janela, calcula distribuição DOK, tendências, temas, atividade, progressão cognitiva e alertas. Integra cognitive_progression_service, pedagogical_summary_service e professor_service. routes/analytics.py requer professor ou administrador nas rotas principais e contém rota explícita de remoção de analytics individual. A ausência de UI individual não substitui verificação do payload, exportações e isolamento de turmas.

innovation_service.py possui recuperação FAISS de evidências e templates de intervenção, refinamento de tópicos, cálculo de prioridade e feedback de decisão. A documentação interna do projeto descreve oito perfis: dúvida conceitual simples, compreensão parcial, recorrência coletiva, compreensão baixa, intermediária, alta, dúvida procedimental e lacuna de pré-requisito. Recomendações com título, prompt, justificativa, força da evidência e recurso apoiam o professor; não representam eficácia causal comprovada. Verificar a exposição efetiva de sugestões no backend, pois não há router dedicado explicitamente incluído em main.py. Validar rotas via OpenAPI e workspace antes de prometer funcionamento ponta a ponta.

## 11. Interface Nuclo e contratos

src/nuclo/main.ts mantém estado da sessão e das views, navegação por History API, tratamento de carregamento, criação e envio de chats, dashboard, materiais e polling de sincronização. api.ts concentra operações do domínio; client.ts implementa fetch, Bearer JWT, parsing JSON e erros HTTP; data.ts contém tipos; workspaces.ts é importado para áreas operacionais e materiais. CSS separado em styles.css, refinement.css e workspace.css. sessionStorage guarda token, identidade, papel e disciplinas; logout remove essas chaves.

Views atuais: /dashboard, /disciplinas, /conversas, /materiais, /nova-conversa, /sobre, /analytics, /suggestions, /benchmark, /admin, /backoffice e /sigaa-sync; conversas existentes em /conversas/{id}. A navegação por papel é conveniência da interface, não autorização.

| HTTP confirmado | Uso |
|---|---|
| POST /sigaa/login | Sessão |
| GET /subjects | Disciplinas |
| GET /chats | Resumos de conversa |
| POST /chat | Criar conversa |
| GET /chat/{chat_id} | Recuperar conversa |
| POST /chat/{chat_id}/message | Perguntar |
| GET /subjects/{subject}/files | Materiais |
| POST /preindex | Preparar índices |
| GET /api/user/token-info | Consumo |
| GET /api/sigaa/sync/status | Status consultado pelo frontend |

Para analytics e benchmark, consultar prefixos e schemas do OpenAPI. O benchmark possui handlers para runs, runs/latest, runs/compare, runs/{run_id} e reports/latest; não confundir visualização de resultados com treinamento online.

## 12. Testes, operação e troubleshooting

Frontend: em apps/web executar npm ci --workspaces=false, npm run typecheck, npm test e npm run build. O teste declarado utiliza node --test --experimental-strip-types tests/nuclo-client.test.mjs. Backend: identificar a suíte e dependências de teste do checkout antes de executar; não assumir que pytest está instalado pelo requirements principal. Os testes não foram executados durante este KT.

Smoke test proposto: autenticar com conta autorizada, abrir disciplina, listar materiais, enviar pergunta documental e follow-up, reabrir histórico, rastrear trace_id e confirmar registros; testar acesso cruzado negado, respostas do provedor indisponível, analytics agregado e consulta de benchmark. Usar dados fictícios ou autorizados.

| Sintoma | Investigação |
|---|---|
| Vite não resolve nuclo | docker compose logs web; docker compose exec web npm ls nuclo; recriar web |
| Chroma indisponível | Heartbeat, rede, CHROMA_HOST/PORT, logs e volume |
| Primeira consulta lenta | Preload de embeddings em background, CPU, download e indexação |
| Sem materiais relevantes | Disciplina, sync, documentos, invalidação, modelo e limiar |
| 401/403 | JWT, expiração, papel e associação à disciplina |
| 429 | Limite de uso |
| Resposta sem registro analítico | trace_id, status de persistência e learning_store |
| Divergência DOK | Contexto, autoria, fonte do classificador, versões e rationale |

O PR #10 corrige volumes de node_modules obsoletos fazendo npm ci antes de Vite no Compose. Não usar docker compose down -v indiscriminadamente: pode apagar Chroma. Scripts documentados: tools/chroma/backup_chroma_volume.sh, inspect_chroma.py, cleanup_questions.py (somente aplicar remoção com --apply após revisão) e cluster_top_doubts.py.

## 13. Segurança, dívida técnica e invariantes

- Nunca confiar em user_id enviado pelo cliente sem comparar com identidade autenticada. Verificar autenticação e autorização por operação, inclusive benchmark, exportação, arquivos e administração.
- Manter privacidade por minimização de dados; auditar payload e logs, não apenas a UI. Revisar retenção, base legal e consentimento institucional com responsáveis.
- Não efetuar treinamento com diálogos reais sem autorização. Separar dataset experimental de dados operacionais.
- Não registrar segredos ou credenciais SIGAA; revisar armazenamento e transporte durante sincronização em background. TLS e segredos próprios em produção.
- Tratar documentos recuperados como dados não confiáveis, não instruções do sistema; testar injeção de prompt e vazamento entre disciplinas.
- Preservar proveniência de DOK e elegibilidade. Evolução do significado de métricas exige versionamento; não sobrescrever históricos como se fossem comparáveis.
- README desatualizado em relação ao Nuclo; revisar onboarding e documentação legada.
- Checar abstenção e duplicidade de mensagem no contexto, compatibilidade do esquema DOK, proteção das rotas benchmark e conectividade de intervenções. São pontos de auditoria, não vulnerabilidades comprovadas.
- Não usar defaults de desenvolvimento em produção. Implantação, escalabilidade, múltiplos workers, backups e recuperação devem ser testados separadamente.

## 14. Fluxo de trabalho do novo desenvolvedor (proposta)

Primeiro dia: setup, leitura deste KT, walkthrough do chat e inspeção de trace_id. Segundo dia: reproduzir uma integração com material fictício, ler análise cognitiva e persistência, executar testes do frontend e localizar testes backend. Terceiro dia: escolher issue pequena, criar branch a partir da base acordada, implementar com teste, documentar e abrir PR. A primeira tarefa recomendada é um teste de contrato ou atualização de documentação, não a alteração da metodologia científica.

Cada PR deve declarar objetivo, base/branch, escopo afetado, testes executados, impacto no contrato, migração, privacidade e reversão. Mudanças em recuperação/modelo exigem comparação reproduzível antes de aprovação. Não misturar refatoração UI, experimento científico e mudança de persistência num único PR sem justificativa.

Critério de onboarding: conseguir explicar o fluxo de uma mensagem, distinguir RAG de memória cognitiva, encontrar um erro pelo trace_id, testar autorização, localizar modelo e proveniência, executar build e apresentar PR revisável.

## 15. Roteiro da reunião de KT — 60 minutos (proposta)

| Minutos | Assunto | Demonstração |
|---|---|---|
| 0–8 | Problema, público e princípios | Visão geral da plataforma |
| 8–18 | Arquitetura e monorepo | Compose, main.py e Nuclo |
| 18–32 | SIGAA e RAG | Disciplina, material, pergunta e resposta |
| 32–43 | DOK e pesquisa | Contexto, autoria, baseline versus SetFit |
| 43–50 | Analytics e privacidade | Indicadores coletivos e intervenções |
| 50–60 | Setup, testes e divisão de trabalho | Primeira issue, acessos e dúvidas |

Perguntas para alinhar: qual área o novo dev assumirá? Qual ambiente contém dados autorizados para desenvolvimento? Quem aprova mudanças metodológicas? Qual branch experimental é referência? Qual é o processo de revisão e deploy? Registrar decisões após a reunião.

## 16. Fontes e limites desta versão

Fontes primárias no baseline: README.md, docker-compose.yml, run.py, apps/api/requirements.txt, apps/api/app/{main,config}.py, routes/{chat,analytics,benchmark}.py, services/{chat_pipeline,question_analysis_service,rag_service,learning_store,learning_analytics_service,innovation_service}.py, core/vectorstore.py, apps/web/package.json e src/nuclo/{main,api,client}.ts. Também foram considerados os registros internos do projeto sobre intervenção pedagógica e as decisões da sprint experimental.

Não foi realizada auditoria integral, execução de containers, consulta a credenciais ou validação científica. O caminho docs/architecture/intervention_pipeline.md não foi localizado no baseline; os perfis pedagógicos foram descritos com base no registro interno, não nesse arquivo. O estado da branch SetFit e a infraestrutura remota devem ser confirmados com o responsável. As seções de onboarding, testes propostos e cronograma são recomendações, não compromissos acordados.

**Manutenção:** atualizar este documento quando houver alteração de stack, fluxo HTTP, armazenamento, metodologia DOK, política de privacidade ou operação.
