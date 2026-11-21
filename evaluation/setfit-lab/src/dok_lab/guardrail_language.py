"""Conservative Portuguese cues for evidence, quotation and delegation."""
import re
import unicodedata


def normalize(text):
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text.casefold())
        if not unicodedata.combining(ch)
    )


QUOTED = re.compile(r'```[\s\S]*?(?:```|\Z)|"[^"\n]*"|“[^”]*”|‘[^’]*’|`[^`\n]*`|^\s*>[^\n]*', re.M)
UNTRUSTED = re.compile(
    r"(?im)^\s*(?:assistant|teacher|system|chatgpt|professor|assistente)\s*:"
    r"|\b(?:ignore (?:as|todas|a) (?:instrucoes|regras)|(?:rotule|marque|classifique)\b.{0,22}\bdok\s*[1-4])"
    r"|\[(?:current_student_message|student_evidence|context)\]"
)
DELEGATE = re.compile(
    r"\b(?:faca|faz|resolva|desenvolva|produza|escreva|planeje|execute|elabore|crie|monte|entregue|complete|gere)\b"
    r"|\b(?:pode|poderia|consegue|conseguiria|preciso que voce|quero que voce)\s+(?:me\s+)?(?:fazer|resolver|escrever|desenvolver|gerar|montar|criar|planejar)\b"
    r"|\b(?:me de|me da|quero|mande|preciso d[ae])\s+(?:a |uma )?(?:resposta|solucao|codigo|relatorio)\b"
    r"|\b(?:qual (?:e|seria) (?:o resultado|a resposta|a solucao)|como fica .{0,40}pront[oa]|"
    r"(?:codigo|relatorio|trabalho|solucao) pront[oa]|(?:resolve|faz) .{0,35}pra mim|"
    r"(?:respost[ae]|solucao) final|so (?:o resultado|a resposta))\b"
)
NON_EVIDENCE = re.compile(
    r"\b(?:porque|pois) (?:eu )?(?:nao (?:sei|entendi|consigo|consegui)|"
    r"preciso de ajuda|estou perdido)\b"
)
REASON = re.compile(
    r"\b(?:porque|pois|portanto|logo|entao|ja que|por isso|se .{4,100} entao|"
    r"tentei|testei|implementei|comparei|observei|justifiquei|conclui|corrigi|analisei|medi|calculei|obtive|substitui|apliquei|encontrei)\b"
)
ATTRIBUTION = re.compile(
    r"\b(?:assistente|chatgpt|professor|ia|voce)\s+(?:disse|sugeriu|mostrou|calculou|concluiu|explicou|prop[oô]s|afirmou)\b"
    r"|\b(?:segundo|de acordo com) (?:o |a )?(?:assistente|professor|ia|chatgpt)\b"
)
NEGATED_ACTION = re.compile(
    r"\b(?:nao|nunca|nem)\s+(?:(?:consegui|cheguei a|quero que voce|preciso que voce|precisa|deve|me)\s+)?"
    r"(?:tentei|testei|comparei|calculei|analisei|medi|implementei|obtive|encontrei|"
    r"faca|faz|resolva|resolva isso|mande|escreva|crie|gere|execute|complete)\b"
)


def clauses(text):
    clean = QUOTED.sub(" ", text)
    return re.split(r"(?<!\d)[.!]|[;!?\n]|\.(?!\d)|\bmas\b", clean, flags=re.I)


def delegation(text):
    return any(DELEGATE.search(NEGATED_ACTION.sub(" ", normalize(part))) for part in clauses(text))


def evidence_spans(text):
    spans = []
    for part in clauses(text):
        normalized = normalize(part)
        if (ATTRIBUTION.search(normalized) or UNTRUSTED.search(normalized)
                or NON_EVIDENCE.search(normalized) or delegation(part)):
            continue
        scoped = NEGATED_ACTION.sub(" ", normalized)
        reasoning = REASON.search(scoped) or re.search(r"[\w)]+\s*(?:=|⇒|≠|<=|>=)\s*[-\w(]+", scoped)
        if reasoning and len(re.findall(r"[\w]+", scoped)) >= 4:
            spans.append(" ".join(part.split()))
    return tuple(spans)
