"""Sync secrets from ~/.secrets/api-keys-secret-file.env into .env for this project."""

from __future__ import annotations

from pathlib import Path

SECRET = Path.home() / ".secrets" / "api-keys-secret-file.env"
ENV = Path(__file__).resolve().parent.parent / ".env"
WANTED = {
    "LLM_PROVIDER_ORDER",
    "OPENROUTER_API_KEY",
    "OPENROUTER_BASE_URL",
    "OPENROUTER_MODEL",
    "NVIDIA_API_KEY",
    "NVIDIA_BASE_URL",
    "NVIDIA_MODEL",
    "GEMINI_API_KEY",
    "GEMINI_BASE_URL",
    "GEMINI_MODEL",
    "GROQ_API_KEY",
    "GROQ_BASE_URL",
    "GROQ_MODEL",
    "JUDGE_PROVIDER",
    "JUDGE_MODEL",
    "ADZUNA_APP_ID",
    "ADZUNA_APP_KEY",
    "ADZUNA_COUNTRY",
}

values: dict[str, str] = {}
for line in SECRET.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, value = line.split("=", 1)
    if key.strip() in WANTED:
        values[key.strip()] = value.strip()

lines = ENV.read_text(encoding="utf-8").splitlines()
seen = set()
out = []
for line in lines:
    if "=" in line and not line.lstrip().startswith("#"):
        key = line.split("=", 1)[0].strip()
        if key in values:
            out.append(f"{key}={values[key]}")
            seen.add(key)
            continue
    out.append(line)
for key, value in values.items():
    if key not in seen:
        out.append(f"{key}={value}")

ENV.write_text("\n".join(out) + "\n", encoding="utf-8")
print(f"updated {ENV} with {len(values)} secret values (file is gitignored)")
