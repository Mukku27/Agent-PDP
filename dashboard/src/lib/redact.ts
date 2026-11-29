const SENSITIVE_KEY = /secret|password|passwd|token|api[_-]?key|authorization|credential|private[_-]?key/i;

function sensitiveValue(): RegExp {
  return /sk-[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|Bearer\s+\S+/g;
}

export function redact(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(redact);
  if (value && typeof value === "object") {
    const cleaned: Record<string, unknown> = {};
    for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
      cleaned[key] = SENSITIVE_KEY.test(key) ? "[REDACTED]" : redact(item);
    }
    return cleaned;
  }
  if (typeof value === "string") {
    const trimmed = value.trim();
    if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
      try {
        const parsed = redact(JSON.parse(value));
        return JSON.stringify(parsed);
      } catch {
        /* show the original text with token shapes removed */
      }
    }
    return value.replace(sensitiveValue(), "[REDACTED]");
  }
  return value;
}

export function redactText(value: string): string {
  const cleaned = redact(value);
  return typeof cleaned === "string" ? cleaned : JSON.stringify(cleaned);
}
