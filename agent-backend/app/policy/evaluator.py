"""Self-contained Policy Decision Point — deterministic, fail-closed."""

from __future__ import annotations

import fnmatch
import re
from typing import Any

from app.policy.budget import BudgetTracker
from app.policy.rules import PolicyDecision, PolicyEffect, PolicyRule, ToolCallIntent
from app.policy.validators import validate_allowed_values, validate_path_prefix, validate_regex


class PolicyEvaluator:
    """Evaluates tool call intents against ordered policy rules.

    Precedence: DENY (BLOCK/VALIDATE fail/BUDGET exceed) > REQUIRE_APPROVAL > ALLOW
    """

    def __init__(
        self,
        budget_tracker: BudgetTracker | None = None,
        default_effect: PolicyEffect = PolicyEffect.ALLOW,
    ) -> None:
        self._rules: list[PolicyRule] = []
        self._budget = budget_tracker or BudgetTracker()
        self._default = default_effect

    @property
    def budget_tracker(self) -> BudgetTracker:
        return self._budget

    def set_rules(self, rules: list[PolicyRule]) -> None:
        self._rules = sorted(
            [r for r in rules if r.enabled],
            key=lambda r: r.priority,
        )

    def get_rules(self) -> list[PolicyRule]:
        return list(self._rules)

    def evaluate(self, intent: ToolCallIntent) -> PolicyDecision:
        matched: list[str] = []
        conflicts: list[str] = []
        validation_errors: list[str] = []

        has_block = False
        has_approval = False
        has_allow = False
        block_reason = ""
        approval_reason = ""

        for rule in self._rules:
            if not self._matches(intent, rule):
                continue

            matched.append(rule.id)

            if rule.effect == PolicyEffect.BLOCK:
                has_block = True
                block_reason = rule.params.get("reason", f"Blocked by rule '{rule.name}'")
                if has_allow:
                    conflicts.append(f"Rule '{rule.id}' BLOCK overrides prior ALLOW")

            elif rule.effect == PolicyEffect.REQUIRE_APPROVAL:
                if not has_block:
                    has_approval = True
                    approval_reason = rule.params.get("reason", f"Approval required by rule '{rule.name}'")

            elif rule.effect == PolicyEffect.VALIDATE:
                errors = self._run_validation(intent.arguments, rule.params)
                if errors:
                    validation_errors.extend(errors)
                    has_block = True
                    block_reason = "; ".join(errors)
                    if has_allow:
                        conflicts.append(f"Rule '{rule.id}' VALIDATE fail overrides prior ALLOW")

            elif rule.effect == PolicyEffect.BUDGET:
                limit = int(rule.params.get("token_limit", 50000))
                self._budget.set_limit(intent.conversation_id, limit)
                ok, msg = self._budget.check(intent.conversation_id, intent.tokens_used)
                if not ok:
                    has_block = True
                    block_reason = msg
                    if has_allow:
                        conflicts.append(f"Rule '{rule.id}' BUDGET exceeded overrides prior ALLOW")

            elif rule.effect == PolicyEffect.ALLOW:
                if has_block:
                    conflicts.append(f"Rule '{rule.id}' ALLOW overridden by prior BLOCK")
                elif not has_block:
                    has_allow = True

        if validation_errors:
            return PolicyDecision(
                effect=PolicyEffect.BLOCK,
                allowed=False,
                reason="; ".join(validation_errors),
                matched_rules=matched,
                conflicts=conflicts,
                validation_errors=validation_errors,
            )

        if has_block:
            return PolicyDecision(
                effect=PolicyEffect.BLOCK,
                allowed=False,
                reason=block_reason or "Blocked by policy",
                matched_rules=matched,
                conflicts=conflicts,
            )

        if has_approval:
            return PolicyDecision(
                effect=PolicyEffect.REQUIRE_APPROVAL,
                allowed=False,
                requires_approval=True,
                reason=approval_reason or "Human approval required",
                matched_rules=matched,
                conflicts=conflicts,
            )

        if has_allow or self._default == PolicyEffect.ALLOW:
            reason = (
                "Allowed by matching policy"
                if has_allow
                else "Allowed by policy (default allow if no deny rules match)"
            )
            return PolicyDecision(
                effect=PolicyEffect.ALLOW,
                allowed=True,
                reason=reason,
                matched_rules=matched,
                conflicts=conflicts,
            )

        return PolicyDecision(
            effect=PolicyEffect.BLOCK,
            allowed=False,
            reason="Denied by default policy: no matching allow rule",
            matched_rules=matched,
            conflicts=conflicts,
        )

    def dry_run(self, intent: ToolCallIntent, candidate_rule: PolicyRule) -> PolicyDecision:
        """Test what would happen if candidate_rule were added."""
        rules = self._rules + [candidate_rule]
        evaluator = PolicyEvaluator(self._budget, default_effect=self._default)
        evaluator.set_rules(rules)
        return evaluator.evaluate(intent)

    def _matches(self, intent: ToolCallIntent, rule: PolicyRule) -> bool:
        m = rule.match
        if m.tool_pattern and not fnmatch.fnmatch(intent.tool_name, m.tool_pattern):
            return False
        if m.server_pattern and not fnmatch.fnmatch(intent.server_name, m.server_pattern):
            return False
        if m.arg_path and m.arg_pattern:
            from app.policy.validators import get_nested_value

            value = get_nested_value(intent.arguments, m.arg_path) if "." in m.arg_path else intent.arguments.get(m.arg_path)
            if value is None:
                return False
            try:
                matched = re.search(m.arg_pattern, str(value))
            except re.error:
                return False
            if not matched:
                return False
        return True

    def _run_validation(self, arguments: dict[str, Any], params: dict[str, Any]) -> list[str]:
        """Fail closed when a VALIDATE rule is missing fields, instead of raising."""
        vtype = params.get("type", "")
        arg_path = params.get("arg_path")
        if not isinstance(arg_path, str) or not arg_path:
            return ["VALIDATE rule is missing params.arg_path"]

        if vtype == "path_prefix":
            prefix = params.get("prefix")
            if not isinstance(prefix, str):
                return ["VALIDATE path_prefix rule is missing params.prefix"]
            err = validate_path_prefix(arguments, arg_path, prefix)
            return [err] if err else []

        if vtype == "regex":
            pattern = params.get("pattern")
            if not isinstance(pattern, str):
                return ["VALIDATE regex rule is missing params.pattern"]
            err = validate_regex(arguments, arg_path, pattern)
            return [err] if err else []

        if vtype == "allowed_values":
            allowed = params.get("allowed")
            if not isinstance(allowed, list):
                return ["VALIDATE allowed_values rule is missing params.allowed"]
            err = validate_allowed_values(arguments, arg_path, allowed)
            return [err] if err else []

        if not vtype:
            return ["VALIDATE rule is missing params.type"]
        return [f"VALIDATE rule has unknown type '{vtype}'"]
