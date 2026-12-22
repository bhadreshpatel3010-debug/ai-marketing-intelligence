const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export interface OverviewKPIs {
  total_spend: number;
  total_revenue: number;
  blended_roas: number;
  total_conversions: number;
  total_leads: number;
  hot_leads_count: number;
  avg_plant_capacity_pct: number;
  channel_breakdown: {
    channel: string;
    spend: number;
    revenue: number;
    conversions: number;
  }[];
}

export interface LeadRecord {
  id: number;
  company: string;
  industry: string;
  website_visits: number;
  email_opens: number;
  estimated_value: number;
  lead_score: number;
  segment: string;
}

export interface SegmentInsight {
  segment: string;
  lead_count: number;
  avg_score: number;
  total_pipeline_value: number;
  recommended_action: string;
}

export interface SQLChartPayload {
  sql_query: string;
  chart_type: "bar" | "line" | "pie" | "kpi" | "table";
  x_axis: string;
  y_axis: string;
  executive_summary: string;
  rows: Record<string, unknown>[];
}

export interface PlantCapacityItem {
  id: number;
  line_id: string;
  product_sku: string;
  available_capacity_pct: number;
  status: string;
  updated_at: string | null;
}

export interface CopilotMetadata {
  intent: string;
  sql_payload: SQLChartPayload | null;
  rag_citations: string[];
  plant_status: PlantCapacityItem[];
}

export interface MultiChannelCopy {
  email_subject: string;
  email_body: string;
  linkedin_post: string;
  ad_headline: string;
  ad_description: string;
  brand_compliance_score: number;
  supply_warning: string | null;
}

export interface IndexedDocument {
  filename: string;
  chunk_count: number;
  last_indexed: string;
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("marketing_ai_token");
}

export function setStoredToken(token: string): void {
  if (typeof window !== "undefined") {
    localStorage.setItem("marketing_ai_token", token);
  }
}

async function authHeaders(isJson = true): Promise<Record<string, string>> {
  const headers: Record<string, string> = {};
  if (isJson) headers["Content-Type"] = "application/json";
  const token = getStoredToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;
  return headers;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData;
  const headers = await authHeaders(!isFormData);
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: { ...headers, ...(init?.headers || {}) },
  });

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errBody.detail || `API Error (${res.status})`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  login: async (email: string, password: string) => {
    const form = new URLSearchParams();
    form.append("username", email);
    form.append("password", password);
    const res = await fetch(`${API_BASE_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form.toString(),
    });
    if (!res.ok) throw new Error("Invalid email or password");
    const data = await res.json();
    setStoredToken(data.access_token);
    return data as { access_token: string; role: string; full_name: string };
  },

  register: async (email: string, fullName: string, password: string) => {
    const data = await request<{ access_token: string; role: string; full_name: string }>(
      "/auth/register",
      {
        method: "POST",
        body: JSON.stringify({ email, full_name: fullName, password, role: "admin" }),
      }
    );
    setStoredToken(data.access_token);
    return data;
  },

  getOverview: () => request<OverviewKPIs>("/analytics/overview"),

  getLeads: (segment?: string) =>
    request<LeadRecord[]>(
      segment ? `/analytics/leads?segment=${encodeURIComponent(segment)}` : "/analytics/leads"
    ),

  rescoreLeads: () =>
    request<{ updated_leads: number; segments: SegmentInsight[] }>(
      "/analytics/leads/rescore",
      { method: "POST" }
    ),

  runNLQuery: (question: string) =>
    request<SQLChartPayload>("/analytics/query", {
      method: "POST",
      body: JSON.stringify({ question }),
    }),

  getPlantCapacity: () => request<PlantCapacityItem[]>("/analytics/plant-capacity"),

  updatePlantCapacity: (line_id: string, product_sku: string, available_capacity_pct: number) =>
    request<PlantCapacityItem>("/analytics/plant-capacity", {
      method: "POST",
      body: JSON.stringify({ line_id, product_sku, available_capacity_pct }),
    }),

  getDocuments: () => request<IndexedDocument[]>("/documents"),

  uploadDocument: (file: File) => {
    const formData = new FormData();
    formData.append("file", file);
    return request<{ filename: string; chunks_indexed: number }>("/documents/upload", {
      method: "POST",
      body: formData,
    });
  },

  deleteDocument: (filename: string) =>
    request<void>(`/documents/${encodeURIComponent(filename)}`, { method: "DELETE" }),

  generateContent: (payload: {
    product_brief: string;
    target_segment: string;
    tone: string;
    product_sku?: string;
  }) =>
    request<MultiChannelCopy>("/content/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  streamCopilot: async (
    question: string,
    handlers: {
      onMetadata: (meta: CopilotMetadata) => void;
      onToken: (text: string) => void;
      onDone: () => void;
      onError: (err: string) => void;
    },
    signal?: AbortSignal
  ) => {
    const headers = await authHeaders(true);
    const res = await fetch(`${API_BASE_URL}/chat/stream`, {
      method: "POST",
      headers,
      body: JSON.stringify({ question }),
      signal,
    });

    if (!res.ok || !res.body) {
      handlers.onError(`Stream failed (${res.status})`);
      return;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop() || "";

      for (const block of blocks) {
        const lines = block.split("\n");
        let eventType = "message";
        let dataStr = "";

        for (const line of lines) {
          if (line.startsWith("event: ")) eventType = line.slice(7).trim();
          if (line.startsWith("data: ")) dataStr = line.slice(6).trim();
        }
        if (!dataStr) continue;

        try {
          const parsed = JSON.parse(dataStr);
          if (eventType === "metadata") handlers.onMetadata(parsed);
          else if (eventType === "token") handlers.onToken(parsed.text || "");
          else if (eventType === "done") handlers.onDone();
          else if (eventType === "error") handlers.onError(parsed.detail || "Stream error");
        } catch {
          // Ignore partial JSON frames
        }
      }
    }
  },
};
