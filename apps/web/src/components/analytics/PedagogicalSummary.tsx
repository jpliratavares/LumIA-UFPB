import { RefreshCw, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const cacheLabels = { hit: "Em cache", miss: "Gerado agora", rebuilt: "Reconstruido" } as const;

interface PedagogicalSummaryReport {
  report_trace_id: string;
  cache_status?: keyof typeof cacheLabels;
  evidence: { source_interaction_count: number };
  summary?: { summary_text?: string | null; error_message?: string | null };
}

export function PedagogicalSummary({ report, onRebuild, isRebuilding }: {
  report: PedagogicalSummaryReport | null;
  onRebuild: () => void;
  isRebuilding: boolean;
}) {
  const summary = report?.summary;

  return (
    <Card>
      <CardHeader className="gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-1.5">
          <CardTitle className="flex items-center gap-2 text-base"><Sparkles className="h-4 w-4 shrink-0" />Resumo pedagogico</CardTitle>
          <CardDescription>Baseado nas interacoes academicas do periodo selecionado.</CardDescription>
        </div>
        <Button variant="outline" size="sm" onClick={onRebuild} disabled={!report || isRebuilding} className="shrink-0 gap-2">
          <RefreshCw className={isRebuilding ? "h-4 w-4 animate-spin" : "h-4 w-4"} />
          Atualizar resumo
        </Button>
      </CardHeader>
      <CardContent className="space-y-3">
        {!report ? (
          <p className="text-sm text-muted-foreground">Selecione uma disciplina e um estudante para consultar o resumo.</p>
        ) : (
          <>
            <p className="whitespace-pre-wrap text-sm leading-6">
              {summary?.summary_text || summary?.error_message || "O resumo pedagogico ainda nao esta disponivel para este estudante."}
            </p>
            <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
              {report.cache_status && <Badge variant="secondary">{cacheLabels[report.cache_status]}</Badge>}
              <span>{report.evidence.source_interaction_count} interacoes analisadas</span>
              <span className="max-w-full truncate" title={report.report_trace_id}>Rastreio: {report.report_trace_id}</span>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
