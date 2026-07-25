import { useState, useEffect, useMemo } from "react";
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
import { ChartContainer, ChartTooltip, ChartTooltipContent } from "@/components/ui/chart";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  PieChart,
  Pie,
  Cell,
  AreaChart,
  Area,
} from "recharts";
import { format } from "date-fns";
import { ptBR } from "date-fns/locale";
import {
  BarChart3,
  ArrowLeft,
  MessageCircle,
  BookOpen,
  MessageSquare,
  Users,
  TrendingUp,
  Lightbulb,
} from "lucide-react";

interface TopQuestion {
  question: string;
  topic?: string;
  count: number;
  category?: string;
}

interface PeriodDay {
  date: string;
  count: number;
  most_frequent_question?: string;
  most_frequent_count?: number;
}

interface PeriodWeek {
  week_start: string;
  week_end: string;
  label: string;
  count: number;
  most_frequent_question?: string;
  most_frequent_count?: number;
}

interface QuestionSample {
  question: string;
  topic: string;
  count: number;
  category: string;
}

interface SubjectAnalytics {
  subject: string;
  total_questions: number;
  unique_users: number;
  top_questions: TopQuestion[];
  by_category: Record<string, number>;
  by_period: PeriodDay[];
  by_week?: PeriodWeek[];
  questions_sample: QuestionSample[];
  period_days?: number;
}

const CATEGORY_LABELS: Record<string, string> = {
  definicao: "Definição",
  exercicio: "Exercício",
  calculo: "Cálculo",
  conceito: "Conceito",
  exemplos: "Exemplos",
  teoria: "Teoria",
  outros: "Outros",
};

const CHART_COLORS = [
  "hsl(var(--chart-1))",
  "hsl(var(--chart-2))",
  "hsl(var(--chart-3))",
  "hsl(var(--chart-4))",
  "hsl(var(--chart-5))",
  "hsl(var(--primary))",
  "hsl(var(--muted-foreground))",
];

const barChartConfig = {
  question: { label: "Dúvida" },
  count: { label: "Vezes", color: "hsl(var(--chart-1))" },
};

const pieChartConfig = {
  category: { label: "Tema" },
  value: { label: "Quantidade" },
};

const areaChartConfig = {
  date: { label: "Data" },
  count: { label: "Perguntas", color: "hsl(var(--chart-2))" },
};

const weeklyChartConfig = {
  week: { label: "Semana" },
  count: { label: "Perguntas", color: "hsl(var(--chart-3))" },
};

const PERIOD_OPTIONS = [
  { value: "7", label: "7 dias" },
  { value: "30", label: "30 dias" },
  { value: "90", label: "90 dias" },
] as const;

const Analytics = () => {
  const navigate = useNavigate();
  const [data, setData] = useState<{ subjects: SubjectAnalytics[] }>({ subjects: [] });
  const [selectedSubject, setSelectedSubject] = useState<string>("");
  const [period, setPeriod] = useState<string>("30");
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchAnalytics = async () => {
      try {
        setIsLoading(true);
        setError(null);
        const response = await fetch(`/admin/analytics?period=${period}`, {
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

        if (result.subjects?.length > 0) {
          setSelectedSubject((currentSubject) => {
            const hasSelected = result.subjects.some((s) => s.subject === currentSubject);
            return hasSelected ? currentSubject : result.subjects[0].subject;
          });
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Erro ao carregar analytics");
        setData({ subjects: [] });
      } finally {
        setIsLoading(false);
      }
    };
    fetchAnalytics();
  }, [period]);

  const current = useMemo(
    () => data.subjects.find((s) => s.subject === selectedSubject) ?? data.subjects[0],
    [data.subjects, selectedSubject]
  );

  const barData = useMemo(
    () =>
      current?.top_questions?.map((q) => ({
        question: q.topic || (q.question.length > 40 ? q.question.slice(0, 40) + "…" : q.question),
        fullQuestion: q.question,
        topic: q.topic,
        count: q.count,
      })) ?? [],
    [current]
  );

  const pieData = useMemo(
    () =>
      current?.top_questions &&
      Object.entries(
        current.top_questions.reduce<Record<string, number>>((acc, q) => {
          const topic = (q.topic || "").trim();
          const fallback = q.question.length > 45 ? q.question.slice(0, 45) + "…" : q.question;
          const key = topic || fallback;
          acc[key] = (acc[key] ?? 0) + q.count;
          return acc;
        }, {})
      )
        .map(([category, value]) => ({
          category,
          value,
        }))
        .sort((a, b) => b.value - a.value),
    [current]
  );

  const lineData = useMemo(
    () =>
      current?.by_period?.map((p) => ({
        date: format(new Date(p.date), "dd/MM", { locale: ptBR }),
        fullDate: p.date,
        count: p.count,
        mostFrequentQuestion: p.most_frequent_question ?? "",
        mostFrequentCount: p.most_frequent_count ?? 0,
      })) ?? [],
    [current]
  );

  const weeklyData = useMemo(
    () =>
      current?.by_week?.map((p) => ({
        week: p.label,
        weekStart: p.week_start,
        weekEnd: p.week_end,
        count: p.count,
        mostFrequentQuestion: p.most_frequent_question ?? "",
        mostFrequentCount: p.most_frequent_count ?? 0,
      })) ?? [],
    [current]
  );

  return (
    <div className="min-h-screen bg-background p-4 sm:p-6">
      <div className="w-full max-w-5xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate("/dashboard")}
            className="flex items-center gap-2"
          >
            <ArrowLeft className="h-4 w-4" />
            Voltar
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigate("/suggestions")}
            className="flex items-center gap-2"
          >
            <Lightbulb className="h-4 w-4" />
            Sugestões
          </Button>
        </div>

        <div className="flex items-center gap-3">
          <BarChart3 className="h-8 w-8 text-primary" />
          <div>
            <h1 className="text-2xl font-bold">Analytics</h1>
            <p className="text-sm text-muted-foreground">
              Dúvidas mais frequentes e métricas por matéria
            </p>
          </div>
        </div>

        {isLoading ? (
          <Card>
            <CardContent className="py-12 text-center text-muted-foreground">
              Carregando...
            </CardContent>
          </Card>
        ) : error ? (
          <Card className="border-destructive">
            <CardContent className="py-8 text-center">
              <p className="text-destructive font-medium">{error}</p>
            </CardContent>
          </Card>
        ) : data.subjects.length === 0 ? (
          <Card>
            <CardContent className="py-12 text-center text-muted-foreground">
              <MessageCircle className="h-12 w-12 mx-auto mb-4 opacity-50" />
              <p>Nenhuma pergunta registrada ainda.</p>
              <p className="text-sm mt-2">
                As dúvidas dos estudantes aparecerão aqui após o uso do chat.
              </p>
            </CardContent>
          </Card>
        ) : (
          <div className="space-y-6">
            {/* Seletores: matéria e período */}
            <div className="flex flex-wrap items-center gap-4">
              {data.subjects.length > 1 && (
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium">Matéria:</span>
                  <Select value={selectedSubject} onValueChange={setSelectedSubject}>
                    <SelectTrigger className="w-full sm:w-[280px]">
                      <SelectValue placeholder="Selecione uma matéria" />
                    </SelectTrigger>
                    <SelectContent>
                      {data.subjects.map((s) => (
                        <SelectItem key={s.subject} value={s.subject}>
                          {s.subject.replace(/_/g, " ")}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              )}
              <div className="flex items-center gap-2">
                <span className="text-sm font-medium">Período:</span>
                <Select value={period} onValueChange={setPeriod}>
                  <SelectTrigger className="w-[140px]">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {PERIOD_OPTIONS.map((opt) => (
                      <SelectItem key={opt.value} value={opt.value}>
                        {opt.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>

            {/* Cards de resumo */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <Card>
                <CardHeader className="flex flex-row items-center justify-between pb-2">
                  <CardTitle className="text-sm font-medium text-muted-foreground">
                    Total de perguntas
                  </CardTitle>
                  <MessageSquare className="h-4 w-4 text-muted-foreground" />
                </CardHeader>
                <CardContent>
                  <p className="text-2xl font-bold">{current?.total_questions ?? 0}</p>
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="flex flex-row items-center justify-between pb-2">
                  <CardTitle className="text-sm font-medium text-muted-foreground">
                    Estudantes únicos
                  </CardTitle>
                  <Users className="h-4 w-4 text-muted-foreground" />
                </CardHeader>
                <CardContent>
                  <p className="text-2xl font-bold">{current?.unique_users ?? 0}</p>
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="flex flex-row items-center justify-between pb-2">
                  <CardTitle className="text-sm font-medium text-muted-foreground">
                    Dúvida mais recorrente
                  </CardTitle>
                  <TrendingUp className="h-4 w-4 text-muted-foreground" />
                </CardHeader>
                <CardContent>
                  <p className="text-sm font-medium truncate" title={current?.top_questions?.[0]?.question}>
                    {current?.top_questions?.[0]
                      ? (current.top_questions[0].topic ||
                        (current.top_questions[0].question.length > 35
                          ? current.top_questions[0].question.slice(0, 35) + "…"
                          : current.top_questions[0].question))
                      : "—"}
                  </p>
                  {current?.top_questions?.[0] && (
                    <p className="text-xs text-muted-foreground mt-1">
                      {current.top_questions[0].count} vez{current.top_questions[0].count !== 1 ? "es" : ""}
                    </p>
                  )}
                </CardContent>
              </Card>
            </div>

            {/* Gráfico de barras - Top 10 dúvidas */}
            {barData.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <BarChart3 className="h-5 w-5" />
                    Top 10 dúvidas
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <ChartContainer config={barChartConfig} className="h-[300px] w-full">
                    <BarChart data={barData} layout="vertical" margin={{ left: 20, right: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" dataKey="count" />
                      <YAxis
                        type="category"
                        dataKey="question"
                        width={180}
                        tick={{ fontSize: 11 }}
                      />
                      <ChartTooltip
                        content={
                          <ChartTooltipContent
                            formatter={(value) => [value, "Vezes"]}
                            labelFormatter={(_, payload) => {
                              const full = payload?.[0]?.payload?.fullQuestion ?? "";
                              const topic = payload?.[0]?.payload?.topic;
                              return topic ? `${topic}\n\nPergunta: ${full}` : full;
                            }}
                          />
                        }
                      />
                      <Bar dataKey="count" fill="hsl(var(--chart-1))" radius={[0, 4, 4, 0]} />
                    </BarChart>
                  </ChartContainer>
                </CardContent>
              </Card>
            )}

            {/* Gráficos de distribuição e evolução */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {pieData && pieData.length > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle>Distribuição por tema de dúvida</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ChartContainer config={pieChartConfig} className="h-[250px] w-full">
                      <PieChart>
                        <ChartTooltip
                          content={
                            <ChartTooltipContent
                              formatter={(value) => [value, "Perguntas"]}
                            />
                          }
                        />
                        <Pie
                          data={pieData}
                          dataKey="value"
                          nameKey="category"
                          cx="50%"
                          cy="50%"
                          outerRadius={80}
                          label={({ category, value }) =>
                            `${category}: ${value}`
                          }
                        >
                          {pieData.map((_, index) => (
                            <Cell
                              key={index}
                              fill={CHART_COLORS[index % CHART_COLORS.length]}
                            />
                          ))}
                        </Pie>
                      </PieChart>
                    </ChartContainer>
                  </CardContent>
                </Card>
              )}

              {weeklyData.length > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle>
                      Perguntas por semana (últimos {current?.period_days ?? 30} dias)
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ChartContainer config={weeklyChartConfig} className="h-[250px] w-full">
                      <AreaChart data={weeklyData}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey="week" tick={{ fontSize: 10 }} />
                        <YAxis allowDecimals={false} />
                        <ChartTooltip
                          content={
                            <ChartTooltipContent
                              formatter={(value) => [value, "Perguntas"]}
                              labelFormatter={(_, payload) => {
                                const p = payload?.[0]?.payload;
                                if (!p?.weekStart) return "";
                                const start = format(new Date(p.weekStart), "dd/MM", { locale: ptBR });
                                const end = format(new Date(p.weekEnd), "dd/MM", { locale: ptBR });
                                if (p.mostFrequentQuestion && p.mostFrequentCount > 0) {
                                  const q = p.mostFrequentQuestion.length > 55
                                    ? p.mostFrequentQuestion.slice(0, 55) + "…"
                                    : p.mostFrequentQuestion;
                                  return (
                                    <span className="block">
                                      <strong>{start} a {end}</strong>
                                      <br />
                                      {p.count} pergunta(s)
                                      <br />
                                      <span className="text-muted-foreground">
                                        Dúvida mais frequente: {q} ({p.mostFrequentCount}x)
                                      </span>
                                    </span>
                                  );
                                }
                                return (
                                  <span className="block">
                                    <strong>{start} a {end}</strong>
                                    <br />
                                    {p.count} pergunta(s)
                                  </span>
                                );
                              }}
                            />
                          }
                        />
                        <Area
                          type="monotone"
                          dataKey="count"
                          stroke="hsl(var(--chart-3))"
                          fill="hsl(var(--chart-3))"
                          fillOpacity={0.3}
                        />
                      </AreaChart>
                    </ChartContainer>
                  </CardContent>
                </Card>
              )}

              {lineData.length > 0 && (
                <Card>
                  <CardHeader>
                    <CardTitle>
                      Perguntas por dia (últimos {current?.period_days ?? 30} dias)
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <ChartContainer config={areaChartConfig} className="h-[250px] w-full">
                      <AreaChart data={lineData}>
                        <CartesianGrid strokeDasharray="3 3" />
                        <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                        <YAxis />
                        <ChartTooltip
                          content={
                            <ChartTooltipContent
                              formatter={(value) => [value, "Perguntas"]}
                              labelFormatter={(_, payload) => {
                                const p = payload?.[0]?.payload;
                                if (!p?.fullDate) return "";
                                const dateStr = format(
                                  new Date(p.fullDate),
                                  "dd 'de' MMMM",
                                  { locale: ptBR }
                                );
                                if (p.mostFrequentQuestion && p.mostFrequentCount > 0) {
                                  const q = p.mostFrequentQuestion.length > 55
                                    ? p.mostFrequentQuestion.slice(0, 55) + "…"
                                    : p.mostFrequentQuestion;
                                  return (
                                    <span className="block">
                                      <strong>{dateStr}</strong>
                                      <br />
                                      {p.count} pergunta(s)
                                      <br />
                                      <span className="text-muted-foreground">
                                        Dúvida mais frequente: {q} ({p.mostFrequentCount}x)
                                      </span>
                                    </span>
                                  );
                                }
                                return (
                                  <span className="block">
                                    <strong>{dateStr}</strong>
                                    <br />
                                    {p.count} pergunta(s)
                                  </span>
                                );
                              }}
                            />
                          }
                        />
                        <Area
                          type="monotone"
                          dataKey="count"
                          stroke="hsl(var(--chart-2))"
                          fill="hsl(var(--chart-2))"
                          fillOpacity={0.3}
                        />
                      </AreaChart>
                    </ChartContainer>
                  </CardContent>
                </Card>
              )}
            </div>

            {/* Lista detalhada */}
            {current?.questions_sample && current.questions_sample.length > 0 && (
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <BookOpen className="h-5 w-5" />
                    Dúvidas detalhadas
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="space-y-3">
                    {current.questions_sample.map((q, idx) => (
                      <div
                        key={idx}
                        className="flex items-start justify-between gap-4 py-2 border-b border-border last:border-0"
                      >
                        <div className="flex-1">
                          {q.topic && (
                            <p className="text-sm font-medium text-foreground">{q.topic}</p>
                          )}
                          <p className="text-sm text-muted-foreground" title={q.question}>
                            {q.question}
                          </p>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <Badge variant="secondary">
                            {CATEGORY_LABELS[q.category] ?? q.category}
                          </Badge>
                          <Badge variant="outline">
                            {q.count} vez{q.count !== 1 ? "es" : ""}
                          </Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            )}

          </div>
        )}
      </div>
    </div>
  );
};

export default Analytics;
