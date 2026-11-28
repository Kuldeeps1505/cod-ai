"""Create development credentials without replacing an existing .env."""

import os
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
values = {
    "POSTGRES_PASSWORD": secrets.token_urlsafe(27),
    "AWS_ACCESS_KEY_ID": "CODAI" + secrets.token_hex(8),
    "AWS_SECRET_ACCESS_KEY": secrets.token_urlsafe(32),
    "GRAFANA_PASSWORD": secrets.token_urlsafe(24),
}
template = (root / ".env.example").read_text().splitlines()
output = "\n".join(
    f"{key}={values[key]}" if (key := line.partition("=")[0]) in values else line
    for line in template
)
try:
    fd = os.open(root / ".env", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
except FileExistsError:
    print("The existing .env was preserved.")
else:
    with os.fdopen(fd, "w") as env:
        env.write(output + "\n")
    print("Created .env with local development credentials.")
