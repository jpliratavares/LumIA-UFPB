import json
import os
import subprocess
import uuid
from pathlib import Path
from typing import Dict, List, Tuple, Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Header, status, UploadFile, File, Form, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend import VectorStore, load_documents
from sigaa_sync_service import sync_service

load_dotenv()

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
TOP_K = int(os.getenv("TOP_K", "3"))
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "500"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama3-8b-8192")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
# aceita tanto ADMIN_PASS quanto ADMIN_PASSWORD para compatibilidade
ADMIN_PASS = os.getenv("ADMIN_PASS") or os.getenv("ADMIN_PASSWORD", "admin")

app = FastAPI(title="LumIA UFPB API", version="0.2.0")

_warmup_done = False

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# caches in-memory (agrupados por usuario)
_stores: Dict[str, Dict[str, VectorStore]] = {}
_store_meta: Dict[str, Dict[str, Dict[str, int]]] = {}
_chats: Dict[str, Dict[str, Dict[str, List[Dict[str, str]]]]] = {}

# arquivo de configuracao de limites de tokens
TOKEN_LIMITS_FILE = Path(__file__).parent / "token_limits.json"
_token_limits_cache: Dict[str, Dict[str, Any]] = {}  # cache em memoria


def _load_token_limits() -> Dict[str, Dict[str, Any]]:
    """Carrega limites de tokens do arquivo JSON"""
    global _token_limits_cache
    if TOKEN_LIMITS_FILE.exists():
        try:
            with open(TOKEN_LIMITS_FILE, 'r', encoding='utf-8') as f:
                _token_limits_cache = json.load(f)
        except Exception as e:
            print(f"[token_limits] Erro ao carregar limites: {e}")
            _token_limits_cache = {}
    else:
        _token_limits_cache = {}
    return _token_limits_cache


def _save_token_limits() -> None:
    """Salva limites de tokens no arquivo JSON"""
    try:
        TOKEN_LIMITS_FILE.write_text(json.dumps(_token_limits_cache, indent=2), encoding='utf-8')
    except Exception as e:
        print(f"[token_limits] Erro ao salvar limites: {e}")


def get_user_daily_limit(user_id: str) -> int:
    """Retorna o limite diario de tokens para um usuario"""
    limits = _load_token_limits()
    default_limit = 100  # limite padrao se nao configurado
    return limits.get(user_id, {}).get("daily_limit", default_limit)


def get_user_usage_today(user_id: str) -> int:
    """Retorna quantas perguntas/tokens o usuario ja usou hoje"""
    from datetime import datetime
    limits = _load_token_limits()
    user_data = limits.get(user_id, {})
    
    # Verificar se a data eh de hoje
    today = datetime.now().strftime("%Y-%m-%d")
    if user_data.get("last_reset_date") != today:
        # Reset counter se for um novo dia
        user_data["last_reset_date"] = today
        user_data["usage_today"] = 0
        limits[user_id] = user_data
        _save_token_limits()
    
    return user_data.get("usage_today", 0)


def increment_user_usage(user_id: str) -> None:
    """Incrementa o contador de uso de tokens do usuario para hoje"""
    from datetime import datetime
    limits = _load_token_limits()
    user_data = limits.get(user_id, {})
    
    # Garantir que tem um limite padrao
    if "daily_limit" not in user_data:
        user_data["daily_limit"] = 100
    
    # Verificar se precisa fazer reset
    today = datetime.now().strftime("%Y-%m-%d")
    if user_data.get("last_reset_date") != today:
        user_data["last_reset_date"] = today
        user_data["usage_today"] = 0
    
    user_data["usage_today"] = user_data.get("usage_today", 0) + 1
    limits[user_id] = user_data
    _save_token_limits()


def set_user_daily_limit(user_id: str, limit: int) -> None:
    """Define o limite diario de tokens para um usuario"""
    limits = _load_token_limits()
    if user_id not in limits:
        limits[user_id] = {}
    limits[user_id]["daily_limit"] = limit
    _save_token_limits()


def check_token_limit(user_id: str) -> Tuple[bool, str]:
    """
    Verifica se o usuario pode enviar uma mensagem.
    Retorna (pode_enviar, mensagem_descriptiva)
    """
    daily_limit = get_user_daily_limit(user_id)
    usage_today = get_user_usage_today(user_id)
    
    if usage_today >= daily_limit:
        remaining_seconds = _seconds_until_midnight()
        return False, f"Limite diario atingido! Voce usou {usage_today}/{daily_limit} perguntas. Tente novamente amanha (em ~{remaining_seconds // 3600}h)."
    
    return True, f"Perguntas: {usage_today + 1}/{daily_limit}"


def _seconds_until_midnight() -> int:
    """Retorna quantidade de segundos ate a proxima meia-noite"""
    from datetime import datetime, date
    now = datetime.now()
    midnight = datetime.combine(date.today(), datetime.min.time()).replace(day=date.today().day + 1)
    if date.today().month == 12 and date.today().day == 31:
        midnight = datetime.combine(date.today().replace(year=date.today().year + 1, month=1, day=1), datetime.min.time())
    else:
        midnight = datetime.combine(date.today().replace(day=date.today().day + 1), datetime.min.time())
    
    delta = midnight - now
    return int(delta.total_seconds())


# Carregar limites ao iniciar
_load_token_limits()


class CreateChatRequest(BaseModel):
    subject: str


class MessageRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    chat_id: str
    subject: str


class Hit(BaseModel):
    text: str
    source: str
    score: float | None = None


class MessageResponse(BaseModel):
    answer: str
    hits: List[Hit]
    log: str | None = None
    model: str = "FAISS"


class UploadRequest(BaseModel):
    subject: str
    filename: str
    content: str


class SigaaLoginRequest(BaseModel):
    user_id: str
    username: str
    password: str
    url: str | None = None
    institution: str | None = None


def _check_admin(user: str, password: str) -> None:
    if not (user == ADMIN_USER and password == ADMIN_PASS):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Credenciais invalidas"
        )


def require_admin(
    authorization: str | None = Header(None),
    x_admin_user: str | None = Header(None),
    x_admin_pass: str | None = Header(None),
) -> bool:
    """
    Valida admin sem disparar popup do navegador.
    Aceita header Authorization: Basic ... ou X-Admin-User/X-Admin-Pass.
    """
    if authorization and authorization.lower().startswith("basic "):
        import base64

        try:
            decoded = base64.b64decode(authorization.split(" ", 1)[1]).decode()
            user, pwd = decoded.split(":", 1)
            _check_admin(user, pwd)
            return True
        except Exception:
            pass
    if x_admin_user and x_admin_pass:
        _check_admin(x_admin_user, x_admin_pass)
        return True
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail="Credenciais invalidas"
    )


def require_user_id(x_user_id: str | None = Header(None)) -> str:
    if not x_user_id:
        raise HTTPException(status_code=400, detail="X-User-Id header required")
    return x_user_id


def format_answer(question: str, hits: List[Dict[str, str]]) -> str:
    if not hits:
        return (
            "Nao encontrei contexto nos materiais desta disciplina. "
            "Por favor, faça uma pergunta relacionada ao conteudo da materia ou adicione novos materiais."
        )
    lines = [f"Pergunta: {question}", "", "Contextos encontrados:"]
    for i, hit in enumerate(hits, start=1):
        lines.append(f"{i}. ({hit['source']}) score {hit['score']:.2f} -> {hit['text']}")
    lines.append("")
    lines.append("Resposta: baseado nos contextos acima.")
    return "\n".join(lines)


def build_groq_prompt(question: str, hits: List[Dict[str, str]], history: List[Dict[str, str]]) -> list:
    context_block = "\n\n".join([f"Fonte: {h['source']}\nTrecho: {h['text']}" for h in hits])
    history_block = "\n".join([f"{m['role']}: {m['content']}" for m in history[-6:]])
    user_content = f"""
Pergunta do usuario: {question}

Contexto recuperado:
{context_block if context_block else 'Nenhum contexto encontrado.'}

Historico recente:
{history_block}

Responda em portugues brasileiro. Seja direto e cordial.
"""
    system_content = (
        "Voce e um assistente academico para a UFPB. "
        "Responda APENAS usando o contexto fornecido dos materiais da disciplina. "
        "Se nao houver contexto suficiente, diga que a pergunta esta fora do escopo da disciplina "
        "e peça uma pergunta relacionada aos materiais."
    )
    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content},
    ]


def answer_with_groq(question: str, hits: List[Dict[str, str]], history: List[Dict[str, str]]) -> Tuple[str, str | None, str]:
    """Retorna (resposta, erro_msg, modelo_usado)"""
    if not hits:
        return "Nao tenho informacoes suficientes sobre o assunto.", None, "FAISS"
    if not GROQ_API_KEY:
        return (
            "Nao tenho informacoes suficientes sobre o assunto.",
            "Groq desabilitado: defina GROQ_API_KEY no .env",
            "FAISS",
        )
    try:
        from groq import Groq

        client = Groq(api_key=GROQ_API_KEY)
        messages = build_groq_prompt(question, hits, history)
        completion = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=messages,
            temperature=0.3,
        )
        text = completion.choices[0].message.content.strip()
        if hits:
            fontes = ", ".join({h["source"] for h in hits})
            text += f"\n\nFontes: {fontes}"
        return text, None, GROQ_MODEL
    except Exception as exc:
        return "Nao tenho informacoes suficientes sobre o assunto.", f"Groq falhou: {exc}.", "FAISS"


def list_subjects(user_id: str) -> List[str]:
    user_dir = DATA_DIR / user_id
    if not user_dir.exists():
        return []
    return sorted([p.name for p in user_dir.iterdir() if p.is_dir()])


def ensure_store(user_id: str, subject: str) -> Tuple[VectorStore, Dict[str, int]]:
    stores = _stores.setdefault(user_id, {})
    metas = _store_meta.setdefault(user_id, {})

    if subject in stores:
        return stores[subject], metas[subject]

    subject_dir = DATA_DIR / user_id / subject
    if not subject_dir.exists() or not subject_dir.is_dir():
        raise HTTPException(status_code=404, detail="Materia nao encontrada")

    # Passar DATA_DIR explicitamente para garantir que os arquivos compartilhados sejam encontrados
    docs = load_documents(subject_dir, subject, include_shared=True, base_dir=DATA_DIR)
    try:
        store = VectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
        store.build(docs)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Falha ao carregar modelo de embeddings: {exc}",
        )
    meta = {"docs": len(docs), "chunks": len(store.chunks)}
    stores[subject] = store
    metas[subject] = meta
    return store, meta


def _preindex_user(user_id: str) -> None:
    try:
        subjects = list_subjects(user_id)
        for subject in subjects:
            try:
                ensure_store(user_id, subject)
            except Exception as exc:
                print(f"[preindex] Falha ao indexar {subject}: {exc}")
    except Exception as exc:
        print(f"[preindex] Falha geral: {exc}")


def _sanitize_name(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in name).strip("_") or "sem_nome"


def _resolve_node_binary() -> str:
    """
    Encontra o binario do NodeJS.
    Ordem: NODE_BIN env, node no PATH, node em C:\\Program Files\\nodejs\\node.exe (WSL/Windows).
    """
    node_env = os.getenv("NODE_BIN")
    if node_env and Path(node_env).exists():
        return node_env
    candidates = [
        "node",
        "/usr/bin/node",
        "/bin/node",
        "/usr/local/bin/node",
        "/mnt/c/Program Files/nodejs/node.exe",
        "C:\\\\Program Files\\\\nodejs\\\\node.exe",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            return candidate
    raise HTTPException(
        status_code=500,
        detail="NodeJS nao encontrado. Instale node no ambiente ou defina NODE_BIN com o caminho do executavel.",
    )


def _to_windows_path(path_str: str) -> str:
    """
    Converte /mnt/c/Users/... para C:\\Users\\... quando usar node.exe do Windows.
    Caso nao esteja em /mnt/<drive>/, retorna o path original.
    """
    if path_str.startswith("/mnt/") and len(path_str) > 6:
        drive = path_str[5]
        rest = path_str[7:]
        return f"{drive.upper()}:\\{rest.replace('/', '\\\\')}"
    return path_str


def run_sigaa_sync(body: SigaaLoginRequest, mode: str = 'sync') -> Dict[str, Any]:
    """
    Executa script Node que usa sigaa-api para baixar materiais por usuario.
    Espera encontrar sigaa_sync.js na raiz do projeto.
    """
    script_path = Path(__file__).parent / "sigaa_sync.js"
    if not script_path.exists():
        raise HTTPException(
            status_code=500,
            detail="Script sigaa_sync.js nao encontrado; instale dependencias Node.",
        )

    try:
        institution = body.institution or "UFPB"
        # Force using Windows Node.js to avoid DNS issues in WSL
        os.environ['NODE_BIN'] = '/mnt/c/Program Files/nodejs/node.exe'
        node_cmd = _resolve_node_binary()
        script_arg = str(script_path)
        data_dir_arg = str(DATA_DIR)
        # Se estiver usando node.exe do Windows a partir do WSL, converte caminhos
        if node_cmd.lower().endswith("node.exe"):
            script_arg = _to_windows_path(script_arg)
            data_dir_arg = _to_windows_path(data_dir_arg)
        print(
            f"[sigaa_sync] node_cmd={node_cmd} script={script_arg} url={body.url} institution={institution} user_id={body.user_id}"
        )
        result = subprocess.run(
            [
                node_cmd,
                script_arg,
                f"--user-id={body.user_id}",
                f"--username={body.username}",
                f"--password={body.password}",
                f"--url={body.url}",
                f"--institution={institution}",
                f"--data-dir={data_dir_arg}",
                f"--mode={mode}",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=300,
        )
        if result.stdout:
            print("[sigaa_sync stdout]", result.stdout.strip())
        if result.stderr:
            print("[sigaa_sync stderr]", result.stderr.strip())
    except subprocess.CalledProcessError as exc:
        message = exc.stderr or exc.stdout or ""
        if "Invalid credentials" in message:
            raise HTTPException(
                status_code=401,
                detail="Credenciais SIGAA invalidas. Verifique usuario/senha/instituicao/URL.",
            )
        raise HTTPException(
            status_code=500,
            detail=f"Falha ao sincronizar SIGAA: {message}",
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=500, detail="Timeout ao sincronizar materiais do SIGAA"
        )
    
    # Extrair informações do stdout
    user_name = "Usuário"
    courses = []
    if result.stdout:
        for line in result.stdout.split('\n'):
            if line.startswith('USER_NAME:'):
                user_name = line.split('USER_NAME:', 1)[1].strip()
            elif line.startswith('COURSES:'):
                courses_str = line.split('COURSES:', 1)[1].strip()
                courses = courses_str.split(',') if courses_str else []
    
    # limpa caches daquele usuario para reindexar
    _stores.pop(body.user_id, None)
    _store_meta.pop(body.user_id, None)
    _chats.pop(body.user_id, None)
    
    return {"user_name": user_name, "courses": courses}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/warmup")
def warmup():
    """Carrega modelo de embeddings e FAISS para reduzir latência na primeira pergunta."""
    global _warmup_done
    if _warmup_done:
        return {"status": "ok", "warmed": True}
    try:
        store = VectorStore(EMBEDDING_MODEL, CHUNK_SIZE, CHUNK_OVERLAP)
        store.build([])
        _warmup_done = True
        return {"status": "ok", "warmed": True}
    except Exception as exc:
        return {"status": "ok", "warmed": False, "error": str(exc)}


@app.post("/preindex")
def preindex(background_tasks: BackgroundTasks, user_id: str = Depends(require_user_id)):
    """Pré-indexa todas as matérias do usuário em background."""
    background_tasks.add_task(_preindex_user, user_id)
    return {"status": "ok", "started": True}


@app.get("/subjects")
def subjects(user_id: str = Depends(require_user_id)):
    return {"subjects": list_subjects(user_id)}


@app.post("/sigaa/login")
def sigaa_login(body: SigaaLoginRequest):
    """
    Faz login no SIGAA e lista matérias para o user_id informado.
    """
    try:
        result = run_sigaa_sync(body, mode='login')
        user_name = result["user_name"]
        courses = result["courses"]
        
        # Inicia sincronização em background após login
        sync_service.start_sync(
            body.user_id, 
            body.username, 
            body.password, 
            body.url or "https://sigaa.ufpb.br", 
            body.institution or "UFPB",
            mode='sync'
        )
        
        return {"status": "ok", "subjects": courses, "user_name": user_name}
    except HTTPException as exc:
        # propaga HTTPException como está
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Erro inesperado no login SIGAA: {exc}"
        )


def find_matching_subject(requested_subject: str, available_subjects: List[str]) -> str | None:
    # Exact match
    if requested_subject in available_subjects:
        return requested_subject
    # Case-insensitive match
    for subj in available_subjects:
        if subj.lower() == requested_subject.lower():
            return subj
    # Match without spaces/special chars
    def normalize(name: str) -> str:
        return "".join(ch for ch in name.lower() if ch.isalnum())
    requested_norm = normalize(requested_subject)
    for subj in available_subjects:
        if normalize(subj) == requested_norm:
            return subj
    return None


@app.post("/chat", response_model=ChatResponse)
def create_chat(body: CreateChatRequest, user_id: str = Depends(require_user_id)):
    subjects = list_subjects(user_id)
    matching_subject = find_matching_subject(body.subject, subjects)
    if not matching_subject:
        raise HTTPException(status_code=404, detail="Materia nao encontrada")
    chat_id = str(uuid.uuid4())
    user_chats = _chats.setdefault(user_id, {})
    user_chats[chat_id] = {"subject": matching_subject, "messages": []}
    return {"chat_id": chat_id, "subject": matching_subject}


@app.post("/chat/{chat_id}/message", response_model=MessageResponse)
def send_message(chat_id: str, body: MessageRequest, user_id: str = Depends(require_user_id)):
    # Verificar se o usuário pode enviar uma mensagem (limite de tokens)
    can_use, limit_message = check_token_limit(user_id)
    if not can_use:
        raise HTTPException(
            status_code=429,  # Too Many Requests
            detail=limit_message
        )
    
    user_chats = _chats.get(user_id, {})
    chat = user_chats.get(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat nao encontrado")
    subject = chat["subject"]
    store, _meta = ensure_store(user_id, subject)

    user_msg = {"role": "user", "content": body.message}
    chat["messages"].append(user_msg)

    hits = store.search(body.message, TOP_K)
    answer, log_msg, model_used = answer_with_groq(body.message, hits, chat["messages"])

    assistant_msg = {"role": "assistant", "content": answer}
    chat["messages"].append(assistant_msg)
    
    # Incrementar uso de tokens/perguntas do usuário
    increment_user_usage(user_id)

    return {"answer": answer, "hits": hits, "log": log_msg, "model": model_used}


@app.post("/admin/material", dependencies=[Depends(require_admin)])
def upload_material(body: UploadRequest, user_id: str = Depends(require_user_id)):
    if not body.subject or not body.filename:
        raise HTTPException(status_code=400, detail="subject e filename sao obrigatorios")

    target_dir = DATA_DIR / user_id / body.subject
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / body.filename
    target_path.write_text(body.content, encoding="utf-8")

    # invalida caches daquela materia para reindexar no proximo uso
    user_stores = _stores.get(user_id, {})
    user_metas = _store_meta.get(user_id, {})
    user_stores.pop(body.subject, None)
    user_metas.pop(body.subject, None)

    return {"status": "ok", "subject": body.subject, "file": str(target_path)}


def _invalidate_all_user_caches(course_name: str) -> None:
    """Invalida o cache de uma matéria para TODOS os usuários após upload compartilhado"""
    print(f"[DEBUG] Invalidando cache para matéria: {course_name}")
    print(f"[DEBUG] Usuários com cache: {list(_stores.keys())}")
    for user_id in list(_stores.keys()):
        user_stores = _stores.get(user_id, {})
        user_metas = _store_meta.get(user_id, {})
        if course_name in user_stores:
            print(f"[DEBUG] Removendo cache do usuário {user_id} para matéria {course_name}")
            user_stores.pop(course_name, None)
            user_metas.pop(course_name, None)
        else:
            print(f"[DEBUG] Usuário {user_id} não tinha cache para {course_name}")


@app.post("/admin/upload-file")
async def upload_file(
    file: UploadFile = File(...),
    course_id: str = Form(...),
    course_name: str = Form(...),
    user_id: str = Depends(require_user_id)
):
    """Upload de arquivo para uma matéria específica - salva em pasta compartilhada"""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Nome do arquivo é obrigatório")

    # Validar extensão do arquivo - APENAS PDF e TXT
    allowed_extensions = {'.pdf', '.txt'}
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in allowed_extensions:
        raise HTTPException(status_code=400, detail=f"Apenas arquivos PDF e TXT são permitidos. Recebido: {file_ext}")

    # Salvar em pasta COMPARTILHADA: data/shared/<course_name>/
    from backend import SHARED_DIR_NAME
    target_dir = DATA_DIR / SHARED_DIR_NAME / course_name
    target_dir.mkdir(parents=True, exist_ok=True)

    # Sanitizar nome do arquivo
    safe_filename = _sanitize_name(Path(file.filename).stem) + file_ext
    target_path = target_dir / safe_filename

    # Salvar arquivo
    try:
        content = await file.read()
        target_path.write_bytes(content)
        print(f"[DEBUG] Arquivo salvo em: {target_path}")
        print(f"[DEBUG] Tamanho: {len(content)} bytes")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao salvar arquivo: {str(e)}")

    # Invalidar caches de TODOS os usuários para essa matéria
    _invalidate_all_user_caches(course_name)

    return {
        "status": "ok",
        "file": {
            "id": str(uuid.uuid4()),
            "nome": safe_filename,
            "tipo": file_ext[1:].upper(),  # Remove o ponto e deixa maiúsculo
            "url": str(target_path),
            "course_id": course_id,
            "course_name": course_name,
            "compartilhado": True
        }
    }


class UrlUploadRequest(BaseModel):
    url: str
    course_id: str
    course_name: str
    filename: str | None = None


@app.post("/admin/upload-url")
async def upload_from_url(
    body: UrlUploadRequest,
    user_id: str = Depends(require_user_id)
):
    """Baixa arquivo/página de uma URL e salva na matéria especificada (compartilhado)"""
    import httpx
    from bs4 import BeautifulSoup
    from backend import SHARED_DIR_NAME
    
    # Validar URL
    try:
        from urllib.parse import urlparse, unquote
        parsed_url = urlparse(body.url)
        if not parsed_url.scheme or not parsed_url.netloc:
            raise ValueError("URL inválida")
    except Exception:
        raise HTTPException(status_code=400, detail="URL inválida")

    # Determinar nome do arquivo
    if body.filename:
        filename = body.filename
    else:
        # Extrair da URL ou usar título da página
        url_path = unquote(parsed_url.path)
        filename = Path(url_path).name or "documento"
    
    # Criar diretório COMPARTILHADO se não existir: data/shared/<course_name>/
    target_dir = DATA_DIR / SHARED_DIR_NAME / body.course_name
    target_dir.mkdir(parents=True, exist_ok=True)

    # Baixar conteúdo
    try:
        async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
            response = await client.get(body.url)
            response.raise_for_status()
            
            content_type = response.headers.get('content-type', '').lower()
            
            # Caso 1: PDF direto
            if 'application/pdf' in content_type or body.url.lower().endswith('.pdf'):
                file_ext = '.pdf'
                safe_filename = _sanitize_name(Path(filename).stem) + file_ext
                target_path = target_dir / safe_filename
                target_path.write_bytes(response.content)
                
            # Caso 2: Arquivo de texto direto
            elif 'text/plain' in content_type or body.url.lower().endswith('.txt'):
                file_ext = '.txt'
                safe_filename = _sanitize_name(Path(filename).stem) + file_ext
                target_path = target_dir / safe_filename
                target_path.write_text(response.text, encoding='utf-8')
                
            # Caso 3: Página HTML - Extrair texto
            elif 'text/html' in content_type or 'html' in body.url.lower():
                soup = BeautifulSoup(response.content, 'html.parser')
                
                # Remover scripts, styles e outros elementos não desejados
                for element in soup(['script', 'style', 'nav', 'footer', 'header', 'aside', 'form']):
                    element.decompose()
                
                # Tentar extrair título da página
                page_title = soup.find('title')
                if page_title and not body.filename:
                    filename = _sanitize_name(page_title.get_text().strip()[:100]) or "documento"
                
                # Extrair texto principal
                # Procurar por elementos comuns de conteúdo
                main_content = soup.find('main') or soup.find('article') or soup.find('div', class_='content') or soup.body
                
                if main_content:
                    text_content = main_content.get_text(separator='\n', strip=True)
                else:
                    text_content = soup.get_text(separator='\n', strip=True)
                
                # Limpar linhas vazias excessivas
                lines = [line.strip() for line in text_content.split('\n') if line.strip()]
                cleaned_text = '\n'.join(lines)
                
                if not cleaned_text or len(cleaned_text) < 100:
                    raise ValueError("Não foi possível extrair conteúdo significativo da página")
                
                # Salvar como TXT
                file_ext = '.txt'
                safe_filename = _sanitize_name(Path(filename).stem) + file_ext
                target_path = target_dir / safe_filename
                target_path.write_text(cleaned_text, encoding='utf-8')
                
            else:
                raise ValueError(f"Tipo de conteúdo não suportado: {content_type}")
            
    except httpx.HTTPError as e:
        raise HTTPException(status_code=400, detail=f"Erro ao baixar da URL: {str(e)}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao processar conteúdo: {str(e)}")

    # Invalidar caches de TODOS os usuários para essa matéria
    _invalidate_all_user_caches(body.course_name)

    return {
        "status": "ok",
        "file": {
            "id": str(uuid.uuid4()),
            "nome": safe_filename,
            "tipo": file_ext[1:].upper(),
            "url": str(target_path),
            "course_id": body.course_id,
            "course_name": body.course_name,
            "compartilhado": True
        }
    }


# Endpoints de sincronização SIGAA
@app.post("/api/sigaa/sync/start")
def start_sigaa_sync(body: SigaaLoginRequest, user_id: str = Depends(require_user_id)):
    """Inicia sincronização de arquivos SIGAA em background"""
    result = sync_service.start_sync(
        user_id, 
        body.username, 
        body.password, 
        body.url or "https://sigaa.ufpb.br", 
        body.institution or "UFPB",
        mode='sync'
    )
    return {"status": result}


@app.get("/api/sigaa/sync/status")
def get_sigaa_sync_status(user_id: str = Depends(require_user_id)):
    """Retorna status da sincronização atual"""
    status = sync_service.get_status(user_id)
    return status


@app.get("/api/sigaa/sync/logs")
def get_sigaa_sync_logs(user_id: str = Depends(require_user_id)):
    """Retorna logs detalhados da sincronização atual"""
    status = sync_service.get_status(user_id)
    return {
        "logs": status.logs,
        "elapsed_time": status.elapsed_time,
        "status": status.status
    }


@app.get("/api/sigaa/courses")
def get_sigaa_courses(user_id: str = Depends(require_user_id)):
    """Retorna lista de cursos com arquivos sincronizados"""
    courses = sync_service.get_all_course_files(user_id)
    return {"courses": courses}


@app.get("/api/sigaa/courses/{course_id}/files")
def get_course_files(course_id: str, user_id: str = Depends(require_user_id)):
    """Retorna arquivos de um curso específico"""
    course_files = sync_service.get_course_files(user_id, course_id)
    if not course_files:
        raise HTTPException(status_code=404, detail="Curso não encontrado")
    return course_files


@app.post("/api/sigaa/download/{course_id}/{file_index}")
def download_sigaa_file(course_id: str, file_index: int, user_id: str = Depends(require_user_id)):
    """Inicia download de um arquivo específico"""
    # Por enquanto, apenas retorna info - implementação completa depois
    course_files = sync_service.get_course_files(user_id, course_id)
    if not course_files or file_index >= len(course_files.files):
        raise HTTPException(status_code=404, detail="Arquivo não encontrado")

    file_info = course_files.files[file_index]
    return {
        "status": "download_initiated",
        "file": file_info,
        "message": "Download será implementado em breve"
    }


# ======================== ENDPOINTS DE ADMIN - GERENCIAMENTO DE LIMITES ========================

class SetTokenLimitRequest(BaseModel):
    daily_limit: int


class UserTokenStats(BaseModel):
    user_id: str
    daily_limit: int
    usage_today: int
    last_reset_date: str | None


@app.get("/api/admin/users/token-limits", dependencies=[Depends(require_admin)])
def list_all_user_limits():
    """Lista todos os usuários e seus limites de tokens - APENAS ADMIN"""
    limits = _load_token_limits()
    
    users_list = []
    for user_id, user_data in limits.items():
        users_list.append({
            "user_id": user_id,
            "daily_limit": user_data.get("daily_limit", 100),
            "usage_today": user_data.get("usage_today", 0),
            "last_reset_date": user_data.get("last_reset_date", None)
        })
    
    return {"users": users_list}


@app.get("/api/admin/users/{user_id}/token-stats", dependencies=[Depends(require_admin)])
def get_user_token_stats(user_id: str):
    """Retorna estatísticas de tokens de um usuário específico - APENAS ADMIN"""
    limits = _load_token_limits()
    user_data = limits.get(user_id, {})
    
    return {
        "user_id": user_id,
        "daily_limit": user_data.get("daily_limit", 100),
        "usage_today": user_data.get("usage_today", 0),
        "last_reset_date": user_data.get("last_reset_date", None)
    }


@app.post("/api/admin/users/{user_id}/token-limit", dependencies=[Depends(require_admin)])
def set_user_token_limit(user_id: str, body: SetTokenLimitRequest):
    """Define o limite diário de tokens para um usuário - APENAS ADMIN"""
    if body.daily_limit <= 0:
        raise HTTPException(status_code=400, detail="Limite deve ser maior que 0")
    
    set_user_daily_limit(user_id, body.daily_limit)
    
    return {
        "status": "ok",
        "user_id": user_id,
        "daily_limit": body.daily_limit,
        "message": f"Limite de {body.daily_limit} perguntas/dia definido para {user_id}"
    }


@app.post("/api/admin/users/{user_id}/reset-usage", dependencies=[Depends(require_admin)])
def reset_user_usage(user_id: str):
    """Reseta o contador de uso diário de um usuário - APENAS ADMIN"""
    from datetime import datetime
    limits = _load_token_limits()
    
    if user_id not in limits:
        limits[user_id] = {}
    
    limits[user_id]["usage_today"] = 0
    limits[user_id]["last_reset_date"] = datetime.now().strftime("%Y-%m-%d")
    _save_token_limits()
    
    return {
        "status": "ok",
        "user_id": user_id,
        "message": f"Contador de uso resetado para {user_id}"
    }


@app.get("/api/user/token-info", )
def get_user_token_info(user_id: str = Depends(require_user_id)):
    """Retorna informação de limites e uso para o usuário atual"""
    daily_limit = get_user_daily_limit(user_id)
    usage_today = get_user_usage_today(user_id)
    can_use, message = check_token_limit(user_id)
    
    return {
        "user_id": user_id,
        "daily_limit": daily_limit,
        "usage_today": usage_today,
        "can_use": can_use,
        "message": message,
        "remaining": max(0, daily_limit - usage_today)
    }


app.mount("/assets", StaticFiles(directory="frontend_novo/dist/assets"), name="assets")

@app.get("/{path:path}")
def serve_spa(path: str):
    return FileResponse("frontend_novo/dist/index.html")


@app.get("/subjects")
def get_subjects(user_id: str = Depends(require_user_id)):
    user_dir = DATA_DIR / user_id
    if not user_dir.exists():
        return []
    subjects = [d.name for d in user_dir.iterdir() if d.is_dir() and not d.name.startswith('_')]
    return subjects
