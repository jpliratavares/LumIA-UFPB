import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, BookOpen, Download, MessageSquare, Percent, TrendingUp, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  AnalyticsDashboard,
  SubjectAnalytics,
  exportSubjectAnalytics,
  fetchAnalyticsDashboard,
  fetchSubjectAnalytics,
} from "@/lib/api";
import { AnalyticsDashboardCard } from "@/components/analytics/AnalyticsDashboardCard";
import { DisciplineSelector } from "@/components/analytics/DisciplineSelector";
import { DOKDistribution } from "@/components/analytics/DOKDistribution";
import { ThemeAnalytics } from "@/components/analytics/ThemeAnalytics";
import { ActivityTimeline } from "@/components/analytics/ActivityTimeline";
import { QuestionEvidencePanel } from "@/components/analytics/QuestionEvidencePanel";
import { AlertsPanel } from "@/components/analytics/AlertsPanel";
import { DOKTimeline } from "@/components/analytics/DOKTimeline";
import { StudentDOKHistory } from "@/components/analytics/StudentDOKHistory";

const PERIOD_OPTIONS = [
  { value: "7", label: "7 dias" },
  { value: "30", label: "30 dias" },
  { value: "90", label: "90 dias" },
];

function formatConfidence(value?: number | null): string {
  return typeof value === "number" ? `${Math.round(value * 100)}%` : "Sem dados";
}

function formatDominantDok(level?: number | null, label?: string | null): string {
  return level ? `${label ?? "DOK predominante"} (DOK ${level})` : "Sem dados";
}

function SummaryMetric({ label, value, detail }: {
  label: string;
  value: string | number;
  detail?: string;
}) {
  return (
    <div className="rounded-md border bg-background p-3">
      <p className="text-xs font-medium uppercase tracking-normal text-muted-foreground">{label}</p>
      <p className="mt-1 text-lg font-semibold leading-6 tabular-nums">{value}</p>
      {detail && <p className="mt-1 text-xs leading-4 text-muted-foreground">{detail}</p>}
    </div>
  );
}

export default function Analytics() {
  const navigate = useNavigate();
  const isStudentSession = sessionStorage.getItem("user_role") === "student";
  const [period, setPeriod] = useState("30");
  const [dashboard, setDashboard] = useState<AnalyticsDashboard | null>(null);
  const [selectedSubject, setSelectedSubject] = useState("");
  const [subjectDetails, setSubjectDetails] = useState<SubjectAnalytics | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSubjectLoading, setIsSubjectLoading] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const selectedSubjectRef = useRef(selectedSubject);
  const subjectRequestRef = useRef(0);

  const resetDependentState = useCallback(() => {
    subjectRequestRef.current += 1;
    setSubjectDetails(null);
    setError(null);
  }, []);

  const handleSubjectChange = useCallback((subjectRef: string) => {
    if (subjectRef === selectedSubjectRef.current) return;
    resetDependentState();
    selectedSubjectRef.current = subjectRef;
    setSelectedSubject(subjectRef);
  }, [resetDependentState]);

  const handlePeriodChange = useCallback((nextPeriod: string) => {
    if (nextPeriod === period) return;
    resetDependentState();
    setPeriod(nextPeriod);
  }, [period, resetDependentState]);

  const handleExport = useCallback(async () => {
    if (!selectedSubject || isExporting) return;
    setIsExporting(true);
    setError(null);
    try {
      await exportSubjectAnalytics(selectedSubject, period);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao exportar relatorio");
    } finally {
      setIsExporting(false);
    }
  }, [isExporting, period, selectedSubject]);

  useEffect(() => {
    if (isStudentSession) {
      setIsLoading(false);
      return;
    }
    let active = true;
    setIsLoading(true);
    setError(null);
    fetchAnalyticsDashboard(period)
      .then((result) => {
        if (!active) return;
        setDashboard(result);
        const nextSubject = result.subjects.some((subject) => subject.subject_ref === selectedSubjectRef.current)
          ? selectedSubjectRef.current
          : result.subjects[0]?.subject_ref ?? "";
        if (nextSubject !== selectedSubjectRef.current) {
          resetDependentState();
          selectedSubjectRef.current = nextSubject;
          setSelectedSubject(nextSubject);
        }
      })
      .catch((err) => {
        if (!active) return;
        setDashboard(null);
        setSubjectDetails(null);
        setError(err instanceof Error ? err.message : "Erro ao carregar analytics");
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isStudentSession, period, resetDependentState]);

  useEffect(() => {
    if (isStudentSession) return;
    const requestId = ++subjectRequestRef.current;
    if (!selectedSubject) {
      setSubjectDetails(null);
      return;
    }
    setIsSubjectLoading(true);
    fetchSubjectAnalytics(selectedSubject, period)
      .then((result) => {
        if (requestId !== subjectRequestRef.current) return;
        setSubjectDetails(result);
        setError(null);
      })
      .catch((err) => {
        if (requestId === subjectRequestRef.current) {
          setSubjectDetails(null);
          setError(err instanceof Error ? err.message : "Erro ao carregar disciplina");
        }
      })
      .finally(() => {
        if (requestId === subjectRequestRef.current) {
          setIsSubjectLoading(false);
        }
      });
  }, [isStudentSession, period, selectedSubject]);

  const subject = useMemo(
    () => dashboard?.subjects.find((item) => item.subject_ref === selectedSubject),
    [dashboard, selectedSubject]
  );

  const aggregate = subjectDetails ?? subject;
  const dashboardDominantDok = formatDominantDok(
    dashboard?.totals.dominant_dok_level,
    dashboard?.totals.dominant_dok_label,
  );
  const aggregateDominantDok = formatDominantDok(
    aggregate?.dominant_dok_level,
    aggregate?.dominant_dok_label,
  );
  const hasAggregateEvidence = (aggregate?.academic_interactions ?? 0) > 0;

  if (isStudentSession) {
    return (
      <main className="mx-auto flex min-h-screen w-full max-w-2xl items-center px-4 py-8">
        <Card className="w-full border-destructive">
          <CardContent className="space-y-4 py-8 text-center">
            <p className="text-sm text-destructive">Acesso restrito a docentes e administradores.</p>
            <Button onClick={() => navigate("/dashboard")}>Voltar ao painel</Button>
          </CardContent>
        </Card>
      </main>
    );
  }

  return (
    <div className="min-h-screen bg-background">
      <main className="mx-auto flex w-full max-w-7xl flex-col gap-5 px-4 py-4 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="ghost" size="sm" onClick={() => navigate("/dashboard")}>
            <ArrowLeft className="mr-2 h-4 w-4" />
            Voltar
          </Button>
          <div className="flex items-center gap-2">
            {PERIOD_OPTIONS.map((option) => (
              <Button
                key={option.value}
                variant={period === option.value ? "default" : "outline"}
                size="sm"
                onClick={() => handlePeriodChange(option.value)}
              >
                {option.label}
              </Button>
            ))}
          </div>
        </div>

        <header className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-normal">Analytics pedagogico</h1>
          <p className="text-sm text-muted-foreground">
            Evidencias cognitivas agregadas por disciplina e historico DOK persistido.
          </p>
        </header>

        {isLoading ? (
          <Card><CardContent className="py-10 text-center text-muted-foreground">Carregando analytics...</CardContent></Card>
        ) : error ? (
          <Card className="border-destructive"><CardContent className="py-8 text-center text-destructive">{error}</CardContent></Card>
        ) : !dashboard || dashboard.subjects.length === 0 ? (
          <Card><CardContent className="py-10 text-center text-muted-foreground">Nenhuma evidencia academica encontrada para suas disciplinas.</CardContent></Card>
        ) : (
          <>
            <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
              <AnalyticsDashboardCard title="Total de estudantes" value={dashboard.totals.students} icon={Users} />
              <AnalyticsDashboardCard title="Total de interacoes" value={dashboard.totals.academic_interactions} icon={MessageSquare} />
              <AnalyticsDashboardCard title="Total de disciplinas" value={dashboard.totals.subjects} icon={BookOpen} />
              <AnalyticsDashboardCard
                title="DOK predominante da turma"
                value={dashboardDominantDok}
                detail={dashboard?.totals.dominant_dok_description ?? undefined}
                icon={TrendingUp}
              />
              <AnalyticsDashboardCard
                title="Media geral de confianca"
                value={formatConfidence(dashboard.totals.average_confidence)}
                icon={Percent}
              />
            </section>

            <section className="grid gap-4 lg:grid-cols-[minmax(260px,340px)_1fr]">
              <div className="space-y-4">
                <DisciplineSelector subjects={dashboard.subjects} value={selectedSubject} onChange={handleSubjectChange} />
                {hasAggregateEvidence && aggregate?.dok_distribution && <DOKDistribution distribution={aggregate.dok_distribution} />}
              </div>

              <div className="space-y-4">
                {isSubjectLoading ? (
                  <Card><CardContent className="py-8 text-center text-muted-foreground">Carregando disciplina...</CardContent></Card>
                ) : aggregate ? (
                  hasAggregateEvidence ? (
                    <div className="space-y-4">
                      <Card>
                        <CardHeader>
                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <CardTitle className="text-base">Resumo da disciplina</CardTitle>
                            {subjectDetails && (
                              <Button variant="outline" size="sm" onClick={handleExport} disabled={isExporting} className="gap-2">
                                <Download className="h-4 w-4" />
                                {isExporting ? "Exportando" : "Exportar JSON"}
                              </Button>
                            )}
                          </div>
                        </CardHeader>
                        <CardContent className="grid gap-3 text-sm sm:grid-cols-2 xl:grid-cols-4">
                          <SummaryMetric label="Alunos" value={aggregate.students ?? 0} />
                          <SummaryMetric label="Perguntas" value={aggregate.academic_interactions ?? 0} />
                          <SummaryMetric
                            label="DOK predominante"
                            value={aggregateDominantDok}
                            detail={aggregate.dominant_dok_description ?? undefined}
                          />
                          <SummaryMetric
                            label="Confianca media"
                            value={formatConfidence(aggregate.average_confidence)}
                          />
                        </CardContent>
                      </Card>
                      {subjectDetails && <AlertsPanel alerts={subjectDetails.alerts} />}
                      {subjectDetails && <QuestionEvidencePanel evidence={subjectDetails.question_evidence} />}
                      <div className="grid gap-4 xl:grid-cols-2">
                        <DOKDistribution distribution={aggregate.dok_distribution ?? {}} />
                        {subjectDetails && <ThemeAnalytics themes={subjectDetails.themes} />}
                        {subjectDetails && <ActivityTimeline activity={subjectDetails.activity} metrics={subjectDetails.activity_metrics} />}
                        {subjectDetails && <DOKTimeline timeline={subjectDetails.dok_timeline} />}
                      </div>
                      {subjectDetails && <StudentDOKHistory students={subjectDetails.student_dok_history} />}
                    </div>
                  ) : (
                    <Card>
                      <CardContent className="py-10 text-center text-sm text-muted-foreground">
                        Ainda nao existem evidencias suficientes para gerar um relatorio pedagogico confiavel.
                      </CardContent>
                    </Card>
                  )
                ) : null}
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
