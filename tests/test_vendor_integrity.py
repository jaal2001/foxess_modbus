"""Check vendored package data against the audited pymodbus 3.6.9 wheel."""

from hashlib import sha256
from pathlib import Path


def test_vendor_tree() -> None:
    base = Path(__file__).resolve().parents[1] / "custom_components/foxess_modbus/vendor/pymodbus/pymodbus-3.6.9"
    digest = sha256()
    for path in sorted((base / "pymodbus").rglob("*"), key=lambda p: p.relative_to(base).as_posix()):
        if path.is_file() and "__pycache__" not in path.parts:
            name = path.relative_to(base).as_posix()
            digest.update(name.encode() + b"\0" + sha256(path.read_bytes()).digest())
    assert digest.hexdigest() == "26cf7fa4d847d62852f25877e0c4e8bccf8f1cad39f0eb9259f121baa5eceac0"
