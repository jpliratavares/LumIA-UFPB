export interface AnalyticsSubject {
  raw_subject: string;
  subject_key: string;
  subject_ref: string;
  display_name: string;
  sigaa_code?: string | null;
  class_section?: string | null;
  academic_interactions?: number;
  students?: number;
  dok_distribution?: Record<string, number>;
  dok_percentages?: Record<string, number>;
  dominant_dok_level?: number | null;
  dominant_dok_label?: string | null;
  dominant_dok_description?: string | null;
  average_confidence?: number | null;
  cognitive_progression?: CognitiveProgression;
  dominant_themes?: Array<{ theme: string; count: number; average_dok: number; average_confidence: number }>;
  last_interaction_at?: number | null;
  activity_metrics?: ActivityMetrics;
}

export interface CognitiveProgression {
  label: "progression" | "stability" | "regression" | "insufficient_data";
  trend: "upward" | "stable" | "downward" | "insufficient_data";
  dominant_level: number | null;
  percentages: Record<string, number>;
  sample_size: number;
  observations: string[];
}

export interface ActivityMetrics {
  interaction_count: number;
  frequency_per_week: number;
  average_interval_hours: number | null;
  last_activity_at: number | null;
}

export interface AnalyticsDashboard {
  analytics_version: string;
  period_days: number;
  totals: {
    subjects: number;
    students: number;
    academic_interactions: number;
    dominant_dok_level?: number | null;
    dominant_dok_label?: string | null;
    dominant_dok_description?: string | null;
    average_confidence?: number | null;
  };
  subjects: AnalyticsSubject[];
  generated_at: number;
}

export interface SubjectTheme {
  theme: string;
  count: number;
  average_dok: number;
  average_confidence: number;
  last_access_at: number;
  dok_distribution: Record<string, number>;
  dok_percentages: Record<string, number>;
}

export interface SubjectActivityPoint {
  date: string;
  academic_interactions: number;
}

export interface SubjectDOKTimelinePoint {
  date: string;
  academic_interactions: number;
  average_dok: number;
  average_confidence: number;
  dok_distribution: Record<string, number>;
}

export interface StudentDOKHistory {
  profile_id: string;
  student_id: string;
  student_name: string;
  academic_interactions: number;
  average_dok: number;
  average_confidence: number;
  dok_trend: Array<{
    interaction_id: string;
    timestamp: number;
    dok_level: number;
    dok_confidence: number;
    theme?: string | null;
  }>;
}

export interface RAGEvidence {
  source?: string | null;
  score?: number | null;
  text?: string | null;
}

export interface QuestionEvidence {
  interaction_id: string;
  timestamp: number;
  question: string;
  discipline?: string | null;
  course_unit?: string | null;
  course_topic?: string | null;
  material_used?: string[] | null;
  rag_sources?: string[];
  rag_retrieved_document_count?: number | null;
  rag_top_score?: number | null;
  rag_evidence?: RAGEvidence[];
  theme?: string | null;
  dok_level: number;
  dok_confidence: number;
  dok_source?: string | null;
  dok_methodology_version?: string | null;
  dok_classifier_model?: string | null;
  dok_prompt_version?: string | null;
  dok_rationale?: string | null;
  evidence_intent?: string | null;
  evidence_sufficiency?: string | null;
  evidence_rationale?: string | null;
  pedagogical_strategy?: string | null;
  evidence_version?: string | null;
  dok_context_source?: string | null;
  dok_context_messages?: number | null;
  lumia_version?: string | null;
  answer_model?: string | null;
  provider?: string | null;
  temperature?: number | null;
  trace_id?: string | null;
  classification_time_seconds?: number | null;
  total_response_time_seconds?: number | null;
  rag_retrieval_time_seconds?: number | null;
  estimated_total_tokens?: number | null;
}

export interface SubjectAnalytics {
  analytics_version: string;
  subject: AnalyticsSubject;
  period_days: number;
  academic_interactions: number;
  students: number;
  dok_distribution: Record<string, number>;
  dok_percentages: Record<string, number>;
  dominant_dok_level: number | null;
  dominant_dok_label?: string | null;
  dominant_dok_description?: string | null;
  average_confidence?: number | null;
  cognitive_progression: CognitiveProgression;
  themes: SubjectTheme[];
  activity: SubjectActivityPoint[];
  activity_metrics: ActivityMetrics;
  dok_timeline: SubjectDOKTimelinePoint[];
  alerts: Array<{ type: string; severity: string; message: string }>;
  evidence_summary: { entries: number; analyzed: number; insufficient: number; unclassified: number };
  engagement?: Engagement;
  generated_at: number;
}




export interface BenchmarkRunInfo {
  run_id: string;
  benchmark_version: string;
  model: string;
  methodology_version: string;
  prompt_version: string;
  lumia_version: string;
  timestamp: number;
  duration_seconds: number;
  dataset_hash?: string | null;
  git_commit?: string | null;
}

export interface BenchmarkMetrics {
  total_cases: number;
  classifiable_cases: number;
  evaluated_cases: number;
  correct_cases: number;
  accuracy: number;
  macro_f1: number;
  weighted_f1: number;
  coverage: number;
  per_dok: Record<string, { precision: number; recall: number; f1: number; support: number }>;
  confusion_matrix: { labels: number[]; matrix: number[][] };
  normalized_confusion_matrix?: { labels: number[]; matrix: number[][] };
  comparison_summary: {
    exact: number;
    underestimated: number;
    overestimated: number;
    uncovered: number;
  };
  confidence_calibration: Record<string, { total: number; correct: number; accuracy: number }>;
}

export interface BenchmarkErrorAnalysis {
  total_errors: number;
  by_subject: Record<string, number>;
  by_expected_dok: Record<string, number>;
  by_predicted_dok: Record<string, number>;
  by_topic: Record<string, number>;
  by_category: Record<string, number>;
  by_strategy: Record<string, number>;
  by_verb: Record<string, number>;
  low_confidence_errors: number;
  insufficient_context_errors: number;
}

export interface BenchmarkResult {
  case_id: string;
  question: string;
  category: string;
  classification_status: string;
  expected_dok: number | null;
  predicted_dok: number | null;
  confidence: number;
  classification_source: string;
  rationale: string;
  expected_rationale: string;
  execution_time: number;
  trace_id: string;
  correct: boolean;
  difference: number | null;
  comparison: "exact" | "underestimated" | "overestimated" | "inconclusive";
}

export interface BenchmarkReport {
  run: BenchmarkRunInfo;
  metrics: BenchmarkMetrics;
  error_analysis: BenchmarkErrorAnalysis;
  results: BenchmarkResult[];
}

export interface BenchmarkRunSummary extends BenchmarkRunInfo {
  metrics: BenchmarkMetrics;
  error_analysis: BenchmarkErrorAnalysis;
}

export interface BenchmarkRunList {
  runs: BenchmarkRunSummary[];
}

export interface BenchmarkComparison {
  base_run: BenchmarkRunInfo;
  candidate_run: BenchmarkRunInfo;
  metric_deltas: Record<string, number>;
  changed_cases: Array<{
    case_id: string;
    base_predicted_dok: number | null;
    candidate_predicted_dok: number | null;
    base_correct: boolean;
    candidate_correct: boolean;
  }>;
}

export interface GuidedQuestion { id: string; question: string; material: string; follow_up: string }
export interface GuidedOffer { attempt_id: string; questions: GuidedQuestion[] }
export interface GuidedAnswer { chat_id: string; question: string; answer: string; follow_up: string }
export interface Engagement {
  attempts: number; offered: number; participants: number; returning_participants: number; selected: number; answered: number;
  resolved: number; unresolved: number; fallback: number; assessment_offered: number;
  assessment_skipped: number; assessment_completed: number; assessment_no_response: number; assessment_insufficient_evidence: number;
  selection_rate: number | null; assessment_completion_rate: number | null;
}
