import asyncio
import json
import os
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel


class SyncStatus(BaseModel):
    status: str  # 'idle', 'running', 'completed', 'error'
    progress: float  # 0.0 to 1.0
    current_course: str = ""
    total_courses: int = 0
    processed_courses: int = 0
    found_files: int = 0
    message: str = ""
    error: str = ""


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
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.status: Dict[str, SyncStatus] = {}  # user_id -> status
        self.course_files: Dict[str, Dict[str, CourseFiles]] = {}  # user_id -> course_id -> files
        self.active_sessions: Dict[str, dict] = {}  # user_id -> session info

    def get_status(self, user_id: str) -> SyncStatus:
        """Retorna status da sincronização para um usuário"""
        if user_id not in self.status:
            return SyncStatus(status="idle", progress=0.0)
        return self.status[user_id]

    def get_course_files(self, user_id: str, course_id: str) -> Optional[CourseFiles]:
        """Retorna arquivos de um curso específico"""
        user_files = self.course_files.get(user_id, {})
        return user_files.get(course_id)

    def get_all_course_files(self, user_id: str) -> List[CourseFiles]:
        """Retorna todos os cursos com arquivos para um usuário"""
        user_files = self.course_files.get(user_id, {})
        return list(user_files.values())

    def start_sync(self, user_id: str, username: str, password: str) -> str:
        """Inicia sincronização em background"""
        if user_id in self.status and self.status[user_id].status == "running":
            return "already_running"

        # Inicializa status
        self.status[user_id] = SyncStatus(
            status="running",
            progress=0.0,
            message="Iniciando sincronização..."
        )

        # Executa em background
        self.executor.submit(self._sync_worker, user_id, username, password)

        return "started"

    def _sync_worker(self, user_id: str, username: str, password: str):
        """Worker que executa a sincronização em background"""
        try:
            import subprocess
            import sys

            # Caminho para o script de sincronização
            script_path = Path(__file__).parent / "sigaa_browser_sync.js"

            # Executa o script Node.js
            cmd = [
                "node", str(script_path),
                f"--user-id={user_id}",
                f"--username={username}",
                f"--password={password}",
                "--json-output"  # Flag para output JSON
            ]

            # Executa e captura output
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=Path(__file__).parent
            )

            # Lê output em tempo real
            while True:
                output = process.stdout.readline()
                if output == '' and process.poll() is not None:
                    break
                if output:
                    try:
                        # Tenta parsear como JSON de progresso
                        data = json.loads(output.strip())
                        self._update_progress(user_id, data)
                    except json.JSONDecodeError:
                        # Output normal, apenas log
                        print(f"[SIGAA] {output.strip()}")

            # Lê stderr
            stderr = process.stderr.read()
            if stderr:
                print(f"[SIGAA ERROR] {stderr}")

            # Verifica resultado
            if process.returncode == 0:
                self.status[user_id].status = "completed"
                self.status[user_id].progress = 1.0
                self.status[user_id].message = "Sincronização concluída!"
            else:
                self.status[user_id].status = "error"
                self.status[user_id].error = stderr or "Erro desconhecido"

        except Exception as e:
            self.status[user_id].status = "error"
            self.status[user_id].error = str(e)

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