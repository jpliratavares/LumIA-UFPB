# Linha do Tempo do Projeto LumIA

Este documento organiza a evolução do projeto em chunks de mudança, conectando a história conceitual da LumIA com o histórico técnico registrado no repositório. A base usada foi o histórico de commits, complementada pela documentação atual em `README.md`, `docs/architecture/MONOREPO_STRUCTURE.md`, guias operacionais e contexto de produto.

## Visão Geral

A LumIA nasceu de uma dor real do ambiente universitário: alunos têm dificuldade para formular dúvidas, acompanhar conteúdos e evoluir de forma consistente; professores, por outro lado, têm pouca visibilidade sobre onde exatamente estão as lacunas de aprendizagem da turma.

O insight central do projeto é que o problema não é apenas falta de conteúdo. O problema é a falta de mediação inteligente entre dúvida, contexto e resposta.

A partir disso, a LumIA evoluiu de um chatbot acadêmico baseado em LLMs e RAG para uma proposta mais ampla: um sistema cognitivo educacional assistido por IA, capaz de transformar dúvidas individuais em inteligência coletiva de aprendizagem.

## Ideia Central

A LumIA se apoia em três pilares:

1. **Mediação de conhecimento:** o aluno pergunta em linguagem natural, e o sistema responde com base em contexto acadêmico relevante.
2. **Diagnóstico de aprendizagem:** as perguntas são armazenadas, analisadas e agrupadas para identificar dificuldades recorrentes.
3. **Inteligência educacional para o professor:** os dados das interações viram insights sobre temas problemáticos, evolução temporal e top dúvidas da turma.

Em uma frase:

> A LumIA transforma perguntas individuais em inteligência educacional estruturada, usando IA para conectar dúvida, contexto e aprendizado real.

## Objetivo do Projeto

Criar uma plataforma inteligente que auxilie alunos e professores simultaneamente:

- Para o aluno: reduzir a fricção na formulação de dúvidas, permitir aprendizado sob demanda e adaptar explicações ao nível de conhecimento.
- Para o professor: revelar onde os alunos estão travando, quais conceitos não foram bem compreendidos e quais ajustes pedagógicos podem ser feitos.
- Para a instituição: estruturar dados educacionais, melhorar indicadores de aprendizagem e abrir caminho para integrações com LMS, LRS, Forms e outros sistemas.

## Diferenciais

- **Contexto acadêmico estruturado:** a resposta não é genérica; ela se ancora em materiais da disciplina.
- **RAG com base disciplinar:** a IA busca conteúdo relevante antes de responder.
- **Clusterização de dúvidas:** perguntas parecidas são agrupadas semanticamente para revelar temas recorrentes.
- **Analytics educacional:** dashboards e relatórios mostram frequência de dúvidas por tema e período.
- **Rota da inovação:** quando o aluno demonstra desconhecimento total, a IA pode deixar de responder diretamente e passar a diagnosticar o nível antes de construir uma explicação progressiva.

## Arquitetura Conceitual

A LumIA opera em camadas:

1. **Entrada:** perguntas dos alunos, usuário, disciplina e contexto da interação.
2. **Orquestração:** classificação da pergunta e decisão entre resposta direta, resposta contextualizada ou diagnóstico.
3. **Base de conhecimento:** busca vetorial em materiais acadêmicos por disciplina/usuário/base compartilhada.
4. **LLM:** geração de resposta contextualizada e adaptada.
5. **Analytics:** armazenamento das interações, clusterização de dúvidas e métricas por turma/período.

Tecnicamente, o projeto evoluiu para um monorepo com backend FastAPI, frontend React/Vite, pipeline RAG, analytics de dúvidas, ferramentas de manutenção do ChromaDB e documentação operacional.

## Timeline por Chunks

| Período | Chunk | Objetivo | Commits relacionados |
| --- | --- | --- | --- |
| 2025-12-06 | Fundação da aplicação integrada | Criar a primeira versão funcional para conectar aluno, interface, backend e materiais acadêmicos via SIGAA. | `86242df`, `5451afc` |
| 2025-12-06 a 2025-12-07 | Estabilização da integração SIGAA | Superar barreiras técnicas do SIGAA/JSF para obter materiais reais do ambiente universitário. | `0abe4e2`, `1c19b20`, `099367c` |
| 2025-12-07 | Materiais dinâmicos e recuperação por contexto | Transformar materiais acadêmicos em base consultável para respostas contextualizadas. | `562967e`, `7d72ecb` |
| 2026-02-03 | Robustez do RAG e compartilhamento de materiais | Tornar as respostas mais confiáveis, ancoradas no documento e reaproveitáveis entre disciplinas/turmas. | `919eee3`, `4d8c00b`, `0b2a558` |
| 2026-03-04 a 2026-03-07 | Otimização do RAG e controle de processamento | Preparar o sistema para lidar melhor com documentos longos, limites de tokens e tipos diferentes de pergunta. | `b532222`, `e80a959` |
| 2026-03-07 | Ajustes de API, frontend e serviços LLM/analytics | Consolidar a camada de produto para suportar chat, perguntas, tópicos e analytics. | `c86e275`, `350f84a` |
| 2026-03-08 a 2026-03-20 | Operação, limites e observabilidade | Controlar uso, melhorar logs e preparar o sistema para uso recorrente por usuários reais. | `434a037`, `45fa255` |
| 2026-03-20 | Analytics de dúvidas por clustering | Sair da resposta individual e gerar inteligência coletiva sobre dificuldades da turma. | `b9469a7` |
| 2026-04-17 | Reorganização em monorepo | Organizar o repositório para manter código, ferramentas, documentos e relatórios com fronteiras claras. | `ac26b77` |

## Detalhamento dos Chunks

### 1. Fundação da Aplicação Integrada

**Data:** 2025-12-06  
**Commits:** `86242df`, `5451afc`

Mudanças principais:

- Criação da base integrada com backend FastAPI e frontend React/Vite.
- Inclusão do fluxo de login com sincronização SIGAA.
- Dashboard dinâmico conectado ao backend.
- Correção de problema de DNS no ambiente Node.js.
- Primeira documentação ampla no `README.md`, explicando o sistema integrado.

Resultado:

- O projeto passou a ter uma base executável de ponta a ponta: frontend chamando backend, backend acionando sincronização SIGAA e exibindo dados no dashboard.
- Conceitualmente, essa etapa validou que a LumIA precisava estar conectada ao contexto real da disciplina, e não ser apenas um chat genérico.

### 2. Estabilização da Integração SIGAA

**Período:** 2025-12-06 a 2025-12-07  
**Commits:** `0abe4e2`, `1c19b20`, `099367c`

Mudanças principais:

- Inclusão de uma versão modificada da biblioteca `sigaa-api` para lidar com particularidades do SIGAA UFPB.
- Ajustes no fluxo JSF e detecção de arquivos.
- Melhorias no processo de sincronização e componentes do frontend.
- Correção de erros de sintaxe no script de sync.
- Registro de notas de diagnóstico sobre redirecionamentos, cookies e comportamento de login.

Resultado:

- A integração com SIGAA ficou mais rastreável e menos dependente do comportamento padrão da biblioteca externa.
- O projeto ganhou base para baixar e expor materiais acadêmicos por curso.
- Essa etapa resolveu uma premissa essencial da proposta: a inteligência da LumIA depende de acesso confiável ao material real usado pelos alunos.

### 3. Materiais Dinâmicos e Recuperação por Contexto

**Data:** 2025-12-07  
**Commits:** `562967e`, `7d72ecb`

Mudanças principais:

- Implementação de carregamento dinâmico de materiais.
- Fallback por filesystem quando materiais não estão disponíveis por outra fonte.
- Introdução de FAISS para busca vetorial.
- Busca segmentada por usuário e matéria.
- Matching flexível de nomes de disciplinas.
- Inclusão de fontes com metadados de matéria e arquivo.

Resultado:

- O LumIA deixou de depender apenas de dados estáticos e passou a recuperar contexto de forma mais flexível.
- As respostas passaram a poder apontar melhor de onde o conteúdo veio.
- O projeto se aproximou do primeiro pilar da LumIA: mediação de conhecimento baseada em contexto acadêmico estruturado.

### 4. Robustez do RAG e Compartilhamento de Materiais

**Data:** 2026-02-03  
**Commits:** `919eee3`, `4d8c00b`, `0b2a558`

Mudanças principais:

- Correção de erro relacionado a PyTorch meta tensor.
- Adição de lock/threading para evitar problemas de inicialização concorrente.
- Desativação do sistema de warmup.
- Implementação de materiais compartilhados entre turmas/disciplinas.
- Correção no carregamento desses materiais.
- Restrição das respostas da IA ao contexto documental recuperado.

Resultado:

- O RAG ficou mais seguro e previsível.
- A IA passou a responder com menor risco de fugir do material disponível.
- Materiais comuns puderam ser reaproveitados entre cursos.
- Essa fase fortaleceu a confiança pedagógica do sistema: a resposta precisa estar ligada ao que foi dado, indicado ou disponibilizado na disciplina.

### 5. Otimização do RAG e Controle de Processamento

**Período:** 2026-03-04 a 2026-03-07  
**Commits:** `b532222`, `e80a959`

Mudanças principais:

- Backup antes de otimizações estruturais.
- Classificação de prompts para diferenciar tipos de pergunta.
- Chunking por tokens para controlar tamanho do contexto.
- Processamento em blocos para lidar melhor com entradas maiores.

Resultado:

- O pipeline de RAG ficou mais preparado para documentos extensos.
- O controle por tokens reduziu risco de estouro de limite no LLM.
- A classificação de prompts abriu espaço para a ideia da rota adaptativa: nem toda pergunta deve ser tratada igual, especialmente quando o aluno indica que não sabe por onde começar.

### 6. Ajustes de API, Frontend e Serviços LLM/Analytics

**Data:** 2026-03-07  
**Commits:** `c86e275`, `350f84a`

Mudanças principais:

- Atualização de requisitos/dependências.
- Refatoração de chamadas de API em componentes do frontend.
- Refatoração dos serviços de analytics e LLM.
- Melhoria na extração de tópicos.
- Ajustes no tratamento e persistência de perguntas.

Resultado:

- Frontend e backend ficaram mais alinhados.
- O sistema abriu caminho para analytics mais rico sobre as dúvidas dos alunos.
- Aqui a LumIA começa a deixar de ser somente um canal de resposta e passa a registrar sinais que podem representar lacunas de aprendizagem.

### 7. Operação, Limites e Observabilidade

**Período:** 2026-03-08 a 2026-03-20  
**Commits:** `434a037`, `45fa255`

Mudanças principais:

- Ajustes no arquivo `token_limits.json` para uso diário por usuário.
- Inclusão de novo usuário com dados iniciais de uso.
- Simplificação de logging do `SIGAASyncService`, mantendo saída no console.
- Atualização de notas/TODOs.

Resultado:

- O projeto ganhou controle operacional mais claro sobre consumo por usuário.
- Logs ficaram menos espalhados em arquivo e mais diretos durante execução.
- Essa etapa prepara o sistema para uso mais contínuo, com usuários identificados, limites e rastreabilidade básica.

### 8. Analytics de Dúvidas por Clustering

**Data:** 2026-03-20  
**Commit:** `b9469a7`

Mudanças principais:

- Evolução do analytics para agrupar perguntas semanticamente similares.
- Uso de embeddings e clustering para consolidar dúvidas equivalentes.
- Filtro por período.
- Documentação do processo em `docs/guides/clustering_questions.md`.
- Geração de relatórios e artefatos de demonstração em `docs/reports/`.

Resultado:

- Professores passam a enxergar temas recorrentes, não apenas perguntas idênticas.
- O analytics fica mais útil para identificar lacunas reais de aprendizado.
- Essa é a etapa em que a proposta de inteligência educacional fica mais evidente: uma dúvida individual deixa de ser apenas uma interação isolada e passa a alimentar um diagnóstico coletivo.

### 9. Reorganização em Monorepo

**Data:** 2026-04-17  
**Commit:** `ac26b77`

Mudanças principais:

- Separação do backend em `apps/api`.
- Separação do frontend em `apps/web`.
- Organização de ferramentas em `tools/`.
- Organização de documentação em `docs/architecture`, `docs/guides`, `docs/operations`, `docs/reports`, `docs/notes` e `docs/legacy`.
- Preservação de wrappers na raiz, como `run.py` e `server.py`, para compatibilidade.
- Documentação da nova estrutura em `docs/architecture/MONOREPO_STRUCTURE.md`.

Resultado:

- O repositório ficou mais fácil de navegar e manter.
- Código de aplicação, operação, documentação e artefatos históricos passaram a ter fronteiras mais claras.
- A reorganização ajuda a sustentar a evolução futura da LumIA como plataforma, separando aplicação, operação, pesquisa, relatórios e legado.

## Estado Atual do Projeto

Componentes principais:

- `apps/api`: backend FastAPI, rotas, serviços, segurança, RAG, analytics e integração SIGAA.
- `apps/web`: frontend React/Vite com telas de login, dashboard, chat, analytics, admin, backoffice e sync SIGAA.
- `tools/chroma`: scripts de backup, auditoria, limpeza e clusterização de perguntas no ChromaDB.
- `tools/analytics`: demonstrações de similaridade.
- `docs`: documentação técnica, operacional, relatórios, notas e legado.

Fluxo principal atual:

1. O aluno interage pelo frontend.
2. O backend recebe mensagens e aciona o pipeline de chat/RAG.
3. Perguntas são persistidas para analytics.
4. Materiais são buscados por disciplina, usuário ou base compartilhada.
5. Analytics consulta as perguntas armazenadas e agrupa dúvidas por frequência e similaridade.
6. Ferramentas operacionais ajudam a inspecionar, limpar, fazer backup e gerar relatórios.

## Visão de Futuro

A LumIA pode evoluir para:

- Integração com Google Forms para avaliações e diagnósticos automáticos.
- Integração com LMS/LRS/LAP para consolidar rastros de aprendizagem.
- Sistema de recomendação de conteúdo por dificuldade detectada.
- Monitor virtual por disciplina, funcionando como assistente pedagógico contínuo.
- Trilhas adaptativas completas, em que a resposta muda conforme o nível do aluno.
- Comparação de dificuldades entre turmas, períodos ou instituições.

## Leitura Narrativa da Evolução

A evolução do projeto segue uma linha clara:

1. Primeiro, foi necessário conectar o sistema ao ambiente real dos alunos: frontend, backend e SIGAA.
2. Depois, foi preciso transformar materiais acadêmicos em contexto recuperável por IA.
3. Em seguida, o foco passou a ser confiabilidade: responder com base no documento, controlar tokens e estabilizar o pipeline.
4. Com as perguntas sendo registradas, o projeto avançou para analytics e clusterização.
5. Por fim, a reorganização em monorepo preparou o código para crescer como uma plataforma educacional mais ampla.

Assim, a LumIA sai de uma implementação inicial de chatbot com RAG e caminha para um sistema de inteligência educacional: ela responde ao aluno, mas também interpreta o conjunto de dúvidas como evidências de aprendizagem.

## Observações

- Existe uma mudança local não commitada em `token_limits.json`, atualizando `joao.tavares` de `2026-04-15`/`26` para `2026-04-17`/`7`.
- O histórico inicial inclui muitos arquivos de dependência e artefatos gerados. A organização atual reduz esse ruído ao separar melhor código, documentação e ferramentas.
- Alguns documentos antigos apresentam sinais de encoding legado; vale normalizar isso em uma etapa separada se a documentação for usada para entrega formal.

## April 2026

### Integration of RAG Model
- **Date**: April 18, 2026
- **Description**: Integrated a Retrieval-Augmented Generation (RAG) model into the intervention pipeline.
  - **Components**:
    - FAISS for context retrieval.
    - Sentence Transformers for embedding generation.
    - GROQ model leveraged for generating responses.
  - **Pipeline Updates**:
    - Retrieval of relevant context for student questions.
    - Generation of suggestions based on retrieved context.
    - Feedback loop for refining suggestions.
  - **Docker Updates**:
    - Added dependencies for FAISS and Sentence Transformers.