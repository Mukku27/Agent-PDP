import { FormEvent, useState } from "react";

const EFFECTS = ["BLOCK", "REQUIRE_APPROVAL", "VALIDATE", "BUDGET", "ALLOW"];

export function DryRunPanel({
  onRun,
}: {
  onRun: (input: {
    tool_name: string;
    server_name: string;
    arguments: string;
    rule_effect: string;
    tool_pattern: string;
  }) => Promise<Record<string, unknown>>;
}) {
  const [draft, setDraft] = useState({
    tool_name: "delete_records",
    server_name: "infra",
    arguments: '{"table": "users", "record_ids": [1]}',
    rule_effect: "BLOCK",
    tool_pattern: "delete_records",
  });
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      setResult(await onRun(draft));
    } catch (err) {
      setResult(null);
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <form className="card max-w-2xl" onSubmit={submit}>
      <h2 className="text-lg font-semibold mb-1">Policy dry run</h2>
      <p className="text-sm text-slate-500 mb-4">Compare the current decision with one candidate rule. Nothing is saved and no tool runs.</p>
      {error && <p role="alert" className="mb-3 text-sm text-rose-300">{error}</p>}
      <div className="space-y-3">
        <label className="block text-xs text-slate-400">
          Tool name
          <input
            className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            value={draft.tool_name}
            onChange={(event) => {
              const tool_name = event.target.value;
              setDraft((current) => ({
                ...current,
                tool_name,
                tool_pattern: current.tool_pattern === current.tool_name ? tool_name : current.tool_pattern,
              }));
            }}
          />
        </label>
        <label className="block text-xs text-slate-400">
          Tool pattern
          <input
            className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
            value={draft.tool_pattern}
            placeholder="delete_records"
            onChange={(event) => setDraft({ ...draft, tool_pattern: event.target.value })}
          />
        </label>
        <label className="block text-xs text-slate-400">
          Server name
          <input className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100" value={draft.server_name} onChange={(event) => setDraft({ ...draft, server_name: event.target.value })} />
        </label>
        <label className="block text-xs text-slate-400">
          Arguments JSON
          <textarea className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm mono h-20 text-slate-100" value={draft.arguments} onChange={(event) => setDraft({ ...draft, arguments: event.target.value })} />
        </label>
        <label className="block text-xs text-slate-400">
          Candidate effect
          <select className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100" value={draft.rule_effect} onChange={(event) => setDraft({ ...draft, rule_effect: event.target.value })}>
            {EFFECTS.map((effect) => <option key={effect} value={effect}>{effect}</option>)}
          </select>
        </label>
        <button className="btn-primary" type="submit">Run dry run</button>
        {result && (
          <pre className="bg-slate-800 p-4 rounded-lg text-xs mono overflow-auto">{JSON.stringify(result, null, 2)}</pre>
        )}
      </div>
    </form>
  );
}
