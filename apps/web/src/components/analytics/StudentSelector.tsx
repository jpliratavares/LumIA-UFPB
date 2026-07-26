import type { AnalyticsStudent } from "@/lib/api";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export function StudentSelector({ students, value, onChange }: {
  students: AnalyticsStudent[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger className="w-full min-w-0 sm:w-[300px]">
        <SelectValue placeholder="Selecione um estudante" />
      </SelectTrigger>
      <SelectContent>
        {students.map((student) => (
          <SelectItem key={student.profile_id} value={student.profile_id}>
            {student.name} ({student.academic_interactions} interacoes)
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
