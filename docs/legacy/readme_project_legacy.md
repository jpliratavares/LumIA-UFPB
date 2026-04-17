# LumIA-UFPB

**Sistema de IA Educacional para Suporte ao Ensino Superior**

Versão: 1.0  
Data: Dezembro 2025  
Autor: João Pedro Lira Tavares  
Repositório: [github.com/jpliratavares/LumIA-UFPB](https://github.com/jpliratavares/LumIA-UFPB)

## Visão Geral do Projeto

Este projeto implementa um sistema Retrieval-Augmented Generation (RAG) integrado ao SIGAA da UFPB, projetado para auxiliar estudantes e professores no processo de aprendizagem. O sistema indexa materiais didáticos específicos de cada disciplina em um vector store FAISS, responde dúvidas dos alunos com alta precisão semântica baseada nos materiais do professor, e sincroniza automaticamente arquivos do SIGAA.

## Problemática Alvo

Em contextos universitários brasileiros, especialmente na UFPB, os estudantes enfrentam:

- Dificuldade em acessar materiais didáticos organizados por disciplina
- Falta de suporte imediato para dúvidas sobre conteúdo específico
- Materiais dispersos no SIGAA sem busca eficiente
- Professores sobrecarregados com dúvidas repetitivas
- Alucinações semânticas em LLMs genéricos devido a corpora não-filtrados por disciplina

## Arquitetura do Sistema

```
[Materiais SIGAA] → [Sincronização Automática] → [FAISS Vector Store] ↔ [LLM RAG Pipeline]
                                                                ↓
[Chat Interface] ← [FastAPI Backend] ← [React Frontend]
```

### Componentes Principais

| Componente | Tecnologia | Função |
|------------|------------|---------|
| **Sincronização SIGAA** | Node.js + sigaa-api | Baixa materiais automaticamente do SIGAA |
| **Indexador FAISS** | Python + Sentence Transformers | Indexa documentos por disciplina/usuário |
| **Chatbot Estudantil** | Groq API + RAG | Responde dúvidas baseadas nos materiais |
| **Backend API** | FastAPI + Python | Gerencia usuários, chat e sincronização |
| **Frontend** | React + TypeScript | Interface de chat e administração |
| **Vector Store** | FAISS | Busca semântica local e eficiente |
## Fluxo Técnico Detalhado

### Sincronização SIGAA (Setup Inicial)
```
1. Usuário faz login via interface web
2. Sistema acessa SIGAA via API/fallback browser automation
3. Baixa materiais de todas as disciplinas ativas
4. Organiza arquivos por usuário/disciplina (data/{user_id}/{disciplina}/)
5. Indexa documentos automaticamente no FAISS
```

### Atendimento de Dúvida (Runtime)
```
Aluno: "Como calcular a integral definida?"
↓
1. Query processada → Embedding via Sentence Transformers
2. FAISS similarity search (top-k=5 chunks relevantes)
3. Recuperação contextual + metadados (disciplina, arquivo origem)
4. Prompt RAG enviado para Groq API
5. Resposta gerada + fontes citadas na interface
```

### Estrutura de Dados
```
data/
├── {user_id}/
│   ├── {disciplina}/
│   │   ├── arquivo1.pdf
│   │   ├── arquivo2.docx
│   │   └── ...
│   └── faiss_index/  # Índice FAISS específico do usuário
```

## Especificações Técnicas

### Stack Tecnológico
- **Backend**: Python 3.11, FastAPI, Uvicorn
- **Frontend**: React 18 + TypeScript, Vite
- **Vector Store**: FAISS (CPU local)
- **LLM**: Groq API (Llama 3.1 70B)
- **Embeddings**: sentence-transformers (paraphrase-multilingual-MiniLM-L6-v2)
- **SIGAA Integration**: Node.js + sigaa-api + Puppeteer (fallback)
- **Database**: Sistema de arquivos (JSON para metadados)

### Requisitos de Hardware
- **Desenvolvimento**: CPU quad-core + 8GB RAM
- **Produção**: CPU 8-core + 16GB RAM (suporta ~50 usuários simultâneos)
- **Armazenamento**: ~100MB por usuário (documentos + índices FAISS)

## Funcionalidades Implementadas

### ✅ Core Features
- **Chat RAG**: Respostas baseadas em materiais específicos do usuário
- **Sincronização SIGAA**: Download automático de materiais das disciplinas
- **Indexação FAISS**: Busca semântica eficiente em documentos
- **Interface Web**: Chat responsivo com histórico de conversas
- **Admin Panel**: Upload manual de materiais adicionais
- **Multi-usuário**: Isolamento completo de dados por usuário

### 🚧 Funcionalidades Planejadas
- Dashboard analítico para professores
- Clustering de dúvidas frequentes
- Sugestões automáticas de conteúdo
- Integração com Moodle/Blackboard
- Fine-tuning do LLM por disciplina

## Instalação e Deploy

### Pré-requisitos
- Python 3.11+
- Node.js 18+
- Git

### Instalação Rápida

```bash
# 1. Clone o repositório
git clone https://github.com/jpliratavares/LumIA-UFPB.git
cd LumIA-UFPB

# 2. Instalar dependências Python
pip install -r requirements.txt

# 3. Instalar dependências Node.js (para SIGAA sync)
npm install

# 4. Instalar dependências do frontend
cd frontend_novo && npm install

# 5. Configurar variáveis de ambiente
# Editar .env com suas chaves API (Groq, etc.)
```

### Executar o Sistema

```bash
# Terminal 1: Backend FastAPI
python server.py

# Terminal 2: Frontend React
cd frontend_novo && npm run dev

# Terminal 3: SIGAA Sync (opcional, para desenvolvimento)
node sigaa_sync.js --help
```

**URLs de Acesso:**
- Frontend: http://localhost:5173
- Backend API: http://localhost:8000
- Documentação API: http://localhost:8000/docs
## Roadmap Futuro

### Próximas Implementações (Q1 2026)
- [ ] **Dashboard Analítico**: Métricas de uso e padrões de dúvidas
- [ ] **Sistema de Feedback**: Avaliação de qualidade das respostas
- [ ] **Notificações**: Alertas para materiais novos no SIGAA
- [ ] **Export de Conversas**: Backup e análise offline

### Melhorias Técnicas
- [ ] **Cache Inteligente**: Reduzir latência de respostas
- [ ] **Processamento em Lote**: Indexação mais eficiente
- [ ] **API REST Completa**: Integração com outros sistemas
- [ ] **Containerização**: Docker para deploy simplificado

### Expansão
- [ ] **Multi-instituição**: Suporte a outras universidades brasileiras
- [ ] **Integração LTI**: Moodle, Google Classroom, etc.
- [ ] **Mobile App**: React Native para acesso móvel
- [ ] **Offline Mode**: Funcionamento sem internet

## Estado Atual do Desenvolvimento

### ✅ Implementado e Funcional
- Sincronização automática com SIGAA
- Indexação FAISS por usuário/disciplina
- Chat RAG com Groq API
- Interface web responsiva
- Sistema de autenticação básico
- Upload manual de materiais

### 🧪 Em Testes
- Busca semântica em português
- Processamento de PDFs e documentos
- Gerenciamento de múltiplos usuários

### 📋 Conhecidos Issues
- Performance com documentos muito grandes
- Timeout em sincronizações longas
- Limitações da API do SIGAA

## Licença e Contato

**Licença**: MIT  
**Autor**: João Pedro Lira Tavares  
**Email**: [contato@jpliratavares.dev](mailto:contato@jpliratavares.dev)  
**Repositório**: [github.com/jpliratavares/LumIA-UFPB](https://github.com/jpliratavares/LumIA-UFPB)  
**LinkedIn**: [linkedin.com/in/jpliratavares](https://linkedin.com/in/jpliratavares)

---

*Projeto desenvolvido como trabalho de conclusão de curso em Ciência da Computação - UFPB*