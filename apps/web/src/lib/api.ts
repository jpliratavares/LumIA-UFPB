/**
 * Utilitário para chamadas à API com autenticação (JWT ou X-User-Id).
 */
export function getAuthHeaders(includeContentType = true): Record<string, string> {
  const token = sessionStorage.getItem("token");
  const userId = sessionStorage.getItem("user_id");
  const headers: Record<string, string> = {};
  if (includeContentType) headers["Content-Type"] = "application/json";
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (userId) {
    headers["X-User-Id"] = userId;
  }
  return headers;
}

export function isAuthenticated(): boolean {
  return !!(sessionStorage.getItem("token") || sessionStorage.getItem("user_id"));
}

export function clearAuth(): void {
  sessionStorage.removeItem("token");
  sessionStorage.removeItem("user_id");
  sessionStorage.removeItem("user_name");
  sessionStorage.removeItem("user_role");
  sessionStorage.removeItem("subjects");
}

async function getJson<T>(url: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      ...getAuthHeaders(init.method !== "GET"),
      ...(init.headers ?? {}),
    },
  });
  if (!response.ok) {
    throw new Error(response.status === 403 ? "Acesso restrito." : `Erro ${response.status}`);
  }
  return response.json() as Promise<T>;
}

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
  student_id: string;
  student_name: string;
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
  student_dok_history: StudentDOKHistory[];
  alerts: Array<{ type: string; severity: string; message: string }>;
  question_evidence: QuestionEvidence[];
  generated_at: number;
}

export function fetchAnalyticsDashboard(period: string): Promise<AnalyticsDashboard> {
  return getJson<AnalyticsDashboard>(`/analytics/dashboard?period=${encodeURIComponent(period)}`);
}

export function fetchSubjectAnalytics(subjectRef: string, period: string): Promise<SubjectAnalytics> {
  return getJson<SubjectAnalytics>(
    `/analytics/subjects/${encodeURIComponent(subjectRef)}?period=${encodeURIComponent(period)}`
  );
}

export async function exportSubjectAnalytics(subjectRef: string, period: string): Promise<void> {
  const response = await fetch(
    `/analytics/subjects/${encodeURIComponent(subjectRef)}/export?period=${encodeURIComponent(period)}`,
    { headers: getAuthHeaders(false) }
  );
  if (!response.ok) {
    throw new Error(response.status === 403 ? "Acesso restrito." : `Erro ${response.status}`);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `analytics-${subjectRef}-${period}d.json`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
