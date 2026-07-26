import type React from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function AnalyticsDashboardCard({ title, value, detail, icon: Icon }: {
  title: string;
  value: string | number;
  detail?: string;
  icon: React.ComponentType<{ className?: string }>;
}) {
  return (
    <Card className="min-h-[132px]">
      <CardHeader className="flex flex-row items-start justify-between gap-3 space-y-0 pb-2">
        <CardTitle className="min-w-0 text-sm font-medium leading-5 text-muted-foreground">{title}</CardTitle>
        <Icon className="h-4 w-4 shrink-0 text-muted-foreground" />
      </CardHeader>
      <CardContent>
        <p className="truncate text-2xl font-bold tabular-nums" title={String(value)}>{value}</p>
        {detail && <p className="mt-1 line-clamp-2 text-xs leading-4 text-muted-foreground">{detail}</p>}
      </CardContent>
    </Card>
  );
}
