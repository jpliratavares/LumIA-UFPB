import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";

const chartConfig = {
  interactions: { label: "Interacoes", color: "hsl(var(--chart-1))" },
} satisfies ChartConfig;

export function DOKDistribution({ distribution }: {
  distribution: Record<string, number>;
}) {
  const data = [1, 2, 3, 4].map((level) => ({
    level: `DOK ${level}`,
    interactions: distribution[String(level)] ?? 0,
  }));

  return (
    <ChartContainer config={chartConfig} className="h-[220px] w-full">
      <BarChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" />
        <XAxis dataKey="level" tickLine={false} axisLine={false} />
        <YAxis allowDecimals={false} width={32} tickLine={false} axisLine={false} />
        <ChartTooltip content={<ChartTooltipContent />} />
        <Bar dataKey="interactions" fill="var(--color-interactions)" radius={[4, 4, 0, 0]} maxBarSize={48} />
      </BarChart>
    </ChartContainer>
  );
}
