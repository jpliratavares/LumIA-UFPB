import { AlertCircle, AlertTriangle, Info } from "lucide-react";
import type { PedagogicalReport } from "@/lib/api";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

const severityStyles: Record<string, { icon: typeof Info; className: string; label: string }> = {
  high: { icon: AlertCircle, className: "border-destructive/50 text-destructive", label: "Alta prioridade" },
  medium: { icon: AlertTriangle, className: "border-yellow-500/50 text-yellow-700 dark:text-yellow-400", label: "Atencao" },
  low: { icon: Info, className: "border-primary/30", label: "Observacao" },
};

export function AlertsPanel({ alerts }: {
  alerts: PedagogicalReport["alerts"];
}) {
  if (alerts.length === 0) {
    return <p className="text-sm text-muted-foreground">Nenhum alerta pedagogico identificado neste periodo.</p>;
  }

  return (
    <div className="space-y-3">
      {alerts.map((alert, index) => {
        const style = severityStyles[alert.severity.toLowerCase()] ?? severityStyles.low;
        const Icon = style.icon;
        return (
          <Alert key={`${alert.type}-${index}`} className={style.className}>
            <Icon className="h-4 w-4" />
            <AlertTitle>{style.label}</AlertTitle>
            <AlertDescription className="leading-5">{alert.message}</AlertDescription>
          </Alert>
        );
      })}
    </div>
  );
}
