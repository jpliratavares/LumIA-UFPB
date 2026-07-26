import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, BookOpen, Brain, MessageSquare, Users } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  AnalyticsDashboard,
  AnalyticsStudent,
  PedagogicalReport,
  fetchAnalyticsDashboard,
  fetchAnalyticsStudents,
  fetchPedagogicalReport,
  rebuildPedagogicalReport,
} from "@/lib/api";
import { AnalyticsDashboardCard } from "@/components/analytics/AnalyticsDashboardCard";
import { DisciplineSelector } from "@/components/analytics/DisciplineSelector";
import { StudentSelector } from "@/components/analytics/StudentSelector";
import { DOKDistribution } from "@/components/analytics/DOKDistribution";
import { ThemeAnalytics } from "@/components/analytics/ThemeAnalytics";
import { ActivityTimeline } from "@/components/analytics/ActivityTimeline";
import { PedagogicalSummary } from "@/components/analytics/PedagogicalSummary";
import { AlertsPanel } from "@/components/analytics/AlertsPanel";

const PERIOD_OPTIONS = [
  { value: "7", label: "7 dias" },
  { value: "30", label: "30 dias" },
  { value: "90", label: "90 dias" },
];

export default function Analytics() {
  const navigate = useNavigate();
  const isStudentSession = sessionStorage.getItem("user_role") === "student";
  const [period, setPeriod] = useState("30");
  const [dashboard, setDashboard] = useState<AnalyticsDashboard | null>(null);
  const [selectedSubject, setSelectedSubject] = useState("");
  const [students, setStudents] = useState<AnalyticsStudent[]>([]);
  const [selectedProfile, setSelectedProfile] = useState("");
  const [report, setReport] = useState<PedagogicalReport | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRebuilding, setIsRebuilding] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const selectedSubjectRef = useRef(selectedSubject);
  const studentsRequestRef = useRef(0);
  const reportRequestRef = useRef(0);

  const resetDependentState = useCallback(() => {
    studentsRequestRef.current += 1;
    reportRequestRef.current += 1;
    setStudents([]);
    setSelectedProfile("");
    setReport(null);
    setError(null);
    setIsRebuilding(false);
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

  const handleProfileChange = useCallback((profileId: string) => {
    reportRequestRef.current += 1;
    setSelectedProfile(profileId);
    setReport(null);
    setError(null);
  }, []);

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
        setStudents([]);
        setReport(null);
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
    const requestId = ++studentsRequestRef.current;
    if (!selectedSubject) {
      setStudents([]);
      setSelectedProfile("");
      return;
    }
    fetchAnalyticsStudents(selectedSubject, period)
      .then((result) => {
        if (requestId !== studentsRequestRef.current) return;
        setStudents(result.students);
        setSelectedProfile(result.students[0]?.profile_id ?? "");
        setError(null);
      })
      .catch((err) => {
        if (requestId === studentsRequestRef.current) {
          setError(err instanceof Error ? err.message : "Erro ao carregar estudantes");
        }
      });
  }, [isStudentSession, period, selectedSubject]);

  useEffect(() => {
    if (isStudentSession) return;
    const requestId = ++reportRequestRef.current;
    if (!selectedSubject || !selectedProfile) {
      setReport(null);
      return;
    }
    fetchPedagogicalReport(selectedSubject, selectedProfile, period)
      .then((result) => {
        if (requestId !== reportRequestRef.current) return;
        setReport(result);
        setError(null);
      })
      .catch((err) => {
        if (requestId === reportRequestRef.current) {
          setError(err instanceof Error ? err.message : "Erro ao carregar relatorio");
        }
      });
  }, [isStudentSession, period, selectedSubject, selectedProfile]);

  const subject = useMemo(
    () => dashboard?.subjects.find((item) => item.subject_ref === selectedSubject),
    [dashboard, selectedSubject]
  );

  const handleRebuild = async () => {
    if (!selectedSubject || !selectedProfile) return;
    const requestId = ++reportRequestRef.current;
    setIsRebuilding(true);
    try {
      const result = await rebuildPedagogicalReport(selectedSubject, selectedProfile, period);
      if (requestId !== reportRequestRef.current) return;
      setReport(result);
      setError(null);
    } catch (err) {
      if (requestId === reportRequestRef.current) {
        setError(err instanceof Error ? err.message : "Erro ao reconstruir relatorio");
      }
    } finally {
      if (requestId === reportRequestRef.current) setIsRebuilding(false);
    }
  };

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
            Evidencias cognitivas por disciplina, estudante e historico DOK persistido.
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
            <section className="grid gap-3 md:grid-cols-4">
              <AnalyticsDashboardCard title="Disciplinas" value={dashboard.totals.subjects} icon={BookOpen} />
              <AnalyticsDashboardCard title="Estudantes" value={dashboard.totals.students} icon={Users} />
              <AnalyticsDashboardCard title="Interacoes academicas" value={dashboard.totals.academic_interactions} icon={MessageSquare} />
              <AnalyticsDashboardCard title="Versao" value={dashboard.analytics_version.replace("pedagogical_", "")} icon={Brain} />
            </section>

            <section className="grid gap-4 lg:grid-cols-[minmax(260px,340px)_1fr]">
              <div className="space-y-4">
                <DisciplineSelector subjects={dashboard.subjects} value={selectedSubject} onChange={handleSubjectChange} />
                <StudentSelector students={students} value={selectedProfile} onChange={handleProfileChange} />
                {subject?.dok_distribution && <DOKDistribution distribution={subject.dok_distribution} />}
              </div>

              <div className="space-y-4">
                <PedagogicalSummary report={report} onRebuild={handleRebuild} isRebuilding={isRebuilding} />
                {report && (
                  <div className="space-y-4">
                    <div className="grid gap-3 border-y py-3 text-sm sm:grid-cols-2 xl:grid-cols-4">
                      <div><p className="text-muted-foreground">DOK dominante</p><p className="font-medium">{report.dominant_dok_level ? `DOK ${report.dominant_dok_level}` : "Sem dados"}</p></div>
                      <div><p className="text-muted-foreground">Tendencia cognitiva</p><p className="font-medium">{report.cognitive_progression.label}</p></div>
                      <div><p className="text-muted-foreground">DOK por nivel</p><p className="font-medium">{[1, 2, 3, 4].map((level) => `${level}: ${report.dok_percentages[String(level)] ?? 0}%`).join(" | ")}</p></div>
                      <div><p className="text-muted-foreground">Atividade semanal</p><p className="font-medium">{report.activity_metrics.frequency_per_week} interacoes</p></div>
                    </div>
                    <div className="grid gap-4 xl:grid-cols-2">
                    <DOKDistribution distribution={report.dok_distribution} />
                    <AlertsPanel alerts={report.alerts} />
                    <ThemeAnalytics themes={report.themes} />
                    <ActivityTimeline activity={report.activity} metrics={report.activity_metrics} />
                    </div>
                  </div>
                )}
              </div>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
