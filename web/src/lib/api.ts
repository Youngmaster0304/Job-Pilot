/**
 * JobPilot API client helpers.
 * The FastAPI backend verifies the Supabase JWT itself (JWKS), so browser and
 * server callers just forward the user's access token as a Bearer header.
 * PII rule: never log request/response bodies here (they may carry resume
 * text or emails).
 */

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8011";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(
  path: string,
  options: {
    method?: string;
    token?: string;
    body?: unknown;
  } = {},
): Promise<T> {
  const { method = "GET", token, body } = options;
  const resp = await fetch(`${API_URL}${path}`, {
    method,
    headers: {
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
  if (!resp.ok) {
    let detail = `request failed (${resp.status})`;
    try {
      const data = (await resp.json()) as { detail?: string };
      if (data.detail) detail = data.detail;
    } catch {
      // non-JSON error body: keep generic message
    }
    throw new ApiError(resp.status, detail);
  }
  return (await resp.json()) as T;
}

// --- account shapes (mirror app/api/account.py) ---

export interface MeResponse {
  user_id: string;
  profile: Record<string, unknown> | null;
  alerts: {
    enabled: boolean;
    frequency: "daily" | "weekly";
    min_score: number;
    last_sent_at?: string | null;
  };
  notifications: { channel: string; enabled: boolean; frequency: string }[];
}

export interface SearchResult {
  id: string;
  title: string;
  company: string;
  location?: string | null;
  country?: string | null;
  remote?: boolean;
  seniority?: string;
  skills?: string[];
  snippet?: string;
  score: number;
  url: string;
  posted_at?: string | null;
}

export const api = {
  me: (token: string) => request<MeResponse>("/me", { token }),
  patchAlerts: (
    token: string,
    body: Partial<{ enabled: boolean; frequency: "daily" | "weekly"; min_score: number }>,
  ) => request<Record<string, unknown>>("/me/alerts", { method: "PATCH", token, body }),
  patchNotification: (
    token: string,
    body: { channel: string; enabled?: boolean; frequency?: string },
  ) =>
    request<Record<string, unknown>>("/me/notifications", {
      method: "PATCH",
      token,
      body,
    }),
  deleteMe: (token: string) =>
    request<{ deleted: Record<string, number>; auth_user_deleted: boolean }>(
      "/me",
      { method: "DELETE", token },
    ),
  search: (params: Record<string, string>) => {
    const qs = new URLSearchParams(params).toString();
    return request<{ results: SearchResult[]; total: number; took_ms: number }>(
      `/search?${qs}`,
    );
  },
  stats: () =>
    request<{ totals: Record<string, number> }>("/stats"),
};
