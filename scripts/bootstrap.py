"""Create fresh development-only identities without printing credentials."""

import hashlib
import json
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
env = root / ".env"
private = root / ".local"
if env.exists() or (private / "tokens.json").exists():
    raise SystemExit("Existing configuration or credentials found, leaving them untouched.")
private.mkdir(exist_ok=True, mode=0o700)
tokens = {role: secrets.token_urlsafe(36) for role in ("analyst", "reviewer", "oversight")}
principals = {
    hashlib.sha256(token.encode()).hexdigest(): {
        "org": "local",
        "actor": role,
        "role": "reviewer" if role == "oversight" else role,
    }
    for role, token in tokens.items()
}
values = {
    "PRINCIPALS": "'" + json.dumps(principals, separators=(",", ":")) + "'",
    "POSTGRES_PASSWORD": secrets.token_hex(32),
    "AUDIT_KEY": secrets.token_hex(32),
    "REDIS_PASSWORD": secrets.token_hex(32),
}
with (private / "tokens.json").open("x", encoding="utf8") as file:
    json.dump(tokens, file, indent=2)
with env.open("x", encoding="utf8") as file:
    for line in (root / ".env.example").read_text(encoding="utf8").splitlines():
        key = line.partition("=")[0]
        print(f"{key}={values[key]}" if key in values else line, file=file)
print("Generated .env and .local/tokens.json. Restrict access to these development files.")
