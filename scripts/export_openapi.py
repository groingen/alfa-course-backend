"""Writes the OpenAPI contract of the running code to openapi.json.

Usage (from the repository root):
    python -m scripts.export_openapi
"""
import json
from pathlib import Path

from app.main import create_app


def render() -> str:
    return json.dumps(create_app().openapi(), ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    Path("openapi.json").write_text(render(), encoding="utf-8")
