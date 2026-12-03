"""Users created by the old backend must still be able to log in.

The old backend (docs/reference/old_backend_reference/app/core/security.py) stores
pbkdf2_sha256$<iterations>$<salt>$<digest> with URL-safe base64 (no padding) and
hashes the decoded salt bytes. These tests use hashes produced by that code.
"""
import ast
import base64
import hashlib
import hmac
import secrets
from pathlib import Path

import pytest

from app.modules.auth.security import hash_password, verify_password

OLD_SECURITY = (Path(__file__).resolve().parents[2] / "docs" / "reference"
                / "old_backend_reference" / "app" / "core" / "security.py")

# Produced by the old hash_password algorithm with salt bytes(range(16)).
# The '_' characters only appear in URL-safe base64, which the old verifier failed on.
OLD_PASSWORD = "Airtech@2024"
OLD_HASH = "pbkdf2_sha256$310000$AAECAwQFBgcICQoLDA0ODw$ESJTuXplc9ujfJfK6aEoHwP_Tiwdozd6fN2kKaGT4Z8"


def _load_old_hash_password():
    """Run the old module's own _b64encode and hash_password source, without its
    settings, database and model imports."""
    tree = ast.parse(OLD_SECURITY.read_text(encoding="utf-8"))
    wanted = {"_PASSWORD_ITERATIONS", "_b64encode", "_b64decode", "hash_password"}
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in wanted:
            nodes.append(node)
        elif isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id in wanted for t in node.targets):
            nodes.append(node)
    namespace = {"base64": base64, "hashlib": hashlib, "hmac": hmac, "secrets": secrets}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(OLD_SECURITY), "exec"), namespace)
    return namespace["hash_password"]


def test_fixed_old_hash_verifies():
    assert verify_password(OLD_PASSWORD, OLD_HASH) is True
    assert verify_password("wrong-password", OLD_HASH) is False


@pytest.mark.parametrize("password", ["Airtech@2024", "p@ss wörd", "x" * 72])
def test_hash_from_old_hash_password_verifies(password):
    old_hash_password = _load_old_hash_password()
    stored = old_hash_password(password)
    assert stored.startswith("pbkdf2_sha256$310000$")
    assert verify_password(password, stored) is True
    assert verify_password(password + "!", stored) is False


@pytest.mark.parametrize("stored", [
    "pbkdf2_sha256$310000$!!!$ESJTuXplc9ujfJfK6aEoHwP_Tiwdozd6fN2kKaGT4Z8",  # bad base64
    "pbkdf2_sha256$310000$AAECAwQFBgcI$ESJTuXplc9ujfJfK6aEoHwP_Tiwdozd6fN2kKaGT4Z8",  # 9-byte salt
    "pbkdf2_sha256$1000$AAECAwQFBgcICQoLDA0ODw$ESJTuXplc9ujfJfK6aEoHwP_Tiwdozd6fN2kKaGT4Z8",  # too few iterations
    "pbkdf2_sha256$abc$AAECAwQFBgcICQoLDA0ODw$ESJTuXplc9ujfJfK6aEoHwP_Tiwdozd6fN2kKaGT4Z8",
    "pbkdf2_sha256$310000$AAECAwQFBgcICQoLDA0ODw",  # missing digest
    "md5$abc",
    "",
])
def test_malformed_hashes_are_rejected(stored):
    assert verify_password(OLD_PASSWORD, stored) is False


def test_empty_password_rejected_for_old_hash():
    assert verify_password("", OLD_HASH) is False


def test_argon2_round_trip_unchanged():
    stored = hash_password("new-user-password")
    assert stored.startswith("$argon2")
    assert verify_password("new-user-password", stored) is True
    assert verify_password("other", stored) is False
