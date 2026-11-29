import { useState } from "react";
import { Approval } from "@/lib/api";
import { redact } from "@/lib/redact";

export function ApprovalsPanel({
  approvals,
  onResolve,
}: {
  approvals: Approval[];
  onResolve: (id: string, approved: boolean) => Promise<void>;
}) {
  const [error, setError] = useState<string | null>(null);
  const resolve = async (id: string, approved: boolean) => {
    setError(null);
    try {
      await onResolve(id, approved);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };
  return (
    <div className="card">
      <h2 className="text-lg font-semibold mb-1">Pending approvals</h2>
      <p className="text-xs text-slate-500 mb-4">
        A held call does not run until you approve it. Deny and expiry both fail closed.
      </p>
      {error && <p role="alert" className="mb-3 text-sm text-rose-300">{error}</p>}
      {approvals.length === 0 ? (
        <p className="text-slate-500 text-sm">Nothing is waiting. Production deploys and outbound email stop here.</p>
      ) : (
        <div className="space-y-3">
          {approvals.map((approval) => (
            <div key={approval.id} className="p-4 rounded-lg border border-amber-500/30 bg-amber-500/5">
              <div className="flex flex-col gap-3 sm:flex-row sm:justify-between sm:items-start">
                <div className="min-w-0">
                  <div className="font-medium text-amber-300">{approval.server_name}.{approval.tool_name}</div>
                  <div className="text-xs text-slate-500 mt-1">{approval.reason}</div>
                  <pre className="text-xs mono mt-2 text-slate-400 overflow-x-auto">{JSON.stringify(redact(approval.arguments), null, 2)}</pre>
                  <div className="text-xs text-slate-600 mt-1">Expires {new Date(approval.expires_at).toLocaleTimeString()}</div>
                </div>
                <div className="flex gap-2">
                  <button type="button" className="btn-primary" onClick={() => resolve(approval.id, true)}>Approve</button>
                  <button type="button" className="btn-danger" onClick={() => resolve(approval.id, false)}>Deny</button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
