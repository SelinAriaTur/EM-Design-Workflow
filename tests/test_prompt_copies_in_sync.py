"""Regression tests verifying fenced Prompt X.Y blocks stay synchronized across playbook and workflow/prompts/."""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PLAYBOOK_PATH = REPO_ROOT / "workflow" / "playbook" / "EM_Design_Workflow_Master.md"
PROMPTS_DIR = REPO_ROOT / "workflow" / "prompts"
SCHEMA_PATH = REPO_ROOT / "templates" / "design_requirements.schema.json"

_FENCED_TEXT_RE = re.compile(
    r"^[ \t]*(`{3,})text[ \t]*\r?\n(.*?)^[ \t]*\1[ \t]*$",
    re.DOTALL | re.MULTILINE,
)
_PROMPT_HEAD_RE = re.compile(r"^#\s*Prompt\s+([0-9]+(?:\.[0-9]+[a-z]?)?)\s*:")
_README_INDEX_RE = re.compile(r"^\|\s*\*\*Prompt\s+([0-9]+(?:\.[0-9]+[a-z]?)?)\*\*\s*\|", re.MULTILINE)


def _extract_prompt_blocks_from_text(text: str) -> tuple[dict[str, list[str]], list[str]]:
    blocks: dict[str, list[str]] = {}
    duplicates: list[str] = []
    for match in _FENCED_TEXT_RE.finditer(text):
        lines = [line.rstrip() for line in match.group(2).splitlines()]
        if not lines:
            continue
        head = _PROMPT_HEAD_RE.match(lines[0])
        if not head:
            continue
        pid = head.group(1)
        if pid in blocks:
            duplicates.append(pid)
        blocks[pid] = lines
    return blocks, duplicates


def _extract_prompt_blocks(md_path: Path) -> tuple[dict[str, list[str]], list[str]]:
    return _extract_prompt_blocks_from_text(md_path.read_text(encoding="utf-8"))


def test_playbook_and_prompt_library_copies_in_sync() -> None:
    """S2: Every # Prompt X.Y fenced text block matches identically across playbook, workflow/prompts/, and README index."""
    pb_blocks, pb_dups = _extract_prompt_blocks(PLAYBOOK_PATH)
    assert pb_dups == [], f"Duplicate prompt IDs in playbook: {pb_dups}"

    prompt_files = sorted(PROMPTS_DIR.glob("phases_*.md"))
    assert prompt_files, "No phases_*.md files found under workflow/prompts/"

    lib_blocks: dict[str, list[str]] = {}
    lib_dups: list[str] = []
    for pfile in prompt_files:
        file_blocks, file_dups = _extract_prompt_blocks(pfile)
        lib_dups.extend(file_dups)
        for pid, lines in file_blocks.items():
            if pid in lib_blocks:
                lib_dups.append(pid)
            lib_blocks[pid] = lines

    assert lib_dups == [], f"Duplicate prompt IDs in workflow/prompts/: {lib_dups}"
    assert set(pb_blocks) == set(lib_blocks), (
        f"Prompt ID set mismatch: only_in_playbook={sorted(set(pb_blocks) - set(lib_blocks))}, "
        f"only_in_prompts={sorted(set(lib_blocks) - set(pb_blocks))}"
    )

    readme_text = (PROMPTS_DIR / "README.md").read_text(encoding="utf-8")
    readme_ids = _README_INDEX_RE.findall(readme_text)
    if readme_ids:
        assert len(readme_ids) == len(set(readme_ids)), f"Duplicate prompt IDs in workflow/prompts/README.md: {readme_ids}"
        assert set(readme_ids) == set(pb_blocks), (
            f"Prompt Index mismatch in workflow/prompts/README.md: "
            f"missing={sorted(set(pb_blocks) - set(readme_ids))}, extra={sorted(set(readme_ids) - set(pb_blocks))}"
        )

    drifted = [pid for pid in sorted(pb_blocks) if pb_blocks[pid] != lib_blocks[pid]]
    assert drifted == [], f"Drifted prompt blocks between playbook and workflow/prompts/: {drifted}"


def test_four_backtick_fence_captures_prompt_3_2_in_full() -> None:
    """C3: 4-backtick fences containing inline 3-backtick snippets must capture the full block, not truncate."""
    synthetic = (
        "````text\n"
        "# Prompt 9.9: Synthetic Fence Test\n"
        "Emit ```json ... ``` inside a 4-backtick block.\n"
        "Final sentinel line after inner fence.\n"
        "````\n"
    )
    syn_blocks, syn_dups = _extract_prompt_blocks_from_text(synthetic)
    assert syn_dups == []
    assert "9.9" in syn_blocks
    assert syn_blocks["9.9"][-1] == "Final sentinel line after inner fence."

    pb_blocks, _ = _extract_prompt_blocks(PLAYBOOK_PATH)
    lib_blocks, _ = _extract_prompt_blocks(PROMPTS_DIR / "phases_1_to_3_spec_and_materials.md")
    for label, blocks in (("playbook", pb_blocks), ("prompt_library", lib_blocks)):
        assert "3.2" in blocks, f"Prompt 3.2 missing from {label}"
        body = "\n".join(blocks["3.2"])
        assert '"open_parameters_for_sweep"' in body, f"Prompt 3.2 truncated in {label}"
        assert "Mandatory config_loader.py Invariant Checklist" in body, (
            f"Prompt 3.2 tail checklist missing in {label}"
        )


def _collect_schema_property_names(node: object) -> set[str]:
    names: set[str] = set()
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict):
            for key, sub in props.items():
                names.add(key)
                names.update(_collect_schema_property_names(sub))
        if "items" in node:
            names.update(_collect_schema_property_names(node["items"]))
    return names


def test_prompt_3_2_covers_all_schema_v2_3_properties() -> None:
    """H1: Every property in templates/design_requirements.schema.json must appear in Prompt 3.2."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    expected_props = _collect_schema_property_names(schema)
    pb_blocks, _ = _extract_prompt_blocks(PLAYBOOK_PATH)
    prompt_text = "\n".join(pb_blocks["3.2"])
    missing = sorted(prop for prop in expected_props if not re.search(rf"\b{re.escape(prop)}\b", prompt_text))
    assert missing == [], f"Schema v2.3 properties missing from Prompt 3.2: {missing}"


def test_stage_headings_in_sync() -> None:
    """Every Stage N heading matches identically between playbook and workflow/prompts/phases_*.md."""
    pb_heading_re = re.compile(r"^###\s+(Stage\s+[1-7]:\s+.+?)\s*$", re.MULTILINE)
    lib_heading_re = re.compile(r"^##\s+(Stage\s+[1-7]:\s+.+?)\s*$", re.MULTILINE)

    pb_headings = pb_heading_re.findall(PLAYBOOK_PATH.read_text(encoding="utf-8"))
    lib_headings: list[str] = []
    for pfile in sorted(PROMPTS_DIR.glob("phases_*.md")):
        lib_headings.extend(lib_heading_re.findall(pfile.read_text(encoding="utf-8")))

    assert len(pb_headings) == 7, f"Expected 7 stage headings in playbook, got {pb_headings}"
    assert pb_headings == lib_headings, (
        f"Stage heading mismatch between playbook and workflow/prompts/:\n"
        f"  playbook={pb_headings}\n  prompts ={lib_headings}"
    )
