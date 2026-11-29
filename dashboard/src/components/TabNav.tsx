export type ConsoleTab = "chat" | "rules" | "approvals" | "audit" | "servers" | "dryrun";

export function TabNav({
  tab,
  approvalCount,
  onChange,
}: {
  tab: ConsoleTab;
  approvalCount: number;
  onChange: (tab: ConsoleTab) => void;
}) {
  const tabs: { id: ConsoleTab; label: string }[] = [
    { id: "chat", label: "Agent" },
    { id: "rules", label: "Guardrails" },
    { id: "approvals", label: `Approvals (${approvalCount})` },
    { id: "audit", label: "Audit chain" },
    { id: "servers", label: "MCP servers" },
    { id: "dryrun", label: "Dry run" },
  ];

  return (
    <nav className="border-b border-slate-800 bg-slate-900/40" aria-label="Console sections">
      <div className="max-w-7xl mx-auto px-6 flex gap-1 overflow-x-auto" role="tablist">
        {tabs.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            id={`tab-${item.id}`}
            aria-selected={tab === item.id}
            aria-controls={`panel-${item.id}`}
            onClick={() => onChange(item.id)}
            className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors whitespace-nowrap ${
              tab === item.id
                ? "border-cyan-400 text-cyan-300"
                : "border-transparent text-slate-500 hover:text-slate-300"
            }`}
          >
            {item.label}
          </button>
        ))}
      </div>
    </nav>
  );
}
