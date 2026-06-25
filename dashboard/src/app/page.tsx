"use client";

import { useCallback, useEffect, useState } from "react";
import {
  api,
  Approval,
  AuditEntry,
  ChatEvent,
  PolicyRule,
} from "@/lib/api";
import { useWebSocket, WsMessage } from "@/lib/useWebSocket";

type Tab = "chat" | "rules" | "approvals" | "audit" | "servers" | "dryrun";

const EFFECTS = ["BLOCK", "REQUIRE_APPROVAL", "VALIDATE", "BUDGET", "ALLOW"];

function EffectBadge({ effect }: { effect: string }) {
  const cls =
    effect === "BLOCK" ? "badge-block" :
    effect === "REQUIRE_APPROVAL" ? "badge-approval" :
    effect === "ALLOW" ? "badge-allow" :
    "badge bg-slate-700 text-slate-300";
  return <span className={cls}>{effect}</span>;
}

export default function Dashboard() {
  const [tab, setTab] = useState<Tab>("chat");
  const [rules, setRules] = useState<PolicyRule[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [auditIntegrity, setAuditIntegrity] = useState(true);
  const [servers, setServers] = useState<Record<string, unknown>>({});
  const [tools, setTools] = useState<unknown[]>([]);
  const [health, setHealth] = useState<Record<string, unknown>>({});
  const [chatInput, setChatInput] = useState("");
  const [chatEvents, setChatEvents] = useState<ChatEvent[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [liveEvents, setLiveEvents] = useState<WsMessage[]>([]);
  const [budget, setBudget] = useState<Record<string, unknown> | null>(null);

  const [newRule, setNewRule] = useState({
    name: "",
    description: "",
    priority: 50,
    effect: "BLOCK",
    tool_pattern: "",
    reason: "",
  });

  const [dryRun, setDryRun] = useState({
    tool_name: "delete_records",
    server_name: "infra",
    arguments: '{"table": "users", "record_ids": [1]}',
    rule_name: "Test block",
    rule_effect: "BLOCK",
    tool_pattern: "delete_records",
  });
  const [dryRunResult, setDryRunResult] = useState<Record<string, unknown> | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [r, a, aud, s, t, h] = await Promise.all([
        api<PolicyRule[]>("/rules"),
        api<Approval[]>("/approvals"),
        api<{ entries: AuditEntry[]; integrity_ok: boolean }>("/audit"),
        api<{ connected: unknown[]; registered: unknown[] }>("/mcp/servers"),
        api<unknown[]>("/tools"),
        api<Record<string, unknown>>("/health"),
      ]);
      setRules(r);
      setApprovals(a);
      setAudit(aud.entries);
      setAuditIntegrity(aud.integrity_ok);
      setServers(s);
      setTools(t);
      setHealth(h);
      if (conversationId) {
        const b = await api<Record<string, unknown>>(`/budget/${conversationId}`);
        setBudget(b);
      }
    } catch (e) {
      console.error("Refresh failed:", e);
    }
  }, [conversationId]);

  useEffect(() => {
    refresh();
    const interval = setInterval(refresh, 10000);
    return () => clearInterval(interval);
  }, [refresh]);

  const onWsMessage = useCallback((msg: WsMessage) => {
    setLiveEvents((prev) => [msg, ...prev].slice(0, 50));
    if (msg.type === "approval_requested" || msg.type === "approval_resolved") {
      refresh();
    }
    if (msg.type === "audit_entry" && msg.data.entry) {
      setAudit((prev) => [msg.data.entry as AuditEntry, ...prev].slice(0, 100));
    }
    if (msg.type === "chat_event" && msg.data) {
      setChatEvents((prev) => [...prev, msg.data as ChatEvent]);
    }
    if (msg.type === "policies_reloaded") {
      refresh();
    }
  }, [refresh]);

  const { connected: wsConnected } = useWebSocket(onWsMessage);

  const toggleRule = async (rule: PolicyRule) => {
    await api(`/rules/${rule.id}`, {
      method: "PATCH",
      body: JSON.stringify({ enabled: !rule.enabled }),
    });
    refresh();
  };

  const createRule = async () => {
    await api("/rules", {
      method: "POST",
      body: JSON.stringify({
        name: newRule.name,
        description: newRule.description,
        priority: newRule.priority,
        enabled: true,
        effect: newRule.effect,
        match: { tool_pattern: newRule.tool_pattern || undefined },
        params: { reason: newRule.reason || `Rule: ${newRule.name}` },
      }),
    });
    setNewRule({ name: "", description: "", priority: 50, effect: "BLOCK", tool_pattern: "", reason: "" });
    refresh();
  };

  const resolveApproval = async (id: string, approved: boolean) => {
    await api(`/approvals/${id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ approved }),
    });
    refresh();
  };

  const sendChat = async () => {
    if (!chatInput.trim()) return;
    setLoading(true);
    setChatEvents([{ type: "user", content: chatInput }]);
    try {
      const res = await api<{ conversation_id: string; events: ChatEvent[] }>("/chat", {
        method: "POST",
        body: JSON.stringify({ message: chatInput, conversation_id: conversationId }),
      });
      setConversationId(res.conversation_id);
      setChatEvents(res.events);
      const b = await api<Record<string, unknown>>(`/budget/${res.conversation_id}`);
      setBudget(b);
    } catch (e) {
      setChatEvents([{ type: "error", content: String(e) }]);
    } finally {
      setLoading(false);
      setChatInput("");
    }
  };

  const runDryRun = async () => {
    try {
      const result = await api<Record<string, unknown>>("/policy/dry-run", {
        method: "POST",
        body: JSON.stringify({
          tool_name: dryRun.tool_name,
          server_name: dryRun.server_name,
          arguments: JSON.parse(dryRun.arguments),
          candidate_rule: {
            name: dryRun.rule_name,
            effect: dryRun.rule_effect,
            match: { tool_pattern: dryRun.tool_pattern },
            params: { reason: "Dry run test" },
          },
        }),
      });
      setDryRunResult(result);
    } catch (e) {
      setDryRunResult({ error: String(e) });
    }
  };

  const tabs: { id: Tab; label: string }[] = [
    { id: "chat", label: "Agent Chat" },
    { id: "rules", label: "Guardrails" },
    { id: "approvals", label: `Approvals (${approvals.length})` },
    { id: "audit", label: "Audit Chain" },
    { id: "servers", label: "MCP Servers" },
    { id: "dryrun", label: "Policy Dry-Run" },
  ];

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold tracking-tight">
              <span className="text-cyan-400">Armor</span>IQ-mini
            </h1>
            <p className="text-xs text-slate-500">Guarded AI Agent · Policy Decision Point</p>
          </div>
          <div className="flex items-center gap-4 text-sm">
            <span className={`flex items-center gap-1.5 ${wsConnected ? "text-emerald-400" : "text-rose-400"}`}>
              <span className={`w-2 h-2 rounded-full ${wsConnected ? "bg-emerald-400" : "bg-rose-400"}`} />
              {wsConnected ? "Live" : "Reconnecting"}
            </span>
            <span className="text-slate-500">
              {String(health.policy_rules ?? 0)} rules · {tools.length} tools
            </span>
            {auditIntegrity ? (
              <span className="badge-allow">Chain OK</span>
            ) : (
              <span className="badge-block">Chain Broken</span>
            )}
          </div>
        </div>
      </header>

      <nav className="border-b border-slate-800 bg-slate-900/40">
        <div className="max-w-7xl mx-auto px-6 flex gap-1">
          {tabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
                tab === t.id
                  ? "border-cyan-400 text-cyan-300"
                  : "border-transparent text-slate-500 hover:text-slate-300"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </nav>

      <main className="max-w-7xl mx-auto px-6 py-6">
        {tab === "chat" && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 card flex flex-col h-[70vh]">
              <h2 className="text-lg font-semibold mb-4">Agent Chat</h2>
              <div className="flex-1 overflow-y-auto space-y-3 mb-4">
                {chatEvents.length === 0 && (
                  <p className="text-slate-500 text-sm">
                    Try: &quot;Query the users table&quot; or &quot;Deploy api-gateway v2.0 to production&quot;
                  </p>
                )}
                {chatEvents.map((ev, i) => (
                  <div key={i} className={`p-3 rounded-lg text-sm ${
                    ev.type === "error" ? "bg-rose-500/10 text-rose-300" :
                    ev.type === "tool_call" ? "bg-amber-500/10 mono" :
                    ev.type === "tool_result" ? "bg-slate-800 mono text-xs" :
                    ev.type === "injection_warning" ? "bg-rose-500/10 text-rose-300" :
                    "bg-slate-800/50"
                  }`}>
                    {ev.type === "tool_call" && (
                      <div><span className="text-amber-400">TOOL CALL</span> {ev.tool}({JSON.stringify(ev.arguments)})</div>
                    )}
                    {ev.type === "tool_result" && (
                      <div><span className="text-cyan-400">RESULT</span> {ev.tool}: {ev.result}</div>
                    )}
                    {ev.content && <div>{ev.content}</div>}
                  </div>
                ))}
              </div>
              <div className="flex gap-2">
                <input
                  className="flex-1 bg-slate-800 border border-slate-700 rounded-lg px-4 py-2 text-sm focus:outline-none focus:border-cyan-500"
                  placeholder="Ask the guarded agent..."
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && sendChat()}
                  disabled={loading}
                />
                <button className="btn-primary" onClick={sendChat} disabled={loading}>
                  {loading ? "Running..." : "Send"}
                </button>
              </div>
            </div>
            <div className="space-y-4">
              {budget && (
                <div className="card">
                  <h3 className="font-semibold mb-2">Token Budget</h3>
                  <div className="text-2xl font-bold text-cyan-400">
                    {String(budget.remaining)} <span className="text-sm text-slate-500">/ {String(budget.token_limit)}</span>
                  </div>
                  <div className="mt-2 h-2 bg-slate-800 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-cyan-500 rounded-full transition-all"
                      style={{ width: `${Math.min(100, (Number(budget.tokens_used) / Number(budget.token_limit)) * 100)}%` }}
                    />
                  </div>
                </div>
              )}
              <div className="card">
                <h3 className="font-semibold mb-2">Live Events</h3>
                <div className="space-y-1 max-h-48 overflow-y-auto text-xs mono">
                  {liveEvents.slice(0, 10).map((ev, i) => (
                    <div key={i} className="text-slate-400">
                      <span className="text-cyan-500">{ev.type}</span>
                    </div>
                  ))}
                  {liveEvents.length === 0 && <p className="text-slate-600">Waiting for events...</p>}
                </div>
              </div>
              <div className="card">
                <h3 className="font-semibold mb-2">Discovered Tools</h3>
                <div className="space-y-1 text-xs mono max-h-40 overflow-y-auto">
                  {(tools as { name: string; description: string }[]).map((t) => (
                    <div key={t.name} className="text-slate-400">
                      <span className="text-emerald-400">{t.name}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {tab === "rules" && (
          <div className="space-y-6">
            <div className="card">
              <h2 className="text-lg font-semibold mb-4">Create Guardrail Rule</h2>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <input className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm" placeholder="Rule name" value={newRule.name} onChange={(e) => setNewRule({ ...newRule, name: e.target.value })} />
                <input className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm" placeholder="Tool pattern (e.g. delete_records)" value={newRule.tool_pattern} onChange={(e) => setNewRule({ ...newRule, tool_pattern: e.target.value })} />
                <select className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm" value={newRule.effect} onChange={(e) => setNewRule({ ...newRule, effect: e.target.value })}>
                  {EFFECTS.map((e) => <option key={e} value={e}>{e}</option>)}
                </select>
                <input className="bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm md:col-span-2" placeholder="Reason / description" value={newRule.reason} onChange={(e) => setNewRule({ ...newRule, reason: e.target.value })} />
                <button className="btn-primary" onClick={createRule}>Create Rule</button>
              </div>
            </div>

            <div className="card">
              <h2 className="text-lg font-semibold mb-4">Active Guardrails ({rules.length})</h2>
              <p className="text-xs text-slate-500 mb-4">Toggle rules live — changes propagate instantly without restart</p>
              <div className="space-y-2">
                {rules.map((rule) => (
                  <div key={rule.id} className={`flex items-center justify-between p-3 rounded-lg border ${rule.enabled ? "border-slate-700 bg-slate-800/50" : "border-slate-800 bg-slate-900/30 opacity-50"}`}>
                    <div className="flex items-center gap-3">
                      <EffectBadge effect={rule.effect} />
                      <div>
                        <div className="font-medium">{rule.name}</div>
                        <div className="text-xs text-slate-500">
                          priority {rule.priority}
                          {rule.match?.tool_pattern && ` · tool: ${rule.match.tool_pattern}`}
                        </div>
                      </div>
                    </div>
                    <button
                      className={rule.enabled ? "btn-danger" : "btn-primary"}
                      onClick={() => toggleRule(rule)}
                    >
                      {rule.enabled ? "Disable" : "Enable"}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {tab === "approvals" && (
          <div className="card">
            <h2 className="text-lg font-semibold mb-4">Pending Approvals</h2>
            {approvals.length === 0 ? (
              <p className="text-slate-500 text-sm">No pending approvals. Try deploying to production.</p>
            ) : (
              <div className="space-y-3">
                {approvals.map((a) => (
                  <div key={a.id} className="p-4 rounded-lg border border-amber-500/30 bg-amber-500/5">
                    <div className="flex justify-between items-start">
                      <div>
                        <div className="font-medium text-amber-300">{a.server_name}.{a.tool_name}</div>
                        <div className="text-xs text-slate-500 mt-1">{a.reason}</div>
                        <pre className="text-xs mono mt-2 text-slate-400">{JSON.stringify(a.arguments, null, 2)}</pre>
                        <div className="text-xs text-slate-600 mt-1">Expires: {new Date(a.expires_at).toLocaleTimeString()}</div>
                      </div>
                      <div className="flex gap-2">
                        <button className="btn-primary" onClick={() => resolveApproval(a.id, true)}>Approve</button>
                        <button className="btn-danger" onClick={() => resolveApproval(a.id, false)}>Deny</button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {tab === "audit" && (
          <div className="card">
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-semibold">Tamper-Evident Audit Chain</h2>
              {auditIntegrity ? (
                <span className="badge-allow">Integrity Verified</span>
              ) : (
                <span className="badge-block">Chain Compromised</span>
              )}
            </div>
            <div className="space-y-2 max-h-[70vh] overflow-y-auto">
              {audit.map((entry) => (
                <div key={entry.id} className="p-3 rounded-lg bg-slate-800/50 border border-slate-700 text-xs mono">
                  <div className="flex justify-between text-slate-400 mb-1">
                    <span className="text-cyan-400">{entry.event_type}</span>
                    <span>{new Date(entry.timestamp).toLocaleTimeString()}</span>
                  </div>
                  <div className="text-slate-500 truncate">hash: {entry.entry_hash.slice(0, 16)}...</div>
                  <div className="text-slate-500 truncate">prev: {entry.prev_hash.slice(0, 16)}...</div>
                  <pre className="mt-1 text-slate-400 whitespace-pre-wrap">{JSON.stringify(entry.payload, null, 2)}</pre>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === "servers" && (
          <div className="card">
            <h2 className="text-lg font-semibold mb-4">MCP Server Registry</h2>
            <div className="space-y-3">
              {((servers as { connected?: { name: string; healthy: boolean; tool_count: number; tools: string[] }[] }).connected || []).map((s) => (
                <div key={s.name} className="p-4 rounded-lg border border-slate-700">
                  <div className="flex items-center gap-3">
                    <span className={`w-2 h-2 rounded-full ${s.healthy ? "bg-emerald-400" : "bg-rose-400"}`} />
                    <span className="font-medium">{s.name}</span>
                    <span className="text-xs text-slate-500">{s.tool_count} tools</span>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {s.tools?.map((t) => (
                      <span key={t} className="badge bg-slate-800 text-slate-400 mono">{t}</span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === "dryrun" && (
          <div className="card max-w-2xl">
            <h2 className="text-lg font-semibold mb-4">Policy Dry-Run Simulator</h2>
            <p className="text-sm text-slate-500 mb-4">Test a candidate rule against a tool call before enabling it.</p>
            <div className="space-y-3">
              <input className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm" value={dryRun.tool_name} onChange={(e) => setDryRun({ ...dryRun, tool_name: e.target.value })} placeholder="Tool name" />
              <input className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm" value={dryRun.server_name} onChange={(e) => setDryRun({ ...dryRun, server_name: e.target.value })} placeholder="Server name" />
              <textarea className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm mono h-20" value={dryRun.arguments} onChange={(e) => setDryRun({ ...dryRun, arguments: e.target.value })} />
              <select className="w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm" value={dryRun.rule_effect} onChange={(e) => setDryRun({ ...dryRun, rule_effect: e.target.value })}>
                {EFFECTS.map((e) => <option key={e} value={e}>{e}</option>)}
              </select>
              <button className="btn-primary" onClick={runDryRun}>Run Dry-Run</button>
              {dryRunResult && (
                <pre className="bg-slate-800 p-4 rounded-lg text-xs mono overflow-auto">{JSON.stringify(dryRunResult, null, 2)}</pre>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
