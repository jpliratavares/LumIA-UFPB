import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { getAuthHeaders } from "@/lib/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { ArrowLeft, Lightbulb, Check, X, Filter } from "lucide-react";

interface InnovationResource {
  type: string;
  title: string;
  description: string;
  url: string;
  content: string;
}

interface InnovationSuggestion {
  id: string;
  kind: "duvida" | "abordagem";
  title: string;
  prompt: string;
  reason: string;
  priority: "alta" | "media" | "baixa";
  related_topic: string;
  category: string;
  resources: InnovationResource[];
  teacher_decision: "pendente" | "aceitar" | "recusar";
}

interface InnovationSubject {
  subject: string;
  period_days: number;
  suggestions: InnovationSuggestion[];
}

interface SubjectSuggestionState {
  subject: string;
  mode: "pending" | "accepted" | "exhausted";
  suggestion?: InnovationSuggestion;
}

const PERIOD_OPTIONS = [
  { value: "7", label: "7 dias" },
  { value: "30", label: "30 dias" },
  { value: "90", label: "90 dias" },
] as const;

const Suggestions = () => {
  const navigate = useNavigate();

  const [period, setPeriod] = useState<string>("30");
  const [selectedSubject, setSelectedSubject] = useState<string>("all");
  const [decisionFilter, setDecisionFilter] = useState<string>("all");
  const [priorityFilter, setPriorityFilter] = useState<string>("all");
  const [searchTerm, setSearchTerm] = useState<string>("");

  const [data, setData] = useState<{ subjects: InnovationSubject[] }>({ subjects: [] });
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [decisionLoadingId, setDecisionLoadingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchSuggestions = async () => {
      try {
        setIsLoading(true);
        setError(null);
        const response = await fetch(`/admin/analytics/innovation?period=${period}`, {
          headers: getAuthHeaders(),
        });

        if (!response.ok) {
          if (response.status === 403) {
            setError("Acesso restrito a professores ou administradores.");
          } else {
            setError(`Erro ${response.status}: ${response.statusText}`);
          }
          setData({ subjects: [] });
          return;
        }

        const result = await response.json();
        setData(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Erro ao carregar sugestões");
        setData({ subjects: [] });
      } finally {
        setIsLoading(false);
      }
    };

    fetchSuggestions();
  }, [period]);

  useEffect(() => {
    if (selectedSubject === "all") return;
    const subjectExists = data.subjects.some((item) => item.subject === selectedSubject);
    if (!subjectExists) {
      setSelectedSubject("all");
    }
  }, [data.subjects, selectedSubject]);

  const allSuggestions = useMemo(
    () =>
      data.subjects.flatMap((subjectItem) =>
        subjectItem.suggestions.map((suggestion) => ({
          ...suggestion,
          subject: subjectItem.subject,
        }))
      ),
    [data]
  );

  const subjectStates = useMemo<SubjectSuggestionState[]>(() => {
    const source =
      selectedSubject === "all"
        ? data.subjects
        : data.subjects.filter((s) => s.subject === selectedSubject);

    return source.map((subjectItem) => {
      const accepted = subjectItem.suggestions.find((s) => s.teacher_decision === "aceitar");
      if (accepted) {
        return {
          subject: subjectItem.subject,
          mode: "accepted",
          suggestion: accepted,
        };
      }

      const pending = subjectItem.suggestions.find((s) => s.teacher_decision === "pendente");
      if (pending) {
        return {
          subject: subjectItem.subject,
          mode: "pending",
          suggestion: pending,
        };
      }

      return {
        subject: subjectItem.subject,
        mode: "exhausted",
      };
    });
  }, [data.subjects, selectedSubject]);

  const filteredSubjectStates = useMemo(() => {
    return subjectStates.filter((state) => {
      if (decisionFilter !== "all") {
        if (decisionFilter === "pendente" && state.mode !== "pending") return false;
        if (decisionFilter === "aceitar" && state.mode !== "accepted") return false;
        if (decisionFilter === "recusar" && state.mode !== "exhausted") return false;
      }

      if (state.suggestion && priorityFilter !== "all" && state.suggestion.priority !== priorityFilter) {
        return false;
      }

      if (searchTerm.trim()) {
        const q = searchTerm.toLowerCase();
        const text = [
          state.subject,
          state.suggestion?.title ?? "",
          state.suggestion?.related_topic ?? "",
          state.suggestion?.reason ?? "",
          state.suggestion?.prompt ?? "",
        ]
          .join(" ")
          .toLowerCase();
        if (!text.includes(q)) return false;
      }

      return true;
    });
  }, [subjectStates, decisionFilter, priorityFilter, searchTerm]);

  const stats = useMemo(() => {
    const counts = allSuggestions.reduce(
      (acc, suggestion) => {
        acc[suggestion.teacher_decision] += 1;
        return acc;
      },
      { aceitar: 0, recusar: 0, pendente: 0 }
    );
    const total = allSuggestions.length;
    const accepted = counts.aceitar;
    const rejected = counts.recusar;
    const pending = counts.pendente;
    const acceptanceRate = total > 0 ? Math.round((accepted / total) * 100) : 0;
    return { total, accepted, rejected, pending, acceptanceRate };
  }, [allSuggestions]);

  const hasActiveFilters =
    selectedSubject !== "all" ||
    decisionFilter !== "all" ||
    priorityFilter !== "all" ||
    searchTerm.trim().length > 0;

  const clearFilters = () => {
    setSelectedSubject("all");
    setDecisionFilter("all");
    setPriorityFilter("all");
    setSearchTerm("");
  };

  const handleDecision = async (suggestionId: string, subject: string, decision: "aceitar" | "recusar") => {
    try {
      setDecisionLoadingId(suggestionId);
      const response = await fetch("/admin/analytics/innovation/decision", {
        method: "POST",
        headers: getAuthHeaders(),
        body: JSON.stringify({
          suggestion_id: suggestionId,
          subject,
          decision,
        }),
      });

      if (!response.ok) {
        throw new Error(`Erro ${response.status}`);
      }

      setData((prev) => ({
        subjects: prev.subjects.map((subjectItem) =>
          subjectItem.subject !== subject
            ? subjectItem
            : {
                ...subjectItem,
                suggestions: subjectItem.suggestions.map((sug) =>
                  sug.id === suggestionId ? { ...sug, teacher_decision: decision } : sug
                ),
              }
        ),
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao registrar decisão");
    } finally {
      setDecisionLoadingId(null);
    }
  };

  const subjectOptions = useMemo(() => data.subjects.map((s) => s.subject), [data.subjects]);

  return (
    <div className="min-h-screen bg-background p-6">
      <div className="max-w-6xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate("/analytics")}
            className="flex items-center gap-2"
          >
            <ArrowLeft className="h-4 w-4" />
            Voltar para Analytics
          </Button>
        </div>

        <div className="flex items-center gap-3">
          <Lightbulb className="h-8 w-8 text-primary" />
          <div>
            <h1 className="text-2xl font-bold">Intervenção sugerida</h1>
            <p className="text-sm text-muted-foreground">
              Intervenção e recurso sugeridos com base nas dúvidas da turma.
            </p>
          </div>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Filter className="h-4 w-4" />
              Filtros
            </CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 md:grid-cols-5 gap-3">
            <Select value={period} onValueChange={setPeriod}>
              <SelectTrigger>
                <SelectValue placeholder="Período" />
              </SelectTrigger>
              <SelectContent>
                {PERIOD_OPTIONS.map((opt) => (
                  <SelectItem key={opt.value} value={opt.value}>
                    {opt.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select value={selectedSubject} onValueChange={setSelectedSubject}>
              <SelectTrigger>
                <SelectValue placeholder="Matéria" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Todas as matérias</SelectItem>
                {subjectOptions.map((subject) => (
                  <SelectItem key={subject} value={subject}>
                    {subject.replace(/_/g, " ")}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select value={decisionFilter} onValueChange={setDecisionFilter}>
              <SelectTrigger>
                <SelectValue placeholder="Status" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Todos os status</SelectItem>
                <SelectItem value="pendente">Pendentes</SelectItem>
                <SelectItem value="aceitar">Aceitas</SelectItem>
                <SelectItem value="recusar">Recusadas</SelectItem>
              </SelectContent>
            </Select>

            <Select value={priorityFilter} onValueChange={setPriorityFilter}>
              <SelectTrigger>
                <SelectValue placeholder="Prioridade" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Todas as prioridades</SelectItem>
                <SelectItem value="alta">Alta</SelectItem>
                <SelectItem value="media">Média</SelectItem>
                <SelectItem value="baixa">Baixa</SelectItem>
              </SelectContent>
            </Select>

            <Input
              placeholder="Buscar por tema, título ou motivo"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
          </CardContent>
        </Card>

        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-muted-foreground">Total</p>
              <p className="text-xl font-bold">{stats.total}</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-muted-foreground">Pendentes</p>
              <p className="text-xl font-bold">{stats.pending}</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-muted-foreground">Aceitas</p>
              <p className="text-xl font-bold">{stats.accepted}</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-muted-foreground">Recusadas</p>
              <p className="text-xl font-bold">{stats.rejected}</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-muted-foreground">Taxa de aceite</p>
              <p className="text-xl font-bold">{stats.acceptanceRate}%</p>
            </CardContent>
          </Card>
        </div>

        {isLoading ? (
          <Card>
            <CardContent className="py-12 text-center text-muted-foreground">Carregando...</CardContent>
          </Card>
        ) : error ? (
          <Card className="border-destructive">
            <CardContent className="py-8 text-center text-destructive">{error}</CardContent>
          </Card>
        ) : filteredSubjectStates.length === 0 ? (
          <Card>
            <CardContent className="py-12 text-center text-muted-foreground">
              <p>Nenhuma sugestão encontrada com os filtros atuais.</p>
              {hasActiveFilters && (
                <div className="mt-4">
                  <Button variant="outline" size="sm" onClick={clearFilters}>
                    Limpar filtros e mostrar fila
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-4">
            {filteredSubjectStates.map((state) => {
              if (state.mode === "exhausted") {
                return (
                  <Card key={state.subject}>
                    <CardHeader>
                      <CardTitle className="flex items-center justify-between gap-2 text-base">
                        <span>{state.subject.replace(/_/g, " ")}</span>
                        <Badge variant="outline">Fila de sugestões encerrada</Badge>
                      </CardTitle>
                    </CardHeader>
                    <CardContent>
                      <p className="text-sm text-muted-foreground">
                        Todas as sugestões desta matéria foram recusadas. Nenhuma nova sugestão será mostrada automaticamente.
                      </p>
                    </CardContent>
                  </Card>
                );
              }

              const sug = state.suggestion;
              if (!sug) return null;
              const primaryResource = sug.resources[0];

              return (
                <Card key={sug.id}>
                  <CardHeader>
                    <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
                      <span>{sug.title}</span>
                      <div className="flex items-center gap-2">
                        <Badge variant="outline">{state.subject.replace(/_/g, " ")}</Badge>
                        <Badge variant="outline">Prioridade {sug.priority}</Badge>
                        <Badge variant="secondary">{sug.related_topic}</Badge>
                      </div>
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <p className="text-sm text-muted-foreground">{sug.reason}</p>
                    <p className="text-sm">{sug.prompt}</p>

                    <div className="space-y-2">
                      <p className="text-xs font-medium text-muted-foreground">Recurso sugerido</p>
                      {primaryResource && (
                        <div className="rounded-md bg-muted/50 px-3 py-2">
                          <p className="text-sm font-medium">{primaryResource.title}</p>
                          <p className="text-xs text-muted-foreground">{primaryResource.description}</p>
                          {primaryResource.url && (
                            <a
                              href={primaryResource.url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-xs text-primary underline"
                            >
                              Abrir recurso
                            </a>
                          )}
                          {primaryResource.content && (
                            <pre className="mt-2 whitespace-pre-wrap text-xs text-muted-foreground">
                              {primaryResource.content}
                            </pre>
                          )}
                        </div>
                      )}
                      {!primaryResource && (
                        <div className="rounded-md bg-muted/50 px-3 py-2">
                          <p className="text-sm text-muted-foreground">
                            Nenhum recurso específico foi sugerido para esta intervenção.
                          </p>
                        </div>
                      )}
                    </div>

                    {state.mode === "accepted" ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => handleDecision(sug.id, state.subject, "recusar")}
                          disabled={decisionLoadingId === sug.id}
                        >
                          Gerar nova intervenção
                        </Button>
                        <Badge variant="secondary">Status: aceitar</Badge>
                        <p className="text-xs text-muted-foreground">
                          Intervenção aceita. Para gerar nova sugestão, esta será recusada.
                        </p>
                      </div>
                    ) : (
                      <div className="flex flex-wrap items-center gap-2">
                        <Button
                          size="sm"
                          onClick={() => handleDecision(sug.id, state.subject, "aceitar")}
                          disabled={decisionLoadingId === sug.id}
                          className="gap-1"
                        >
                          <Check className="h-4 w-4" />
                          Vou aplicar
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleDecision(sug.id, state.subject, "recusar")}
                          disabled={decisionLoadingId === sug.id}
                          className="gap-1"
                        >
                          <X className="h-4 w-4" />
                          Não vou aplicar
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => handleDecision(sug.id, state.subject, "recusar")}
                          disabled={decisionLoadingId === sug.id}
                        >
                          Gerar nova intervenção
                        </Button>
                        <Badge variant="secondary">Status: pendente</Badge>
                      </div>
                    )}
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};

export default Suggestions;
