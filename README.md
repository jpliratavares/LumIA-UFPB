# Chatbot UFPB em Streamlit (FAISS local)

Aplicacao Streamlit simples para MVP que indexa documentos locais em um vector store FAISS e responde usando busca vetorial dos documentos passados.

## Pre-requisitos
- Python 3.10+
- Ambiente virtual (venv)

## Instalacao
```bash
python3 -m venv venv
source venv/bin/activate  # PowerShell: .\\venv\\Scripts\\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

## Variaveis de ambiente opcionais
Defina em `.env` ou no ambiente:
- `DATA_DIR` (padrao: `data`)
- `EMBEDDING_MODEL` (padrao: `sentence-transformers/all-MiniLM-L6-v2`)
- `TOP_K` (padrao: `3`)
- `CHUNK_SIZE` (padrao: `500`), `CHUNK_OVERLAP` (padrao: `100`)

## Uso
1) Coloque arquivos `.txt` ou `.md` em `data/` (ja existe `data/exemplo.txt`).
2) Rode o app:
```bash
streamlit run app.py
```
3) Pelo sidebar clique em "Recarregar index" sempre que adicionar/alterar arquivos.

## Como responde
- Gera embeddings com Sentence Transformers, cria um index FAISS (similaridade coseno via produto interno normalizado) e retorna os trechos mais proximos.
- A resposta inclui os contextos encontrados e nao chama nenhum backend externo.

Adapte o formato do resumo/retorno em `format_answer` se quiser integrar com um modelo gerador.
