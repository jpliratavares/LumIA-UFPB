import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const DOK_LABELS: Record<number, { label: string; description: string }> = {
  1: { label: "Recuperacao", description: "Lembranca e reconhecimento" },
  2: { label: "Predominancia", description: "Aplicacao de conceitos" },
  3: { label: "Analise", description: "Raciocinio estrategico" },
  4: { label: "Extensao", description: "Investigacao e sintese" },
};

export function DOKDistribution({ distribution }: {
  distribution: Record<string, number>;
}) {
  const total = [1, 2, 3, 4].reduce((sum, level) => sum + (distribution[String(level)] ?? 0), 0);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Distribuicao DOK</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {[1, 2, 3, 4].map((level) => {
          const value = distribution[String(level)] ?? 0;
          const percent = total > 0 ? Math.round((value / total) * 100) : 0;
          const metadata = DOK_LABELS[level];

          return (
            <div key={level} className="space-y-1.5">
              <div className="flex items-start justify-between gap-3 text-sm">
                <div className="min-w-0">
                  <p className="font-medium">{metadata.label}</p>
                  <p className="text-xs leading-4 text-muted-foreground">
                    {metadata.description} (DOK {level})
                  </p>
                </div>
                <div className="shrink-0 text-right tabular-nums">
                  <p className="font-medium">{value}</p>
                  <p className="text-xs text-muted-foreground">{percent}%</p>
                </div>
              </div>
              <div className="h-2 overflow-hidden rounded-sm bg-muted">
                <div
                  className="h-full rounded-sm bg-primary"
                  style={{ width: `${percent}%` }}
                />
              </div>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}
