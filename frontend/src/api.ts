import type {
  CompanyDetail,
  CompanyPage,
  IngestionJob,
  IngestionLog,
  SourceRecord,
  TokenResponse,
  User,
} from "./types";

const ACCESS_KEY = "cp_access";
const REFRESH_KEY = "cp_refresh";
const USER_KEY = "cp_user";

export function getStoredUser(): User | null {
  const raw = localStorage.getItem(USER_KEY);
  return raw ? (JSON.parse(raw) as User) : null;
}

export function storeSession(payload: TokenResponse) {
  localStorage.setItem(ACCESS_KEY, payload.access_token);
  localStorage.setItem(REFRESH_KEY, payload.refresh_token);
  localStorage.setItem(USER_KEY, JSON.stringify(payload.user));
}

export function clearSession() {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
  localStorage.removeItem(USER_KEY);
}

async function refreshSession(): Promise<boolean> {
  const refresh = localStorage.getItem(REFRESH_KEY);
  if (!refresh) return false;
  const response = await fetch("/api/v1/auth/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refresh }),
  });
  if (!response.ok) {
    clearSession();
    return false;
  }
  storeSession((await response.json()) as TokenResponse);
  return true;
}

export async function api<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  const access = localStorage.getItem(ACCESS_KEY);
  if (access) headers.set("Authorization", `Bearer ${access}`);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(path, { ...init, headers });
  if (response.status === 401 && retry && (await refreshSession())) {
    return api<T>(path, init, false);
  }
  if (!response.ok) {
    let detail = "request failed";
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) {
        detail = body.detail
          .map((item) =>
            typeof item === "object" && item && "msg" in item
              ? String((item as { msg: string }).msg)
              : String(item),
          )
          .join(", ");
      }
    } catch {
      detail = response.statusText;
    }
    throw new Error(detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export function register(email: string, password: string) {
  return api<TokenResponse>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function login(email: string, password: string) {
  return api<TokenResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function fetchMe() {
  return api<User>("/api/v1/auth/me");
}

export function searchCompanies(params: {
  q?: string;
  country?: string;
  status?: string;
  page?: number;
}) {
  const query = new URLSearchParams();
  if (params.q) query.set("q", params.q);
  if (params.country) query.set("country", params.country);
  if (params.status) query.set("status", params.status);
  query.set("page", String(params.page ?? 1));
  return api<CompanyPage>(`/api/v1/companies?${query.toString()}`);
}

export function fetchCompany(id: string) {
  return api<CompanyDetail>(`/api/v1/companies/${id}`);
}

export function fetchCompanySources(id: string) {
  return api<SourceRecord[]>(`/api/v1/companies/${id}/sources`);
}

export function fetchJobs() {
  return api<IngestionJob[]>("/api/v1/admin/ingestion/jobs");
}

export function fetchJobLogs(id: string) {
  return api<IngestionLog[]>(`/api/v1/admin/ingestion/jobs/${id}/logs`);
}

export function queueWikidata(limit = 5) {
  return api<IngestionJob>("/api/v1/admin/ingestion/jobs", {
    method: "POST",
    body: JSON.stringify({ source: "wikidata", job_type: "seed", limit }),
  });
}

export function uploadCsv(file: File) {
  const body = new FormData();
  body.append("file", file);
  return api<IngestionJob>("/api/v1/admin/ingestion/csv", {
    method: "POST",
    body,
  });
}
