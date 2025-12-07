# LumIA UFPB - Chatbot Acadêmico Integrado

Sistema completo de chatbot acadêmico para estudantes da UFPB, integrando frontend React/TypeScript com backend FastAPI, sincronização automática com SIGAA e busca vetorial local usando FAISS.

## 🚀 Funcionalidades

- **Login Integrado com SIGAA**: Autenticação automática que sincroniza matérias e materiais do SIGAA
- **Dashboard Dinâmico**: Interface moderna mostrando matérias carregadas dinamicamente
- **Chatbot Inteligente**: Respostas baseadas em busca vetorial dos materiais acadêmicos
- **Multi-usuário**: Isolamento completo de dados por usuário
- **Frontend Moderno**: React/TypeScript com Tailwind CSS e shadcn/ui
- **Backend Robusto**: FastAPI com vector stores FAISS e integração SIGAA

## 🏗️ Arquitetura

```
frontend_novo/     # React/TypeScript (Vite)
├── src/
│   ├── pages/
│   │   ├── Login.tsx      # Login com sync SIGAA
│   │   ├── Dashboard.tsx  # Dashboard dinâmico
│   │   └── Chat.tsx       # Interface de chat
│   └── components/ui/     # Componentes shadcn/ui
├── dist/                  # Build estático servido pelo backend

server.py          # FastAPI backend
├── /sigaa/login   # POST - Sync SIGAA e retorna matérias
├── /subjects      # GET - Lista matérias do usuário
├── /chat          # POST - Cria chat para matéria
├── /chat/{id}/message # POST - Envia mensagem
└── /admin/material # POST - Upload de materiais (admin)

data/             # Dados sincronizados por usuário
├── {user_id}/
│   ├── {materia}/
│   │   ├── arquivos...
│   │   └── noticias...
```

## 📋 Pré-requisitos

- **Python 3.10+** com venv
- **Node.js 18+** (Windows - usado pelo backend)
- **Git**

## 🔧 Instalação

### 1. Clone o repositório
```bash
git clone https://github.com/jpliratavares/LumIA-UFPB.git
cd LumIA-UFPB
```

### 2. Backend (Python)
```bash
# No WSL/Linux
python3 -m venv venv
source venv/bin/activate

# No Windows PowerShell
# python -m venv venv
# .\venv\Scripts\Activate.ps1

pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Frontend (já buildado)
O frontend já está buildado em `frontend_novo/dist/` e é servido automaticamente pelo backend.

## ⚙️ Configuração

### Variáveis de Ambiente (.env)
```bash
# Dados
DATA_DIR=data
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
TOP_K=3
CHUNK_SIZE=500
CHUNK_OVERLAP=100

# Groq API (opcional para melhorias futuras)
GROQ_MODEL=llama3-8b-8192
GROQ_API_KEY=your_key_here

# Admin (para upload manual)
ADMIN_USER=admin
ADMIN_PASS=admin
```

## 🚀 Como Usar

### 1. Executar o Sistema Integrado
```bash
# No WSL/Linux
source venv/bin/activate
uvicorn server:app --reload --port 8000

# No Windows (se configurado)
# uvicorn server:app --reload --port 8000
```

### 2. Acessar a Aplicação
Abra `http://localhost:8000` no navegador.

### 3. Primeiro Login
- **ID do Usuário**: Seu ID único (ex: 20250104501)
- **Nome de Usuário**: Seu login do SIGAA
- **Senha**: Sua senha do SIGAA

O sistema fará login no SIGAA, sincronizará suas matérias e materiais automaticamente!

### 4. Navegar
- **Dashboard**: Veja suas matérias carregadas
- **Chat**: Selecione uma matéria e converse com seus materiais

## 🔐 Segurança

- Dados isolados por usuário em `data/{user_id}/`
- Credenciais SIGAA não são armazenadas (apenas usadas para sync)
- Autenticação baseada em user_id único
- CORS configurado para desenvolvimento local

## 🛠️ Desenvolvimento

### Frontend
```bash
cd frontend_novo
npm install
npm run dev  # Desenvolvimento
npm run build  # Build para produção
```

### Backend
- Modifique `server.py` para novos endpoints
- Adicione lógica em `backend.py` para processamento de chat
- Teste com `python -c "import server; print('OK')"`

### SIGAA Sync
- Script `sigaa_sync.js` usa `sigaa-api` para scraping
- Executado automaticamente no login via backend
- Dados salvos em `data/{user_id}/{materia}/`

## 📊 API Endpoints

### Público
- `GET /subjects` - Lista matérias (requer `X-User-Id`)
- `POST /sigaa/login` - Sync SIGAA e retorna matérias
- `POST /chat` - Cria chat para matéria
- `POST /chat/{id}/message` - Envia mensagem

### Admin
- `POST /admin/material` - Upload manual (Basic Auth)

## 🔍 Como Funciona

1. **Login**: Frontend coleta credenciais → Backend chama `sigaa_sync.js` → Dados salvos em `data/`
2. **Materiais**: Arquivos `.txt`/`.md` indexados com FAISS por matéria
3. **Chat**: Busca vetorial retorna trechos relevantes → Resposta contextual

## 🤝 Contribuição

1. Fork o projeto
2. Crie uma branch (`git checkout -b feature/nova-feature`)
3. Commit suas mudanças (`git commit -am 'Adiciona nova feature'`)
4. Push (`git push origin feature/nova-feature`)
5. Abra um Pull Request

## 📝 Licença

Este projeto é parte do LumIA UFPB - Todos os direitos reservados.

## 👥 Equipe

- **Desenvolvimento**: [jpliratavares](https://github.com/jpliratavares)
- **Instituição**: Universidade Federal da Paraíba (UFPB)
