export function EffectBadge({ effect }: { effect: string }) {
  const cls =
    effect === "BLOCK" ? "badge-block" :
    effect === "REQUIRE_APPROVAL" ? "badge-approval" :
    effect === "ALLOW" ? "badge-allow" :
    "badge bg-slate-700 text-slate-300";
  return <span className={cls}>{effect}</span>;
}
