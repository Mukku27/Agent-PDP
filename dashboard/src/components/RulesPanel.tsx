import { FormEvent, useState } from "react";
import { PolicyRule } from "@/lib/api";
import { EffectBadge } from "./EffectBadge";

const EFFECTS = ["BLOCK", "REQUIRE_APPROVAL", "VALIDATE", "BUDGET", "ALLOW"];

export type RuleDraft = {
  name: string;
  tool_pattern: string;
  effect: string;
  reason: string;
  priority: number;
  arg_path: string;
  arg_pattern: string;
};

const EMPTY_DRAFT: RuleDraft = {
  name: "",
  tool_pattern: "",
  effect: "BLOCK",
  reason: "",
  priority: 50,
  arg_path: "",
  arg_pattern: "",
};

export function RulesPanel({
  rules,
  onCreate,
  onToggle,
  onDelete,
}: {
  rules: PolicyRule[];
  onCreate: (rule: RuleDraft) => Promise<void>;
  onToggle: (rule: PolicyRule) => Promise<void>;
  onDelete: (rule: PolicyRule) => Promise<void>;
}) {
  const [draft, setDraft] = useState<RuleDraft>(EMPTY_DRAFT);
  const [error, setError] = useState<string | null>(null);
  const [pendingId, setPendingId] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      await onCreate(draft);
      setDraft(EMPTY_DRAFT);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="space-y-6">
      <form className="card" onSubmit={submit}>
        <h2 className="text-lg font-semibold mb-1">Create a guardrail</h2>
        <p className="text-xs text-slate-500 mb-4">
          Deny wins over approval, and approval wins over allow. A new rule is active as soon as you save it.
        </p>
        {error && <p role="alert" className="mb-3 text-sm text-rose-300">{error}</p>}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <label className="text-xs text-slate-400">
            Name
            <input
              required
              className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              value={draft.name}
              onChange={(event) => setDraft({ ...draft, name: event.target.value })}
            />
          </label>
          <label className="text-xs text-slate-400">
            Tool pattern
            <input
              className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              placeholder="delete_records"
              value={draft.tool_pattern}
              onChange={(event) => setDraft({ ...draft, tool_pattern: event.target.value })}
            />
          </label>
          <label className="text-xs text-slate-400">
            Effect
            <select
              className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              value={draft.effect}
              onChange={(event) => setDraft({ ...draft, effect: event.target.value })}
            >
              {EFFECTS.map((effect) => <option key={effect} value={effect}>{effect}</option>)}
            </select>
          </label>
          <label className="text-xs text-slate-400">
            Priority
            <input
              type="number"
              min={1}
              className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              value={draft.priority}
              onChange={(event) => setDraft({ ...draft, priority: Number(event.target.value) })}
            />
          </label>
          <label className="text-xs text-slate-400">
            Arg path
            <input
              className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              placeholder="environment"
              value={draft.arg_path}
              onChange={(event) => setDraft({ ...draft, arg_path: event.target.value })}
            />
          </label>
          <label className="text-xs text-slate-400">
            Arg pattern
            <input
              className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              placeholder="^production$"
              value={draft.arg_pattern}
              onChange={(event) => setDraft({ ...draft, arg_pattern: event.target.value })}
            />
          </label>
          <label className="text-xs text-slate-400 md:col-span-2">
            Reason
            <input
              className="mt-1 w-full bg-slate-800 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              value={draft.reason}
              onChange={(event) => setDraft({ ...draft, reason: event.target.value })}
            />
          </label>
          <button className="btn-primary self-end" type="submit">Create rule</button>
        </div>
      </form>

      <div className="card">
        <h2 className="text-lg font-semibold mb-1">Active guardrails ({rules.length})</h2>
        <p className="text-xs text-slate-500 mb-4">Toggles apply to the running agent without a restart.</p>
        {rules.length === 0 && <p className="text-sm text-slate-500">No rules loaded. Start the backend so the seed can run.</p>}
        <div className="space-y-2">
          {rules.map((rule) => (
            <div key={rule.id} className={`flex items-center justify-between gap-3 p-3 rounded-lg border ${rule.enabled ? "border-slate-700 bg-slate-800/50" : "border-slate-800 bg-slate-900/30 opacity-60"}`}>
              <div className="flex items-center gap-3 min-w-0">
                <EffectBadge effect={rule.effect} />
                <div className="min-w-0">
                  <div className="font-medium">{rule.name}</div>
                  <div className="text-xs text-slate-500 truncate">
                    priority {rule.priority}
                    {rule.match?.tool_pattern && ` · tool: ${rule.match.tool_pattern}`}
                    {rule.match?.arg_path && ` · arg: ${rule.match.arg_path}`}
                  </div>
                </div>
              </div>
              <div className="flex gap-2 shrink-0">
                <button
                  type="button"
                  className={rule.enabled ? "btn-danger" : "btn-primary"}
                  disabled={pendingId === rule.id}
                  onClick={async () => {
                    setPendingId(rule.id);
                    setError(null);
                    try {
                      await onToggle(rule);
                    } catch (err) {
                      setError(err instanceof Error ? err.message : String(err));
                    } finally {
                      setPendingId(null);
                    }
                  }}
                >
                  {rule.enabled ? "Disable" : "Enable"}
                </button>
                <button
                  type="button"
                  className="btn-ghost"
                  disabled={pendingId === rule.id}
                  onClick={async () => {
                    setPendingId(rule.id);
                    setError(null);
                    try {
                      await onDelete(rule);
                    } catch (err) {
                      setError(err instanceof Error ? err.message : String(err));
                    } finally {
                      setPendingId(null);
                    }
                  }}
                >
                  Delete
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
