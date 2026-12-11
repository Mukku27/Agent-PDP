"use client";

import { useCallback, useEffect, useState } from "react";
import { ApprovalsPanel } from "@/components/ApprovalsPanel";
import { AuditPanel } from "@/components/AuditPanel";
import { ChatPanel } from "@/components/ChatPanel";
import { DryRunPanel } from "@/components/DryRunPanel";
import { HeaderBar } from "@/components/HeaderBar";
import { RuleDraft, RulesPanel } from "@/components/RulesPanel";
import { ConnectedServer, ServersPanel } from "@/components/ServersPanel";
import { StatusBanner } from "@/components/StatusBanner";
import { ConsoleTab, TabNav } from "@/components/TabNav";
import {
  API_URL,
  api,
  Approval,
  AuditEntry,
  ChatEvent,
  PolicyRule,
} from "@/lib/api";
import { useWebSocket, WsMessage } from "@/lib/useWebSocket";

type ServerList = { connected?: ConnectedServer[] };

export default function Dashboard() {
  const [tab, setTab] = useState<ConsoleTab>("chat");
  const [rules, setRules] = useState<PolicyRule[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [auditIntegrity, setAuditIntegrity] = useState(true);
  const [servers, setServers] = useState<ConnectedServer[]>([]);
  const [tools, setTools] = useState<{ name: string }[]>([]);
  const [health, setHealth] = useState<Record<string, unknown>>({});
  const [chatInput, setChatInput] = useState("");
  const [chatEvents, setChatEvents] = useState<ChatEvent[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [awaitingApproval, setAwaitingApproval] = useState(false);
  const [liveEvents, setLiveEvents] = useState<WsMessage[]>([]);
  const [budget, setBudget] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [ruleRows, approvalRows, auditBody, serverBody, toolRows, healthBody] = await Promise.all([
        api<PolicyRule[]>("/rules"),
        api<Approval[]>("/approvals"),
        api<{ entries: AuditEntry[]; integrity_ok: boolean }>("/audit"),
        api<ServerList>("/mcp/servers"),
        api<{ name: string }[]>("/tools"),
        api<Record<string, unknown>>("/health"),
      ]);
      setRules(ruleRows);
      setApprovals(approvalRows);
      setAudit(auditBody.entries);
      setAuditIntegrity(auditBody.integrity_ok);
      setServers(serverBody.connected ?? []);
      setTools(toolRows);
      setHealth(healthBody);
      setError(null);
      if (conversationId) {
        setBudget(await api<Record<string, unknown>>(`/budget/${conversationId}`));
      }
    } catch (err) {
      const text = err instanceof Error ? err.message : String(err);
      if (text.includes("401") || text.includes("Unauthorized")) {
        setError("The API rejected the console token. Set NEXT_PUBLIC_API_TOKEN to the same value as API_TOKEN.");
      } else {
        setError(`Cannot reach the API at ${API_URL}. Start the backend, then refresh.`);
      }
    }
  }, [conversationId]);

  useEffect(() => {
    refresh();
    const interval = setInterval(refresh, 10000);
    return () => clearInterval(interval);
  }, [refresh]);

  const onWsMessage = useCallback((msg: WsMessage) => {
    setLiveEvents((prev) => [msg, ...prev].slice(0, 50));
    if (msg.type === "approval_requested") {
      setAwaitingApproval(true);
      refresh();
    }
    if (msg.type === "approval_resolved" || msg.type === "approval_expired") {
      setAwaitingApproval(false);
      refresh();
    }
    if (msg.type === "audit_entry" && msg.data.entry) {
      setAudit((prev) => [msg.data.entry as AuditEntry, ...prev].slice(0, 100));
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
    await refresh();
  };

  const createRule = async (draft: RuleDraft) => {
    const match: Record<string, string> = {};
    if (draft.tool_pattern) match.tool_pattern = draft.tool_pattern;
    if (draft.arg_path) match.arg_path = draft.arg_path;
    if (draft.arg_pattern) match.arg_pattern = draft.arg_pattern;
    await api("/rules", {
      method: "POST",
      body: JSON.stringify({
        name: draft.name,
        description: draft.reason,
        priority: draft.priority || 50,
        enabled: true,
        effect: draft.effect,
        match,
        params: { reason: draft.reason || `Rule: ${draft.name}` },
      }),
    });
    await refresh();
  };

  const deleteRule = async (rule: PolicyRule) => {
    await api(`/rules/${rule.id}`, { method: "DELETE" });
    await refresh();
  };

  const reconnectServer = async (name: string) => {
    await api(`/mcp/servers/${encodeURIComponent(name)}/reconnect`, { method: "POST" });
    await refresh();
  };

  const resolveApproval = async (id: string, approved: boolean) => {
    await api(`/approvals/${id}/resolve`, {
      method: "POST",
      body: JSON.stringify({ approved }),
    });
    setAwaitingApproval(false);
    await refresh();
  };

  const sendChat = async () => {
    const message = chatInput.trim();
    if (!message) return;
    setLoading(true);
    setAwaitingApproval(false);
    setChatEvents([{ type: "user", content: message }]);
    try {
      const res = await api<{ conversation_id: string; events: ChatEvent[] }>("/chat", {
        method: "POST",
        body: JSON.stringify({ message, conversation_id: conversationId }),
      });
      setConversationId(res.conversation_id);
      setChatEvents(res.events);
      setBudget(await api<Record<string, unknown>>(`/budget/${res.conversation_id}`));
      setError(null);
    } catch (err) {
      setChatEvents([{ type: "error", content: err instanceof Error ? err.message : String(err) }]);
    } finally {
      setLoading(false);
      setAwaitingApproval(false);
      setChatInput("");
    }
  };

  const runDryRun = async (draft: {
    tool_name: string;
    server_name: string;
    arguments: string;
    rule_effect: string;
    tool_pattern: string;
  }) => {
    let parsed: Record<string, unknown> = {};
    try {
      parsed = JSON.parse(draft.arguments) as Record<string, unknown>;
    } catch {
      throw new Error("Arguments must be JSON.");
    }
    return api<Record<string, unknown>>("/policy/dry-run", {
      method: "POST",
      body: JSON.stringify({
        tool_name: draft.tool_name,
        server_name: draft.server_name,
        arguments: parsed,
        candidate_rule: {
          name: "Dry run",
          effect: draft.rule_effect,
          match: { tool_pattern: draft.tool_pattern },
          params: { reason: "Dry run" },
        },
      }),
    });
  };

  return (
    <div className="min-h-screen">
      <HeaderBar
        connected={wsConnected}
        ruleCount={Number(health.policy_rules ?? rules.length)}
        toolCount={tools.length}
        auditOk={auditIntegrity}
      />
      <TabNav tab={tab} approvalCount={approvals.length} onChange={setTab} />
      <main className="max-w-7xl mx-auto px-6 py-6">
        <StatusBanner message={error} />
        <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
          {tab === "chat" && (
            <ChatPanel
              events={chatEvents}
              input={chatInput}
              loading={loading}
              awaitingApproval={awaitingApproval}
              budget={budget}
              liveEvents={liveEvents}
              tools={tools}
              onInput={setChatInput}
              onSend={sendChat}
            />
          )}
          {tab === "rules" && (
            <RulesPanel rules={rules} onCreate={createRule} onToggle={toggleRule} onDelete={deleteRule} />
          )}
          {tab === "approvals" && <ApprovalsPanel approvals={approvals} onResolve={resolveApproval} />}
          {tab === "audit" && <AuditPanel entries={audit} intact={auditIntegrity} />}
          {tab === "servers" && <ServersPanel servers={servers} onReconnect={reconnectServer} />}
          {tab === "dryrun" && <DryRunPanel onRun={runDryRun} />}
        </div>
      </main>
    </div>
  );
}
