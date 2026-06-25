const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/api/ws";

export { API_URL, WS_URL };

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}/api${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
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
