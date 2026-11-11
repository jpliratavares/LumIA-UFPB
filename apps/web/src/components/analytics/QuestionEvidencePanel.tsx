import { ChevronDown, MessageSquareText } from "lucide-react";
import { useState } from "react";
import type { QuestionEvidence } from "@/lib/api";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

function formatDate(timestamp: number): string {
  return new Date(timestamp * 1000).toLocaleDateString("pt-BR");
}

function formatDateTime(timestamp: number): string {
  return new Date(timestamp * 1000).toLocaleString("pt-BR");
}

function formatConfidence(value: number): string {
  return `${Math.round(value * 100)}%`;
}

function formatSeconds(value?: number | null): string {
  return typeof value === "number" ? `${value.toFixed(2)}s` : "Nao registrado";
}

function formatNumber(value?: number | null): string {
  return typeof value === "number" ? String(value) : "Nao registrado";
}

function formatScore(value?: number | null): string {
  return typeof value === "number" ? value.toFixed(3) : "Nao registrado";
}

function fallback(value?: string | number | null): string {
  return value === null || value === undefined || value === "" ? "Nao registrado" : String(value);
}

function formatList(values?: string[] | null): string {
  return values && values.length > 0 ? values.join(", ") : "Nao registrado";
}

function sourceLabel(source?: string | null): string {
  const labels: Record<string, string> = {
    groq: "Modelo",
    heuristic: "Heuristica",
    legacy: "Legado",
    test: "Teste",
  };
  return source ? labels[source] ?? source : "Sem origem";
}

function EvidenceField({ label, value }: {
  label: string;
  value?: string | number | null;
}) {
  return (
    <div className="min-w-0 rounded-md border bg-background p-3">
      <p className="text-xs font-medium uppercase tracking-normal text-muted-foreground">{label}</p>
      <p className="mt-1 break-words text-sm leading-5">{fallback(value)}</p>
    </div>
  );
}

export function QuestionEvidencePanel({ evidence }: {
  evidence: QuestionEvidence[];
}) {
  const [filter, setFilter] = useState("all");
  const known = evidence.filter((item) => Boolean(item.evidence_sufficiency));
  const insufficient = known.filter((item) => item.evidence_sufficiency === "insufficient").length;
  const displayed = filter === "all" ? evidence : evidence.filter((item) =>
    filter === "unclassified" ? !item.evidence_sufficiency : item.evidence_sufficiency === filter
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <MessageSquareText className="h-4 w-4 shrink-0" />
          Perguntas analisadas
        </CardTitle>
        <CardDescription>
          Classificacoes DOK e evidencias das interacoes recentes. A demanda DOK nao mede dominio individual.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="mb-4 flex flex-wrap items-center gap-2 text-xs">
          <Badge variant="secondary">{known.length} com analise de evidencia</Badge>
          <Badge variant="outline">{insufficient} pedidos sem evidencia suficiente</Badge>
          <Badge variant="outline">{evidence.length - known.length} sem classificacao de evidencia</Badge>
          <label htmlFor="evidence-filter" className="ml-auto text-muted-foreground">Filtrar</label>
          <select id="evidence-filter" className="rounded-md border bg-background p-2" value={filter} onChange={(event) => setFilter(event.target.value)}>
            <option value="all">Todas</option>
            <option value="insufficient">Evidencia insuficiente</option>
            <option value="partial_evidence">Tentativa observada</option>
            <option value="declared_difficulty">Duvida declarada</option>
            <option value="context_dependent">Depende do contexto</option>
            <option value="undetermined">Indeterminada</option>
            <option value="unclassified">Legado / nao classificada</option>
          </select>
        </div>
        {displayed.length === 0 ? (
          <p className="py-4 text-sm text-muted-foreground">
            Nao ha interacoes para o filtro selecionado neste periodo.
          </p>
        ) : (
          <Accordion type="single" collapsible className="space-y-2">
            {displayed.map((item) => (
              <AccordionItem
                key={item.interaction_id}
                value={item.interaction_id}
                className="rounded-md border px-3"
              >
                <AccordionTrigger className="gap-3 py-3 text-left hover:no-underline [&>svg]:hidden">
                  <div className="grid min-w-0 flex-1 gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="secondary">DOK {item.dok_level}</Badge>
                      <Badge variant="outline">Confianca {formatConfidence(item.dok_confidence)}</Badge>
                      {item.theme && <Badge variant="outline">{item.theme}</Badge>}
                      <span className="text-xs text-muted-foreground">{formatDate(item.timestamp)}</span>
                    </div>
                    <p className="line-clamp-2 text-sm font-medium leading-5">{item.question}</p>
                    <p className="text-xs text-muted-foreground">
                      {sourceLabel(item.dok_source)} - {item.evidence_sufficiency || "sem analise de evidencia"}
                    </p>
                  </div>
                  <ChevronDown className="h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-200" />
                </AccordionTrigger>
                <AccordionContent className="space-y-3 pb-3">
                  <div className="space-y-2">
                    <p className="text-xs font-medium uppercase tracking-normal text-muted-foreground">
                      Resumo da classificacao
                    </p>
                    <div className="grid gap-2 sm:grid-cols-3">
                      <EvidenceField label="DOK" value={`DOK ${item.dok_level}`} />
                      <EvidenceField label="Confianca" value={formatConfidence(item.dok_confidence)} />
                      <EvidenceField label="Origem" value={sourceLabel(item.dok_source)} />
                    </div>
                  </div>

                  <div className="rounded-md bg-muted/50 p-3">
                    <p className="text-xs font-medium uppercase tracking-normal text-muted-foreground">
                      Justificativa da classificacao
                    </p>
                    <p className="mt-1 text-sm leading-6">
                      {fallback(item.dok_rationale)}
                    </p>
                  </div>

                  <div className="space-y-2">
                    <p className="text-xs font-medium uppercase tracking-normal text-muted-foreground">
                      Evidencias persistidas
                    </p>
                    <div className="grid gap-2 sm:grid-cols-2">
                      <EvidenceField label="Pergunta original" value={item.question} />
                      <EvidenceField label="Disciplina" value={item.discipline} />
                      <EvidenceField label="Unidade/conteudo" value={item.course_unit} />
                      <EvidenceField label="Topico da disciplina" value={item.course_topic} />
                      <EvidenceField label="Tema" value={item.theme} />
                      <EvidenceField label="Interacao" value={item.interaction_id} />
                      <EvidenceField label="Intencao" value={item.evidence_intent} />
                      <EvidenceField label="Suficiencia de evidencia" value={item.evidence_sufficiency} />
                      <EvidenceField label="Estrategia pedagogica" value={item.pedagogical_strategy} />
                      <EvidenceField label="Justificativa da evidencia" value={item.evidence_rationale} />
                    </div>
                  </div>

                  <div className="space-y-2">
                    <p className="text-xs font-medium uppercase tracking-normal text-muted-foreground">
                      Evidencias RAG
                    </p>
                    <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                      <EvidenceField label="Material utilizado" value={formatList(item.material_used)} />
                      <EvidenceField label="Documentos recuperados" value={formatList(item.rag_sources)} />
                      <EvidenceField label="Quantidade recuperada" value={formatNumber(item.rag_retrieved_document_count)} />
                      <EvidenceField label="Score superior" value={formatScore(item.rag_top_score)} />
                    </div>
                    {item.rag_evidence && item.rag_evidence.length > 0 ? (
                      <div className="space-y-2">
                        {item.rag_evidence.slice(0, 3).map((hit, index) => (
                          <div key={`${hit.source ?? "rag"}-${index}`} className="rounded-md border bg-background p-3">
                            <p className="text-xs font-medium uppercase tracking-normal text-muted-foreground">
                              {fallback(hit.source)} {typeof hit.score === "number" ? `- score ${hit.score.toFixed(3)}` : ""}
                            </p>
                            <p className="mt-1 line-clamp-3 text-sm leading-5">{fallback(hit.text)}</p>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-sm text-muted-foreground">Nao registrado</p>
                    )}
                  </div>

                  <div className="space-y-2">
                    <p className="text-xs font-medium uppercase tracking-normal text-muted-foreground">
                      Metadados da classificacao
                    </p>
                    <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
                      <EvidenceField label="Modelo classificador" value={item.dok_classifier_model} />
                      <EvidenceField label="Modelo resposta" value={item.answer_model} />
                      <EvidenceField label="Provider" value={item.provider} />
                      <EvidenceField label="Temperatura" value={item.temperature} />
                      <EvidenceField label="Metodologia DOK" value={item.dok_methodology_version} />
                      <EvidenceField label="Prompt DOK" value={item.dok_prompt_version} />
                      <EvidenceField label="Versao do avaliador de evidencia" value={item.evidence_version} />
                      <EvidenceField label="Seletor de contexto DOK" value={item.dok_context_source} />
                      <EvidenceField label="Mensagens contextuais" value={item.dok_context_messages} />
                      <EvidenceField label="Versao LumIA" value={item.lumia_version} />
                      <EvidenceField label="Trace ID" value={item.trace_id} />
                      <EvidenceField label="Tempo classificacao" value={formatSeconds(item.classification_time_seconds)} />
                      <EvidenceField label="Tempo resposta total" value={formatSeconds(item.total_response_time_seconds)} />
                      <EvidenceField label="Tempo RAG" value={formatSeconds(item.rag_retrieval_time_seconds)} />
                      <EvidenceField label="Tokens estimados" value={formatNumber(item.estimated_total_tokens)} />
                      <EvidenceField label="Data" value={formatDateTime(item.timestamp)} />
                    </div>
                  </div>
                </AccordionContent>
              </AccordionItem>
            ))}
          </Accordion>
        )}
      </CardContent>
    </Card>
  );
}
