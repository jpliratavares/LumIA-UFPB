import type { SubjectAnalytics } from './contracts';

// Explicit allowlist: never serialize an entire API payload to a teacher's download.
export function aggregateReport(report: SubjectAnalytics) {
  const evidence = report.evidence_summary;
  return {
    analytics_version: report.analytics_version,
    period_days: report.period_days,
    generated_at: report.generated_at,
    subject: { display_name: report.subject.display_name, subject_ref: report.subject.subject_ref,
      sigaa_code: report.subject.sigaa_code, class_section: report.subject.class_section },
    academic_interactions: report.academic_interactions,
    students_with_interactions: report.students,
    classified_task_demand: { ...report.dok_distribution },
    themes: report.themes.map(theme => ({ theme: theme.theme, count: theme.count })),
    activity: report.dok_timeline.map(item => ({ date: item.date, academic_interactions: item.academic_interactions })),
    recent_evidence_sample: evidence ? { entries: evidence.entries, analyzed: evidence.analyzed, insufficient: evidence.insufficient, unclassified: evidence.unclassified } : null,
    engagement: report.engagement ? Object.fromEntries(['attempts', 'offered', 'participants', 'returning_participants', 'selected', 'answered', 'resolved', 'unresolved', 'fallback', 'assessment_offered', 'assessment_skipped', 'assessment_completed', 'assessment_no_response', 'assessment_insufficient_evidence', 'selection_rate', 'assessment_completion_rate'].map(key => [key, report.engagement![key as keyof typeof report.engagement]])) : null,
    limitations: ['DOK classification describes task demand, not student proficiency.',
      'Evidence counts cover only the recent API sample, not the whole class.',
      'Engagement is observed participation, not interest or proficiency.'],
  };
}

export function downloadAggregateReport(report: SubjectAnalytics) {
  const blob = new Blob([JSON.stringify(aggregateReport(report), null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `analytics-${report.period_days}d-agregado.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
