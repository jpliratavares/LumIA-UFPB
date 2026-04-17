"""Generate analytics demo artifacts for fixed student questions.

Outputs, per subject:
- CSV 20x20 cosine similarity matrix
- PNG heatmap
- Markdown analysis
"""
from __future__ import annotations

import argparse
import csv
import math
import re
import struct
import unicodedata
import zlib
from collections import Counter
from pathlib import Path
from typing import Iterable


DEMO_QUESTIONS: dict[str, list[str]] = {
    "CALCULO_I": [
        "O que e limite de uma funcao?",
        "Como calculo limites laterais?",
        "Quando um limite nao existe?",
        "Pode explicar continuidade com um exemplo?",
        "Qual a diferenca entre limite e valor da funcao?",
        "Como resolver limite com indeterminacao zero sobre zero?",
        "Quando devo usar fatoracao em limites?",
        "Como aplicar a regra de L'Hopital?",
        "O que significa derivada geometricamente?",
        "Como calculo a derivada de uma potencia?",
        "Qual a regra do produto em derivadas?",
        "Como uso a regra da cadeia?",
        "Para que serve a derivada na pratica?",
        "Como encontrar maximos e minimos de uma funcao?",
        "O que e ponto critico?",
        "Como interpretar concavidade pelo grafico?",
        "Qual a diferenca entre integral definida e indefinida?",
        "Como calculo area sob a curva?",
        "O que e uma antiderivada?",
        "Como escolher substituicao em integrais?",
    ],
    "ALGORITMOS": [
        "O que e um algoritmo?",
        "Como representar um algoritmo em pseudocodigo?",
        "Qual a diferenca entre variavel e constante?",
        "Como funciona uma estrutura condicional?",
        "Quando usar if e else?",
        "O que e um loop while?",
        "Qual a diferenca entre while e for?",
        "Como evitar loop infinito?",
        "O que e uma lista ou vetor?",
        "Como percorrer um vetor?",
        "Como encontrar o maior valor em uma lista?",
        "O que e uma funcao em programacao?",
        "Como passar parametros para uma funcao?",
        "Qual a diferenca entre retorno e impressao?",
        "O que e recursao?",
        "Quando uma recursao para?",
        "Como medir complexidade de um algoritmo?",
        "O que significa O(n)?",
        "Qual a diferenca entre busca linear e busca binaria?",
        "Quando usar ordenacao?",
    ],
}


def normalize_text(text: str) -> str:
    base = unicodedata.normalize("NFD", text.lower())
    base = "".join(ch for ch in base if unicodedata.category(ch) != "Mn")
    base = re.sub(r"[^a-z0-9\s]", " ", base)
    return re.sub(r"\s+", " ", base).strip()


Vector = list[float]
Matrix = list[list[float]]


def encode_questions(questions: list[str], model_name: str, method: str) -> tuple[Matrix, str]:
    if method == "tfidf":
        return encode_with_tfidf(questions), "tfidf"

    try:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(model_name)
        embeddings = model.encode(
            questions,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [[float(value) for value in row] for row in embeddings.tolist()], model_name
    except Exception as exc:
        if method == "embeddings":
            raise RuntimeError(f"Could not load embedding model {model_name}: {exc}") from exc
        return encode_with_tfidf(questions), f"tfidf fallback ({exc.__class__.__name__})"


def tokenize(text: str) -> list[str]:
    words = normalize_text(text).split()
    bigrams = [f"{a}_{b}" for a, b in zip(words, words[1:])]
    return words + bigrams


def encode_with_tfidf(questions: list[str]) -> Matrix:
    tokenized = [tokenize(q) for q in questions]
    vocabulary = sorted({token for row in tokenized for token in row})
    index = {token: i for i, token in enumerate(vocabulary)}
    doc_freq = Counter(token for row in tokenized for token in set(row))
    total_docs = len(questions)

    vectors: Matrix = []
    for row in tokenized:
        counts = Counter(row)
        total_terms = max(sum(counts.values()), 1)
        vector = [0.0] * len(vocabulary)
        for token, count in counts.items():
            tf = count / total_terms
            idf = math.log((1 + total_docs) / (1 + doc_freq[token])) + 1
            vector[index[token]] = tf * idf
        vectors.append(vector)
    return vectors


def cosine_similarity(a: Vector, b: Vector) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))


def cosine_matrix(vectors: Matrix) -> Matrix:
    return [[cosine_similarity(a, b) for b in vectors] for a in vectors]


def write_csv(path: Path, questions: list[str], matrix: Matrix) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["question_id", "question", *[f"Q{i:02d}" for i in range(1, len(questions) + 1)]])
        for idx, (question, row) in enumerate(zip(questions, matrix), start=1):
            writer.writerow([f"Q{idx:02d}", question, *[f"{value:.4f}" for value in row]])


def color_for_similarity(value: float) -> tuple[int, int, int]:
    value = max(0.0, min(1.0, float(value)))
    low = (245, 247, 250)
    mid = (86, 155, 214)
    high = (20, 73, 118)
    if value < 0.5:
        t = value / 0.5
        return tuple(int(low[i] + (mid[i] - low[i]) * t) for i in range(3))
    t = (value - 0.5) / 0.5
    return tuple(int(mid[i] + (high[i] - mid[i]) * t) for i in range(3))


def png_chunk(kind: bytes, data: bytes) -> bytes:
    chunk = kind + data
    return struct.pack(">I", len(data)) + chunk + struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)


def write_png_heatmap(path: Path, matrix: Matrix, cell_size: int = 28) -> None:
    n = len(matrix)
    width = n * cell_size
    height = n * cell_size
    rows = []
    for y in range(height):
        row_idx = y // cell_size
        raw = bytearray()
        for x in range(width):
            col_idx = x // cell_size
            border = x % cell_size == 0 or y % cell_size == 0
            color = (255, 255, 255) if border else color_for_similarity(matrix[row_idx][col_idx])
            raw.extend(color)
        rows.append(b"\x00" + bytes(raw))

    data = b"".join(rows)
    png = [
        b"\x89PNG\r\n\x1a\n",
        png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)),
        png_chunk(b"IDAT", zlib.compress(data, level=9)),
        png_chunk(b"IEND", b""),
    ]
    path.write_bytes(b"".join(png))


def top_pairs(matrix: Matrix, questions: list[str], limit: int = 8) -> list[tuple[float, int, int]]:
    pairs = []
    for i in range(len(questions)):
        for j in range(i + 1, len(questions)):
            pairs.append((float(matrix[i][j]), i, j))
    return sorted(pairs, reverse=True)[:limit]


def average_off_diagonal(matrix: Matrix) -> float:
    n = len(matrix)
    if n <= 1:
        return 0.0
    total = sum(matrix[i][j] for i in range(n) for j in range(n) if i != j)
    return total / (n * (n - 1))


def write_markdown(path: Path, subject: str, questions: list[str], matrix: Matrix, method: str) -> None:
    avg = average_off_diagonal(matrix)
    pairs = top_pairs(matrix, questions)
    lines = [
        f"# Demo de Similaridade - {subject}",
        "",
        f"- Perguntas fixas: {len(questions)}",
        f"- Método de vetorização: `{method}`",
        f"- Similaridade média fora da diagonal: `{avg:.3f}`",
        "",
        "## Perguntas",
        "",
    ]
    for idx, question in enumerate(questions, start=1):
        lines.append(f"- Q{idx:02d}: {question}")

    lines.extend(["", "## Pares mais similares", ""])
    for score, i, j in pairs:
        lines.append(f"- `{score:.3f}`: Q{i + 1:02d} + Q{j + 1:02d}")
        lines.append(f"  - {questions[i]}")
        lines.append(f"  - {questions[j]}")

    lines.extend([
        "",
        "## Leitura para a reunião",
        "",
        "A diagonal tem similaridade 1.0 porque cada pergunta é comparada com ela mesma.",
        "Blocos mais escuros indicam perguntas semanticamente próximas e ajudam a justificar agrupamentos por tema.",
        "Pares com baixa similaridade indicam temas distintos que não deveriam cair no mesmo cluster.",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def selected_subjects(names: Iterable[str]) -> dict[str, list[str]]:
    if not names:
        return DEMO_QUESTIONS
    selected = {}
    for name in names:
        key = name.strip().upper()
        if key not in DEMO_QUESTIONS:
            available = ", ".join(sorted(DEMO_QUESTIONS))
            raise ValueError(f"Unknown subject {name!r}. Available: {available}")
        selected[key] = DEMO_QUESTIONS[key]
    return selected


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="docs/reports")
    parser.add_argument("--subject", action="append", default=[])
    parser.add_argument("--model", default="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    parser.add_argument(
        "--method",
        choices=["auto", "embeddings", "tfidf"],
        default="auto",
        help="auto uses sentence-transformers and falls back to TF-IDF if the model is unavailable.",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for subject, questions in selected_subjects(args.subject).items():
        vectors, method_used = encode_questions(questions, args.model, args.method)
        matrix = cosine_matrix(vectors)

        stem = f"demo_similarity_{subject.lower()}"
        csv_path = out_dir / f"{stem}.csv"
        png_path = out_dir / f"{stem}.png"
        md_path = out_dir / f"{stem}.md"

        write_csv(csv_path, questions, matrix)
        write_png_heatmap(png_path, matrix)
        write_markdown(md_path, subject, questions, matrix, method_used)

        print(f"subject={subject}")
        print(f"csv={csv_path}")
        print(f"png={png_path}")
        print(f"markdown={md_path}")


if __name__ == "__main__":
    main()
