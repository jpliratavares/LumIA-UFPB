"""Opt-in stage restrictions and per-run diagnostics for Alpha v2.2."""
from collections import Counter
from datetime import datetime, timezone
import json
import re
from time import monotonic

from . import alpha_catalog as catalog, alpha_v21
from .dok_evidence_experiment import _literal_quote


class Audit:
    def __init__(self):
        self.events = []
        self.review = []

    def bind(self, result):
        self.result = result
        result.update(architecture="v2.2", catalog_version=catalog.VERSION,
                      catalog_sha256=catalog.DIGEST, occurrences=self.events,
                      review_queue=self.review)

    def record(self, code, expected, received, action, **context):
        rule = catalog.BY_ID[code]
        if rule.detection != "deterministic" or self.stage.split("/")[0] not in rule.stages:
            raise ValueError("Invalid automatic detection")
        self.events.append(dict(
            execution_id=self.result["execution_id"], event_id=f"evt_{len(self.events)+1:04}",
            timestamp=datetime.now(timezone.utc).isoformat(), architecture="v2.2",
            catalog_version=catalog.VERSION, catalog_sha256=catalog.DIGEST, error_id=code, stage=self.stage,
            detected_by=rule.detection, severity=rule.severity, description=rule.description,
            expected=expected, received=received, action=action, **context))

    async def ask(self, structured, stage, prompt, data, schema):
        self.stage = stage
        rules = catalog.select(stage)
        if rules:
            prompt += "\n" + "\n".join(r.instruction for r in rules)
        call = dict(applied_ids=[r.id for r in rules])
        start = monotonic()
        try:
            answer = await structured(prompt, data, schema)
        except Exception as exc:
            self.record("ERR-SYS-001", schema.__name__, type(exc).__name__, "abort")
            self.result["trace"].append(dict(stage=stage, prompt=prompt, inputs=data,
                                              error=type(exc).__name__, details=call))
            raise
        finally:
            call["elapsed_ms"] = round((monotonic() - start) * 1000, 2)
        self.result["trace"].append(dict(stage=stage, prompt=prompt, inputs=data,
                                         output=answer.model_dump(), **call))
        kind = stage.split("/")[0]
        if kind == "structure":
            self.structure(answer, data["source"]["text"])
        elif kind in ("criteria", "specific"):
            self.citations(answer, data)
        elif kind == "mapping":
            self.ids(range(len(data["combinations"])), [m.combination_id for m in answer.matches])
            if (not any(m.status == "supported" for m in answer.matches)
                    and any(m.status == "insufficient" for m in answer.matches)):
                self.flag("ERR-MAP-001", "uncertain_combination")
        return answer

    def flag(self, code, reason):
        self.review.append(dict(stage=self.stage, candidate_id=code, reason=reason,
                                status="pending_human_review"))

    def ids(self, expected, actual):
        if sorted(expected) != sorted(actual):
            self.record("ERR-DET-001", list(expected), actual, "abort")

    def citations(self, answer, data):
        sources = {s["id"]: s["text"] for s in data["sources"]}
        self.ids([c["id"] for c in data["criteria"]], [r.criterion_id for r in answer.reviews])
        for review in answer.reviews:
            action = "downgrade_to_insufficient" if review.status != "insufficient" else "retain_insufficient"
            if not review.citations and review.status != "insufficient":
                self.record("ERR-EVD-003", "citation", [], action, criterion=review.criterion_id)
            for c in review.citations:
                if c.source_id not in sources or not _literal_quote(c.quote, sources[c.source_id]):
                    code = "ERR-EVD-001" if c.source_id == "focus" and "focus" in data else "ERR-EVD-002"
                    self.record(code, list(sources), c.model_dump(), action, criterion=review.criterion_id)

    def structure(self, plan, text):
        if plan.status != "supported" or not plan.leaves:
            return
        seen = set()
        n = len(plan.leaves)
        for i, leaf in enumerate(plan.leaves, 1):
            if not leaf.quote.strip() or leaf.quote not in text:
                self.record("ERR-EXT-002", "literal", leaf.quote, "reject_plan", node=i)
            description = leaf.description.strip()
            if not description or description in seen:
                self.record("ERR-EXT-003", "unique_description", description, "reject_plan", node=i)
            seen.add(description)
        used = Counter()
        for i, group in enumerate(plan.groups, n + 1):
            if not group.cue:
                self.flag("ERR-LOG-002", f"empty_cue/{i}")
            elif not group.cue.strip() or not re.search(
                    r"(?<!\\w)" + re.escape(group.cue) + r"(?!\\w)", text):
                self.record("ERR-LOG-003", "literal", group.cue, "reject_plan", node=i)
            for j in group.members:
                used[j] += 1
                if not 1 <= j < i or used[j] > 1:
                    self.record("ERR-LOG-004", f"unique member in 1..{i-1}", j, "reject_plan", node=i)
        missing = sorted(set(range(1, n + len(plan.groups))) - set(used))
        if missing:
            self.record("ERR-LOG-001", "single_root", missing, "reject_plan")


async def analyze(case, structured, identify_prompt, *, trace_dir=None, model=None, sample=None):
    audit = Audit()
    try:
        result = await alpha_v21.analyze(case, structured, identify_prompt, audit=audit)
    except Exception:
        if trace_dir and hasattr(audit, "result"):
            audit.result.update(outcome="technical_error", initial_pass=None, mapping_pass=None)
            export(audit.result, trace_dir, model, sample)
        raise
    result["error_counts"] = dict(Counter(e["error_id"] for e in audit.events))
    if trace_dir:
        export(result, trace_dir, model, sample)
    return result


def export(result, directory, model, sample):
    alpha_v21.export({"results": {sample: result}}, directory, model, version="v2.2")
    path = directory / result["execution_id"]
    with (path / "events.jsonl").open("w", encoding="utf8") as stream:
        for event in result["occurrences"]:
            print(json.dumps(dict(event, model=model, sample=sample), ensure_ascii=False), file=stream)
