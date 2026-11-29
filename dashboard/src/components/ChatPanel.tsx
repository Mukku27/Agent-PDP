import { ChatEvent } from "@/lib/api";
import { redactText } from "@/lib/redact";
import { WsMessage } from "@/lib/useWebSocket";

export function ChatPanel({
  events,
  input,
  loading,
  awaitingApproval,
  budget,
  liveEvents,
  tools,
  onInput,
  onSend,
}: {
  events: ChatEvent[];
  input: string;
  loading: boolean;
  awaitingApproval: boolean;
  budget: Record<string, unknown> | null;
  liveEvents: WsMessage[];
  tools: { name: string }[];
  onInput: (value: string) => void;
  onSend: () => void;
}) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <div className="lg:col-span-2 card flex flex-col h-[70vh]">
        <h2 className="text-lg font-semibold mb-4">Agent</h2>
        {awaitingApproval && (
          <p role="status" className="mb-3 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
            A tool call is held for approval. Open Approvals to allow or deny it. This request stays open until you do.
          </p>
        )}
        <div className="flex-1 overflow-y-auto space-y-3 mb-4" aria-live="polite">
          {events.length === 0 && (
            <p className="text-slate-500 text-sm">
              Ask for a read, for example &quot;Query the users table&quot;. Deletes and secret reads are denied. Production deploys wait for approval.
            </p>
          )}
          {events.map((ev, i) => (
            <div key={i} className={`p-3 rounded-lg text-sm ${
              ev.type === "error" ? "bg-rose-500/10 text-rose-300" :
              ev.type === "tool_call" ? "bg-amber-500/10 mono" :
              ev.type === "tool_result" ? "bg-slate-800 mono text-xs" :
              ev.type === "injection_warning" ? "bg-rose-500/10 text-rose-300" :
              "bg-slate-800/50"
            }`}>
              {ev.type === "tool_call" && (
                <div>
                  <span className="text-amber-400">TOOL CALL</span> {ev.tool}(
                  {redactText(JSON.stringify(ev.arguments ?? {}))})
                </div>
              )}
              {ev.type === "tool_result" && (
                <div>
                  <span className="text-cyan-400">RESULT</span> {ev.tool}: {redactText(ev.result || "")}
                </div>
              )}
              {ev.content && <div>{ev.content}</div>}
            </div>
          ))}
        </div>
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            onSend();
          }}
        >
          <label className="sr-only" htmlFor="agent-message">Message</label>
          <input
            id="agent-message"
            className="flex-1 bg-slate-800 border border-slate-700 rounded-lg px-4 py-2 text-sm focus:outline-none focus:border-cyan-500"
            placeholder="Ask the guarded agent..."
            value={input}
            onChange={(event) => onInput(event.target.value)}
            disabled={loading}
          />
          <button className="btn-primary" type="submit" disabled={loading || !input.trim()}>
            {loading ? "Running..." : "Send"}
          </button>
        </form>
      </div>
      <div className="space-y-4">
        {budget && (
          <div className="card">
            <h3 className="font-semibold mb-2">Token budget</h3>
            <div className="text-2xl font-bold text-cyan-400">
              {String(budget.remaining)} <span className="text-sm text-slate-500">/ {String(budget.token_limit)}</span>
            </div>
            <div className="mt-2 h-2 bg-slate-800 rounded-full overflow-hidden">
              <div
                className="h-full bg-cyan-500 rounded-full transition-all"
                style={{ width: `${Math.min(100, (Number(budget.tokens_used) / Number(budget.token_limit || 1)) * 100)}%` }}
              />
            </div>
          </div>
        )}
        <div className="card">
          <h3 className="font-semibold mb-2">Live events</h3>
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
          <h3 className="font-semibold mb-2">Discovered tools</h3>
          <div className="space-y-1 text-xs mono max-h-40 overflow-y-auto">
            {tools.length === 0 && <p className="text-slate-600">No tools discovered yet.</p>}
            {tools.map((tool) => (
              <div key={tool.name} className="text-emerald-400">{tool.name}</div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
