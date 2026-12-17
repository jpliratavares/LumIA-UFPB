"""Sugestões de intervenção pedagógica e feedback do professor."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from typing import Any, Dict, List, Tuple

from app.config import DATA_DIR
from app.core.document_loader import load_article_documents
import faiss

MODEL_NAME = "all-MiniLM-L6-v2"
EMBEDDING_SIZE = 384

_model: SentenceTransformer | None = None
_index = faiss.IndexFlatL2(EMBEDDING_SIZE)
_indexed_data: List[str] = []
_article_docs_cache: List[Dict[str, str]] | None = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def add_to_index(data: List[str]) -> None:
    """Adiciona textos ao indice FAISS usado como apoio contextual."""
    if not data:
        return
    embeddings = _get_model().encode(data)
    _index.add(embeddings)
    _indexed_data.extend(data)


def retrieve_context(query: str, top_k: int = 5) -> List[str]:
    """Recupera textos previamente indexados, sem falhar quando o indice esta vazio."""
    if not query.strip() or not _indexed_data:
        return []
    query_embedding = _get_model().encode([query])
    _, indices = _index.search(query_embedding, min(top_k, len(_indexed_data)))
    return [_indexed_data[i] for i in indices[0] if 0 <= i < len(_indexed_data)]


def _get_article_docs() -> List[Dict[str, str]]:
    """Loads intervention-only articles. These docs are never used by student chat RAG."""
    global _article_docs_cache
    if _article_docs_cache is None:
        _article_docs_cache = load_article_documents()
    return _article_docs_cache


def _article_evidence_for(topic: str, profile: Dict[str, Any], limit: int = 2) -> List[Dict[str, str]]:
    query = _normalize_text(" ".join([topic, profile.get("title", ""), profile.get("evidence", "")]))
    terms = {term for term in query.split() if len(term) >= 5}
    if not terms:
        return []

    scored: List[Tuple[int, Dict[str, str]]] = []
    for doc in _get_article_docs():
        text = doc.get("text", "")
        haystack = _normalize_text(f"{doc.get('source', '')} {text[:12000]}")
        score = sum(1 for term in terms if term in haystack)
        if score > 0:
            scored.append((score, doc))

    scored.sort(key=lambda item: item[0], reverse=True)
    evidence = []
    for _, doc in scored[:limit]:
        text = re.sub(r"\s+", " ", doc.get("text", "")).strip()
        evidence.append({
            "source": doc.get("source", "articles"),
            "excerpt": text[:500],
        })
    return evidence

INTERVENTION_FEEDBACK_FILE = DATA_DIR / "_indices" / "intervention_feedback.json"


def _normalize_text(text: str) -> str:
    base = unicodedata.normalize("NFD", (text or "").lower())
    base = "".join(ch for ch in base if unicodedata.category(ch) != "Mn")
    base = re.sub(r"[^a-z0-9\s]", " ", base)
    return re.sub(r"\s+", " ", base).strip()


def _correct_accentuation(text: str) -> str:
    if not text:
        return text
    corrections = {
        "intervencao": "intervenção",
        "intervencoes": "intervenções",
        "questao": "questão",
        "questoes": "questões",
        "explicacao": "explicação",
        "explicacoes": "explicações",
        "aplicacao": "aplicação",
        "revisao": "revisão",
        "ja ": "já ",
        "ate ": "até ",
        "matematica": "matemática",
        "calculo": "cálculo",
        "programacao": "programação",
        "funcoes": "funções",
        "introducao": "introdução",
        "prerequisito": "pré-requisito",
        "prerequisitos": "pré-requisitos",
        "professor": "professor",
    }
    out = text
    for k, v in corrections.items():
        out = re.sub(rf"\b{k}\b", v, out, flags=re.IGNORECASE)
    return out


def _slugify(text: str) -> str:
    normalized = _normalize_text(text)
    return re.sub(r"\s+", "-", normalized)[:80] or "tema"


def _priority_from_count(count: int, total_questions: int) -> str:
    if total_questions <= 0:
        return "media"
    ratio = count / total_questions
    if ratio >= 0.2 or count >= 12:
        return "alta"
    if ratio >= 0.08 or count >= 5:
        return "media"
    return "baixa"


def _resource_templates(subject: str, topic: str, category_label: str) -> List[Dict[str, str]]:
    topic_safe = topic or "tema da disciplina"
    subject_safe = subject.replace("_", " ")
    query = topic_safe.replace(" ", "+")
    subject_query = subject_safe.replace(" ", "+")

    return [
        {
            "type": "video",
            "title": f"Vídeo-aula sugerida: {topic_safe}",
            "description": "Busca pronta no YouTube para selecionar uma aula curta e objetiva.",
            "url": f"https://www.youtube.com/results?search_query={subject_query}+{query}",
            "content": "",
        },
        {
            "type": "pdf",
            "title": f"PDF mastigado de {topic_safe}",
            "description": "Roteiro pronto para gerar um PDF de reforço em 1 página.",
            "url": "",
            "content": (
                f"Título: Revisão rápida - {topic_safe}\n"
                "1) Definição curta\n"
                "2) Regra/princípio central\n"
                "3) Exemplo resolvido passo a passo\n"
                "4) Erros comuns\n"
                "5) Checklist final de estudo\n"
                f"Categoria alvo: {category_label}"
            ),
        },
        {
            "type": "exercises",
            "title": f"Lista guiada de exercícios: {topic_safe}",
            "description": "Sequência curta (fácil -> médio -> aplicação) para reduzir dúvidas recorrentes.",
            "url": "",
            "content": (
                "Bloco A (2 questões): consolidar conceito\n"
                "Bloco B (3 questões): prática padrão\n"
                "Bloco C (2 questões): variações e pegadinhas\n"
                "Fechamento: 1 mini quiz em sala de 5 minutos"
            ),
        },
    ]


DOCUMENT_INTERVENTION_LIBRARY: Dict[str, Dict[str, Any]] = {
    "conceptual_simple": {
        "id": "conceptual_intervention",
        "category": "conceitual",
        "situation": "Dúvida conceitual simples",
        "title": "aprendizagem ativa com explicação guiada",
        "description": "Ação pedagógica voltada ao esclarecimento de conceitos, definições e relações conceituais.",
        "evidence": (
            "Freeman et al. sustentam active learning para desempenho e inventários conceituais; "
            "Ribeiro et al. indicam Peer Instruction para conteúdos conceituais."
        ),
        "evidence_strength": "alta",
        "is_active_methodology": True,
        "active_methodology_type": "active_learning",
        "expected_effect": "Estudantes demonstram compreensão consistente do conceito em pergunta diagnóstica.",
        "literature_basis": [
            "Freeman et al., 2014",
            "Rosenshine, 2012",
            "Novak & Canas, 2008"
        ],
        "embedding_text": (
            "Intervenção indicada quando estudantes apresentam dúvidas conceituais recorrentes, "
            "confusão entre definições, baixa precisão terminológica ou compreensão parcial de conceitos centrais. "
            "Recomenda-se explicação direta, exemplos, contraexemplos, analogias e mapas conceituais."
        ),
        "steps": [
            "explicação breve",
            "analogia ou exemplo simples",
            "pergunta diagnóstica curta",
            "verificação em palavras próprias",
        ],
        "resource": {
            "type": "active_learning_script",
            "title": "Roteiro: explicação ativa + pergunta guiada",
            "description": "Estrutura para tratar uma dúvida conceitual sem entregar apenas uma resposta direta.",
            "url": "",
            "content": (
                "1) Explique o conceito em até 3 frases\n"
                "2) Use uma analogia ou exemplo próximo\n"
                "3) Aplique uma pergunta diagnóstica curta\n"
                "4) Peça que a turma diferencie esse conceito de outro semelhante"
            )
        },
    },
    "partial_understanding": {
        "id": "conceptual_intervention_partial",
        "category": "conceitual",
        "situation": "Dúvida conceitual com compreensão parcial",
        "title": "Peer Instruction adaptada",
        "description": "Ação pedagógica voltada ao esclarecimento de conceitos através de discussão entre pares.",
        "evidence": (
            "Ribeiro et al. descrevem ciclos de teste conceitual, resposta individual, "
            "debate entre pares e nova resposta."
        ),
        "evidence_strength": "alta",
        "is_active_methodology": True,
        "active_methodology_type": "peer_instruction",
        "expected_effect": "Estudantes aumentam taxa de acertos e clareza conceitual após discussão entre pares.",
        "literature_basis": [
            "Ribeiro et al., 2005",
            "Prince, 2004",
            "Freeman et al., 2014"
        ],
        "embedding_text": (
            "Intervenção indicada quando estudantes demonstram compreensão parcial de um conceito, "
            "confusão interpretativa ou dificuldade em explicar o raciocínio. "
            "Recomenda-se peer instruction, think-pair-share e discussão entre pares."
        ),
        "steps": ["resposta individual", "justificativa curta", "comparação de raciocínios", "nova tentativa"],
        "resource": {
            "type": "peer_instruction",
            "title": "Ciclo de Peer Instruction adaptada",
            "description": "Pergunta conceitual objetiva para revisar uma compreensão ainda instável.",
            "url": "",
            "content": (
                "Aplique uma pergunta curta, peça justificativa individual, compare duas respostas possíveis "
                "e reaplique uma questão semelhante após a discussão."
            ),
        },
    },
    "collective_recurrence": {
        "id": "conceptual_intervention_collective",
        "category": "conceitual",
        "situation": "Duvida conceitual recorrente na turma",
        "title": "intervenção coletiva orientada por dados",
        "description": "Ação pedagógica voltada a intervir coletivamente quando muitos estudantes compartilham a mesma dúvida.",
        "evidence": (
            "Freeman et al. associam aprendizagem ativa a melhor desempenho que aulas expositivas; "
            "Ribeiro et al. usam testes conceituais para orientar a acao docente."
        ),
        "evidence_strength": "alta",
        "is_active_methodology": True,
        "active_methodology_type": "active_learning",
        "expected_effect": "Turma demonstra aumento na taxa de acertos em teste conceitual após intervenção.",
        "literature_basis": [
            "Freeman et al., 2014",
            "Ribeiro et al., 2005",
            "Black & Wiliam, 1998"
        ],
        "embedding_text": (
            "Intervenção indicada quando muitos estudantes apresentam a mesma dúvida recorrente. "
            "Recomenda-se mini-aula, revisão coletiva, discussão em grupos e atividades com feedback imediato."
        ),
        "steps": [
            "mini revisão de 10 a 15 minutos",
            "questão conceitual diagnóstica",
            "discussão em grupo se houver respostas divididas",
            "nova tentativa",
        ],
        "resource": {
            "type": "class_intervention",
            "title": "Mini revisão coletiva orientada por dúvidas",
            "description": "Plano curto para transformar recorrência de perguntas em ação de sala.",
            "url": "",
            "content": (
                "Leve exemplos reais das dúvidas da turma, retome o conceito central, aplique uma questão "
                "diagnóstica e promova discussão entre pares se houver divisão."
            ),
        },
    },
    "low_understanding": {
        "id": "reinforcement_intervention",
        "category": "reforco",
        "situation": "Baixa compreensao conceitual",
        "title": "revisitacao do conceito com nova abordagem",
        "description": "Acao pedagogica voltada a consolidar conteudos com baixa compreensao e alta recorrencia.",
        "evidence": (
            "No fluxo de Ribeiro et al., rendimento abaixo de 30% pede revisitar o conceito, "
            "esclarecer duvidas e aplicar nova questao."
        ),
        "evidence_strength": "alta",
        "is_active_methodology": False,
        "active_methodology_type": None,
        "expected_effect": "Estudantes alcancam compreensao basica e conseguem argumentar sobre o conceito.",
        "literature_basis": [
            "Rosenshine, 2012",
            "Black & Wiliam, 1998",
            "Ribeiro et al., 2005"
        ],
        "embedding_text": (
            "Intervenção indicada quando a turma apresenta baixa compreensão, dúvidas recorrentes, "
            "erros repetidos ou lacunas em conteúdos essenciais. "
            "Recomenda-se revisão dirigida, retomada de pré-requisitos, exercícios graduados e feedback imediato."
        ),
        "steps": [
            "voltar ao pre-requisito imediato",
            "reexplicar com linguagem mais simples",
            "usar analogia",
            "aplicar nova pergunta basica",
        ],
        "resource": {
            "type": "reteaching_script",
            "title": "Roteiro de reexplicacao com nova abordagem",
            "description": "Intervenção para quando ainda faltam elementos mínimos para argumentar.",
            "url": "",
            "content": (
                "Nao avance para aplicacoes complexas. Reexplique o conceito-base, mostre um exemplo minimo "
                "e verifique entendimento com uma pergunta direta."
            ),
        },
    },
    "intermediate_understanding": {
        "id": "collaborative_intervention",
        "category": "colaborativa",
        "situation": "Compreensão intermediária da turma",
        "title": "discussão em pequenos grupos",
        "description": "Ação pedagógica que utiliza interação entre estudantes para promover explicação coletiva.",
        "evidence": (
            "Ribeiro et al. indicam discussao em grupos quando acertos ficam entre 30% e 70%, "
            "preferencialmente com estudantes que deram respostas diferentes."
        ),
        "evidence_strength": "alta",
        "is_active_methodology": True,
        "active_methodology_type": "collaborative_learning",
        "expected_effect": "Estudantes chegam a consenso através de discussão e melhoram compreensão mútua.",
        "literature_basis": [
            "Ribeiro et al., 2005",
            "Prince, 2004",
            "Freeman et al., 2014"
        ],
        "embedding_text": (
            "Intervenção indicada quando há compreensão intermediária, respostas divergentes, "
            "baixa participação ou potencial de aprendizagem por discussão entre pares. "
            "Recomenda-se peer instruction, think-pair-share, tutoria entre colegas ou resolução colaborativa."
        ),
        "steps": [
            "formar grupos de 2 a 5 estudantes",
            "misturar respostas diferentes",
            "pedir defesa do raciocinio",
            "reaplicar questao semelhante",
        ],
        "resource": {
            "type": "group_discussion",
            "title": "Discussão entre pares com nova tentativa",
            "description": "Atividade para consolidar conceito quando a turma está dividida.",
            "url": "",
            "content": (
                "Organize duplas ou trios com respostas diferentes. Cada estudante defende sua resposta; "
                "depois o professor reaplica questão semelhante."
            ),
        },
    },
    "high_understanding": {
        "id": "deepening_intervention",
        "category": "aprofundamento",
        "situation": "Alta compreensao da turma",
        "title": "fechamento conceitual breve e avanço",
        "description": "Ação pedagógica voltada a ampliar a complexidade e aplicação de um conteúdo bem compreendido.",
        "evidence": (
            "Na Peer Instruction descrita por Ribeiro et al., rendimento igual ou superior a 70% "
            "indica fechamento dos pontos fundamentais e avanco."
        ),
        "evidence_strength": "alta",
        "is_active_methodology": True,
        "active_methodology_type": "problem_based_learning",
        "expected_effect": "Estudantes conseguem aplicar conceito em problemas complexos e novas situações.",
        "literature_basis": [
            "Hmelo-Silver, 2004",
            "Freeman et al., 2014",
            "Ribeiro et al., 2005"
        ],
        "embedding_text": (
            "Intervenção indicada quando a turma já demonstra boa compreensão básica e pode avançar "
            "para aplicações, problemas complexos, projetos, estudos de caso ou discussões de maior profundidade."
        ),
        "steps": [
            "sintese curta do ponto-chave",
            "registro de erro comum",
            "material complementar para poucos alunos",
            "avanco ao proximo topico",
        ],
        "resource": {
            "type": "closure",
            "title": "Fechamento breve",
            "description": "Síntese para consolidar sem gastar tempo com intervenção longa.",
            "url": "",
            "content": (
                "Explique o ponto central em 2 minutos, mostre um erro comum e indique apoio individual "
                "ou material complementar aos poucos alunos com duvida."
            ),
        },
    },
    "procedural_guided_practice": {
        "id": "procedural_intervention",
        "category": "procedimental",
        "situation": "Duvida procedimental ou de resolucao de exercicio",
        "title": "prática guiada ativa",
        "description": "Ação pedagógica voltada a orientar a execução de procedimentos, métodos e algoritmos.",
        "evidence": (
            "Freeman et al. incluem resolucao de problemas em grupo, worksheets e tutoriais como active learning. "
            "Forca media no mapeamento atual por faltar artigo especifico sobre worked examples/guided practice."
        ),
        "evidence_strength": "media",
        "is_active_methodology": True,
        "active_methodology_type": "guided_practice",
        "expected_effect": "Estudantes conseguem executar procedimento independentemente com compreensão das etapas.",
        "literature_basis": [
            "Freeman et al., 2014",
            "Rosenshine, 2012",
            "Wood, Bruner & Ross, 1976"
        ],
        "embedding_text": (
            "Intervenção indicada quando estudantes compreendem parcialmente o conteúdo, mas apresentam "
            "dificuldade na execução de procedimentos, etapas de cálculo, algoritmos, fórmulas ou métodos. "
            "Recomenda-se resolução guiada, modelagem, checklist e prática supervisionada."
        ),
        "steps": [
            "decompor o exercício em etapas",
            "pedir decisão sobre o próximo passo",
            "oferecer feedback imediato",
            "mostrar a resolução completa apenas ao final",
        ],
        "resource": {
            "type": "guided_practice",
            "title": "Prática guiada por etapas",
            "description": "Roteiro para evitar resolver tudo de uma vez e manter o estudante ativo.",
            "url": "",
            "content": (
                "Divida o problema em blocos. Antes de cada bloco, pergunte qual é o próximo passo e por que. "
                "Corrija o raciocínio, avance gradualmente e feche com uma resolução completa."
            ),
        },
    },
    "prerequisite_gap": {
        "id": "diagnostic_intervention",
        "category": "diagnostica",
        "situation": "Duvida por possivel lacuna de pre-requisito",
        "title": "retomada diagnostica de pre-requisito",
        "description": "Acao pedagogica voltada a identificar o nivel real de compreensao antes de avancar ou revisar.",
        "evidence": (
            "O mapeamento atual sustenta a retomada pela adaptacao ao nivel de compreensao em Peer Instruction, "
            "mas marca forca media/baixa por ainda faltar referencia especifica sobre prior knowledge e scaffolding."
        ),
        "evidence_strength": "media",
        "is_active_methodology": False,
        "active_methodology_type": None,
        "expected_effect": "Professor identifica corretamente se a lacuna esta em pre-requisito ou conteudo atual.",
        "literature_basis": [
            "Black & Wiliam, 1998",
            "Wood, Bruner & Ross, 1976"
        ],
        "embedding_text": (
            "Intervenção indicada quando há incerteza sobre o nível de compreensão da turma, "
            "dúvidas muito variadas, sinais de lacunas anteriores ou baixa confiança na análise automática. "
            "Recomenda-se quiz diagnóstico, sondagem conceitual ou teste rápido de pré-requisitos."
        ),
        "steps": [
            "inferir o pre-requisito ausente",
            "revisar o conceito-base",
            "aplicar pergunta simples de verificacao",
            "retornar ao conteudo principal",
        ],
        "resource": {
            "type": "prerequisite_check",
            "title": "Checklist de pre-requisito",
            "description": "Diagnostico rapido antes de retomar o tema principal.",
            "url": "",
            "content": (
                "Pergunte qual conteudo anterior e necessario, revise esse ponto em poucos minutos "
                "e aplique uma pergunta basica antes de voltar ao topico atual."
            ),
        },
    },
    "metacognitive_intervention": {
        "id": "metacognitive_intervention",
        "category": "metacognitiva",
        "situation": "Duvida vaga ou erro recorrente sem consciencia",
        "title": "intervenção metacognitiva com análise de erro",
        "description": "Ação pedagógica voltada a desenvolver consciência sobre o próprio processo de aprendizagem.",
        "evidence": (
            "Nicol e Macfarlane-Dick relacionam avaliacao formativa e aprendizagem autorregulada, "
            "propondo principios de bom feedback. Hattie e Timperley argumentam que feedback influencia "
            "fortemente aprendizagem e desempenho."
        ),
        "evidence_strength": "alta",
        "is_active_methodology": False,
        "active_methodology_type": None,
        "expected_effect": "Estudante identifica onde travou, qual estrategia falhou e como melhorar.",
        "literature_basis": [
            "Nicol & Macfarlane-Dick, 2006",
            "Hattie & Timperley, 2007"
        ],
        "embedding_text": (
            "Intervenção indicada quando estudantes apresentam dúvidas vagas, baixa autonomia, "
            "dificuldade de identificar o próprio erro ou repetição de estratégias inadequadas. "
            "Recomenda-se análise de erro, autoavaliação, diário de aprendizagem e explicitação do raciocínio."
        ),
        "steps": [
            "pedir que o aluno explique onde travou",
            "comparar com exemplo resolvido",
            "identificar qual estrategia foi usada",
            "propor nova estrategia",
        ],
        "resource": {
            "type": "error_analysis",
            "title": "Roteiro de analise de erro",
            "description": "Estrutura para que o estudante reflita sobre seu processo de aprendizagem.",
            "url": "",
            "content": (
                "1) Aonde voce travou? (Qual etapa?)\n"
                "2) O que tentou fazer naquela etapa?\n"
                "3) Por que acha que nao deu certo?\n"
                "4) O que faria diferente agora?"
            ),
        },
    },
    "formative_assessment_intervention": {
        "id": "formative_assessment_intervention",
        "category": "avaliativa_formativa",
        "situation": "Necessidade de verificar aprendizagem e fornecer feedback imediato",
        "title": "intervenção avaliativa com feedback imediato",
        "description": "Ação pedagógica que usa avaliação durante o processo de ensino para orientar ajustes imediatos.",
        "evidence": (
            "Black e Wiliam mostram que praticas de avaliacao formativa, especialmente com feedback frequente, "
            "podem gerar ganhos substanciais. Hattie e Timperley analisam o impacto do feedback na aprendizagem."
        ),
        "evidence_strength": "alta",
        "is_active_methodology": False,
        "active_methodology_type": None,
        "expected_effect": "Professor consegue decidir se a turma está pronta para avançar ou precisa de revisão.",
        "literature_basis": [
            "Black & Wiliam, 1998",
            "Hattie & Timperley, 2007"
        ],
        "embedding_text": (
            "Intervenção indicada quando o professor precisa verificar aprendizagem durante o processo, "
            "identificar erros persistentes, fornecer feedback imediato ou decidir se a turma pode avançar. "
            "Recomenda-se quiz formativo, pergunta de saída, correção comentada ou rubrica."
        ),
        "steps": [
            "aplicar atividade curta para avaliar compreensao",
            "fornecer feedback imediato",
            "ajustar estrategia de ensino conforme resultado",
            "reavaliar antes de avancar",
        ],
        "resource": {
            "type": "formative_assessment",
            "title": "Quiz formativo com feedback",
            "description": "Instrumento para verificar compreensao e orientar decisoes didaticas.",
            "url": "",
            "content": (
                "Elabore 3 a 5 questões curtas que cubram os pontos principais da aula. "
                "Depois corrija em sala com explicação, não apenas marca certo/errado. "
                "Use os erros para decidir se retoma, avança ou oferece apoio diferenciado."
            ),
        },
    },
    "differentiated_intervention": {
        "id": "differentiated_intervention",
        "category": "adaptativa_diferenciada",
        "situation": "Turma heterogenea com diferentes niveis de compreensao",
        "title": "intervenção adaptativa com trilhas diferenciadas",
        "description": "Ação pedagógica que adapta conteúdo, processo, produto ou apoio conforme diferentes necessidades.",
        "evidence": (
            "Tomlinson descreve a instrucao diferenciada como resposta a diferentes niveis de prontidao, "
            "interesses e perfis de aprendizagem dos estudantes em salas heterogeneas."
        ),
        "evidence_strength": "media_alta",
        "is_active_methodology": False,
        "active_methodology_type": None,
        "expected_effect": "Estudantes trabalham em trilhas adequadas e conseguem avançar sem se entediar ou ficar para trás.",
        "literature_basis": [
            "Tomlinson, 2001",
            "Eikeland & Ohna, 2022"
        ],
        "embedding_text": (
            "Intervenção indicada quando a turma apresenta níveis diferentes de compreensão, "
            "clusters distintos de dúvida, alta variação de desempenho ou necessidade de personalização. "
            "Recomenda-se trilhas por nível, grupos por dificuldade, rotação por estações ou materiais diferenciados."
        ),
        "steps": [
            "diagnosticar niveis de compreensao",
            "formar grupos homogeneos por necessidade",
            "oferecer atividades apropriadas para cada grupo",
            "monitorar progresso e ajustar dinamicamente",
        ],
        "resource": {
            "type": "differentiated_learning",
            "title": "Plano de trilhas diferenciadas",
            "description": "Estrutura para atender alunos com diferentes velocidades e profundidades.",
            "url": "",
            "content": (
                "Trilha A (Reforço): exercícios básicos, revisão de pré-requisito, prática supervisionada.\n"
                "Trilha B (Prática): exercícios intermediários, discussão de exemplos, aplicações.\n"
                "Trilha C (Desafio): problemas complexos, estudo de caso, extensões e variações."
            ),
        },
    },
}

INTERVENTION_LIBRARY = DOCUMENT_INTERVENTION_LIBRARY


def _choose_intervention_profile(
    *,
    question: str,
    topic: str,
    category: str,
    sample_answer: str,
    inferred_context: str,
    count: int,
    total_questions: int,
) -> Tuple[str, Dict[str, Any], List[str]]:
    text = _normalize_text(" ".join([question, topic, category, sample_answer]))
    matched: List[str] = []
    share = (count / total_questions) if total_questions > 0 else 0.0
    is_recurring = count >= 8 or share >= 0.2
    is_intermediate = count >= 5 or share >= 0.08

    prerequisite_terms = [
        "pre requisito",
        "prerequisito",
        "conteudo anterior",
        "nao lembro do anterior",
        "nao sei o basico",
        "depende de que",
        "base para comecar",
    ]
    if any(term in text for term in prerequisite_terms):
        matched.append("sinais de lacuna de pre-requisito ou conteudo anterior ausente")
        return "prerequisite_gap", INTERVENTION_LIBRARY["prerequisite_gap"], matched

    low_understanding_terms = [
        "nao sei nem por onde comecar",
        "nao entendi nada",
        "nao entendi esse conteudo",
        "nao sei o que significa",
        "estou perdido",
        "perdido",
    ]
    if any(term in text for term in low_understanding_terms):
        matched.append("manifestacao de baixa compreensao conceitual")
        return "low_understanding", INTERVENTION_LIBRARY["low_understanding"], matched

    partial_terms = [
        "mais ou menos",
        "acho que",
        "nao sei explicar",
        "sei aplicar as vezes",
        "as vezes",
        "quando muda o exemplo",
        "confund",
        "diferenca entre",
    ]
    if any(term in text for term in partial_terms):
        matched.append("sinais de compreensao parcial ou instavel")
        return "partial_understanding", INTERVENTION_LIBRARY["partial_understanding"], matched

    procedural_terms = [
        "passo a passo",
        "como resolvo",
        "como resolver",
        "resolver essa questao",
        "sei a formula",
        "nao sei aplicar",
        "travei",
        "calcular",
        "calculo",
    ]
    if inferred_context == "programacao":
        matched.append("contexto de programacao tratado como duvida procedimental")
        return "procedural_guided_practice", INTERVENTION_LIBRARY["procedural_guided_practice"], matched
    if category in {"calculo", "exercicio"} or any(term in text for term in procedural_terms):
        matched.append("dificuldade ligada a execucao de procedimento ou resolucao de exercicio")
        return "procedural_guided_practice", INTERVENTION_LIBRARY["procedural_guided_practice"], matched

    if is_recurring:
        matched.append("recorrencia coletiva detectada por volume relativo ou absoluto de perguntas")
        return "collective_recurrence", INTERVENTION_LIBRARY["collective_recurrence"], matched

    if is_intermediate:
        matched.append("recorrencia moderada sugere compreensao intermediaria da turma")
        return "intermediate_understanding", INTERVENTION_LIBRARY["intermediate_understanding"], matched

    if total_questions >= 20 and count <= 2:
        matched.append("duvida pontual em turma com baixo sinal de recorrencia")
        return "high_understanding", INTERVENTION_LIBRARY["high_understanding"], matched

    matched.append("pergunta conceitual simples ou pedido de definicao/explicacao")
    return "conceptual_simple", INTERVENTION_LIBRARY["conceptual_simple"], matched


def _build_intervention_prompt(topic: str, profile: Dict[str, Any]) -> str:
    steps = " + ".join(profile["steps"])
    return (
        f"Aplique uma intervenção de {profile['title']} em {topic}: {steps}. "
        "Use até 20 minutos e finalize com uma evidência observável de entendimento."
    )


def _build_intervention_reason(
    *,
    count: int,
    share: str,
    matched: List[str],
    profile: Dict[str, Any],
    reason_suffix: str,
) -> str:
    trigger_text = "; ".join(matched)
    parts = [
        f"Tema recorrente com {count} ocorrencias ({share}) no periodo atual.",
        f"Criterio usado: {trigger_text}.",
        f"Situacao mapeada: {profile.get('situation', '')}.",
        f"Base pedagogica: {profile.get('evidence', '')}",
        f"Forca da evidencia: {profile.get('evidence_strength', '')}.",
    ]

    # Include literature basis with years when available (e.g. "Freeman et al., 2014" -> "Freeman et al. (2014)").
    literature = profile.get("literature_basis") or []
    if literature:
        formatted: List[str] = []
        for entry in literature:
            entry = (entry or "").strip()
            if not entry:
                continue
            parts_split = [p.strip() for p in re.split(r",\s*", entry) if p.strip()]
            if parts_split and re.match(r"^\d{4}$", parts_split[-1]):
                year = parts_split[-1]
                name = ", ".join(parts_split[:-1]) or entry
                formatted.append(f"{name} ({year})")
            else:
                m = re.search(r"(\d{4})", entry)
                if m:
                    year = m.group(1)
                    name = re.sub(r"[,()]*\s*\d{4}", "", entry).strip().rstrip(",")
                    formatted.append(f"{name} ({year})")
                else:
                    formatted.append(entry)

        if formatted:
            parts.append(f"Referencias: {', '.join(formatted)}.")

    parts.append(reason_suffix or "")
    return " ".join(p for p in parts if p).strip()


def _deterministic_template_index(topic: str, category: str) -> int:
    key = f"{_normalize_text(topic)}|{_normalize_text(category)}"
    score = sum(ord(ch) for ch in key)
    return score % 3


def _dedupe_top_questions(top_questions: List[Dict[str, Any]], limit: int = 6) -> List[Dict[str, Any]]:
    """Mantem apenas a melhor ocorrencia por topico para evitar IDs duplicados."""
    by_topic: Dict[str, Dict[str, Any]] = {}
    for item in top_questions:
        topic = (item.get("topic") or item.get("question") or "").strip()
        if not topic:
            continue
        key = _normalize_text(topic)
        count = int(item.get("count") or 0)
        prev = by_topic.get(key)
        if not prev or count > int(prev.get("count") or 0):
            by_topic[key] = item
    deduped = list(by_topic.values())
    deduped.sort(key=lambda q: int(q.get("count") or 0), reverse=True)
    return deduped[:limit]


FUNCTION_KEYWORDS = ["funcao", "funcoes", "function", "functions"]
PROGRAMMING_HINTS = [
    "python",
    "codigo",
    "programacao",
    "parametro",
    "parametros",
    "argumento",
    "argumentos",
    "retorno",
    "return",
    "def ",
    "variavel",
    "chamar",
    "chamada",
    "assinatura",
    "script",
]
MATH_HINTS = [
    "matematica",
    "dominio",
    "imagem",
    "grafico",
    "equacao",
    "f x",
    "derivada",
    "integral",
    "limite",
    "parabola",
    "raiz",
    "polinomio",
    "seno",
    "cosseno",
]


def _count_hints(text: str, hints: List[str]) -> int:
    return sum(1 for hint in hints if hint in text)


def _infer_functions_context(question: str, topic: str, sample_answer: str) -> str:
    """
    Classifica contexto de "funções" entre programação e matemática.
    Retorna: "programacao", "matematica" ou "" (indefinido).
    """
    question_n = _normalize_text(question)
    topic_n = _normalize_text(topic)
    answer_n = _normalize_text(sample_answer)
    combined_n = " ".join(part for part in [question_n, topic_n, answer_n] if part).strip()

    if not combined_n:
        return ""
    if not any(kw in combined_n for kw in FUNCTION_KEYWORDS):
        return ""

    prog_score = _count_hints(combined_n, PROGRAMMING_HINTS)
    math_score = _count_hints(combined_n, MATH_HINTS)

    # Sinais fortes em resposta com código: "def ..." e "return".
    answer_raw = (sample_answer or "").lower()
    if "def " in answer_raw:
        prog_score += 2
    if "return" in answer_raw:
        prog_score += 1
    if "f(x" in answer_raw or "f(x)" in answer_raw:
        math_score += 1

    if prog_score >= 2 and prog_score > math_score:
        return "programacao"
    if math_score >= 2 and math_score > prog_score:
        return "matematica"
    return ""


def _refine_topic_with_context(question: str, topic: str, sample_answer: str) -> tuple[str, str]:
    """Refina tópico com heurística determinística de contexto pergunta+resposta."""
    inferred = _infer_functions_context(question, topic, sample_answer)
    if not inferred:
        return topic, ""

    topic_n = _normalize_text(topic)
    question_n = _normalize_text(question)

    if inferred == "programacao":
        if "python" in topic_n:
            return topic, inferred
        if "func" in topic_n or "func" in question_n:
            return "Funcoes em Python", inferred
        return topic, inferred

    if inferred == "matematica":
        if "matemat" in topic_n:
            return topic, inferred
        if "func" in topic_n or "func" in question_n:
            return "Funcoes matematicas", inferred
    return topic, inferred


def _load_feedback() -> List[Dict[str, Any]]:
    if not INTERVENTION_FEEDBACK_FILE.exists():
        return []
    try:
        return json.loads(INTERVENTION_FEEDBACK_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_feedback(items: List[Dict[str, Any]]) -> None:
    INTERVENTION_FEEDBACK_FILE.parent.mkdir(parents=True, exist_ok=True)
    INTERVENTION_FEEDBACK_FILE.write_text(
        json.dumps(items, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def _latest_decision_map(user_id: str, subject: str) -> Dict[str, str]:
    feedback = _load_feedback()
    latest: Dict[str, Dict[str, Any]] = {}
    for item in feedback:
        if item.get("user_id") != user_id:
            continue
        if item.get("subject") != subject:
            continue
        suggestion_id = item.get("suggestion_id")
        if not suggestion_id:
            continue
        prev = latest.get(suggestion_id)
        if not prev or item.get("created_at", "") > prev.get("created_at", ""):
            latest[suggestion_id] = item
    return {k: v.get("decision", "") for k, v in latest.items()}


def build_subject_innovation_suggestions(
    *,
    user_id: str,
    subject: str,
    analytics: Dict[str, Any],
    files: List[Dict[str, Any]],
) -> Dict[str, Any]:
    total_questions = int(analytics.get("total_questions", 0) or 0)
    top_questions = analytics.get("top_questions", []) or []

    if not top_questions:
        return {
            "subject": subject,
            "period_days": int(analytics.get("period_days", 30) or 30),
            "suggestions": [],
        }

    decision_map = _latest_decision_map(user_id, subject)

    local_material_names = [
        (f.get("nome") or f.get("name") or "").strip() for f in files if (f.get("nome") or f.get("name"))
    ]

    suggestions: List[Dict[str, Any]] = []
    for q in _dedupe_top_questions(top_questions, limit=6):
        question = (q.get("question") or "").strip()
        sample_answer = (q.get("sample_answer") or "").strip()
        raw_topic = (q.get("topic") or "").strip() or (question or "Tema relevante")
        topic, inferred_context = _refine_topic_with_context(question, raw_topic, sample_answer)
        count = int(q.get("count") or 0)
        category = (q.get("category") or "outros").strip() or "outros"
        profile_key, profile, matched_signals = _choose_intervention_profile(
            question=question,
            topic=topic,
            category=category,
            sample_answer=sample_answer,
            inferred_context=inferred_context,
            count=count,
            total_questions=total_questions,
        )
        suggestion_id = f"{subject.lower()}:{_slugify(topic)}:{profile_key}"
        article_evidence = _article_evidence_for(topic, profile)

        resources: List[Dict[str, str]]
        profile_resource = dict(profile["resource"])
        # work on a shallow copy of profile to avoid mutating the global library
        profile_copy = dict(profile)
        # correct accentuation in profile fields
        for fld in ("title", "description", "evidence", "embedding_text", "expected_effect"):
            if fld in profile_copy and isinstance(profile_copy.get(fld), str):
                profile_copy[fld] = _correct_accentuation(profile_copy[fld])
        if isinstance(profile_resource.get("title"), str):
            profile_resource["title"] = _correct_accentuation(profile_resource["title"])
        if isinstance(profile_resource.get("description"), str):
            profile_resource["description"] = _correct_accentuation(profile_resource["description"])
        if isinstance(profile_resource.get("content"), str):
            profile_resource["content"] = _correct_accentuation(profile_resource["content"])

        matches = [name for name in local_material_names if _normalize_text(topic) in _normalize_text(name)]
        if matches:
            resources = [
                {
                    "type": "existing_material",
                    "title": f"Material ja disponivel: {matches[0]}",
                    "description": "Recomendado para reforco imediato em aula ou monitoria.",
                    "url": "",
                    "content": "",
                },
                profile_resource,
            ]
        else:
            resources = [profile_resource]

        share = f"{(count / total_questions * 100):.1f}%" if total_questions > 0 else "0%"
        reason_suffix = ""
        if inferred_context == "programacao":
            reason_suffix = " Contexto pergunta+resposta indica funcoes em programacao (Python)."
        elif inferred_context == "matematica":
            reason_suffix = " Contexto pergunta+resposta indica funcoes matematicas."
        # correct topic and suggestion-level strings
        topic = _correct_accentuation(topic)
        reason_suffix = _correct_accentuation(reason_suffix)
        suggestion_title = _correct_accentuation(f"{profile_copy.get('situation')}: {topic}")
        prompt_text = _correct_accentuation(_build_intervention_prompt(topic, profile_copy))

        suggestions.append(
            {
                "id": suggestion_id,
                "kind": "duvida",
                "title": suggestion_title,
                "prompt": prompt_text,
                "reason": _correct_accentuation(
                    _build_intervention_reason(
                        count=count,
                        share=share,
                        matched=matched_signals,
                        profile=profile_copy,
                        reason_suffix=reason_suffix,
                    )
                ),
                "priority": _priority_from_count(count, total_questions),
                "related_topic": topic,
                "category": category,
                "resources": resources,
                "article_evidence": article_evidence,
                "teacher_decision": decision_map.get(suggestion_id) or "pendente",
            }
        )

    return {
        "subject": subject,
        "period_days": int(analytics.get("period_days", 30) or 30),
        "suggestions": suggestions,
    }


def save_intervention_feedback(
    *,
    user_id: str,
    subject: str,
    suggestion_id: str,
    decision: str,
) -> Dict[str, Any]:
    if decision not in {"aceitar", "recusar"}:
        raise ValueError("Decisao invalida. Use 'aceitar' ou 'recusar'.")

    created_at = datetime.utcnow().isoformat() + "Z"
    payload = {
        "user_id": user_id,
        "subject": subject,
        "suggestion_id": suggestion_id,
        "decision": decision,
        "created_at": created_at,
    }

    items = _load_feedback()
    items.append(payload)
    _save_feedback(items)
    return payload

