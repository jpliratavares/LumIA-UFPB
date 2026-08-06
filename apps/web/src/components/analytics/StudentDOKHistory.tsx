import type { StudentDOKHistory as StudentDOKHistoryItem } from "@/lib/api";
import { Badge } from "@/components/ui/badge";

function formatConfidence(value: number): string {
  return `${Math.round(value * 100)}%`;
}

export function StudentDOKHistory({ students }: {
  students: StudentDOKHistoryItem[];
}) {
  if (students.length === 0) {
    return <p className="text-sm text-muted-foreground">Sem historico DOK por estudante no periodo.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] text-sm">
        <thead className="border-b text-left text-muted-foreground">
          <tr>
            <th className="pb-2 pr-3 font-medium">Estudante</th>
            <th className="pb-2 px-3 text-right font-medium">Interacoes</th>
            <th className="pb-2 px-3 text-right font-medium">DOK medio</th>
            <th className="pb-2 px-3 text-right font-medium">Confianca media</th>
            <th className="pb-2 pl-3 font-medium">Evolucao recente</th>
          </tr>
        </thead>
        <tbody>
          {students.map((student) => (
            <tr key={student.profile_id} className="border-b last:border-0">
              <td className="max-w-[220px] py-3 pr-3 font-medium">
                <span className="line-clamp-2">{student.student_name}</span>
              </td>
              <td className="py-3 px-3 text-right tabular-nums">{student.academic_interactions}</td>
              <td className="py-3 px-3 text-right">
                <Badge variant="secondary">{student.average_dok.toFixed(1)}</Badge>
              </td>
              <td className="py-3 px-3 text-right tabular-nums">{formatConfidence(student.average_confidence)}</td>
              <td className="py-3 pl-3">
                <div className="flex flex-wrap gap-1">
                  {student.dok_trend.slice(-8).map((point) => (
                    <Badge key={point.interaction_id} variant="outline">DOK {point.dok_level}</Badge>
                  ))}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
