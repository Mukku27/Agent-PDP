"""Token/cost budget tracking per conversation."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ConversationBudget:
    conversation_id: str
    token_limit: int
    tokens_used: int = 0

    @property
    def remaining(self) -> int:
        return max(0, self.token_limit - self.tokens_used)

    @property
    def exceeded(self) -> bool:
        return self.tokens_used >= self.token_limit

    def add_tokens(self, count: int) -> None:
        self.tokens_used += count


class BudgetTracker:
    def __init__(self, default_limit: int = 50000) -> None:
        self._default_limit = default_limit
        self._budgets: dict[str, ConversationBudget] = {}

    def get_or_create(self, conversation_id: str, limit: int | None = None) -> ConversationBudget:
        if conversation_id not in self._budgets:
            self._budgets[conversation_id] = ConversationBudget(
                conversation_id=conversation_id,
                token_limit=limit or self._default_limit,
            )
        return self._budgets[conversation_id]

    def check(self, conversation_id: str, additional_tokens: int = 0) -> tuple[bool, str]:
        budget = self.get_or_create(conversation_id)
        projected = budget.tokens_used + additional_tokens
        if projected > budget.token_limit:
            return False, (
                f"Token budget exceeded: {projected}/{budget.token_limit} "
                f"(conversation {conversation_id})"
            )
        return True, ""

    def record(self, conversation_id: str, tokens: int) -> None:
        self.get_or_create(conversation_id).add_tokens(tokens)

    def set_limit(self, conversation_id: str, limit: int) -> None:
        self.get_or_create(conversation_id).token_limit = limit

    def snapshot(self, conversation_id: str) -> dict:
        b = self.get_or_create(conversation_id)
        return {
            "conversation_id": conversation_id,
            "token_limit": b.token_limit,
            "tokens_used": b.tokens_used,
            "remaining": b.remaining,
            "exceeded": b.exceeded,
        }
