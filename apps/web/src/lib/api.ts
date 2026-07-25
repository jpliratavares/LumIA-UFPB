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
