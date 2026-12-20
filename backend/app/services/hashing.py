"""File fingerprinting."""
import hashlib


def generate_hash(file_path):
    """Return the SHA-256 hex digest of the file's bytes."""
    with open(file_path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()
