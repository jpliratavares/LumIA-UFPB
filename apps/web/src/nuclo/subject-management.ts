import type { AnalyticsSubject } from './contracts';

export interface SyncedCourse { course_id: string; course_name: string }
export interface UploadDestination {
  courseName: string;
  courseId: string;
  label: string;
  scope: string;
}

// Match actual storage destinations, without guessing that two sections are the same.
export const folderName = (value: string) => value.trim().replaceAll(' ', '_').replace(/^_+|_+$/g, '');
const comparable = (value: string) => folderName(value).toLowerCase();

export function uploadDestinations(
  existingSubjects: string[], syncedCourses: SyncedCourse[], teacherSubjects?: AnalyticsSubject[],
): UploadDestination[] {
  const destinations = new Map<string, UploadDestination>();
  for (const raw of existingSubjects) {
    const courseName = folderName(raw);
    if (!courseName) continue;
    const exact = teacherSubjects?.filter(subject => comparable(subject.raw_subject) === comparable(courseName)) ?? [];
    const shared = teacherSubjects?.filter(subject => comparable(subject.subject_key) === comparable(courseName)) ?? [];
    // Teacher scope is derived from the server's authorized subjects. A generic existing
    // corpus is explicitly shared, never represented as a particular SIGAA section.
    if (teacherSubjects && !exact.length && !shared.length) continue;
    const matchingSynced = syncedCourses.filter(course => comparable(course.course_name) === comparable(courseName));
    const exactTeacher = exact.length === 1 ? exact[0] : undefined;
    const courseId = matchingSynced.length === 1 && matchingSynced[0].course_id
      ? matchingSynced[0].course_id
      : exactTeacher?.sigaa_code ?? `local_${courseName.toLowerCase()}`;
    const label = exactTeacher?.display_name ?? raw.replaceAll('_', ' ');
    const scope = exactTeacher?.class_section
      ? [exactTeacher.sigaa_code, `Turma ${exactTeacher.class_section}`].filter(Boolean).join(' · ')
      : 'Corpus compartilhado da disciplina';
    if (!destinations.has(courseName)) destinations.set(courseName, { courseName, courseId, label, scope });
  }
  return [...destinations.values()].sort((a, b) => a.label.localeCompare(b.label, 'pt-BR') || a.courseName.localeCompare(b.courseName));
}
