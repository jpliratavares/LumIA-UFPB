/**
 * Utilitário para chamadas à API com autenticação (JWT ou X-User-Id).
 */
export interface SubjectInfo {
  id: string;
  name: string;
  raw?: string | null;
}

export interface UserPermissions {
  user_id: string;
  role: "student" | "teacher";
  is_platform_admin: boolean;
  can_upload_content: boolean;
  can_view_analytics: boolean;
  can_manage_platform: boolean;
  can_use_test_mode: boolean;
  test_mode_enabled: boolean;
  test_mode_subject_id: string | null;
  test_mode_subject_name: string | null;
}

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

export function getStoredSubjects(): SubjectInfo[] {
  const raw = sessionStorage.getItem("subjects");
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .map((item) => {
        if (typeof item === "string") {
          return { id: item, name: item.replace(/_/g, " ") };
        }
        if (item && typeof item.id === "string") {
          return {
            id: item.id,
            name: item.name || item.id.replace(/_/g, " "),
            raw: item.raw ?? null,
          } as SubjectInfo;
        }
        return null;
      })
      .filter(Boolean) as SubjectInfo[];
  } catch {
    return [];
  }
}

export function getStoredPermissions(): UserPermissions | null {
  const raw = sessionStorage.getItem("user_permissions");
  if (!raw) return null;
  try {
    return JSON.parse(raw) as UserPermissions;
  } catch {
    return null;
  }
}

export async function fetchUserPermissions(): Promise<UserPermissions | null> {
  try {
    const response = await fetch("/api/user/me", { headers: getAuthHeaders() });
    if (!response.ok) return null;
    const data = (await response.json()) as UserPermissions;
    sessionStorage.setItem("user_permissions", JSON.stringify(data));
    sessionStorage.setItem("user_role", data.role);
    return data;
  } catch {
    return null;
  }
}

export async function updateTestMode(enabled: boolean, subjectId?: string | null) {
  const response = await fetch("/api/user/test-mode", {
    method: "PUT",
    headers: getAuthHeaders(),
    body: JSON.stringify({
      enabled,
      subject_id: enabled ? subjectId : null,
    }),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.detail || "Erro ao atualizar modo de teste");
  }
  return response.json();
}

export function clearAuth(): void {
  sessionStorage.removeItem("token");
  sessionStorage.removeItem("user_id");
  sessionStorage.removeItem("user_name");
  sessionStorage.removeItem("user_role");
  sessionStorage.removeItem("subjects");
  sessionStorage.removeItem("user_permissions");
}
