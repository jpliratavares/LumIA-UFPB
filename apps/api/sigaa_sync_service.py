import asyncio
import json
import os
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel
from app.config import DATA_DIR

_INVISIBLE_CHARS = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)


def _clean_arg(value: str | None) -> str:
    return (value or "").translate(_INVISIBLE_CHARS).strip()


import unicodedata

def normalize_course_name(course_name: str) -> str:
    """Normalize course name by replacing underscores with spaces and removing accents."""
    course_name = course_name.replace("_", " ")
    course_name = unicodedata.normalize("NFKD", course_name).encode("ASCII", "ignore").decode("utf-8")
    return course_name


class SyncStatus(BaseModel):
    status: str  # 'idle', 'running', 'completed', 'error'
    progress: float  # 0.0 to 1.0
    current_course: str = ""
    total_courses: int = 0
    processed_courses: int = 0
    found_files: int = 0
    message: str = ""
    error: str = ""
    logs: List[str] = []  # Logs em tempo real
    start_time: float = 0.0
    elapsed_time: float = 0.0
    synced_course_titles: List[str] = []


class FileInfo(BaseModel):
    name: str
    url: str
    course_id: str
    course_name: str
    file_type: str = "unknown"  # pdf, doc, etc.


class CourseFiles(BaseModel):
    course_id: str
    course_name: str
    files: List[FileInfo]
    last_sync: float


class SIGAASyncService:
    def __init__(self):
        self.executor = ThreadPoolExecutor(max_workers=4)
        self.status: Dict[str, SyncStatus] = {}  # user_id -> status
        self.course_files: Dict[str, Dict[str, CourseFiles]] = {}  # user_id -> course_id -> files
        self.active_sessions: Dict[str, dict] = {}  # user_id -> session info

    def get_status(self, user_id: str) -> SyncStatus:
        """Retorna status da sincronização para um usuário"""
        if user_id not in self.status:
            return SyncStatus(status="idle", progress=0.0)

        status = self.status[user_id]

        # Atualiza tempo decorrido se estiver rodando
        if status.status == "running" and status.start_time > 0:
            import time
            status.elapsed_time = time.time() - status.start_time

        return status

    def get_course_files(self, user_id: str, course_id: str) -> Optional[CourseFiles]:
        """Retorna arquivos de um curso específico"""
        user_files = self.course_files.get(user_id, {})

        # Se não há dados no cache, tentar ler do sistema de arquivos
        if not user_files:
            user_files = self._load_course_files_from_filesystem(user_id)
            # Atualizar o cache com os dados do filesystem
            if user_files:
                self.course_files[user_id] = user_files

        return user_files.get(course_id)

    def get_all_course_files(self, user_id: str) -> List[CourseFiles]:
        """Retorna todos os cursos com arquivos para um usuário"""
        user_files = self.course_files.get(user_id, {})

        # Se não há dados no cache, tentar ler do sistema de arquivos
        if not user_files:
            user_files = self._load_course_files_from_filesystem(user_id)
            # Atualizar o cache com os dados do filesystem
            if user_files:
                self.course_files[user_id] = user_files

        return list(user_files.values())

    def _load_course_files_from_filesystem(self, user_id: str) -> Dict[str, CourseFiles]:
        """Carrega arquivos de cursos do sistema de arquivos quando não há no cache"""
        user_files = {}
        data_dir = Path(DATA_DIR) / user_id

        if not data_dir.exists():
            return user_files

        # Mapear nomes de diretórios para IDs de curso (aproximado)
        course_name_to_id = {
            "CALCULO_I": "364479",
            "FUNDAMENTOS_ANTROPOFILOS_FICOS_DA_EDUCA_O": "362516",
            "INTRODUCAO_AO_COMPUTADOR": "364283",
            "INTRODUCAO_A_PROGRAMACAO": "364282",
            "MATEM_TICA_DISCRETA": "364481",
            "METODOLOGIA_CIENTIFICA": "364288"
        }

        try:
            for course_dir in data_dir.iterdir():
                if course_dir.is_dir() and not course_dir.name.startswith('_'):
                    course_name = course_dir.name
                    # Substituir underscores e normalizar caracteres para exibição
                    course_name_display = normalize_course_name(course_name)
                    course_id = course_name_to_id.get(course_name, course_name_display)  # fallback para o nome se não encontrar

                    # Atualizar o nome exibido
                    course_name = course_name_display

                    files = []
                    for file_path in course_dir.glob('*'):
                        if file_path.is_file() and not file_path.name.startswith('_'):
                            files.append(FileInfo(
                                name=file_path.name,
                                url=str(file_path),  # caminho local como URL
                                course_id=course_id,
                                course_name=course_name.replace('_', ' '),
                                file_type=self._guess_file_type(file_path.name)
                            ))

                    if files:  # só adicionar se houver arquivos
                        user_files[course_id] = CourseFiles(
                            course_id=course_id,
                            course_name=course_name.replace('_', ' '),
                            files=files,
                            last_sync=os.path.getmtime(course_dir)
                        )

        except Exception as e:
            print(f"Erro ao carregar arquivos do filesystem para {user_id}: {e}")

        return user_files

    def start_sync(self, user_id: str, username: str, password: str, url: str = "https://sigaa.ufpb.br", institution: str = "UFPB", mode: str = 'sync') -> str:
        """Inicia sincronização em background"""
        user_id = _clean_arg(user_id)
        username = _clean_arg(username)
        url = _clean_arg(url) or "https://sigaa.ufpb.br"
        institution = (_clean_arg(institution) or "UFPB").upper()
        mode = _clean_arg(mode) or "sync"
        if user_id in self.status and self.status[user_id].status == "running":
            return "already_running"

        import time

        # Inicializa status
        self.status[user_id] = SyncStatus(
            status="running",
            progress=0.0,
            message="Iniciando sincronização...",
            logs=["🚀 Iniciando sincronização SIGAA"],
            start_time=time.time(),
            elapsed_time=0.0
        )

        # Executa em background
        self.executor.submit(self._sync_worker, user_id, username, password, url, institution, mode)

        return "started"

    def _sync_worker(self, user_id: str, username: str, password: str, url: str = "https://sigaa.ufpb.br", institution: str = "UFPB", mode: str = 'sync'):
        """Worker que executa a sincronização em background"""
        import threading
        import queue
        import time
        import logging

        # Configura logging apenas para console (sem criar arquivos)
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[logging.StreamHandler()]
        )

        logger = logging.getLogger(f'sigaa_sync_{user_id}')
        logger.info(f"=== Iniciando sincronização SIGAA para {user_id} ===")

        try:
            import os
            import subprocess

            from app.services.subject_service import get_user_portal_type

            portal_type = get_user_portal_type(user_id)

            # Caminho para o script de sincronização
            script_path = Path(__file__).parent / "sigaa_sync.js"
            data_dir = os.getenv("DATA_DIR", "data")
            node_cmd = os.getenv("NODE_BIN", "node")

            # Executa o script Node.js com credenciais via env para nao expor em ps.
            env = dict(os.environ)
            env["SIGAA_USERNAME"] = username
            env["SIGAA_PASSWORD"] = password

            cmd = [
                node_cmd, str(script_path),
                f"--user-id={user_id}",
                f"--username={username}",
                f"--url={url}",
                f"--institution={institution}",
                f"--data-dir={data_dir}",
                f"--mode={mode}",
                f"--portal-type={portal_type}",
            ]

            # Fila para comunicação entre threads
            output_queue = queue.Queue()

            def read_output(process, queue, logger):
                """Thread para ler output em tempo real"""
                try:
                    while True:
                        # Lê stdout se disponível
                        if process.poll() is None:  # Processo ainda rodando
                            output = process.stdout.readline()
                            if output:
                                queue.put(('stdout', output.strip()))

                        # Lê stderr se disponível
                        try:
                            error_output = process.stderr.readline()
                            if error_output:
                                queue.put(('stderr', error_output.strip()))
                        except:
                            pass

                        # Verifica se processo terminou
                        if process.poll() is not None:
                            # Lê qualquer output restante
                            remaining_stdout = process.stdout.read()
                            if remaining_stdout:
                                for line in remaining_stdout.splitlines():
                                    if line.strip():
                                        queue.put(('stdout', line.strip()))

                            remaining_stderr = process.stderr.read()
                            if remaining_stderr:
                                for line in remaining_stderr.splitlines():
                                    if line.strip():
                                        queue.put(('stderr', line.strip()))
                            break

                        # Pequena pausa para não consumir CPU
                        time.sleep(0.01)

                except Exception as e:
                    queue.put(('error', f"Erro lendo output: {e}"))
                finally:
                    queue.put(('done', None))

            # Executa e captura output
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=str(Path(__file__).parent),
                env=env
            )

            print(f"[SIGAA DEBUG] Subprocess iniciado - PID: {process.pid}")
            logger.info(f"Subprocess iniciado - PID: {process.pid}")

            # Inicia thread para leitura
            reader_thread = threading.Thread(target=read_output, args=(process, output_queue, logger))
            reader_thread.daemon = True
            reader_thread.start()

            print("[SIGAA DEBUG] Thread de leitura iniciada")
            logger.info("Thread de leitura iniciada")

            # Processa output em tempo real
            start_time = time.time()
            timeout = 300  # 5 minutos timeout
            message_count = 0

            while reader_thread.is_alive() or not output_queue.empty():
                try:
                    # Timeout de 1 segundo para não bloquear
                    msg_type, content = output_queue.get(timeout=1.0)
                    message_count += 1

                    if msg_type == 'stdout':
                        # Processa logs do sigaa_sync.js
                        self._process_log_line(user_id, content)
                        print(f"[SIGAA] {content}")
                        logger.info(f"STDOUT: {content}")

                    elif msg_type == 'stderr':
                        # Processa erros do stderr
                        print(f"[SIGAA ERROR] {content}")
                        logger.error(f"STDERR: {content}")
                        # Também tenta processar como log normal
                        self._process_log_line(user_id, content)

                    elif msg_type == 'error':
                        print(f"[SIGAA ERROR] {content}")
                        logger.error(f"READ_ERROR: {content}")
                        break

                    elif msg_type == 'done':
                        print(f"[SIGAA DEBUG] Processamento concluído - {message_count} mensagens processadas")
                        logger.info(f"Processamento concluído - {message_count} mensagens processadas")
                        break

                except queue.Empty:
                    # Verifica se processo ainda está rodando
                    elapsed = time.time() - start_time
                    if elapsed > timeout:
                        print(f"[SIGAA] Timeout após {elapsed:.1f}s")
                        process.terminate()
                        self.status[user_id].status = "error"
                        self.status[user_id].error = f"Timeout após {elapsed:.1f} segundos"
                        break

                    # Log de progresso a cada 5 segundos
                    if int(elapsed) % 5 == 0 and elapsed > 0:
                        print(f"[SIGAA DEBUG] Aguardando output... ({elapsed:.1f}s)")
                        logger.info(f"Aguardando output... ({elapsed:.1f}s)")
                    time.sleep(0.1)

            # Aguarda thread terminar
            reader_thread.join(timeout=5)

            # Lê stderr se houver
            try:
                stderr = process.stderr.read()
                if stderr:
                    print(f"[SIGAA ERROR] {stderr}")
                    self._process_error(user_id, stderr)
            except:
                pass

            # Verifica resultado final
            if process.returncode == 0:
                self.status[user_id].status = "completed"
                self.status[user_id].progress = 1.0
                self.status[user_id].message = "Sincronização concluída!"
                self._persist_enrolled_subjects(user_id)
                print("[SIGAA] Sincronização concluída com sucesso")
                logger.info("Sincronização concluída com sucesso")
            elif process.returncode is not None:
                self.status[user_id].status = "error"
                self.status[user_id].error = f"Processo falhou com código {process.returncode}"
                print(f"[SIGAA] Processo falhou com código {process.returncode}")
                logger.error(f"Processo falhou com código {process.returncode}")
            else:
                # Processo foi terminado por timeout
                self.status[user_id].status = "error"
                self.status[user_id].error = "Processo interrompido por timeout"
                print("[SIGAA] Processo interrompido por timeout")
                logger.error("Processo interrompido por timeout")

        except Exception as e:
            print(f"[SIGAA] Erro geral: {e}")
            logger.exception(f"Erro geral na sincronização: {e}")
            self.status[user_id].status = "error"
            self.status[user_id].error = str(e)

    def _process_log_line(self, user_id: str, line: str):
        """Processa uma linha de log do sigaa_sync.js"""
        status = self.status.get(user_id)
        if not status:
            return

        # Adiciona log à lista (mantém apenas os últimos 50 logs)
        status.logs.append(line)
        if len(status.logs) > 50:
            status.logs = status.logs[-50:]

        # Mapeia logs para progresso
        if "🚀 Iniciando LumIA SIGAA Sync" in line:
            status.message = "Iniciando sincronização..."
            status.progress = 0.0
        elif "🔐 Iniciando processo de login" in line:
            status.message = "Fazendo login no SIGAA..."
            status.progress = 0.1
        elif "✅ Login concluído em" in line:
            status.message = "Login realizado com sucesso"
            status.progress = 0.2
        elif "🎓 Vínculo de estudante encontrado" in line:
            status.message = "Obtendo informações do estudante..."
            status.progress = 0.3
        elif "📚 Obtendo matérias do vínculo" in line:
            status.message = "Buscando matérias..."
            status.progress = 0.4
        elif "✅" in line and "matérias encontradas em" in line:
            # Extrai número de matérias
            import re
            match = re.search(r'(\d+) matérias encontradas', line)
            if match:
                status.total_courses = int(match.group(1))
                status.message = f"Encontradas {status.total_courses} matérias"
                status.progress = 0.5
        elif "🚀 Iniciando processamento da matéria:" in line:
            # Extrai nome da matéria
            course_name = line.split("🚀 Iniciando processamento da matéria:")[1].strip()
            status.current_course = course_name
            status.processed_courses += 1
            if course_name and course_name not in status.synced_course_titles:
                status.synced_course_titles.append(course_name)
            status.message = f"Processando: {course_name}"
            if status.total_courses > 0:
                status.progress = 0.5 + (status.processed_courses / status.total_courses) * 0.4
        elif "🌐 Browser automation" in line:
            status.message = f"Usando browser automation para: {status.current_course}"
        elif "⏱️ Matéria" in line and "processada em" in line:
            status.message = f"Concluído: {status.current_course}"
        elif "✅ Sincronização concluída com sucesso" in line:
            status.message = "Sincronização concluída!"
            status.progress = 1.0
            status.status = "completed"

    def _process_error(self, user_id: str, error: str):
        """Processa erros do stderr"""
        status = self.status.get(user_id)
        if status:
            status.status = "error"
            status.error = error

    def _persist_enrolled_subjects(self, user_id: str) -> None:
        """Atualiza _enrolled.json com as matérias sincronizadas do SIGAA."""
        status = self.status.get(user_id)
        if not status or not status.synced_course_titles:
            return
        try:
            from app.services.sigaa_login_service import ensure_login_subject_dirs
            from app.services.rag_service import invalidate_user

            ensure_login_subject_dirs(user_id, status.synced_course_titles)
            invalidate_user(user_id)
        except Exception as exc:
            print(f"[SIGAA] Falha ao salvar matrículas do SIGAA: {exc}")

    def _update_progress(self, user_id: str, data: dict):
        """Atualiza progresso baseado no output JSON do script"""
        if "type" not in data:
            return

        status = self.status.get(user_id)
        if not status:
            return

        if data["type"] == "login_success":
            status.message = "Login realizado com sucesso"
            status.progress = 0.1

        elif data["type"] == "courses_found":
            status.total_courses = data.get("count", 0)
            status.message = f"Encontradas {status.total_courses} matérias"
            status.progress = 0.2

        elif data["type"] == "course_processing":
            status.current_course = data.get("course_name", "")
            status.processed_courses = data.get("processed", 0)
            status.message = f"Processando: {status.current_course}"
            if status.total_courses > 0:
                status.progress = 0.2 + (0.7 * status.processed_courses / status.total_courses)

        elif data["type"] == "files_found":
            course_id = data.get("course_id", "")
            course_name = data.get("course_name", "")
            files = data.get("files", [])

            # Converte para FileInfo
            file_infos = []
            for f in files:
                file_infos.append(FileInfo(
                    name=f.get("name", "arquivo_sem_nome"),
                    url=f.get("url", ""),
                    course_id=course_id,
                    course_name=course_name,
                    file_type=self._guess_file_type(f.get("name", ""))
                ))

            # Salva no cache
            if user_id not in self.course_files:
                self.course_files[user_id] = {}

            self.course_files[user_id][course_id] = CourseFiles(
                course_id=course_id,
                course_name=course_name,
                files=file_infos,
                last_sync=time.time()
            )

            status.found_files += len(file_infos)

    def _guess_file_type(self, filename: str) -> str:
        """Tenta adivinhar o tipo do arquivo pela extensão"""
        if not filename:
            return "unknown"

        filename = filename.lower()
        if filename.endswith('.pdf'):
            return "pdf"
        elif filename.endswith(('.doc', '.docx')):
            return "doc"
        elif filename.endswith(('.xls', '.xlsx')):
            return "xls"
        elif filename.endswith(('.ppt', '.pptx')):
            return "ppt"
        elif filename.endswith('.zip'):
            return "zip"
        else:
            return "unknown"


# Instância global do serviço
sync_service = SIGAASyncService()
