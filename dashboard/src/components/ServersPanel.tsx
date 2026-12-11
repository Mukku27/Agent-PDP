import { useState } from "react";

export type ConnectedServer = {
  name: string;
  healthy: boolean;
  tool_count: number;
  tools: string[];
};

export function ServersPanel({
  servers,
  onReconnect,
}: {
  servers: ConnectedServer[];
  onReconnect: (name: string) => Promise<void>;
}) {
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<string | null>(null);

  return (
    <div className="card">
      <h2 className="text-lg font-semibold mb-1">MCP servers</h2>
      <p className="text-xs text-slate-500 mb-4">Tools are discovered from the live session, not from a hardcoded list.</p>
      {error && <p role="alert" className="mb-3 text-sm text-rose-300">{error}</p>}
      {servers.length === 0 && <p className="text-sm text-slate-500">No server is connected.</p>}
      <div className="space-y-3">
        {servers.map((server) => (
          <div key={server.name} className="p-4 rounded-lg border border-slate-700">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <span className={`w-2 h-2 rounded-full ${server.healthy ? "bg-emerald-400" : "bg-rose-400"}`} />
                <span className="font-medium">{server.name}</span>
                <span className="text-xs text-slate-500">{server.tool_count} tools</span>
              </div>
              <button
                type="button"
                className="btn-ghost"
                disabled={pending === server.name}
                onClick={async () => {
                  setPending(server.name);
                  setError(null);
                  try {
                    await onReconnect(server.name);
                  } catch (err) {
                    setError(err instanceof Error ? err.message : String(err));
                  } finally {
                    setPending(null);
                  }
                }}
              >
                Reconnect
              </button>
            </div>
            <div className="mt-2 flex flex-wrap gap-1">
              {server.tools?.map((tool) => (
                <span key={tool} className="badge bg-slate-800 text-slate-400 mono">{tool}</span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
