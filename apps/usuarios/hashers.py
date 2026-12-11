"""Hasher compatible con los hashes bcrypt heredados de Spring Security.

El proyecto Java guardaba contraseñas con `BCryptPasswordEncoder` en formato
`$2a$...` / `$2b$...`. Django, por defecto, espera el prefijo `bcrypt$`.
Este hasher permite verificar esos registros sin obligar a resetear claves y,
al mismo tiempo, mantiene PBKDF2 como algoritmo para nuevas contraseñas.
"""
import bcrypt
from django.contrib.auth.hashers import BasePasswordHasher


class LegacyBCryptPasswordHasher(BasePasswordHasher):
    algorithm = "bcrypt_legacy"

    def salt(self) -> str:
        return bcrypt.gensalt().decode("ascii")

    def encode(self, password: str, salt: str | None = None) -> str:
        salt_bytes = (salt or self.salt()).encode("ascii")
        hashed = bcrypt.hashpw(password.encode("utf-8"), salt_bytes)
        return f"{self.algorithm}${hashed.decode('ascii')}"

    def decode(self, encoded: str) -> dict:
        algorithm, _, hash_ = encoded.partition("$")
        return {"algorithm": algorithm, "hash": hash_}

    def verify(self, password: str, encoded: str) -> bool:
        if encoded.startswith(f"{self.algorithm}$"):
            hash_ = encoded.split("$", 1)[1]
        elif encoded.startswith(("$2a$", "$2b$", "$2y$")):
            # Hash heredado del proyecto Java (sin prefijo de Django).
            hash_ = encoded
        else:
            return False
        try:
            return bcrypt.checkpw(password.encode("utf-8"), hash_.encode("ascii"))
        except (ValueError, TypeError):
            return False

    def safe_summary(self, encoded: str) -> dict:
        decoded = self.decode(encoded)
        return {"algorithm": decoded["algorithm"], "hash": "****"}

    def must_update(self, encoded: str) -> bool:
        # Los hashes heredados deben migrarse a PBKDF2 al iniciar sesión.
        return encoded.startswith(("$2a$", "$2b$", "$2y$"))

    def harden_runtime(self, password: str, encoded: str) -> None:
        pass
