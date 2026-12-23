"""The types of the interface are the ones of the API."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "generate_api_types.py"


def test_the_types_of_the_interface_are_up_to_date() -> None:
    spec = importlib.util.spec_from_file_location("generate_api_types", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert script.TARGET.read_text(encoding="utf-8") == script.generate(), (
        "Run scripts/generate_api_types.py"
    )
