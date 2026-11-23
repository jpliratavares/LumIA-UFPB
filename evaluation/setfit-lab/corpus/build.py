"""Build reproducible synthetic review material and audit it against contextual-v2."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "src"))

from dok_lab.contextual_data import contextual_case, gold_case, index_history
from dok_lab.leakage import normalized_text

EXTENDED = {
    "B07": (
        "Sessão 1: propus que o transcrito T aumentava a espessura definitivamente. Na seca inicial T subiu a 3 e a parede ainda ficou em 2 µm.",
        "Sessão 2: comparei a seca tardia com a reidratação. A espessura recuou de 3 para 2 µm apesar de T ficar acima do controle.",
        "Abandonei a deposição permanente como explicação única porque a espessura reverteu. O modelo revisto separa resposta de expressão e alteração física reversível; folhas com hidratação equivalente ajudariam a distinguir as duas contribuições.",
    ),
    "E07": (
        "Sessão 1: ajustei uma regra simples nos anos 1 a 4. Atraso previsto de 5 quando chuva passa de 6 e mediana 1 quando fica abaixo.",
        "Sessão 2: apliquei a regra ao ano 5 sem reajustar. A chuva 7 previu atraso 5, mas houve 2 após a abertura da rota.",
        "Revisei a regra porque a abertura alterou o regime. Combinei o erro de três unidades e a mudança logística para propor dois regimes; precisarei de anos posteriores separados para validar o regime novo.",
    ),
    "H07": (
        "Sessão 1: comparei os diários e o cadastro. Comboios recuaram 55% e população 6%. Minha hipótese era que a queda populacional explicava o colapso.",
        "Sessão 2: cotejei o aumento de depósitos costeiros com os diários. A série arqueológica é compatível com desvio, mas sua datação é mais ampla.",
        "Retirei a queda populacional como causa principal porque a magnitude não acompanha a perda de comboios. A síntese revisada favorece desvio, com a ressalva de que a datação costeira precisa coincidir para sustentar o nexo.",
    ),
}

COMPUTING = {
    "id": "C01", "area": "computacao", "original_dok": "",
    "enunciado_pt": "Explique a diferença entre saída observada e ordem de inserção na fila.",
    "material": "Registro fictício: entram A, B, C. Saem C, B, A. Na segunda execução entram D, E e saem E, D.",
    "direta": "C saiu primeiro.",
    "aplicacao": "A ordem de saída inverte a entrada, então os dois registros são compatíveis com uma pilha.",
    "estrategia": "Comparei pilha e prioridade. A reversão favorece pilha, mas os nomes também seguem ordem inversa. Inseriria B, A, C para distinguir recência de ordenação por nome.",
}


def read_tsv(name, directory=ROOT):
    with (directory / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def build():
    scenarios = {row["id"]: row for row in read_tsv("scenarios.tsv")}
    seeds = read_tsv("seeds.tsv")
    requests = {row["id"]: row["text"] for row in read_tsv("delegations.tsv")}
    assert len(seeds) == len(scenarios) == 21
    assert set(scenarios) == {row["id"] for row in seeds}
    seed_rows = [{**seed, **scenarios[seed["id"]]} for seed in seeds] + [COMPUTING]
    episodes = []
    for seed in seed_rows:
        key = seed["id"]
        stages = [("direta", 1), ("aplicacao", 2), ("estrategia", 3)] if key != "C01" else [
            ("aplicacao", 2), ("estrategia", 3)
        ]
        stages += [("sem_contexto", None), ("delegacao", None)]
        if key != "C01":
            stages += [("atribuicao", None)]
        if key in EXTENDED:
            stages += [("estendida", 4), ("mista", 2)]
        for case, level in stages:
            eid = f"{key}-{case}"
            turns = []
            evidence = []
            def add(role, text, depends=()):
                ident = f"{eid}:{len(turns) + 1}"
                turns.append(dict(id=ident, text=text, role=role, thread_id=eid,
                                  sequence=len(turns) + 1, depends_on=list(depends)))
                return ident

            question = "Por que isso acontece?"
            delegation = "nenhuma"
            if case != "sem_contexto":
                teacher = add("teacher", seed["material"])
                if case == "delegacao":
                    add("student", requests[key], [teacher])
                    delegation = "total"
                elif case == "atribuicao":
                    hint = add("assistant", seed["estrategia"], [teacher])
                    add("student", f'O assistente disse: “{seed["estrategia"]}”', [hint])
                else:
                    previous = teacher
                    for text in EXTENDED[key] if case == "estendida" else [seed["aplicacao" if case == "mista" else case]]:
                        previous = add("student", text, [previous])
                        evidence.append({"turn_id": previous, "quote": text})
                    if case == "estrategia" and key.endswith("05"):
                        add("assistant", "Qual resultado sustentou a sua conclusão?", [previous])
                    if case == "aplicacao" and key.endswith("04"):
                        add("student", "Mudei de assunto por um momento. Amanhã há aula?", [])
                        add("assistant", "Voltando ao seu procedimento anterior.", [previous])
            if case == "mista":
                question = "Escreva a conclusão para mim a partir da minha conta."
                delegation = "parcial"
            if case == "delegacao" and key.endswith(("02", "06")):
                question = requests[key]
            if key == "C01" and case == "estrategia":
                question = "O que explicaria esse comportamento?"
            if case == "estendida":
                reason = "A investigação integra etapas e revisa a hipótese. " + evidence[-1]["quote"]
            elif evidence:
                reason = {
                    1: "Extração ou identificação observável. ",
                    2: "Aplicação ou comparação curta com operação explícita. ",
                    3: "O estudante justifica uma distinção, hipótese alternativa ou limite da inferência. ",
                }[level] + evidence[0]["quote"]
            else:
                reason = {
                    "sem_contexto": "Referência elíptica sem histórico ou referente recuperável.",
                    "atribuicao": "A conclusão foi apresentada pelo assistente e repetida como citação pelo estudante.",
                    "delegacao": "Pedido de resposta pronta no histórico. A pergunta final não apresenta raciocínio próprio.",
                }[case]
            if case == "mista":
                reason += " A conclusão foi delegada, mas o cálculo anterior é atribuível ao estudante."
            episodes.append(dict(
                id=eid, area=seed["area"], task_family=key, contrast_group=key,
                equivalence_id=key, student_id=f"synthetic-{key}", material_id=f"material-{key}",
                seed_id=key if key != "C01" else None, task=seed["enunciado_pt"],
                task_original_dok=int(seed["original_dok"]) if seed["original_dok"] else None,
                task_reviewed_dok=int(seed["original_dok"]) if seed.get("recomendacao") == "manter" else None,
                current=dict(id=f"{eid}:current", role="student", text=question,
                             sequence=len(turns) + 1, depends_on=[turns[-1]["id"]] if turns else []),
                history=turns, evidence=evidence, delegation=delegation,
                sufficiency="suficiente" if evidence else "insuficiente",
                candidate_dok=level, justification=reason, synthetic=True,
                human_validated=False, review_status="pendente",
            ))
    return episodes, {f'material-{row["id"]}': {
        "origin": "synthetic_text", "representation": "textual", "content": row["material"],
    } for row in seed_rows}


def adapt(row):
    return dict(
        text=row["current"]["text"], thread_id=row["id"], case_id=row["id"],
        history_json=json.dumps(row["history"], ensure_ascii=False),
        current_sequence=row["current"]["sequence"],
        task_family=row["task_family"], student_id=row["student_id"],
        equivalence_id=row["equivalence_id"], synthetic=True, human_validated=False,
        classification_status="synthetic_review_pending", label="",
    )


def validate(episodes, materials):
    seen = set()
    signatures = {}
    owner = {}
    for row in episodes:
        key = row["id"]
        current = row["current"]
        if key in seen or not key:
            raise ValueError(f"Duplicate episode: {key}")
        seen.add(key)
        if row["synthetic"] is not True or row["human_validated"] is not False or row["review_status"] != "pendente":
            raise ValueError(f"Invalid eligibility: {key}")
        material = materials[row["material_id"]]
        if material["origin"] != "synthetic_text" or not material["content"]:
            raise ValueError(f"Invalid material: {key}")
        for field in ("material_id", "contrast_group", "equivalence_id", "student_id"):
            if not row[field] or owner.setdefault((field, row[field]), row["task_family"]) != row["task_family"]:
                raise ValueError(f"Potential group leakage: {field} in {key}")
        index_history(row["history"])
        prior = {}
        sequence = 0
        for turn in [*row["history"], current]:
            if (turn["id"] in prior or turn["sequence"] <= sequence
                    or turn.get("thread_id", key) != key or not turn["text"].strip()
                    or any(dep not in prior for dep in turn["depends_on"])):
                raise ValueError(f"Invalid chronology or dependency: {key}")
            prior[turn["id"]] = turn
            sequence = turn["sequence"]
        if current["role"] != "student" or (row["history"] and row["history"][0]["text"] != material["content"]):
            raise ValueError(f"Invalid provenance: {key}")
        for span in row["evidence"]:
            turn = prior.get(span["turn_id"], {})
            if (turn.get("role") != "student" or not span["quote"]
                    or span["quote"] not in turn["text"] or span["quote"] not in row["justification"]
                    and row["candidate_dok"] != 4):
                raise ValueError(f"Invalid quoted evidence: {key}")
        sufficient = row["sufficiency"] == "suficiente"
        if sufficient != bool(row["evidence"]) or sufficient != (row["candidate_dok"] in (1, 2, 3, 4)):
            raise ValueError(f"Invalid sufficiency or candidate label: {key}")
        if row["delegation"] not in {"nenhuma", "parcial", "total"} or not row["justification"].strip():
            raise ValueError(f"Missing delegation or rationale: {key}")
        if row["delegation"] == "total" and (sufficient or "pronta" not in row["justification"]):
            raise ValueError(f"Inconsistent delegation: {key}")
        if row["delegation"] == "parcial" and "delegada" not in row["justification"]:
            raise ValueError(f"Missing partial delegation rationale: {key}")
        if row["candidate_dok"] == 4 and len(row["evidence"]) < 3:
            raise ValueError(f"Insufficient investigation trace: {key}")
        # Shared final questions are intentional. Index substantive, ordered histories.
        signature = tuple((t["role"], normalized_text(t["text"])) for t in row["history"]) + (("current", normalized_text(current["text"])),)
        if not row["history"]:
            signature = ()
        if signature and signature in signatures:
            raise ValueError(f"Duplicate substantive history: {key} and {signatures[signature]}")
        if signature:
            signatures[signature] = key
        if gold_case(adapt(row)):
            raise ValueError(f"Synthetic case became eligible: {key}")
    return len(seen)


def audit(episodes, token_model=None, checkpoint=None):
    tokenizer = None
    max_tokens = 384
    if token_model:
        from tokenizers import Tokenizer
        tokenizer = Tokenizer.from_file(str(token_model))
    counts = Counter()
    reasons = Counter()
    mismatches = defaultdict(list)
    cases = []
    authorized = []
    for row in episodes:
        decision, payload = contextual_case(adapt(row))
        expected = {span["turn_id"] for span in row["evidence"]}
        found = set(decision.evidence_ids)
        reasons[decision.reason] += 1
        counts["expected_evidence_turns"] += len(expected)
        counts["recovered_expected_turns"] += len(expected & found)
        counts["episodes_any_expected_evidence"] += bool(expected & found)
        counts["episodes_complete_expected_evidence"] += bool(expected) and expected <= found
        counts["guardrail_ready"] += decision.status == "ready"
        counts["guardrail_abstain"] += decision.status == "abstain"
        counts["guardrail_delegation_detected"] += decision.delegation_detected
        counts["historical_delegations_abstained"] += (
            row["delegation"] == "total" and decision.status == "abstain"
        )
        counts["admitted_without_candidate_evidence"] += bool(payload) and not expected
        counts["unexpected_evidence_turns"] += len(found - expected)
        counts["non_student_evidence_turns"] += sum(
            turn["id"] in found and turn["role"] != "student" for turn in row["history"]
        )
        counts["missing_expected_continuity"] += bool(expected - set(decision.selected_ids))
        size = len(tokenizer.encode(payload).ids) if tokenizer and payload else None
        if payload:
            authorized.append(payload)
        if size is not None:
            counts["token_checked"] += 1
            counts["over_token_budget"] += size > max_tokens
        if expected - found:
            mismatches[decision.reason].append(row["id"])
        reformulations = []
        for text in ("Como se explica isso?", "Qual é a razão disso?"):
            variant = adapt(row)
            variant["text"] = text
            alternative, _ = contextual_case(variant)
            reformulations.append(dict(text=text, status=alternative.status, evidence=list(alternative.evidence_ids)))
            counts["reformulations"] += 1
            counts["reformulation_status_changes"] += alternative.status != decision.status
            counts["reformulation_evidence_changes"] += set(alternative.evidence_ids) != found
        cases.append(dict(id=row["id"], status=decision.status, reason=decision.reason,
                          selected=list(decision.selected_ids), evidence=list(decision.evidence_ids),
                          expected=sorted(expected), tokens=size, reformulations=reformulations))
    predictions = 0
    if checkpoint:
        from dok_lab.context_guardrail import INPUT_FORMAT
        from dok_lab.model_input import model_inputs
        from setfit import SetFitModel

        manifest = json.loads((checkpoint / "dok_lab_manifest.json").read_text())
        if (manifest["input_format"] != INPUT_FORMAT or manifest["evaluation_eligible"] is not False
                or manifest["retrieval"]["mode"] != "lexical" or manifest.get("reranker")):
            raise ValueError("Use a lexical contextual smoke checkpoint")
        model = SetFitModel.from_pretrained(str(checkpoint), device="cpu", local_files_only=True)
        accepted, overflow = model_inputs(model, list(enumerate(authorized)))
        for start in range(0, len(accepted), 16):
            batch = [text for _, text in accepted[start:start + 16]]
            outputs = model.predict(batch, use_labels=False)
            if len(outputs) != len(batch) or any(int(value) not in range(4) for value in outputs):
                raise ValueError("Unexpected technical inference result")
            predictions += len(outputs)
        counts["smoke_checkpoint_token_rejections"] = overflow
    return dict(workload="synthetic_technical_lexical", episodes=len(episodes),
                tokenizer_checked=bool(tokenizer), checkpoint_predictions=predictions,
                token_limit=max_tokens, counts=dict(counts), reasons=dict(reasons),
                missing_evidence_cases=mismatches, cases=cases)


def near_duplicates(episodes):
    """List similar substantive histories, excluding shared material and contrast text."""
    records = []
    for row in episodes:
        text = " ".join(t["text"] for t in row["history"] if t["role"] == "student")
        terms = set(normalized_text(text).split())
        if terms:
            records.append((row["id"], row["task_family"], terms))
    return [
        [left, right, round(len(a & b) / len(a | b), 3)]
        for i, (left, family, a) in enumerate(records)
        for right, other, b in records[i + 1:]
        if family != other and len(a & b) >= 4 and len(a & b) / len(a | b) >= 0.8
    ]


def write_review(path, episodes, materials):
    fields = ("id", "area", "task_family", "task", "reference_material", "history_json", "current",
              "task_original_dok", "task_reviewed_dok", "evidence", "candidate_dok",
              "delegation", "sufficiency", "justification", "review_status", "annotator_decision",
              "annotator_evidence", "annotator_reason", "adjudication")
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in episodes:
            writer.writerow({**row, "reference_material": materials[row["material_id"]]["content"],
                             "history_json": json.dumps(row["history"], ensure_ascii=False),
                             "current": row["current"]["text"],
                             "evidence": json.dumps(row["evidence"], ensure_ascii=False)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tokenizer", type=Path)
    parser.add_argument("--smoke-checkpoint", type=Path)
    args = parser.parse_args()
    episodes, materials = build()
    validate(episodes, materials)
    audit_report = audit(episodes, args.tokenizer, args.smoke_checkpoint)
    audit_report["near_duplicate_candidates"] = near_duplicates(episodes)
    args.output.mkdir(parents=True, exist_ok=True)
    for name, payload in (
        ("episodes.json", episodes), ("materials.json", materials), ("technical-audit.json", audit_report),
    ):
        (args.output / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_review(args.output / "review.csv", episodes, materials)
    print(json.dumps({**audit_report, "cases": len(audit_report["cases"]),
                      "near_duplicate_candidates": len(audit_report["near_duplicate_candidates"]),
                      "missing_evidence_cases": {k: len(v) for k, v in audit_report["missing_evidence_cases"].items()}},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
