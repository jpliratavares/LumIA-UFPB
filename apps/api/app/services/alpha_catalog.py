"""Reviewed Alpha restrictions. IDs survive revisions; never reuse retired IDs."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from typing import Literal

VERSION = "1.0.0"


@dataclass(frozen=True)
class Rule:
    id: str
    stages: tuple[str, ...]
    description: str
    instruction: str = ""
    detection: Literal["deterministic", "human_review"] = "deterministic"
    severity: str = "high"


RULES = (
    Rule("ERR-EXT-001", ("structure",), "Solução no lugar da exigência",
         "Em description descreva a ação pedida no infinitivo e no idioma original. "
         "Não resolva a tarefa, forneça código de solução ou antecipe uma resposta.", "human_review"),
    Rule("ERR-EXT-002", ("structure",), "Trecho ausente do enunciado",
         "Copie quote exatamente de source.text, sem tradução, paráfrase ou solução gerada."),
    Rule("ERR-LOG-001", ("structure",), "Estrutura desconectada ou relação ausente",
         "Conecte todas as folhas em uma árvore com raiz única. Se o escopo for incerto, "
         "use insufficient em vez de inventar relações."),
    Rule("ERR-LOG-002", ("structure",), "Omissão de conectivo explícito",
         "Copie em cue o conectivo que coordena as obrigações, mesmo entre frases. "
         "Use vazio somente para ligação implícita.", "human_review", "medium"),
    Rule("ERR-EVD-001", ("criteria", "specific"), "Uso de focus como fonte",
         "Somente os IDs listados em sources podem ser citados. focus é orientação, "
         "nunca evidência. Cada quote deve vir do texto original da fonte indicada."),
    Rule("ERR-MAP-001", ("mapping",), "Inversão entre necessidade e suficiência",
         "Teste a direção combinação → exigência. A combinação cobre todas as operações "
         "e relações essenciais? Se falta uma operação identificável, use contradicted e "
         "nomeie a lacuna. Reserve insufficient para ambiguidade real. Não decida pela "
         "obrigatoriedade individual dos critérios na tarefa.", "human_review"),
    Rule("ERR-EXT-003", ("structure",), "Descrição vazia ou repetida"),
    Rule("ERR-LOG-003", ("structure",), "Conectivo ausente da fonte"),
    Rule("ERR-LOG-004", ("structure",), "Referência inválida ou nó reutilizado"),
    Rule("ERR-EVD-002", ("criteria", "specific"), "Fonte desconhecida ou trecho inválido"),
    Rule("ERR-EVD-003", ("criteria", "specific"), "Julgamento conclusivo sem citação"),
    Rule("ERR-SYS-001", ("structure", "atomicity", "criteria", "mapping", "specific"),
         "Exceção na chamada estruturada"),
    Rule("ERR-DET-001", ("criteria", "mapping", "specific"), "IDs de resposta divergentes"),
)
BY_ID = {rule.id: rule for rule in RULES}
if len(BY_ID) != len(RULES):
    raise ValueError("Duplicate Alpha error ID")
DIGEST = sha256(json.dumps([asdict(r) for r in RULES], sort_keys=True).encode()).hexdigest()


def select(stage):
    return tuple(r for r in RULES if stage.split("/")[0] in r.stages and r.instruction)
