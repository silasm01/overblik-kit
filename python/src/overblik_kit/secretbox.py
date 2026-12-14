"""Encryption for secrets stored in an app's database (tokens, passwords).

From CalManage, made general. The key is the app's SECRET_KEY setting if it
is set. If not, a random key is made once and kept in a file next to the
database (secret.key, mode 600). A database backup alone does not show the secrets.

    box = SecretBox(secret_key=settings.secret_key, key_file=data_dir / "secret.key")
    blob = box.seal({"token": "..."})
    box.unseal(blob)["token"]
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


class SecretError(RuntimeError):
    pass


class SecretBox:
    def __init__(self, *, secret_key: str | None = None, key_file: Path | str = "secret.key"):
        self.secret_key = secret_key or None
        self.key_file = Path(key_file)

    def _fernet(self, create: bool) -> Fernet | None:
        if self.secret_key:
            raw = hashlib.sha256(self.secret_key.encode()).digest()
            return Fernet(base64.urlsafe_b64encode(raw))
        if self.key_file.exists():
            return Fernet(self.key_file.read_bytes().strip())
        if not create:
            return None
        self.key_file.parent.mkdir(parents=True, exist_ok=True)
        key = Fernet.generate_key()
        fd = os.open(self.key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(key)
        return Fernet(key)

    def seal(self, values: dict) -> str:
        if not values:
            return ""
        f = self._fernet(create=True)
        assert f is not None
        return f.encrypt(json.dumps(values, sort_keys=True).encode()).decode()

    def unseal(self, blob: str) -> dict:
        if not blob:
            return {}
        f = self._fernet(create=False)
        if f is None:
            raise SecretError(f"secret key missing ({self.key_file}); enter the secrets again")
        try:
            return json.loads(f.decrypt(blob.encode()))
        except InvalidToken:
            raise SecretError("cannot read stored secrets: the secret key changed; enter them again") from None
