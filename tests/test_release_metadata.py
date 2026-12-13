"""Protect the installation identity and configuration translations."""

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "foxess_modbus"


def test_release_metadata() -> None:
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert manifest["domain"] == "foxess_modbus"
    assert hacs["zip_release"] and hacs["filename"] == "foxess_modbus.zip"
    assert (COMPONENT / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()


def test_german_config_translations() -> None:
    def signature(value: Any, *, translated: bool) -> Any:
        if isinstance(value, dict):
            return {key: signature(item, translated=translated) for key, item in value.items()}
        assert isinstance(value, str)
        # Some English selectors intentionally use blank labels.
        if translated:
            assert value.strip()
        return sorted(re.findall(r"{[^{}]+}", value))

    translations = COMPONENT / "translations"
    en = json.loads((translations / "en.json").read_text(encoding="utf-8"))
    de = json.loads((translations / "de.json").read_text(encoding="utf-8"))
    assert signature(de, translated=True) == signature(en, translated=False)
