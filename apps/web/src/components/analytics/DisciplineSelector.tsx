import type { AnalyticsSubject } from "@/lib/api";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export function DisciplineSelector({ subjects, value, onChange }: {
  subjects: AnalyticsSubject[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger className="w-full min-w-0 sm:w-[300px]">
        <SelectValue placeholder="Selecione uma disciplina" />
      </SelectTrigger>
      <SelectContent>
        {subjects.map((subject) => (
          <SelectItem key={subject.subject_key} value={subject.subject_key}>
            {subject.display_name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
