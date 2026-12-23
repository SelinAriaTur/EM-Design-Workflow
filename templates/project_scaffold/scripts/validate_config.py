"""Validate config/design_requirements.json and print all issues by JSON path."""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    sys.stderr.write(
        f"Error: Python 3.11+ is required (running {sys.version.split()[0]} via {sys.executable}).\n"
        "Activate your virtual environment first (e.g. `source .venv/bin/activate`).\n"
    )
    raise SystemExit(1)

import argparse
import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pydantic import ValidationError  # noqa: E402

from src.config_loader import DesignRequirements, check_config_plausibility  # noqa: E402


def _format_json_path(parts: Any) -> str:
    if not parts:
        return "<root>"
    out = ""
    for part in parts:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out = f"{out}.{part}" if out else str(part)
    return out


def validate_config_file(
    config_path: Path,
    *,
    schema_path: Path | None = None,
    allow_draft: bool = False,
) -> tuple[list[str], list[str]]:
    """Return `(errors, warnings)` formatted by JSON path without raw tracebacks."""
    errors: list[str] = []
    warnings_list: list[str] = []

    if not config_path.is_file():
        return [f"{config_path}: file not found."], warnings_list

    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"{config_path}: invalid JSON at line {exc.lineno} col {exc.colno}: {exc.msg}"], warnings_list

    if schema_path is not None and schema_path.is_file():
        try:
            import jsonschema  # type: ignore[import-untyped]
        except ImportError:
            warnings_list.append(
                "schema: jsonschema package not installed; skipped Draft 2020-12 JSON Schema check."
            )
        else:
            try:
                schema = json.loads(schema_path.read_text(encoding="utf-8"))
                validator = jsonschema.Draft202012Validator(schema)
                for err in sorted(validator.iter_errors(raw), key=lambda e: list(e.absolute_path)):
                    path = _format_json_path(list(err.absolute_path))
                    errors.append(f"{path}: {err.message}")
            except Exception as exc:
                errors.append(f"schema: failed to load/validate schema {schema_path}: {exc}")

    cfg: DesignRequirements | None = None
    try:
        cfg = DesignRequirements.model_validate(raw)
    except ValidationError as exc:
        for err in exc.errors():
            path = _format_json_path(err.get("loc", ()))
            msg = err.get("msg", "validation error")
            if msg not in "\n".join(errors) or path not in "\n".join(errors):
                errors.append(f"{path}: {msg}")

    if cfg is not None:
        if not allow_draft and cfg.project_metadata.status not in ("FROZEN_BASE", "DESIGN_FREEZE"):
            errors.append(
                f"project_metadata.status: expected 'FROZEN_BASE' or 'DESIGN_FREEZE' for Gate 3, "
                f"got {cfg.project_metadata.status!r}."
            )
        warnings_list.extend(check_config_plausibility(cfg))

    return errors, warnings_list


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate design_requirements.json and report errors/warnings by JSON path."
    )
    parser.add_argument(
        "config",
        nargs="?",
        type=Path,
        default=PROJECT_ROOT / "config" / "design_requirements.json",
        help="Path to design_requirements.json (default: config/design_requirements.json).",
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=PROJECT_ROOT / "config" / "design_requirements.schema.json",
        help="Path to design_requirements.schema.json.",
    )
    parser.add_argument(
        "--allow-draft",
        action="store_true",
        help="Allow non-frozen status ('EXAMPLE' or 'DRAFT') during authoring.",
    )
    args = parser.parse_args(argv)

    errors, warnings_list = validate_config_file(
        args.config,
        schema_path=args.schema,
        allow_draft=args.allow_draft,
    )

    for w in warnings_list:
        print(f"[WARN] {w}")

    if errors:
        print(f"\nConfiguration validation FAILED ({len(errors)} error(s)):", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    warn_note = f" with {len(warnings_list)} warning(s)" if warnings_list else ""
    print(f"Configuration validation PASSED{warn_note}: {args.config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
