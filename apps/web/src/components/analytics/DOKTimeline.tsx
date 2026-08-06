import { Line, LineChart, CartesianGrid, XAxis, YAxis } from "recharts";
import type { SubjectDOKTimelinePoint } from "@/lib/api";
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";

const chartConfig = {
  average_dok: { label: "DOK medio", color: "hsl(var(--chart-1))" },
  average_confidence: { label: "Confianca", color: "hsl(var(--chart-3))" },
} satisfies ChartConfig;

export function DOKTimeline({ timeline }: {
  timeline: SubjectDOKTimelinePoint[];
}) {
  if (timeline.length === 0) {
    return <p className="text-sm text-muted-foreground">Sem evolucao DOK registrada no periodo.</p>;
  }

  return (
    <div className="space-y-3">
      <div className="grid gap-2 text-xs text-muted-foreground sm:grid-cols-3">
        <span>{timeline.length} dias com evidencia</span>
        <span>{timeline.reduce((total, point) => total + point.academic_interactions, 0)} interacoes</span>
        <span>Confianca e DOK medios por dia</span>
      </div>
      <ChartContainer config={chartConfig} className="h-[240px] w-full">
        <LineChart data={timeline} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid vertical={false} strokeDasharray="3 3" />
          <XAxis dataKey="date" tickLine={false} axisLine={false} minTickGap={24} tick={{ fontSize: 11 }} />
          <YAxis yAxisId="dok" domain={[1, 4]} width={32} tickLine={false} axisLine={false} />
          <YAxis yAxisId="confidence" orientation="right" domain={[0, 1]} width={32} tickLine={false} axisLine={false} />
          <ChartTooltip content={<ChartTooltipContent />} />
          <Line yAxisId="dok" type="monotone" dataKey="average_dok" stroke="var(--color-average_dok)" strokeWidth={2} dot={false} />
          <Line yAxisId="confidence" type="monotone" dataKey="average_confidence" stroke="var(--color-average_confidence)" strokeWidth={2} dot={false} />
        </LineChart>
      </ChartContainer>
    </div>
  );
}
