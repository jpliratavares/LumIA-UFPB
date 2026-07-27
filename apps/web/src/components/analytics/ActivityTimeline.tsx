import { Area, AreaChart, CartesianGrid, XAxis, YAxis } from "recharts";
import type { PedagogicalReport } from "@/lib/api";
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";

const chartConfig = {
  academic_interactions: { label: "Interacoes", color: "hsl(var(--chart-2))" },
} satisfies ChartConfig;

export function ActivityTimeline({ activity, metrics }: {
  activity: PedagogicalReport["activity"];
  metrics: PedagogicalReport["activity_metrics"];
}) {
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-3 gap-2 text-xs text-muted-foreground">
        <span>{metrics.frequency_per_week} por semana</span>
        <span>{metrics.average_interval_hours ?? "-"}h entre acessos</span>
        <span>{metrics.last_activity_at ? new Date(metrics.last_activity_at * 1000).toLocaleDateString("pt-BR") : "Sem acesso"}</span>
      </div>
      <ChartContainer config={chartConfig} className="h-[240px] w-full">
        <AreaChart data={activity} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
          <defs>
            <linearGradient id="activity-fill" x1="0" x2="0" y1="0" y2="1">
              <stop offset="5%" stopColor="var(--color-academic_interactions)" stopOpacity={0.35} />
              <stop offset="95%" stopColor="var(--color-academic_interactions)" stopOpacity={0.04} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} strokeDasharray="3 3" />
          <XAxis dataKey="date" tickLine={false} axisLine={false} minTickGap={24} tick={{ fontSize: 11 }} />
          <YAxis allowDecimals={false} width={32} tickLine={false} axisLine={false} />
          <ChartTooltip content={<ChartTooltipContent />} />
          <Area type="monotone" dataKey="academic_interactions" stroke="var(--color-academic_interactions)" fill="url(#activity-fill)" strokeWidth={2} />
        </AreaChart>
      </ChartContainer>
    </div>
  );
}
