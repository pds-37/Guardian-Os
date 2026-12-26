"""Create a local .env with an independent signing secret. Never overwrite a configuration."""

import os
from pathlib import Path
import secrets


def main():
    template = Path(".env.example").read_text(encoding="utf-8")
    placeholder = "replace-with-a-random-value-at-least-32-characters"
    if template.count(placeholder) != 1:
        raise SystemExit("Unexpected .env.example. No changes made.")
    try:
        fd = os.open(".env", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise SystemExit(".env already exists. No changes made.") from None
    with os.fdopen(fd, "w", encoding="utf-8") as config:
        config.write(template.replace(placeholder, secrets.token_urlsafe(48)))
    print("Created .env with a new signing secret. Keep it private.")


if __name__ == "__main__":
    main()
