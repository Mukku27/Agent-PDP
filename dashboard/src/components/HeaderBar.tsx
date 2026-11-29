export function HeaderBar({
  connected,
  ruleCount,
  toolCount,
  auditOk,
}: {
  connected: boolean;
  ruleCount: number;
  toolCount: number;
  auditOk: boolean;
}) {
  return (
    <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-50">
      <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight">
            <span className="text-cyan-400">Armor</span>IQ Mini
          </h1>
          <p className="text-xs text-slate-500">Policy decision point for MCP tool calls</p>
        </div>
        <div className="flex items-center gap-4 text-sm">
          <span className={`flex items-center gap-1.5 ${connected ? "text-emerald-400" : "text-rose-400"}`}>
            <span className={`w-2 h-2 rounded-full ${connected ? "bg-emerald-400" : "bg-rose-400"}`} />
            {connected ? "Live" : "Reconnecting"}
          </span>
          <span className="text-slate-500">
            {ruleCount} rules · {toolCount} tools
          </span>
          {auditOk ? (
            <span className="badge-allow">Chain OK</span>
          ) : (
            <span className="badge-block">Chain broken</span>
          )}
        </div>
      </div>
    </header>
  );
}
