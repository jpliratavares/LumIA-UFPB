import type { AnalyticsSubject } from './contracts';

export interface SyncedCourse { course_id: string; course_name: string }
export interface UploadDestination {
  courseName: string;
  courseId: string;
  label: string;
  scope: string;
}

// Match actual storage destinations, without guessing that two sections are the same.
export const folderName = (value: string) => value.normalize('NFC').trim().replaceAll(' ', '_').replace(/^_+|_+$/g, '');
export const foldSearch = (value: string) => value.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase('pt-BR');
const comparable = (value: string) => foldSearch(folderName(value));
const exactName = (value: string) => folderName(value).toLocaleLowerCase('pt-BR');
const hasAccents = (value: string) => value !== value.normalize('NFD').replace(/\p{M}/gu, '');

export function uploadDestinations(
  existingSubjects: string[], syncedCourses: SyncedCourse[], teacherSubjects?: AnalyticsSubject[],
): UploadDestination[] {
  const destinations = new Map<string, UploadDestination>();
  const accentSpellings = new Map<string, Set<string>>();
  for (const raw of [...existingSubjects, ...syncedCourses.map(course => course.course_name),
    ...(teacherSubjects ?? []).flatMap(subject => [subject.raw_subject, subject.subject_key])]) {
    if (!hasAccents(raw)) continue;
    const folded = comparable(raw);
    const spellings = accentSpellings.get(folded) ?? new Set<string>();
    spellings.add(exactName(raw));
    accentSpellings.set(folded, spellings);
  }
  // Ambiguous accented spellings are distinct. The API owns legacy folder aliases.
  const identity = (value: string) => (accentSpellings.get(comparable(value))?.size ?? 0) > 1
    ? 'exact:' + exactName(value) : 'fold:' + comparable(value);
  for (const raw of existingSubjects) {
    const courseName = folderName(raw);
    if (!courseName) continue;
    const exact = teacherSubjects?.filter(subject => identity(subject.raw_subject) === identity(courseName)) ?? [];
    const shared = teacherSubjects?.filter(subject => identity(subject.subject_key) === identity(courseName)) ?? [];
    // Teacher scope is derived from the server's authorized subjects. A generic existing
    // corpus is explicitly shared, never represented as a particular SIGAA section.
    if (teacherSubjects && !exact.length && !shared.length) continue;
    const matchingSynced = syncedCourses.filter(course => identity(course.course_name) === identity(courseName));
    const exactTeacher = exact.length === 1 ? exact[0] : undefined;
    const courseId = matchingSynced.length === 1 && matchingSynced[0].course_id
      ? matchingSynced[0].course_id
      : exactTeacher?.sigaa_code ?? `local_${courseName.toLowerCase()}`;
    const displayFolder = courseName.replace(/^\d+_-_/, '').replace(/_-_T\d+$/i, '').replaceAll('_', ' ');
    const label = /[^\x00-\x7F]/.test(displayFolder) ? displayFolder : exactTeacher?.display_name ?? raw.replaceAll('_', ' ');
    const scope = exactTeacher?.class_section
      ? [exactTeacher.sigaa_code, `Turma ${exactTeacher.class_section}`].filter(Boolean).join(' · ')
      : 'Corpus compartilhado da disciplina';
    const key = identity(courseName);
    const previous = destinations.get(key);
    if (!previous || (hasAccents(courseName) && !hasAccents(previous.courseName)))
      destinations.set(key, { courseName, courseId, label, scope });
  }
  return [...destinations.values()].sort((a, b) => a.label.localeCompare(b.label, 'pt-BR') || a.courseName.localeCompare(b.courseName));
}
