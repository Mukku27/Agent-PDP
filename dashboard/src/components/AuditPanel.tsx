import { AuditEntry } from "@/lib/api";
import { redact } from "@/lib/redact";

export function AuditPanel({ entries, intact }: { entries: AuditEntry[]; intact: boolean }) {
  return (
    <div className="card">
      <div className="flex justify-between items-center gap-3 mb-4">
        <h2 className="text-lg font-semibold">Audit chain</h2>
        {intact ? <span className="badge-allow">Integrity verified</span> : <span className="badge-block">Chain compromised</span>}
      </div>
      {entries.length === 0 && <p className="text-sm text-slate-500">No decisions recorded yet.</p>}
      <div className="space-y-2 max-h-[70vh] overflow-y-auto">
        {entries.map((entry) => (
          <article key={entry.id} className="p-3 rounded-lg bg-slate-800/50 border border-slate-700 text-xs mono">
            <div className="flex justify-between text-slate-400 mb-1 gap-3">
              <span className="text-cyan-400">{entry.event_type}</span>
              <time dateTime={entry.timestamp}>{new Date(entry.timestamp).toLocaleTimeString()}</time>
            </div>
            <div className="text-slate-500 truncate">hash {entry.entry_hash.slice(0, 16)}…</div>
            <div className="text-slate-500 truncate">prev {entry.prev_hash.slice(0, 16)}…</div>
            <pre className="mt-1 text-slate-400 whitespace-pre-wrap">{JSON.stringify(redact(entry.payload), null, 2)}</pre>
          </article>
        ))}
      </div>
    </div>
  );
}
