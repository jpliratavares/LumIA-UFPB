import type { PedagogicalReport } from "@/lib/api";
import { Badge } from "@/components/ui/badge";

function formatLastAccess(timestamp: number): string {
  return new Date(timestamp * 1000).toLocaleDateString("pt-BR");
}

export function ThemeAnalytics({ themes }: {
  themes: PedagogicalReport["themes"];
}) {
  if (themes.length === 0) {
    return <p className="text-sm text-muted-foreground">Nenhum tema identificado no periodo.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[620px] text-sm">
        <thead className="border-b text-left text-muted-foreground">
          <tr>
            <th className="pb-2 pr-3 font-medium">Tema</th>
            <th className="pb-2 px-3 text-right font-medium">Interacoes</th>
            <th className="pb-2 pl-3 text-right font-medium">DOK medio</th>
            <th className="pb-2 pl-3 text-right font-medium">Ultimo acesso</th>
            <th className="pb-2 pl-3 text-right font-medium">Distribuicao DOK</th>
          </tr>
        </thead>
        <tbody>
          {themes.map((theme) => (
            <tr key={theme.theme} className="border-b last:border-0">
              <td className="max-w-[260px] py-3 pr-3 font-medium"><span className="line-clamp-2">{theme.theme}</span></td>
              <td className="py-3 px-3 text-right tabular-nums">{theme.count}</td>
              <td className="py-3 pl-3 text-right"><Badge variant="secondary">{theme.average_dok.toFixed(1)}</Badge></td>
              <td className="py-3 pl-3 text-right tabular-nums">{formatLastAccess(theme.last_access_at)}</td>
              <td className="py-3 pl-3 text-right tabular-nums">{[1, 2, 3, 4].map((level) => `${level}: ${theme.dok_percentages[String(level)] ?? 0}%`).join(" ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
