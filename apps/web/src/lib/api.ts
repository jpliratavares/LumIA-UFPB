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
  totals: { subjects: number; students: number; academic_interactions: number };
  subjects: AnalyticsSubject[];
  generated_at: number;
}

export interface AnalyticsStudent {
  profile_id: string;
  student_id: string;
  name: string;
  academic_interactions: number;
  dok_distribution: Record<string, number>;
  last_interaction_at: number;
}

export interface PedagogicalReport {
  analytics_version: string;
  report_trace_id: string;
  student: { profile_id: string; student_id: string; name: string };
  subject: AnalyticsSubject;
  period_days: number;
  evidence: { source_interaction_count: number; source_interaction_hash: string; period_start: number; period_end: number };
  dok_distribution: Record<string, number>;
  dok_percentages: Record<string, number>;
  dominant_dok_level: number | null;
  cognitive_progression: CognitiveProgression;
  dok_trend: Array<{ interaction_id: string; timestamp: number; dok_level: number; dok_confidence: number; theme?: string | null }>;
  themes: Array<{
    theme: string;
    count: number;
    average_dok: number;
    average_confidence: number;
    last_access_at: number;
    dok_distribution: Record<string, number>;
    dok_percentages: Record<string, number>;
  }>;
  activity: Array<{ date: string; academic_interactions: number }>;
  activity_metrics: ActivityMetrics;
  cognitive_profile: {
    total_interactions: number;
    average_dok: number;
    high_dok_ratio: number;
    low_dok_ratio: number;
    dominant_dok_level: number | null;
    dok_percentages: Record<string, number>;
  };
  alerts: Array<{ type: string; severity: string; message: string }>;
  summary?: { summary_text?: string | null; status: string; summary_model?: string | null; summary_prompt_version?: string | null; summary_prompt_hash?: string | null; error_message?: string | null };
  cache_status?: "hit" | "miss" | "rebuilt";
  generated_at?: number;
}

export function fetchAnalyticsDashboard(period: string): Promise<AnalyticsDashboard> {
  return getJson<AnalyticsDashboard>(`/analytics/dashboard?period=${encodeURIComponent(period)}`);
}

export function fetchAnalyticsStudents(subjectRef: string, period: string): Promise<{ students: AnalyticsStudent[] }> {
  return getJson<{ students: AnalyticsStudent[] }>(
    `/analytics/subjects/${encodeURIComponent(subjectRef)}/students?period=${encodeURIComponent(period)}`
  );
}

export function fetchPedagogicalReport(subjectRef: string, profileId: string, period: string): Promise<PedagogicalReport> {
  return getJson<PedagogicalReport>(
    `/analytics/subjects/${encodeURIComponent(subjectRef)}/students/${encodeURIComponent(profileId)}/report?period=${encodeURIComponent(period)}`
  );
}

export function rebuildPedagogicalReport(subjectRef: string, profileId: string, period: string): Promise<PedagogicalReport> {
  return getJson<PedagogicalReport>(
    `/analytics/subjects/${encodeURIComponent(subjectRef)}/students/${encodeURIComponent(profileId)}/report/rebuild?period=${encodeURIComponent(period)}`,
    { method: "POST" }
  );
}
