from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_report_payload(
    run: dict[str, Any],
    metrics: dict[str, Any],
    results: list[dict[str, Any]],
    error_analysis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "run": run,
        "metrics": metrics,
        "error_analysis": error_analysis or {},
        "results": results,
    }


def generate_markdown_report(payload: dict[str, Any]) -> str:
    run = payload["run"]
    metrics = payload["metrics"]
    results = payload["results"]
    incorrect = [result for result in results if result.get("expected_dok") in {1, 2, 3, 4} and not result.get("correct")]
    inconclusive = [result for result in results if result.get("expected_dok") is None]
    error_analysis = payload.get("error_analysis", {})

    lines = [
        "# Benchmark DOK v1",
        "",
        f"- Run ID: `{run['run_id']}`",
        f"- Benchmark: `{run['benchmark_version']}`",
        f"- Modelo: `{run['model']}`",
        f"- Metodologia: `{run['methodology_version']}`",
        f"- Prompt: `{run['prompt_version']}`",
        f"- LumIA: `{run['lumia_version']}`",
        f"- Casos avaliados: {metrics['evaluated_cases']}",
        f"- Accuracy: {metrics['accuracy']}",
        f"- Macro F1: {metrics['macro_f1']}",
        f"- Weighted F1: {metrics.get('weighted_f1', 0.0)}",
        f"- Cobertura: {metrics['coverage']}",
        "",
        "## Matriz de Confusao",
        "",
        json.dumps(metrics["confusion_matrix"], ensure_ascii=False),
        "",
        "## Analise Automatica de Erros",
        "",
        f"- Total de erros: {error_analysis.get('total_errors', 0)}",
        f"- Erros de baixa confianca: {error_analysis.get('low_confidence_errors', 0)}",
        f"- Por categoria: {error_analysis.get('by_category', {})}",
        f"- Por estrategia: {error_analysis.get('by_strategy', {})}",
        f"- Por verbo: {error_analysis.get('by_verb', {})}",
        "",
        "## Casos Incorretos",
        "",
        "| Case ID | Categoria | Status | Fonte | Esperado | Produzido | Confianca | Pergunta | Justificativa |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]

    for result in incorrect:
        lines.append(
            "| {case_id} | {category} | {status} | {source} | {expected} | {predicted} | {confidence:.2f} | {question} | {rationale} |".format(
                case_id=result["case_id"],
                category=result.get("category", ""),
                status=result.get("classification_status", ""),
                source=result.get("classification_source", ""),
                expected=result["expected_dok"],
                predicted=result.get("predicted_dok"),
                confidence=float(result.get("confidence") or 0.0),
                question=result.get("question", "").replace("|", "\\|"),
                rationale=result.get("rationale", "").replace("|", "\\|"),
            )
        )

    lines.extend(["", "## Casos Inconclusivos", ""])
    for result in inconclusive:
        lines.append(f"- `{result['case_id']}`: {result.get('question', '')}")

    return "\n".join(lines) + "\n"


def persist_reports(output_dir: Path, payload: dict[str, Any]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "benchmark_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output_dir / "benchmark_report.md").write_text(generate_markdown_report(payload), encoding="utf-8")
    (output_dir / "metrics.json").write_text(
        json.dumps(payload["metrics"], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
