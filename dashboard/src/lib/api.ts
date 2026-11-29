const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/api/ws";
const API_TOKEN = process.env.NEXT_PUBLIC_API_TOKEN || "";

export { API_URL, WS_URL, API_TOKEN };

export function websocketUrl(): string {
  if (!API_TOKEN) return WS_URL;
  const join = WS_URL.includes("?") ? "&" : "?";
  return `${WS_URL}${join}token=${encodeURIComponent(API_TOKEN)}`;
}

function authHeaders(): HeadersInit {
  return API_TOKEN ? { Authorization: `Bearer ${API_TOKEN}` } : {};
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}/api${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...options?.headers,
    },
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(err || res.statusText);
  }
  return res.json();
}

export type PolicyRule = {
  id: string;
  name: string;
  description: string;
  priority: number;
  enabled: boolean;
  effect: string;
  match: Record<string, string>;
  params: Record<string, unknown>;
};

export type Approval = {
  id: string;
  conversation_id: string;
  tool_name: string;
  server_name: string;
  arguments: Record<string, unknown>;
  reason: string;
  status: string;
  created_at: string;
  expires_at: string;
};

export type AuditEntry = {
  id: string;
  timestamp: string;
  event_type: string;
  conversation_id: string;
  payload: Record<string, unknown>;
  prev_hash: string;
  entry_hash: string;
};

export type ChatEvent = {
  type: string;
  content?: string;
  tool?: string;
  arguments?: Record<string, unknown>;
  result?: string;
};
