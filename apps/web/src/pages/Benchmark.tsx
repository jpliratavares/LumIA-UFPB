import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, Download, Filter, Gauge, GitCompare, Grid3X3, Target } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  BenchmarkComparison,
  BenchmarkReport,
  BenchmarkResult,
  BenchmarkRunSummary,
  compareBenchmarkRuns,
  fetchBenchmarkRun,
  fetchBenchmarkRuns,
  fetchLatestBenchmarkRun,
} from "@/lib/api";

function percent(value: number): string {
  return `${Math.round(value * 100)}%`;
}

function formatDok(value: number | null): string {
  return value ? `DOK ${value}` : "Inconclusivo";
}

function MetricCard({ title, value, detail, icon: Icon }: {
  title: string;
  value: string | number;
  detail?: string;
  icon: typeof Target;
}) {
  return (
    <Card>
      <CardContent className="flex items-start justify-between gap-3 p-4">
        <div>
          <p className="text-xs font-medium uppercase tracking-normal text-muted-foreground">{title}</p>
          <p className="mt-2 text-2xl font-semibold tabular-nums">{value}</p>
          {detail && <p className="mt-1 text-xs text-muted-foreground">{detail}</p>}
        </div>
        <div className="rounded-md bg-primary/10 p-2 text-primary">
          <Icon className="h-5 w-5" />
        </div>
      </CardContent>
    </Card>
  );
}

function DokDistribution({ report }: { report: BenchmarkReport }) {
  const entries = Object.entries(report.metrics.per_dok);
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Desempenho por DOK</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {entries.map(([dok, metric]) => (
          <div key={dok} className="grid grid-cols-[64px_1fr] items-center gap-3 text-sm">
            <span className="font-medium">DOK {dok}</span>
            <div className="grid grid-cols-4 gap-2 rounded-md border p-2 text-xs">
              <span>Precisao {percent(metric.precision)}</span>
              <span>Recall {percent(metric.recall)}</span>
              <span>F1 {percent(metric.f1)}</span>
              <span>n={metric.support}</span>
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

function ConfusionMatrix({ report }: { report: BenchmarkReport }) {
  const { labels, matrix } = report.metrics.confusion_matrix;
  const maxValue = Math.max(1, ...matrix.flat());
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Matriz de confusao</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid gap-2 text-sm" style={{ gridTemplateColumns: `80px repeat(${labels.length}, minmax(48px, 1fr))` }}>
          <div />
          {labels.map((label) => <div key={label} className="text-center text-xs text-muted-foreground">P {label}</div>)}
          {matrix.map((row, rowIndex) => (
            <Fragment key={labels[rowIndex]}>
              <div key={`label-${labels[rowIndex]}`} className="flex items-center text-xs font-medium text-muted-foreground">
                E {labels[rowIndex]}
              </div>
              {row.map((value, columnIndex) => (
                <div
                  key={`${rowIndex}-${columnIndex}`}
                  className="rounded-md border px-3 py-2 text-center font-medium tabular-nums"
                  style={{ backgroundColor: `rgba(14, 165, 233, ${0.08 + (value / maxValue) * 0.24})` }}
                >
                  {value}
                </div>
              ))}
            </Fragment>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function ConfidenceCalibration({ report }: { report: BenchmarkReport }) {
  const labels: Record<string, string> = { high: "Alta", medium: "Media", low: "Baixa" };
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Confianca x acerto</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {Object.entries(report.metrics.confidence_calibration).map(([bucket, item]) => (
          <div key={bucket} className="flex items-center justify-between rounded-md border p-3 text-sm">
            <span>{labels[bucket] ?? bucket}</span>
            <span className="font-medium tabular-nums">{percent(item.accuracy)} ({item.correct}/{item.total})</span>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

function ErrorAnalysis({ report }: { report: BenchmarkReport }) {
  const groups = [
    ["Por categoria", report.error_analysis?.by_category ?? {}],
    ["Por estrategia", report.error_analysis?.by_strategy ?? {}],
    ["Por verbo", report.error_analysis?.by_verb ?? {}],
    ["Por DOK esperado", report.error_analysis?.by_expected_dok ?? {}],
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Analise automatica de erros</CardTitle>
      </CardHeader>
      <CardContent className="grid gap-3 text-sm sm:grid-cols-2">
        <div className="rounded-md border p-3">
          <p className="text-xs text-muted-foreground">Erros totais</p>
          <p className="text-xl font-semibold tabular-nums">{report.error_analysis?.total_errors ?? 0}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            Baixa confianca: {report.error_analysis?.low_confidence_errors ?? 0}
          </p>
        </div>
        {groups.map(([title, values]) => (
          <div key={title as string} className="rounded-md border p-3">
            <p className="mb-2 text-xs font-medium uppercase tracking-normal text-muted-foreground">{title as string}</p>
            {Object.entries(values as Record<string, number>).slice(0, 4).map(([label, count]) => (
              <div key={label} className="flex justify-between gap-3 text-xs">
                <span className="truncate">{label}</span>
                <span className="font-medium tabular-nums">{count}</span>
              </div>
            ))}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

function ResultTable({ title, results }: { title: string; results: BenchmarkResult[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {results.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nenhum caso nesta categoria.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Case ID</TableHead>
                <TableHead>Pergunta</TableHead>
                <TableHead>Esperado</TableHead>
                <TableHead>Produzido</TableHead>
                <TableHead>Confianca</TableHead>
                <TableHead>Justificativa</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {results.map((result) => (
                <TableRow key={result.case_id}>
                  <TableCell className="font-medium">{result.case_id}</TableCell>
                  <TableCell className="min-w-[260px]">{result.question}</TableCell>
                  <TableCell>{formatDok(result.expected_dok)}</TableCell>
                  <TableCell>{formatDok(result.predicted_dok)}</TableCell>
                  <TableCell>{percent(result.confidence)}</TableCell>
                  <TableCell className="min-w-[280px] text-muted-foreground">{result.rationale}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}

export default function Benchmark() {
  const navigate = useNavigate();
  const [report, setReport] = useState<BenchmarkReport | null>(null);
  const [runs, setRuns] = useState<BenchmarkRunSummary[]>([]);
  const [selectedRunId, setSelectedRunId] = useState("");
  const [baseRunId, setBaseRunId] = useState("");
  const [comparison, setComparison] = useState<BenchmarkComparison | null>(null);
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [comparisonFilter, setComparisonFilter] = useState("all");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const runRequestRef = useRef(0);
  const comparisonRequestRef = useRef(0);

  useEffect(() => {
    let active = true;
    Promise.all([fetchLatestBenchmarkRun(), fetchBenchmarkRuns().catch(() => ({ runs: [] }))])
      .then(([payload, runList]) => {
        if (!active) return;
        setReport(payload);
        setRuns(runList.runs);
        setSelectedRunId(payload.run.run_id);
        setBaseRunId(runList.runs.find((run) => run.run_id !== payload.run.run_id)?.run_id ?? "");
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Erro ao carregar benchmark");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedRunId || selectedRunId === report?.run.run_id) return;
    const requestId = ++runRequestRef.current;
    setLoading(true);
    fetchBenchmarkRun(selectedRunId)
      .then((payload) => {
        if (requestId !== runRequestRef.current) return;
        setReport(payload);
        setError(null);
      })
      .catch((err) => {
        if (requestId === runRequestRef.current) {
          setError(err instanceof Error ? err.message : "Erro ao carregar execucao");
        }
      })
      .finally(() => {
        if (requestId === runRequestRef.current) setLoading(false);
      });
  }, [report?.run.run_id, selectedRunId]);

  useEffect(() => {
    const requestId = ++comparisonRequestRef.current;
    if (!baseRunId || !selectedRunId || baseRunId === selectedRunId) {
      setComparison(null);
      return;
    }
    compareBenchmarkRuns(baseRunId, selectedRunId)
      .then((payload) => {
        if (requestId === comparisonRequestRef.current) setComparison(payload);
      })
      .catch(() => {
        if (requestId === comparisonRequestRef.current) setComparison(null);
      });
  }, [baseRunId, selectedRunId]);

  const incorrect = useMemo(
    () => (report?.results ?? [])
      .filter((result) => result.expected_dok !== null && !result.correct)
      .filter((result) => categoryFilter === "all" || result.category === categoryFilter)
      .filter((result) => comparisonFilter === "all" || result.comparison === comparisonFilter),
    [categoryFilter, comparisonFilter, report],
  );
  const inconclusive = useMemo(
    () => (report?.results ?? [])
      .filter((result) => result.expected_dok === null || result.comparison === "inconclusive")
      .filter((result) => categoryFilter === "all" || result.category === categoryFilter)
      .filter((result) => comparisonFilter === "all" || result.comparison === comparisonFilter),
    [categoryFilter, comparisonFilter, report],
  );
  const categories = useMemo(
    () => Array.from(new Set((report?.results ?? []).map((result) => result.category))).sort(),
    [report],
  );

  return (
    <div className="min-h-screen bg-background">
      <main className="mx-auto flex w-full max-w-7xl flex-col gap-5 px-4 py-4 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="ghost" size="sm" onClick={() => navigate("/dashboard")}>
            <ArrowLeft className="mr-2 h-4 w-4" />
            Voltar
          </Button>
          <Button variant="outline" size="sm" asChild>
            <a href="/api/benchmark/reports/latest" download>
              <Download className="mr-2 h-4 w-4" />
              Baixar JSON
            </a>
          </Button>
        </div>

        <header>
          <h1 className="text-2xl font-semibold tracking-normal">Benchmark DOK</h1>
          <p className="text-sm text-muted-foreground">Validacao objetiva do classificador DOK contra gold standard.</p>
        </header>

        {loading ? (
          <Card><CardContent className="py-10 text-center text-muted-foreground">Carregando benchmark...</CardContent></Card>
        ) : error ? (
          <Card className="border-destructive"><CardContent className="py-8 text-center text-destructive">{error}</CardContent></Card>
        ) : report ? (
          <>
            <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard title="Accuracy" value={percent(report.metrics.accuracy)} detail={`${report.metrics.correct_cases}/${report.metrics.classifiable_cases} corretos`} icon={Target} />
              <MetricCard title="Macro F1" value={percent(report.metrics.macro_f1)} icon={Gauge} />
              <MetricCard title="Weighted F1" value={percent(report.metrics.weighted_f1 ?? 0)} detail={`${report.metrics.evaluated_cases} avaliados`} icon={Grid3X3} />
              <MetricCard title="Divergencias" value={incorrect.length} detail={`${report.metrics.comparison_summary.underestimated} sub / ${report.metrics.comparison_summary.overestimated} super`} icon={GitCompare} />
            </section>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Execucoes e filtros</CardTitle>
              </CardHeader>
              <CardContent className="grid gap-3 text-sm md:grid-cols-4">
                <label className="grid gap-1">
                  <span className="text-xs text-muted-foreground">Run atual</span>
                  <select className="h-9 rounded-md border bg-background px-2" value={selectedRunId} onChange={(event) => setSelectedRunId(event.target.value)}>
                    {[report.run, ...runs.filter((run) => run.run_id !== report.run.run_id)].map((run) => (
                      <option key={run.run_id} value={run.run_id}>{run.run_id}</option>
                    ))}
                  </select>
                </label>
                <label className="grid gap-1">
                  <span className="text-xs text-muted-foreground">Comparar com</span>
                  <select className="h-9 rounded-md border bg-background px-2" value={baseRunId} onChange={(event) => setBaseRunId(event.target.value)}>
                    <option value="">Sem comparacao</option>
                    {runs.filter((run) => run.run_id !== selectedRunId).map((run) => (
                      <option key={run.run_id} value={run.run_id}>{run.run_id}</option>
                    ))}
                  </select>
                </label>
                <label className="grid gap-1">
                  <span className="text-xs text-muted-foreground">Categoria</span>
                  <select className="h-9 rounded-md border bg-background px-2" value={categoryFilter} onChange={(event) => setCategoryFilter(event.target.value)}>
                    <option value="all">Todas</option>
                    {categories.map((category) => <option key={category} value={category}>{category}</option>)}
                  </select>
                </label>
                <label className="grid gap-1">
                  <span className="text-xs text-muted-foreground">Erro</span>
                  <select className="h-9 rounded-md border bg-background px-2" value={comparisonFilter} onChange={(event) => setComparisonFilter(event.target.value)}>
                    <option value="all">Todos</option>
                    <option value="underestimated">Subestimou</option>
                    <option value="overestimated">Superestimou</option>
                    <option value="inconclusive">Inconclusivo</option>
                  </select>
                </label>
              </CardContent>
            </Card>

            {comparison && (
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Filter className="h-4 w-4" />
                    Comparacao entre versoes
                  </CardTitle>
                </CardHeader>
                <CardContent className="grid gap-3 text-sm sm:grid-cols-4">
                  {Object.entries(comparison.metric_deltas).map(([metric, delta]) => (
                    <div key={metric} className="rounded-md border p-3">
                      <p className="text-xs uppercase tracking-normal text-muted-foreground">{metric}</p>
                      <p className="text-lg font-semibold tabular-nums">{delta >= 0 ? "+" : ""}{percent(delta)}</p>
                    </div>
                  ))}
                  <div className="rounded-md border p-3">
                    <p className="text-xs uppercase tracking-normal text-muted-foreground">Casos alterados</p>
                    <p className="text-lg font-semibold tabular-nums">{comparison.changed_cases.length}</p>
                  </div>
                </CardContent>
              </Card>
            )}

            <section className="grid gap-4 lg:grid-cols-2">
              <DokDistribution report={report} />
              <ConfidenceCalibration report={report} />
              <ConfusionMatrix report={report} />
              <ErrorAnalysis report={report} />
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Versionamento</CardTitle>
                </CardHeader>
                <CardContent className="grid gap-2 text-sm">
                  <div><span className="text-muted-foreground">Run:</span> {report.run.run_id}</div>
                  <div><span className="text-muted-foreground">Benchmark:</span> {report.run.benchmark_version}</div>
                  <div><span className="text-muted-foreground">Modelo:</span> {report.run.model}</div>
                  <div><span className="text-muted-foreground">Prompt:</span> {report.run.prompt_version}</div>
                  <div><span className="text-muted-foreground">Metodologia:</span> {report.run.methodology_version}</div>
                  <div><span className="text-muted-foreground">LumIA:</span> {report.run.lumia_version}</div>
                  <div><span className="text-muted-foreground">Dataset hash:</span> {report.run.dataset_hash ?? "nao registrado"}</div>
                  <div><span className="text-muted-foreground">Git:</span> {report.run.git_commit ?? "nao registrado"}</div>
                </CardContent>
              </Card>
            </section>

            <ResultTable title="Casos incorretos" results={incorrect} />
            <ResultTable title="Casos inconclusivos" results={inconclusive} />
          </>
        ) : null}
      </main>
    </div>
  );
}
