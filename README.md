# LumIA UFPB - Chatbot Acadêmico Integrado

Sistema completo de chatbot acadêmico para estudantes da UFPB, integrando frontend React/TypeScript com backend FastAPI, sincronização automática com SIGAA e busca vetorial local usando FAISS.

## 🚀 Funcionalidades

- **Login Integrado com SIGAA**: Autenticação que coleta matérias do SIGAA
- **Dashboard Dinâmico**: Interface moderna mostrando matérias carregadas dinamicamente
- **Chatbot Inteligente**: Respostas baseadas em busca vetorial dos materiais acadêmicos
- **Multi-usuário**: Isolamento completo de dados por usuário
- **Frontend Moderno**: React/TypeScript com Vite, Tailwind CSS e shadcn/ui
- **Backend Robusto**: FastAPI com vector stores FAISS para busca semântica
- **Documentos Compartilhados**: Materiais compartilhados entre usuários da mesma disciplina

## 🏗️ Arquitetura

```
frontend_novo/              # React/TypeScript (Vite) - SPA
├── src/
│   ├── pages/
│   │   ├── Login.tsx       # Autenticação SIGAA
│   │   ├── Dashboard.tsx   # Lista de matérias
│   │   ├── Chat.tsx        # Interface de chat
│   │   ├── Admin.tsx       # Upload de materiais
│   │   ├── SIGAASync.tsx   # Status de sincronização
│   │   └── NotFound.tsx
│   └── components/ui/      # Componentes shadcn/ui
├── dist/                   # Build servido pelo backend
└── package.json

server.py                   # FastAPI principal (764 linhas)
├── /sigaa/login           # POST - Autentica no SIGAA
├── /subjects              # GET - Lista matérias do usuário
├── /chat                  # POST - Cria sessão de chat
├── /chat/{id}/message     # POST - Envia mensagem
├── /sync/status/{user_id} # GET - Status da sincronização
└── /admin/material        # POST - Upload de materiais

backend.py                  # Lógica de busca vetorial (145 linhas)
├── load_documents()        # Carrega documentos da matéria
├── VectorStore            # Classe de indexação FAISS
└── Suporte a docs compartilhados (data/shared/)

sigaa_sync_service.py       # Serviço de sincronização (487 linhas)
├── SIGAASyncService       # Gerencia sincronizações por usuário
├── get_status()           # Retorna progresso da sync
└── run_sync()             # Executa sync em thread

data/                       # Dados persistidos
├── {user_id}/             # Dados isolados por usuário
│   ├── {materia}/
│   │   ├── documentos.txt
│   │   └── ...
├── shared/                # Documentos compartilhados
│   └── {materia}/
└── cookies.json           # Sessões SIGAA por usuário

logs/                       # Logs de sincronização
output_puppet/             # Saída de scraping (debug)
```

## 📋 Pré-requisitos

- **Python 3.10+** com venv
- **Node.js 18+** (para build do frontend)
- **Git**

## 🔧 Instalação

### 1. Clone o repositório
```bash
git clone https://github.com/jpliratavares/LumIA-UFPB.git
cd LumIA-UFPB
```

### 2. Backend (Python)

#### WSL/Linux:
```bash
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

#### Windows PowerShell:
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Frontend (React/TypeScript)

```bash
cd frontend_novo
npm install  # ou bun install se usar Bun
npm run build  # Gera dist/ servido pelo backend
cd ..
```

**Nota**: O build do frontend é servido automaticamente por `server.py` na rota raiz.

## ⚙️ Configuração

### Variáveis de Ambiente (.env)

Crie um arquivo `.env` na raiz do projeto:

```bash
# Diretórios
DATA_DIR=data
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2

# Search parameters
TOP_K=3
CHUNK_SIZE=500
CHUNK_OVERLAP=100

# Groq API (opcional - para melhorias futuras)
GROQ_MODEL=llama3-8b-8192
GROQ_API_KEY=your_key_here

# Admin (para upload manual de materiais)
ADMIN_USER=admin
ADMIN_PASS=admin
ADMIN_PASSWORD=admin  # Aceita ambos ADMIN_PASS e ADMIN_PASSWORD

# Streamlit (app.py legado)
ENABLE_BACKEND=0  # 0 = usa FastAPI, 1 = usa Streamlit
```

## 🚀 Como Usar

### Opção 1: FastAPI + Frontend React (Recomendado)

```bash
# Ativar venv
source venv/bin/activate  # Linux
# ou
.\venv\Scripts\Activate.ps1  # Windows

# Rodar o servidor
uvicorn server:app --reload --port 8000
```

Acesse em `http://localhost:8000`

#### Primeiro Login:
1. Digite um **ID único** (ex: 20250104501)
2. Digite seu **login SIGAA**
3. Digite sua **senha do SIGAA**
4. O sistema autenticará e carregará suas matérias

#### Navegação:
- **Dashboard**: Visualiza matérias carregadas
- **Chat**: Seleciona uma matéria e conversa com os materiais
- **Admin**: Upload manual de documentos (requer autenticação)
- **SIGAA Sync**: Visualiza progresso de sincronizações

### Opção 2: Streamlit (Legado)

Se preferir usar a interface Streamlit (menos funcional):

```bash
source venv/bin/activate
ENABLE_BACKEND=1 streamlit run app.py
```

Acesse em `http://localhost:8501`

## 🔐 Segurança

- **Isolamento de dados por usuário**: `data/{user_id}/` - cada usuário só vê seus dados
- **Documentos compartilhados**: `data/shared/{materia}/` - materiais enviados via admin são compartilhados
- **Credenciais SIGAA**: Não são armazenadas no banco, apenas usadas para autenticação
- **Autenticação simples**: Baseada em user_id único + login SIGAA
- **CORS**: Configurado para desenvolvimento (aceita todas as origens)
- **Admin Auth**: Autenticação básica HTTP para upload de documentos

## 🛠️ Desenvolvimento

### Estrutura de Arquivos-Chave

```
.env                    # Configuração local
requirements.txt        # Dependências Python
package.json (raiz)     # Dependências Node (opcional)

server.py              # FastAPI application (principal)
backend.py             # Lógica de busca vetorial
sigaa_sync_service.py  # Serviço de sincronização
app.py                 # Streamlit legado/alternativa

frontend_novo/
├── package.json        # Dependências React
├── vite.config.ts      # Configuração Vite
├── tailwind.config.ts  # Tailwind CSS
└── src/
    └── pages/          # Páginas React
```

### Fluxo de Dados

1. **Autenticação**: 
   - Frontend envia credenciais SIGAA → Backend valida → Sigaa scraping
   
2. **Sincronização**:
   - Backend chama `sigaa_sync_service.py` em thread separada
   - Arquivos baixados salvos em `data/{user_id}/{materia}/`
   - Status atualizado para frontend em tempo real

3. **Chat**:
   - Frontend envia pergunta + matéria
   - Backend carrega documentos com `backend.py`
   - FAISS busca trechos semanticamente similares
   - Resposta gerada com base nos trechos encontrados

### Frontend Development

```bash
cd frontend_novo

# Desenvolvimento com hot-reload
npm run dev

# Build para produção
npm run build

# Preview do build
npm run preview
```

### Backend Development

```bash
# Rodar com reload automático
uvicorn server:app --reload --port 8000

# Testar importações
python -c "from server import app; print('OK')"
python -c "from backend import VectorStore; print('OK')"
python -c "from sigaa_sync_service import SIGAASyncService; print('OK')"
```

### Adicionar Nova Dependência Python
```bash
source venv/bin/activate
pip install nova-lib
pip freeze > requirements.txt
```

## 📊 API Endpoints

### Frontend (estático)
- `GET /` - Retorna index.html (SPA React)

### Autenticação & SIGAA
- `POST /sigaa/login` - Login no SIGAA
  ```json
  Body: {"user_id": "20250104501", "username": "seu.usuario", "password": "senha"}
  Response: {"user_id": "...", "subjects": [{"id": "...", "name": "CALCULO_I"}]}
  ```

### Matérias
- `GET /subjects` - Lista matérias do usuário (header: `X-User-Id`)
  ```json
  Response: [{"id": "CALCULO_I", "name": "Calculo I", "last_sync": 1234567890}]
  ```

### Chat
- `POST /chat` - Cria sessão de chat
  ```json
  Body: {"user_id": "...", "subject": "CALCULO_I"}
  Response: {"chat_id": "uuid-123", "subject": "CALCULO_I"}
  ```

- `POST /chat/{chat_id}/message` - Envia mensagem
  ```json
  Body: {"message": "Qual é a derivada de x²?"}
  Response: {"answer": "A derivada de x² é 2x...", "sources": ["arquivo1.txt", "arquivo2.txt"]}
  ```

### Sincronização
- `GET /sync/status/{user_id}` - Status da sincronização
  ```json
  Response: {
    "status": "running",
    "progress": 0.45,
    "current_course": "CALCULO_I",
    "processed_courses": 2,
    "total_courses": 5
  }
  ```

### Admin
- `POST /admin/material` - Upload manual (Basic Auth)
  ```
  Headers: Authorization: Basic YWRtaW46YWRtaW4=
  Form-data: subject=CALCULO_I, file=documento.txt
  Response: {"status": "uploaded", "path": "data/shared/CALCULO_I/documento.txt"}
  ```

## 🔍 Como Funciona Internamente

### 1. Autenticação SIGAA
- Credenciais enviadas ao servidor
- Server executa scraping do SIGAA (browser automation ou API)
- Matérias extraídas e retornadas ao frontend
- Usuário armazenado em `data/{user_id}/cookies.json`

### 2. Sincronização de Materiais
- `SIGAASyncService` gerencia sincronizações em thread pool
- Cada sincronização:
  - Download de arquivos/documentos do SIGAA
  - Armazenamento em `data/{user_id}/{materia}/`
  - Status atualizado em tempo real (usado por SIGAASync.tsx)
  - Índices FAISS criados por matéria

### 3. Busca Vetorial (Chat)
- `backend.py` carrega documentos da matéria
- Texto dividido em chunks (500 caracteres, 100 de overlap)
- Cada chunk convertido em embedding (sentence-transformers)
- Query do usuário também convertida em embedding
- FAISS busca por trechos mais similares (TOP_K=3)
- Trechos retornados ao frontend como contexto

### 4. Geração de Resposta
- Trechos relevantes formatados como contexto
- Pergunta + contexto enviados ao modelo (Groq ou local)
- Resposta gerada com base no contexto encontrado

## 📁 Estrutura de Pastas Explicada

```
data/
├── {user_id}/              # Dados isolados por usuário
│   ├── cookies.json        # Sessão SIGAA
│   └── {materia}/          # Pasta por disciplina
│       ├── arquivo1.txt    # Materiais sincronizados
│       └── arquivo2.md
├── shared/                 # Documentos compartilhados
│   └── {materia}/          # Uploads feitos por admin
│       └── documento_compartilhado.txt

frontend_novo/
├── src/pages/
│   ├── Login.tsx           # Tela de login + SIGAA
│   ├── Dashboard.tsx       # Lista de matérias
│   ├── Chat.tsx            # Interface de chat
│   ├── Admin.tsx           # Upload de arquivos
│   └── SIGAASync.tsx       # Monitor de sincronização
├── dist/                   # Build estático (gerado por npm run build)
└── public/

logs/                       # Logs de sistema
output_puppet/             # Saída de debug (se houver)

.env                       # Configuração local (não commitado)
requirements.txt           # Dependências Python
chat-log.md, mindlog.md   # Documentação de desenvolvimento
TODO.md, TODO_SIGAA_FIXES.md  # Tarefas pendentes
```

## 🤝 Contribuição

1. Fork o projeto
2. Crie uma branch (`git checkout -b feature/nova-feature`)
3. Commit suas mudanças (`git commit -am 'Adiciona nova feature'`)
4. Push (`git push origin feature/nova-feature`)
5. Abra um Pull Request

### Checklist antes de fazer PR:
- [ ] Frontend build gerado (`npm run build` em `frontend_novo/`)
- [ ] Código Python formatado
- [ ] Dependencies atualizadas em `requirements.txt`
- [ ] Funcionalidade testada em ambos os navegadores (Chrome/Firefox)

## 📝 Licença

Este projeto é parte do LumIA UFPB - Todos os direitos reservados.

Desenvolvido como projeto acadêmico na Universidade Federal da Paraíba (UFPB).

## 👥 Equipe

- **Desenvolvimento Principal**: [jpliratavares](https://github.com/jpliratavares)
- **Instituição**: Universidade Federal da Paraíba (UFPB)
- **Status**: Em desenvolvimento ativo

## 🐛 Troubleshooting

### Frontend não carrega em `http://localhost:8000`
- Verifique se o build foi feito: `cd frontend_novo && npm run build`
- Reinicie o servidor FastAPI
- Limpe o cache do navegador (Ctrl+Shift+Delete)

### Erro ao fazer login SIGAA
- Verifique se as credenciais estão corretas
- Confira a disponibilidade do SIGAA (está up?)
- Veja logs em `logs/`

### Chat retorna "Nenhum documento encontrado"
- Certifique-se que documentos foram sincronizados (Dashboard mostra matéria?)
- Adicione arquivos `.txt` ou `.md` manualmente em `data/{user_id}/{materia}/`
- Ou use Admin → Upload para compartilhar um documento

### VectorStore erro ao inicializar
- Delete a pasta `data/` e tente novamente (perderá dados sincronizados)
- Ou rode: `python -c "from backend import VectorStore; VectorStore('data/test')"`

## 📚 Documentação Adicional

- [Documentação.md](Documentação.md) - Especificações técnicas
- [TODO.md](TODO.md) - Tarefas em andamento
- [TODO_SIGAA_FIXES.md](TODO_SIGAA_FIXES.md) - Fixes necessários no SIGAA Sync
- [SIGAA_BROWSER_SYNC_README.md](SIGAA_BROWSER_SYNC_README.md) - Detalhes do browser sync
