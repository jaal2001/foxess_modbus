"""Check vendored package data against the audited pymodbus 3.16.3 wheel."""

from hashlib import sha256
from pathlib import Path


def test_vendor_tree() -> None:
    base = Path(__file__).resolve().parents[1] / "custom_components/foxess_modbus/vendor/pymodbus"
    digest = sha256()
    for path in sorted(base.rglob("*"), key=lambda p: p.relative_to(base).as_posix()):
        if path != base / "__init__.py" and path.is_file() and "__pycache__" not in path.parts:
            name = path.relative_to(base).as_posix()
            digest.update(name.encode() + b"\0" + sha256(path.read_bytes()).digest())
    assert digest.hexdigest() == "8a03229ceb20e2fdbad2c9c7bf7356bbd3f1e4b8ac85da6ed1e06ba7448e23a3"
