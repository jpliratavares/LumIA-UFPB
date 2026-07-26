import { useEffect, useMemo, useState } from "react";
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
  const [period, setPeriod] = useState("30");
  const [dashboard, setDashboard] = useState<AnalyticsDashboard | null>(null);
  const [selectedSubject, setSelectedSubject] = useState("");
  const [students, setStudents] = useState<AnalyticsStudent[]>([]);
  const [selectedProfile, setSelectedProfile] = useState("");
  const [report, setReport] = useState<PedagogicalReport | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRebuilding, setIsRebuilding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setIsLoading(true);
    setError(null);
    fetchAnalyticsDashboard(period)
      .then((result) => {
        if (!active) return;
        setDashboard(result);
        setSelectedSubject((current) =>
          result.subjects.some((subject) => subject.subject_key === current)
            ? current
            : result.subjects[0]?.subject_key ?? ""
        );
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
  }, [period]);

  useEffect(() => {
    if (!selectedSubject) {
      setStudents([]);
      setSelectedProfile("");
      return;
    }
    fetchAnalyticsStudents(selectedSubject, period)
      .then((result) => {
        setStudents(result.students);
        setSelectedProfile((current) =>
          result.students.some((student) => student.profile_id === current)
            ? current
            : result.students[0]?.profile_id ?? ""
        );
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Erro ao carregar estudantes"));
  }, [period, selectedSubject]);

  useEffect(() => {
    if (!selectedSubject || !selectedProfile) {
      setReport(null);
      return;
    }
    fetchPedagogicalReport(selectedSubject, selectedProfile, period)
      .then(setReport)
      .catch((err) => setError(err instanceof Error ? err.message : "Erro ao carregar relatorio"));
  }, [period, selectedSubject, selectedProfile]);

  const subject = useMemo(
    () => dashboard?.subjects.find((item) => item.subject_key === selectedSubject),
    [dashboard, selectedSubject]
  );

  const handleRebuild = async () => {
    if (!selectedSubject || !selectedProfile) return;
    setIsRebuilding(true);
    try {
      setReport(await rebuildPedagogicalReport(selectedSubject, selectedProfile, period));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erro ao reconstruir relatorio");
    } finally {
      setIsRebuilding(false);
    }
  };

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
                onClick={() => setPeriod(option.value)}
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
                <DisciplineSelector subjects={dashboard.subjects} value={selectedSubject} onChange={setSelectedSubject} />
                <StudentSelector students={students} value={selectedProfile} onChange={setSelectedProfile} />
                {subject?.dok_distribution && <DOKDistribution distribution={subject.dok_distribution} />}
              </div>

              <div className="space-y-4">
                <PedagogicalSummary report={report} onRebuild={handleRebuild} isRebuilding={isRebuilding} />
                {report && (
                  <div className="grid gap-4 xl:grid-cols-2">
                    <DOKDistribution distribution={report.dok_distribution} />
                    <AlertsPanel alerts={report.alerts} />
                    <ThemeAnalytics themes={report.themes} />
                    <ActivityTimeline activity={report.activity} />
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
