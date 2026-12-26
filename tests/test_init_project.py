"""End-to-end integration tests for scripts/init_project.py and templates/project_scaffold/."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INIT_SCRIPT = REPO_ROOT / "scripts" / "init_project.py"
_REQUIRES_GIT_CHECKOUT = pytest.mark.skipif(
    not (REPO_ROOT / ".git").exists(),
    reason="requires a git checkout",
)


def test_list_catalog_cli() -> None:
    res = subprocess.run(
        [sys.executable, str(INIT_SCRIPT), "--list-catalog"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "vac_vacodur_49" in res.stdout
    assert "arnold_recoma_35e" in res.stdout
    assert "toray_t1000g" in res.stdout


def test_unknown_material_rejected(tmp_path: Path) -> None:
    target = tmp_path / "bad_project"
    res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Bad_Project",
            "--materials",
            "nonexistent_grade_xyz",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode != 0
    assert "Unknown material ID" in res.stderr
    assert not target.exists()


def test_wanted_material_rejected(tmp_path: Path) -> None:
    target = tmp_path / "wanted_project"
    res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Wanted_Project",
            "--materials",
            "carpenter_hiperco_50",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode != 0
    assert "status='wanted'" in res.stderr
    assert not target.exists()


@pytest.mark.slow
def test_bootstrap_and_run_downstream_pytest(tmp_path: Path) -> None:
    import yaml

    catalog = yaml.safe_load((REPO_ROOT / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8"))
    standards_entries = catalog.get("standards_and_regs") or []
    std_ids = [standards_entries[0]["id"]] if standards_entries else []

    target = tmp_path / "demo_pmsm"
    cmd = [
        sys.executable,
        str(INIT_SCRIPT),
        "--target",
        str(target),
        "--project-name",
        "Demo_Halbach_PMSM",
        "--materials",
        "vac_vacodur_49",
        "arnold_recoma_35e",
        "toray_t1000g",
        "--allow-dirty",
    ]
    if std_ids:
        cmd.extend(["--standards", *std_ids])
    res = subprocess.run(
        cmd,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr

    # Verify key scaffold & snapshotted files
    assert (target / "AGENTS.md").is_file()
    assert (target / "SKILL.md").is_file()
    assert (target / "docs" / "Baseline_Requirements_Master.md").is_file()
    assert "Demo_Halbach_PMSM" in (target / "docs" / "Baseline_Requirements_Master.md").read_text(
        encoding="utf-8"
    )
    assert (target / "docs" / "Design_Deliverables_Report_Template.md").is_file()
    assert "Demo_Halbach_PMSM" in (target / "docs" / "Design_Deliverables_Report_Template.md").read_text(
        encoding="utf-8"
    )
    assert (target / "docs" / "DECISION_GATES.md").is_file()
    assert (target / "data" / "materials" / "vac_vacodur49_bh.csv").is_file()
    assert (target / "data" / "materials" / "vac_vacodur49_core_loss.csv").is_file()
    assert (target / "data" / "materials" / "arnold_recoma35e_demag.csv").is_file()

    lock_data = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    assert lock_data["project_name"] == "Demo_Halbach_PMSM"
    assert lock_data["upstream_repo"] == "EM-Design-Workflow"

    expected_pdf_rels = [
        "datasheets/laminations/VAC_VACODUR-49.pdf",
        "datasheets/laminations/VAC_VACOFLUX-VACODUR_CoFe-Brochure.pdf",
        "datasheets/magnets/Arnold_RECOMA-35E_Sm2Co17.pdf",
        "datasheets/sleeves/Toray_TORAYCA-T1000G_CFRP.pdf",
    ]
    if standards_entries:
        expected_pdf_rels.append(standards_entries[0]["source_pdf"])
    link_only_sources = {item["source_path"] for item in lock_data.get("link_only_pdfs", [])}
    std_pdf_rels = {entry["source_pdf"] for entry in standards_entries}
    for rel_pdf in expected_pdf_rels:
        subdir = "regulations" if rel_pdf in std_pdf_rels else "datasheets"
        if (REPO_ROOT / rel_pdf).is_file():
            assert (target / "docs" / "references" / subdir / Path(rel_pdf).name).is_file()
        else:
            assert rel_pdf in link_only_sources

    assert len(lock_data["files"]) >= 3
    assert len(lock_data["files"]) + len(lock_data.get("link_only_pdfs", [])) >= 7

    # Run pytest directly inside the bootstrapped downstream project
    downstream_pytest = subprocess.run(
        [sys.executable, "-m", "pytest", "-v"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert downstream_pytest.returncode == 0, (
        downstream_pytest.stdout + "\n" + downstream_pytest.stderr
    )

    # Verify tampering with a snapshotted CSV triggers verify_library_lock failure
    csv_path = target / "data" / "materials" / "vac_vacodur49_bh.csv"
    csv_path.write_text(csv_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    tamper_check = subprocess.run(
        [
            sys.executable,
            "-c",
            "from src.materials.helpers import verify_library_lock; errs = verify_library_lock('.'); assert errs, 'Expected mismatch'; print(errs[0])",
        ],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert tamper_check.returncode == 0, tamper_check.stderr
    assert "SHA-256 mismatch" in tamper_check.stdout


def test_bootstrap_excludes_cache_directories_and_files(tmp_path: Path, monkeypatch) -> None:
    """N8b: Bootstrapping must never copy __pycache__, .pytest_cache, .DS_Store, or *.pyc from the scaffold."""
    import shutil
    import scripts.init_project as init_mod

    scaffold_copy = tmp_path / "scaffold_copy"
    shutil.copytree(init_mod.SCAFFOLD_DIR, scaffold_copy)
    # Plant cache/system artifacts in the temp copy (never in the real scaffold)
    pycache = scaffold_copy / "src" / "__pycache__"
    pycache.mkdir(parents=True, exist_ok=True)
    (pycache / "x.pyc").write_bytes(b"\x00\x00")
    pytest_cache = scaffold_copy / ".pytest_cache"
    pytest_cache.mkdir(parents=True, exist_ok=True)
    (pytest_cache / "README.md").write_text("cache", encoding="utf-8")
    (scaffold_copy / ".DS_Store").write_bytes(b"DS")

    monkeypatch.setattr(init_mod, "SCAFFOLD_DIR", scaffold_copy)
    target = tmp_path / "clean_pmsm"
    init_mod.bootstrap_project(
        target=target,
        project_name="Clean_Cache_Check",
        material_ids=["vac_vacodur_49"],
        standard_ids=[],
        allow_dirty=True,
    )
    forbidden = [
        p
        for p in target.rglob("*")
        if p.name in {"__pycache__", ".pytest_cache", ".DS_Store"} or p.suffix == ".pyc"
    ]
    assert forbidden == [], f"Cache/system artifacts copied into target: {forbidden}"
    for sub in ("regulations", "datasheets", "assumptions", "rejected"):
        assert (target / "docs" / "references" / sub).is_dir()
    assert (target / "data" / "materials").is_dir()
    assert (target / ".agents" / "skills").is_dir()
    assert not (target / ".antigravity").exists()


def test_scaffold_files_hashed_and_drift_reported_informationally(tmp_path: Path) -> None:
    """F8: library_lock.json hashes scaffold_files separately; downstream edits report drift without failing strict lock."""
    target = tmp_path / "drift_pmsm"
    res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Drift_Check",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    lock_data = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    scaffold_paths = {e["target_path"] for e in lock_data.get("scaffold_files", [])}
    assert "src/config_loader.py" in scaffold_paths
    assert "docs/DECISION_GATES.md" in scaffold_paths
    assert "docs/Baseline_Requirements_Master.md" in scaffold_paths

    # Modify a downstream src file -> verify_library_lock still passes, check_scaffold_drift reports it
    loader = target / "src" / "config_loader.py"
    loader.write_text(loader.read_text(encoding="utf-8") + "\n# local edit\n", encoding="utf-8")
    chk = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from src.materials.helpers import verify_library_lock, check_scaffold_drift; "
                "assert verify_library_lock('.') == []; "
                "drift = check_scaffold_drift('.'); "
                "assert any('src/config_loader.py' in d for d in drift), drift"
            ),
        ],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk.returncode == 0, chk.stderr


def test_dirty_upstream_refused_unless_allow_dirty(tmp_path: Path, monkeypatch) -> None:
    """F8/N1: bootstrap_project refuses a dirty upstream (listing dirty paths) unless allow_dirty=True."""
    import scripts.init_project as init_mod

    monkeypatch.setattr(init_mod, "_git_metadata", lambda: ("deadbeef", True, ["templates/foo.py"]))
    with pytest.raises(RuntimeError, match=r"templates/foo\.py.*--allow-dirty"):
        init_mod.bootstrap_project(
            target=tmp_path / "blocked",
            project_name="Dirty_Test",
            material_ids=["vac_vacodur_49"],
            standard_ids=[],
            allow_dirty=False,
        )


@_REQUIRES_GIT_CHECKOUT
def test_dirty_check_scopes_untracked_to_bootstrap_inputs_and_lists_paths(tmp_path: Path) -> None:
    """N1: untracked root note passes cleanly; untracked bootstrap-input or modified tracked file fails with paths."""
    import shutil
    import scripts.init_project as init_mod

    repo_copy = tmp_path / "upstream_copy"
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO_ROOT)
    for rel_b in raw.split(b"\x00"):
        if not rel_b:
            continue
        rel = rel_b.decode("utf-8")
        src = REPO_ROOT / rel
        if src.is_file():
            dst = repo_copy / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo_copy, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_copy, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local", "commit", "-qm", "snap"],
        cwd=repo_copy,
        check=True,
    )

    # 1. Untracked note at repo root -> allowed cleanly without --allow-dirty
    (repo_copy / "UNTRACKED_NOTE.md").write_text("local note", encoding="utf-8")
    ds1 = tmp_path / "ds_root_note"
    res1 = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds1),
            "--project-name",
            "Root_Note_Ok",
            "--materials",
            "vac_vacodur_49",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res1.returncode == 0, res1.stderr
    lock1 = json.loads((ds1 / "library_lock.json").read_text(encoding="utf-8"))
    assert lock1["upstream_dirty"] is False
    assert lock1["upstream_dirty_paths"] == []

    # 2. Untracked file under templates/ -> refused, error names the offending path
    stray = repo_copy / "templates" / "stray_untracked.txt"
    stray.write_text("stray", encoding="utf-8")
    ds2 = tmp_path / "ds_templates_blocked"
    res2 = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds2),
            "--project-name",
            "Stray_Blocked",
            "--materials",
            "vac_vacodur_49",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res2.returncode != 0
    assert "templates/stray_untracked.txt" in res2.stderr
    stray.unlink()

    # 3. Modified tracked file -> refused with path; --allow-dirty records path in library_lock.json
    readme = repo_copy / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8") + "\n# dirty\n", encoding="utf-8")
    ds3 = tmp_path / "ds_tracked_dirty"
    res3 = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds3),
            "--project-name",
            "Tracked_Blocked",
            "--materials",
            "vac_vacodur_49",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res3.returncode != 0
    assert "README.md" in res3.stderr

    res3_allow = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds3),
            "--project-name",
            "Tracked_Allowed",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res3_allow.returncode == 0, res3_allow.stderr
    lock3 = json.loads((ds3 / "library_lock.json").read_text(encoding="utf-8"))
    assert lock3["upstream_dirty"] is True
    assert "README.md" in lock3["upstream_dirty_paths"]
    _ = init_mod  # keep import validated


def test_force_refuses_unsafe_targets_and_non_bootstrapped_dirs(tmp_path: Path) -> None:
    """F9: --force refuses REPO_ROOT, its ancestors/subpaths, home, /, and any dir without a valid library_lock.json."""
    import scripts.init_project as init_mod

    for forbidden in (REPO_ROOT, REPO_ROOT / "sub_inside", REPO_ROOT.parent, Path.home(), Path("/")):
        with pytest.raises(ValueError, match="Refusing"):
            init_mod._validate_target_path(forbidden, force=True)

    # Arbitrary existing directory without library_lock.json must be refused (and untouched)
    non_bootstrap_dir = tmp_path / "unrelated_folder"
    non_bootstrap_dir.mkdir()
    marker = non_bootstrap_dir / "keep.txt"
    marker.write_text("do not delete", encoding="utf-8")
    with pytest.raises(ValueError, match="no prior library_lock.json"):
        init_mod.bootstrap_project(
            target=non_bootstrap_dir,
            project_name="Should_Fail",
            material_ids=["vac_vacodur_49"],
            standard_ids=[],
            force=True,
            allow_dirty=True,
        )
    assert marker.is_file()

    # Directory with foreign library_lock.json must also be refused
    foreign_dir = tmp_path / "foreign_lock_dir"
    foreign_dir.mkdir()
    (foreign_dir / "library_lock.json").write_text(json.dumps({"upstream_repo": "OtherRepo"}), encoding="utf-8")
    with pytest.raises(ValueError, match="not from EM-Design-Workflow"):
        init_mod._validate_target_path(foreign_dir, force=True)

    # Directory previously bootstrapped by EM-Design-Workflow IS allowed with --force
    valid_dir = tmp_path / "prior_bootstrap"
    init_mod.bootstrap_project(
        target=valid_dir,
        project_name="First_Run",
        material_ids=["vac_vacodur_49"],
        standard_ids=[],
        allow_dirty=True,
    )
    init_mod.bootstrap_project(
        target=valid_dir,
        project_name="Second_Run",
        material_ids=["vac_vacodur_49"],
        standard_ids=[],
        force=True,
        allow_dirty=True,
    )
    lock_after = json.loads((valid_dir / "library_lock.json").read_text(encoding="utf-8"))
    assert lock_after["project_name"] == "Second_Run"


def test_force_overwrite_restores_backup_if_staging_rename_fails(tmp_path: Path, monkeypatch) -> None:
    """N8a: If staging.rename(target) fails during --force, prior project is restored intact."""
    import scripts.init_project as init_mod

    target = tmp_path / "existing_project"
    init_mod.bootstrap_project(
        target=target,
        project_name="Original_Project",
        material_ids=["vac_vacodur_49"],
        standard_ids=[],
        allow_dirty=True,
    )
    orig_lock = (target / "library_lock.json").read_text(encoding="utf-8")

    real_rename = Path.rename

    def _fail_staging_rename(self: Path, dest: Path) -> Path:
        if ".staging." in self.name and dest == target:
            raise OSError("Simulated rename failure")
        return real_rename(self, dest)

    monkeypatch.setattr(Path, "rename", _fail_staging_rename)
    with pytest.raises(OSError, match="Simulated rename failure"):
        init_mod.bootstrap_project(
            target=target,
            project_name="Replacement_Project",
            material_ids=["vac_vacodur_49"],
            standard_ids=[],
            force=True,
            allow_dirty=True,
        )

    assert target.is_dir()
    assert (target / "library_lock.json").read_text(encoding="utf-8") == orig_lock
    # Also confirm no leftover staging/backup sibling directories remain
    leftovers = [p for p in tmp_path.iterdir() if p != target]
    assert leftovers == []


@_REQUIRES_GIT_CHECKOUT
def test_bootstrap_excludes_gitignored_and_untracked_scaffold_files(tmp_path: Path) -> None:
    """M3: Bootstrapping copies only git ls-files under templates/project_scaffold, never gitignored/untracked files."""
    import shutil

    repo_copy = tmp_path / "upstream_copy"
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO_ROOT)
    for rel_b in raw.split(b"\x00"):
        if not rel_b:
            continue
        rel = rel_b.decode("utf-8")
        src = REPO_ROOT / rel
        if src.is_file():
            dst = repo_copy / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo_copy, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_copy, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local", "commit", "-qm", "snap"],
        cwd=repo_copy,
        check=True,
    )

    scaffold_copy = repo_copy / "templates" / "project_scaffold"
    planted_rels = (
        "confidential/x.txt",
        ".venv/pyvenv.cfg",
        "run.log",
        ".vscode/settings.json",
        "untracked_stray.txt",
    )
    for rel in planted_rels:
        p = scaffold_copy / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("do not leak", encoding="utf-8")

    ds = tmp_path / "ds_clean_scaffold"
    res = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds),
            "--project-name",
            "No_Leak_Check",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr

    lock_data = json.loads((ds / "library_lock.json").read_text(encoding="utf-8"))
    assert lock_data.get("scaffold_copy_mode") == "git_ls_files"
    hashed_paths = {e["target_path"] for e in lock_data.get("scaffold_files", [])}
    for rel in planted_rels:
        assert not (ds / rel).exists(), f"Leaked into target: {rel}"
        assert rel not in hashed_paths, f"Leaked into scaffold_files: {rel}"


def test_bootstrap_git_unavailable_requires_allow_dirty_and_records_copytree_fallback(
    tmp_path: Path, monkeypatch
) -> None:
    """M3: When git is unavailable, bootstrap refuses without --allow-dirty and records copytree_fallback with it."""
    import scripts.init_project as init_mod

    def _no_git(*_args, **_kwargs):
        raise FileNotFoundError("git executable not found")

    monkeypatch.setattr(init_mod.subprocess, "check_output", _no_git)
    with pytest.raises(RuntimeError):
        init_mod.bootstrap_project(
            target=tmp_path / "blocked_no_git",
            project_name="No_Git_Blocked",
            material_ids=["vac_vacodur_49"],
            standard_ids=[],
            allow_dirty=False,
        )

    ok_target = tmp_path / "fallback_no_git"
    lock_payload = init_mod.bootstrap_project(
        target=ok_target,
        project_name="No_Git_Fallback",
        material_ids=["vac_vacodur_49"],
        standard_ids=[],
        allow_dirty=True,
    )
    assert lock_payload["upstream_commit_sha"] == "UNKNOWN"
    assert lock_payload["scaffold_copy_mode"] == "copytree_fallback"


@_REQUIRES_GIT_CHECKOUT
def test_bootstrap_records_both_hashes_and_warns_on_revised_pdf(tmp_path: Path) -> None:
    """R1: If a copied PDF's hash differs from datasheet_links.yaml, record expected+actual hashes and warn."""
    import hashlib
    import shutil
    import yaml

    repo_copy = tmp_path / "upstream_copy"
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO_ROOT)
    for rel_b in raw.split(b"\x00"):
        if not rel_b:
            continue
        rel = rel_b.decode("utf-8")
        src = REPO_ROOT / rel
        if src.is_file():
            dst = repo_copy / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo_copy, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_copy, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local", "commit", "-qm", "snap"],
        cwd=repo_copy,
        check=True,
    )

    rel_pdf = "datasheets/mechanical_and_ancillaries/Henkel_Loctite-EA-9497_TDS.pdf"
    links_list = yaml.safe_load((repo_copy / "datasheets" / "datasheet_links.yaml").read_text(encoding="utf-8"))
    loctite_entry = next(item for item in links_list if item["path"] == rel_pdf)
    expected_sha = loctite_entry["sha256"]

    revised_payload = b"%PDF-1.4\n" + b"R" * 2048
    actual_sha = hashlib.sha256(revised_payload).hexdigest()
    assert actual_sha != expected_sha
    pdf_dest = repo_copy / rel_pdf
    pdf_dest.parent.mkdir(parents=True, exist_ok=True)
    pdf_dest.write_bytes(revised_payload)

    ds = tmp_path / "ds_revised_pdf"
    res = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds),
            "--project-name",
            "Revised_PDF_Check",
            "--materials",
            "henkel_loctite_ea9497",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert f"WARNING: {rel_pdf} differs from the revision the catalog and CSVs were digitized from" in res.stderr
    assert expected_sha in res.stderr
    if loctite_entry.get("note"):
        assert loctite_entry["note"] in res.stderr

    lock_data = json.loads((ds / "library_lock.json").read_text(encoding="utf-8"))
    pdf_records = [f for f in lock_data["files"] if f["source_path"] == rel_pdf]
    assert len(pdf_records) == 1
    rec = pdf_records[0]
    assert rec["expected_sha256"] == expected_sha
    assert rec["actual_sha256"] == actual_sha
    assert rec["sha256"] == actual_sha

    lock_chk = subprocess.run(
        [
            sys.executable,
            "-c",
            "from src.materials.helpers import verify_library_lock; assert verify_library_lock('.') == []",
        ],
        cwd=ds,
        capture_output=True,
        text=True,
        check=False,
    )
    assert lock_chk.returncode == 0, lock_chk.stderr


def test_bootstrap_all_materials_flag_and_gitignore(tmp_path: Path) -> None:
    """--all-materials selects all acquired entries, rejects combining with --materials, ships .gitignore, and records PDF URL/access."""
    import yaml

    bad_target = tmp_path / "bad_combo"
    bad_res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(bad_target),
            "--project-name",
            "Bad_Combo",
            "--all-materials",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_res.returncode != 0
    assert "--all-materials cannot be combined" in bad_res.stderr
    assert not bad_target.exists()

    catalog = yaml.safe_load((REPO_ROOT / "data" / "materials" / "catalog.yaml").read_text(encoding="utf-8"))
    expected_acquired = sorted(
        entry["id"]
        for entries in (catalog.get("materials") or {}).values()
        for entry in (entries or [])
        if entry.get("status") != "wanted"
    )
    expected_wanted = {
        entry["id"]
        for entries in (catalog.get("materials") or {}).values()
        for entry in (entries or [])
        if entry.get("status") == "wanted"
    }

    target = tmp_path / "all_mats_check"
    res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "All_Mats_Check",
            "--all-materials",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr

    gitignore = target / ".gitignore"
    assert gitignore.is_file()
    assert "docs/references/**/*.pdf" in gitignore.read_text(encoding="utf-8")

    lock_data = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    assert lock_data["selected_materials"] == expected_acquired
    assert expected_wanted.isdisjoint(lock_data["selected_materials"])

    pdf_entries = [entry for entry in lock_data["files"] if entry.get("origin", "").startswith("pdf:")]
    for entry in pdf_entries:
        assert "url" in entry, f"Missing url provenance in {entry}"
        assert "access" in entry, f"Missing access provenance in {entry}"


def test_verify_library_lock_handles_absent_gitignored_pdfs(tmp_path: Path) -> None:
    """Absent gitignored PDFs pass default verify_library_lock(), fail with require_pdfs=True; missing CSVs always fail."""
    target = tmp_path / "lock_pdf_check"
    res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Lock_PDF_Check",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr

    lock_data = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    pdf_files = [entry["target_path"] for entry in lock_data["files"] if entry.get("origin", "").startswith("pdf:")]
    csv_files = [entry["target_path"] for entry in lock_data["files"] if entry.get("origin", "").startswith("csv:")]
    assert csv_files, "Expected at least one CSV for vac_vacodur_49"

    if pdf_files:
        (target / pdf_files[0]).unlink()
        chk_default = subprocess.run(
            [
                sys.executable,
                "-c",
                "from src.materials.helpers import verify_library_lock; assert verify_library_lock('.') == []",
            ],
            cwd=target,
            capture_output=True,
            text=True,
            check=False,
        )
        assert chk_default.returncode == 0, chk_default.stderr

        chk_strict = subprocess.run(
            [
                sys.executable,
                "-c",
                "from src.materials.helpers import verify_library_lock; errs = verify_library_lock('.', require_pdfs=True); assert any('Missing locked file:' in e for e in errs), errs",
            ],
            cwd=target,
            capture_output=True,
            text=True,
            check=False,
        )
        assert chk_strict.returncode == 0, chk_strict.stderr

    # Missing CSV must ALWAYS fail even with default require_pdfs=False
    (target / csv_files[0]).unlink()
    chk_csv = subprocess.run(
        [
            sys.executable,
            "-c",
            "from src.materials.helpers import verify_library_lock; errs = verify_library_lock('.'); assert any('Missing locked file:' in e for e in errs), errs",
        ],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk_csv.returncode == 0, chk_csv.stderr


def test_day1_empty_bootstrap_and_update_materials(tmp_path: Path) -> None:
    """Day-1 bootstrap with zero materials creates reference subdirs; --update-materials syncs without touching user files."""
    target = tmp_path / "day1_pmsm"
    boot = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Day1_PMSM",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot.returncode == 0, boot.stderr
    for sub in ("regulations", "datasheets", "assumptions", "rejected", "inbox"):
        assert (target / "docs" / "references" / sub).is_dir()
        assert (target / "docs" / "references" / sub / ".gitkeep").is_file()
    assert (target / "scripts" / "ingest_references.py").is_file()
    assert (target / "src" / "reference_utils.py").is_file()
    assert (target / "config" / "design_requirements.schema.json").is_file()

    orig_lock = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    assert orig_lock["selected_materials"] == []
    assert orig_lock["files"] == []
    assert "config/design_requirements.schema.json" in {
        e["target_path"] for e in orig_lock.get("scaffold_files", [])
    }

    # Verify default lock check passes on empty bootstrap
    chk0 = subprocess.run(
        [sys.executable, "-c", "from src.materials.helpers import verify_library_lock; assert verify_library_lock('.') == []"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk0.returncode == 0, chk0.stderr

    # Write user-authored files that --update-materials must never overwrite
    baseline_file = target / "docs" / "Baseline_Requirements_Master.md"
    baseline_file.write_text("# Custom Baseline v1\n", encoding="utf-8")
    req_file = target / "config" / "design_requirements.json"
    req_file.write_text('{"custom": true}\n', encoding="utf-8")
    assumption_file = target / "docs" / "references" / "assumptions" / "baseline_ress_spec.md"
    assumption_file.write_text("# [Engineering Assumption — Gate 1]\n", encoding="utf-8")

    upd = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "arnold_recoma_35e",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd.returncode == 0, upd.stderr
    assert (target / "data" / "materials" / "vac_vacodur49_bh.csv").is_file()
    assert (target / "data" / "materials" / "arnold_recoma35e_demag.csv").is_file()

    new_lock = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    link_only_sources = {item["source_path"] for item in new_lock.get("link_only_pdfs", [])}
    for rel_pdf in (
        "datasheets/laminations/VAC_VACODUR-49.pdf",
        "datasheets/magnets/Arnold_RECOMA-35E_Sm2Co17.pdf",
    ):
        if (REPO_ROOT / rel_pdf).is_file():
            assert (target / "docs" / "references" / "datasheets" / Path(rel_pdf).name).is_file()
        else:
            assert rel_pdf in link_only_sources
    assert "updated_utc" in new_lock
    assert new_lock["project_name"] == "Day1_PMSM"
    assert new_lock["created_utc"] == orig_lock["created_utc"]
    assert new_lock["scaffold_files"] == orig_lock["scaffold_files"]
    assert new_lock["selected_materials"] == ["vac_vacodur_49", "arnold_recoma_35e"]

    chk1 = subprocess.run(
        [sys.executable, "-c", "from src.materials.helpers import verify_library_lock; assert verify_library_lock('.') == []"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk1.returncode == 0, chk1.stderr

    # Confirm user-authored files remain untouched
    assert baseline_file.read_text(encoding="utf-8") == "# Custom Baseline v1\n"
    assert req_file.read_text(encoding="utf-8") == '{"custom": true}\n'
    assert assumption_file.read_text(encoding="utf-8") == "# [Engineering Assumption — Gate 1]\n"


def test_update_materials_prunes_removed_and_respects_no_prune(tmp_path: Path) -> None:
    """--update-materials prunes deselected locked files by default and keeps them when --no-prune is set."""
    target = tmp_path / "prune_pmsm"
    boot = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Prune_PMSM",
            "--materials",
            "vac_vacodur_49",
            "arnold_recoma_35e",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot.returncode == 0, boot.stderr
    user_note = target / "docs" / "references" / "assumptions" / "notes.md"
    user_note.write_text("keep me\n", encoding="utf-8")
    recoma_csv = target / "data" / "materials" / "arnold_recoma35e_demag.csv"
    assert recoma_csv.is_file()

    # Prune arnold_recoma_35e
    upd_prune = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_prune.returncode == 0, upd_prune.stderr
    assert not recoma_csv.exists()
    assert (target / "data" / "materials" / "vac_vacodur49_bh.csv").is_file()
    assert user_note.is_file()

    # Re-add arnold_recoma_35e, then drop with --no-prune
    upd_readd = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "arnold_recoma_35e",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_readd.returncode == 0, upd_readd.stderr
    assert recoma_csv.is_file()

    upd_keep = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--no-prune",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_keep.returncode == 0, upd_keep.stderr
    assert recoma_csv.is_file()
    lock_data = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    assert lock_data["selected_materials"] == ["vac_vacodur_49"]


def test_update_materials_validation_errors(tmp_path: Path) -> None:
    """Reject invalid --update-materials and --no-prune invocations."""
    no_lock_dir = tmp_path / "plain_dir"
    no_lock_dir.mkdir()
    res_no_lock = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(no_lock_dir),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_no_lock.returncode != 0
    assert "library_lock.json" in res_no_lock.stderr

    res_force = subprocess.run(
        [sys.executable, str(INIT_SCRIPT), "--target", str(no_lock_dir), "--update-materials", "--force"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_force.returncode != 0
    assert "--force" in res_force.stderr

    res_init_git = subprocess.run(
        [sys.executable, str(INIT_SCRIPT), "--target", str(no_lock_dir), "--update-materials", "--init-git"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_init_git.returncode != 0
    assert "--init-git" in res_init_git.stderr

    res_no_prune_alone = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(tmp_path / "x"),
            "--project-name",
            "X",
            "--no-prune",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_no_prune_alone.returncode != 0
    assert "--no-prune" in res_no_prune_alone.stderr

    target = tmp_path / "valid_proj"
    boot = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Valid_Proj",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot.returncode == 0, boot.stderr

    res_wanted = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "carpenter_hiperco_50",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_wanted.returncode != 0
    assert "status='wanted'" in res_wanted.stderr

    # Seed a locked material so we can verify empty --update-materials never wipes it
    seed = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert seed.returncode == 0, seed.stderr
    seeded_csv = target / "data" / "materials" / "vac_vacodur49_bh.csv"
    assert seeded_csv.is_file()

    res_empty = subprocess.run(
        [sys.executable, str(INIT_SCRIPT), "--target", str(target), "--update-materials", "--allow-dirty"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_empty.returncode != 0
    assert "--clear" in res_empty.stderr
    assert seeded_csv.is_file()

    res_clear_alone = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(tmp_path / "y"),
            "--project-name",
            "Y",
            "--clear",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_clear_alone.returncode != 0
    assert "--clear" in res_clear_alone.stderr

    res_clear_combo = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--clear",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_clear_combo.returncode != 0
    assert "--clear" in res_clear_combo.stderr
    assert seeded_csv.is_file()

    res_clear_ok = subprocess.run(
        [sys.executable, str(INIT_SCRIPT), "--target", str(target), "--update-materials", "--clear", "--allow-dirty"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_clear_ok.returncode == 0, res_clear_ok.stderr
    assert not seeded_csv.exists()
    cleared_lock = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    assert cleared_lock["selected_materials"] == []
    assert cleared_lock["files"] == []


def test_downstream_config_loader_validates_project_config(tmp_path: Path) -> None:
    """Gate 3: downstream tests/test_config_loader.py must validate config/design_requirements.json when present."""
    target = tmp_path / "gate3_cfg_check"
    boot = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Gate3_Check",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot.returncode == 0, boot.stderr

    proj_cfg = target / "config" / "design_requirements.json"
    example_cfg = target / "config" / "design_requirements.example.json"

    # Before Gate 3 config is authored, both project config tests must explicitly SKIP (not pass silently)
    pre = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_config_loader.py", "-rs"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert pre.returncode == 0, pre.stdout + "\n" + pre.stderr
    assert "config/design_requirements.json not written yet (required at Gate 3)" in pre.stdout

    # G5: copying design_requirements.example.json unchanged (status='EXAMPLE') must FAIL Gate 3
    proj_cfg.write_text(example_cfg.read_text(encoding="utf-8"), encoding="utf-8")
    ex_fail = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_config_loader.py", "-q"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ex_fail.returncode != 0
    assert "EXAMPLE" in (ex_fail.stdout + ex_fail.stderr)

    # H6a: flipping ONLY status to 'FROZEN_BASE' on an example copy must FAIL similarity guard
    raw_flipped = json.loads(example_cfg.read_text(encoding="utf-8"))
    raw_flipped["project_metadata"]["status"] = "FROZEN_BASE"
    proj_cfg.write_text(json.dumps(raw_flipped, indent=2) + "\n", encoding="utf-8")
    sim_fail = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_config_loader.py", "-q"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert sim_fail.returncode != 0
    assert "identical to design_requirements.example.json" in (sim_fail.stdout + sim_fail.stderr)

    # Customized project config with FROZEN_BASE passes Gate 3
    raw_frozen = json.loads(example_cfg.read_text(encoding="utf-8"))
    raw_frozen["project_metadata"]["project_name"] = "Custom_EV_PMSM"
    raw_frozen["project_metadata"]["version"] = "2.0.0"
    raw_frozen["project_metadata"]["status"] = "FROZEN_BASE"
    raw_frozen["project_metadata"]["timestamp_utc"] = "2026-12-23T12:00:00Z"
    raw_frozen["machine_topology"]["rotor_type"] = "ipm_v"
    raw_frozen["machine_topology"]["winding_type"] = "fractional_slot_concentrated"
    raw_frozen["regulatory_envelope"]["max_outer_diameter_m"] = 0.240
    raw_frozen["regulatory_envelope"]["stator_housing_radial_thickness_m"] = 0.012
    raw_frozen["regulatory_envelope"]["max_axial_length_m"] = 0.310
    raw_frozen["regulatory_envelope"]["max_active_mass_kg"] = 24.0
    raw_frozen["regulatory_envelope"]["base_speed_rpm"] = 5500.0
    raw_frozen["regulatory_envelope"]["max_operating_speed_rpm"] = 18000.0
    raw_frozen["regulatory_envelope"]["overspeed_factor"] = 1.25
    raw_frozen["regulatory_envelope"]["t_ambient_min_c"] = -40.0
    raw_frozen["regulatory_envelope"]["mechanical_airgap_min_m"] = 0.0008
    raw_frozen["regulatory_envelope"]["non_active_axial_allowance_m"] = 0.055
    raw_frozen["regulatory_envelope"]["operating_altitude_m"] = 2000.0
    raw_frozen["regulatory_envelope"]["banned_materials"] = ["beryllium", "cadmium"]
    raw_frozen["duty_cycle_and_objectives"]["continuous_active_power_w"] = 150000.0
    raw_frozen["duty_cycle_and_objectives"]["peak_regen_power_w"] = 280000.0
    raw_frozen["duty_cycle_and_objectives"]["peak_pulse_duration_s"] = 15.0
    raw_frozen["duty_cycle_and_objectives"]["mass_equivalence_kg_per_kw_loss"] = 0.8
    raw_frozen["duty_cycle_and_objectives"]["housing_mass_overhead_ratio"] = 0.5
    raw_frozen["duty_cycle_and_objectives"]["operating_points"] = [
        {"point_id": "OP1_CITY", "speed_rpm": 5000.0, "torque_nm": 250.0, "weight": 0.5, "mode": "drive"},
        {"point_id": "OP2_HWY", "speed_rpm": 12000.0, "torque_nm": 90.0, "weight": 0.35, "mode": "drive"},
        {"point_id": "OP3_BRK", "speed_rpm": 10000.0, "torque_nm": -150.0, "weight": 0.15, "mode": "regen"},
    ]
    raw_frozen["electrical_operating_limits"]["v_dc_bus_nominal_v"] = 700.0
    raw_frozen["electrical_operating_limits"]["v_dc_bus_min_v"] = 560.0
    raw_frozen["electrical_operating_limits"]["v_dc_bus_max_v"] = 850.0
    raw_frozen["electrical_operating_limits"]["i_phase_max_arms"] = 580.0
    raw_frozen["electrical_operating_limits"]["i_phase_cont_arms"] = 300.0
    raw_frozen["electrical_operating_limits"]["f_switching_pwm_hz"] = 20000.0
    raw_frozen["electrical_operating_limits"]["pdiv_min_v_pk"] = 2200.0
    raw_frozen["electrical_operating_limits"]["peak_active_power_w"] = 300000.0
    raw_frozen["rotor_sleeve"] = None
    raw_frozen["open_parameters_for_sweep"] = []
    raw_frozen["winding_and_cooling"]["stator_bore_sleeve_thickness_m"] = 0.0
    raw_frozen["winding_and_cooling"]["coolant_inlet_temp_c"] = 55.0
    raw_frozen["winding_and_cooling"]["max_winding_hotspot_c"] = 180.0
    raw_frozen["winding_and_cooling"]["max_current_density_a_m2"] = 18000000.0
    raw_frozen["demagnetization_fault_cases"][0].update({"i_d_pk_a": -250.0, "i_q_pk_a": 700.0})
    raw_frozen["demagnetization_fault_cases"][1].update({"i_d_pk_a": -300.0, "i_q_pk_a": -680.0})
    raw_frozen["demagnetization_fault_cases"][2].update({"i_d_pk_a": -800.0, "i_q_pk_a": 0.0})
    raw_frozen["demagnetization_fault_cases"][7].update({"i_d_pk_a": -550.0, "i_q_pk_a": 500.0})
    proj_cfg.write_text(json.dumps(raw_frozen, indent=2) + "\n", encoding="utf-8")

    ok = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_config_loader.py", "-rs"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0, ok.stdout + "\n" + ok.stderr

    proj_cfg.write_text('{"invalid": true}\n', encoding="utf-8")
    bad = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_config_loader.py", "-q"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode != 0
    assert "test_project_config_loads_cleanly" in (bad.stdout + bad.stderr)


@_REQUIRES_GIT_CHECKOUT
def test_update_materials_preserves_link_only_pdf_and_moves_deselected_pdf_to_rejected(
    tmp_path: Path,
) -> None:
    """A1: never prune PDFs moved to link_only_pdfs; move deselected PDFs to rejected/ and log to stderr."""
    import shutil

    repo_copy = tmp_path / "upstream_a1"
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO_ROOT)
    for rel_b in raw.split(b"\x00"):
        if not rel_b:
            continue
        rel = rel_b.decode("utf-8")
        src = REPO_ROOT / rel
        if src.is_file():
            dst = repo_copy / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo_copy, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_copy, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local", "commit", "-qm", "snap"],
        cwd=repo_copy,
        check=True,
    )

    fake_pdf = repo_copy / "datasheets" / "laminations" / "TataSteel_Hi-Lite-NO10-1270N_010mm.pdf"
    fake_pdf.parent.mkdir(parents=True, exist_ok=True)
    fake_pdf.write_bytes(b"%PDF-1.4\n%fake\n" + b"0" * 1200)

    ds = tmp_path / "ds_a1"
    boot = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds),
            "--project-name",
            "A1_Test",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot.returncode == 0, boot.stderr
    ds_pdf = ds / "docs" / "references" / "datasheets" / "TataSteel_Hi-Lite-NO10-1270N_010mm.pdf"
    assert ds_pdf.is_file()

    # Delete upstream PDF so it becomes link-only on update -> downstream PDF MUST stay!
    fake_pdf.unlink()
    upd_keep = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds),
            "--update-materials",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_keep.returncode == 0, upd_keep.stderr
    assert ds_pdf.is_file(), "Link-only PDF of still-selected material must never be deleted"

    # Deselect material -> PDF moves to rejected/ (not unlinked), CSV is pruned, stderr logs both
    upd_deselect = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_deselect.returncode == 0, upd_deselect.stderr
    assert not ds_pdf.exists()
    rejected_pdf = ds / "docs" / "references" / "rejected" / "TataSteel_Hi-Lite-NO10-1270N_010mm.pdf"
    assert rejected_pdf.is_file()
    assert "docs/references/rejected/TataSteel_Hi-Lite-NO10-1270N_010mm.pdf" in upd_deselect.stderr
    assert "Pruned removed file:" in upd_deselect.stderr

    # A4: references_links.yaml tracks the moved rejected PDF and validator passes inside downstream project
    import yaml

    manifest = yaml.safe_load((ds / "docs" / "references" / "references_links.yaml").read_text(encoding="utf-8"))
    manifest_paths = {item["path"] for item in manifest}
    assert "docs/references/rejected/TataSteel_Hi-Lite-NO10-1270N_010mm.pdf" in manifest_paths
    assert "docs/references/datasheets/TataSteel_Hi-Lite-NO10-1270N_010mm.pdf" not in manifest_paths
    ref_chk = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_references_links.py", "-q"],
        cwd=ds,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ref_chk.returncode == 0, ref_chk.stdout + "\n" + ref_chk.stderr


@_REQUIRES_GIT_CHECKOUT
def test_update_materials_carries_over_omitted_flags_and_logs_removals(tmp_path: Path) -> None:
    """A6b: omitting --standards carries over prior standards; passing --standards updates/removes with stderr log."""
    import shutil
    import yaml

    repo_copy = tmp_path / "upstream_a6b"
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO_ROOT)
    for rel_b in raw.split(b"\x00"):
        if not rel_b:
            continue
        rel = rel_b.decode("utf-8")
        src = REPO_ROOT / rel
        if src.is_file():
            dst = repo_copy / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    std_pdf = repo_copy / "standards_and_regs" / "Test_Standard_Ed1.pdf"
    std_pdf.parent.mkdir(parents=True, exist_ok=True)
    std_pdf.write_bytes(b"%PDF-1.4\n%std\n" + b"0" * 1200)
    std_pdf2 = repo_copy / "standards_and_regs" / "Test_Standard_Ed2.pdf"
    std_pdf2.write_bytes(b"%PDF-1.4\n%std2\n" + b"0" * 1200)

    cat_path = repo_copy / "data" / "materials" / "catalog.yaml"
    cat = yaml.safe_load(cat_path.read_text(encoding="utf-8"))
    cat["standards_and_regs"] = [
        {
            "id": "test_std_1",
            "title": "Test Standard Ed 1",
            "source_pdf": "standards_and_regs/Test_Standard_Ed1.pdf",
            "status": "pdf_ingested",
        },
        {
            "id": "test_std_2",
            "title": "Test Standard Ed 2",
            "source_pdf": "standards_and_regs/Test_Standard_Ed2.pdf",
            "status": "pdf_ingested",
        },
    ]
    cat_path.write_text(yaml.safe_dump(cat, sort_keys=False), encoding="utf-8")

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo_copy, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_copy, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local", "commit", "-qm", "snap"],
        cwd=repo_copy,
        check=True,
    )

    ds = tmp_path / "ds_a6b"
    boot = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds),
            "--project-name",
            "A6b_Test",
            "--materials",
            "vac_vacodur_49",
            "--standards",
            "test_std_1",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot.returncode == 0, boot.stderr
    std_dst = ds / "docs" / "references" / "regulations" / "Test_Standard_Ed1.pdf"
    assert std_dst.is_file()

    # Omit --standards -> test_std_1 MUST be carried over!
    upd_mat_only = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds),
            "--update-materials",
            "--materials",
            "arnold_recoma_35e",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_mat_only.returncode == 0, upd_mat_only.stderr
    assert "Removed material: vac_vacodur_49" in upd_mat_only.stderr
    assert "Removed standard:" not in upd_mat_only.stderr
    lock1 = json.loads((ds / "library_lock.json").read_text(encoding="utf-8"))
    assert lock1["selected_materials"] == ["arnold_recoma_35e"]
    assert lock1["selected_standards"] == ["test_std_1"]
    assert std_dst.is_file()

    # B2: explicitly empty --materials or --standards must fail without --clear and keep lock intact
    for empty_flag in ("--materials", "--standards"):
        res_empty_flag = subprocess.run(
            [
                sys.executable,
                "scripts/init_project.py",
                "--target",
                str(ds),
                "--update-materials",
                empty_flag,
                "--allow-dirty",
            ],
            cwd=repo_copy,
            capture_output=True,
            text=True,
            check=False,
        )
        assert res_empty_flag.returncode != 0
        assert "needs at least one ID; use --clear to empty the lock" in res_empty_flag.stderr
    assert std_dst.is_file()

    # Explicitly pass --standards test_std_2 -> replaces test_std_1, logs removal, moves Ed1 PDF to rejected/
    upd_swap_std = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds),
            "--update-materials",
            "--standards",
            "test_std_2",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_swap_std.returncode == 0, upd_swap_std.stderr
    assert "Removed standard: test_std_1" in upd_swap_std.stderr
    lock2 = json.loads((ds / "library_lock.json").read_text(encoding="utf-8"))
    assert lock2["selected_materials"] == ["arnold_recoma_35e"]
    assert lock2["selected_standards"] == ["test_std_2"]
    assert not std_dst.exists()
    assert (ds / "docs" / "references" / "rejected" / "Test_Standard_Ed1.pdf").is_file()
    assert (ds / "docs" / "references" / "regulations" / "Test_Standard_Ed2.pdf").is_file()

    # --clear clears remaining materials and standards and logs removal
    upd_clear = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds),
            "--update-materials",
            "--clear",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_clear.returncode == 0, upd_clear.stderr
    assert "Removed material: arnold_recoma_35e" in upd_clear.stderr
    assert "Removed standard: test_std_2" in upd_clear.stderr
    lock3 = json.loads((ds / "library_lock.json").read_text(encoding="utf-8"))
    assert lock3["selected_materials"] == []
    assert lock3["selected_standards"] == []


@_REQUIRES_GIT_CHECKOUT
def test_pre_dec047_flat_pdf_migration_present_and_absent(tmp_path: Path) -> None:
    """B1/B4/B5b/B5c: flat-PDF migration, superseded suffixing, retrieved_on stability, and absent link-only pruning."""
    import shutil
    import yaml

    repo_copy = tmp_path / "upstream_b1"
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO_ROOT)
    for rel_b in raw.split(b"\x00"):
        if not rel_b:
            continue
        rel = rel_b.decode("utf-8")
        src = REPO_ROOT / rel
        if src.is_file():
            dst = repo_copy / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    # Pin a past url_checked_on on Tata NO10 so B4 can prove retrieved_on doesn't churn to today
    links_path = repo_copy / "datasheets" / "datasheet_links.yaml"
    links_data = yaml.safe_load(links_path.read_text(encoding="utf-8"))
    tata_rel = "datasheets/laminations/TataSteel_Hi-Lite-NO10-1270N_010mm.pdf"
    for item in links_data:
        if item.get("path") == tata_rel:
            item["url_checked_on"] = "2025-01-15"
    links_path.write_text(yaml.safe_dump(links_data, sort_keys=False), encoding="utf-8")

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo_copy, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_copy, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local", "commit", "-qm", "snap"],
        cwd=repo_copy,
        check=True,
    )

    fake_pdf = repo_copy / tata_rel
    fake_pdf.parent.mkdir(parents=True, exist_ok=True)
    pdf_v1 = b"%PDF-1.4\n%tata-v1\n" + b"0" * 1200
    pdf_v2 = b"%PDF-1.4\n%tata-v2-different\n" + b"1" * 1200
    fake_pdf.write_bytes(pdf_v1)

    def _convert_to_flat_no_manifest(project_dir: Path, payload: bytes | None = None) -> Path:
        ds_pdf = project_dir / "docs" / "references" / "datasheets" / fake_pdf.name
        flat_pdf = project_dir / "docs" / "references" / fake_pdf.name
        flat_pdf.write_bytes(ds_pdf.read_bytes() if payload is None else payload)
        ds_pdf.unlink()
        lock_file = project_dir / "library_lock.json"
        lock = json.loads(lock_file.read_text(encoding="utf-8"))
        for rec in lock["files"]:
            if rec.get("target_path") == f"docs/references/datasheets/{fake_pdf.name}":
                rec["target_path"] = f"docs/references/{fake_pdf.name}"
        lock_file.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
        (project_dir / "docs" / "references" / "references_links.yaml").unlink()
        return flat_pdf

    # Case A: upstream PDF present, identical SHA -> delete flat duplicate, nothing in rejected/
    ds_a = tmp_path / "ds_b1_same"
    r = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_a),
            "--project-name",
            "B1_Same",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    flat_a = _convert_to_flat_no_manifest(ds_a)
    upd_a = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_a),
            "--update-materials",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_a.returncode == 0, upd_a.stderr
    assert not flat_a.exists()
    assert (ds_a / "docs" / "references" / "datasheets" / fake_pdf.name).is_file()
    assert list((ds_a / "docs" / "references" / "rejected").glob("*.pdf")) == []
    assert "Removed flat duplicate" in upd_a.stderr
    assert "deselected" not in upd_a.stderr.lower()
    chk_a = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_references_links.py", "-q"],
        cwd=ds_a,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk_a.returncode == 0, chk_a.stdout + "\n" + chk_a.stderr

    # B4: retrieved_on uses url_checked_on ("2025-01-15") and stays stable across re-runs
    man_a1 = yaml.safe_load((ds_a / "docs" / "references" / "references_links.yaml").read_text(encoding="utf-8"))
    tata_entry = next(e for e in man_a1 if e["path"].endswith(fake_pdf.name))
    assert str(tata_entry["retrieved_on"]) == "2025-01-15"
    # Bump upstream url_checked_on; unchanged SHA must keep previous retrieved_on ("2025-01-15")
    for item in links_data:
        if item.get("path") == tata_rel:
            item["url_checked_on"] = "2026-12-22"
    links_path.write_text(yaml.safe_dump(links_data, sort_keys=False), encoding="utf-8")
    upd_b4 = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_a),
            "--update-materials",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_b4.returncode == 0, upd_b4.stderr
    man_a2 = yaml.safe_load((ds_a / "docs" / "references" / "references_links.yaml").read_text(encoding="utf-8"))
    tata_entry2 = next(e for e in man_a2 if e["path"].endswith(fake_pdf.name))
    assert str(tata_entry2["retrieved_on"]) == "2025-01-15"

    # Case B: upstream PDF present, different SHA -> flat moved to rejected/ with manifest entry + B5b suffix
    ds_b = tmp_path / "ds_b1_diff"
    r_b = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_b),
            "--project-name",
            "B1_Diff",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_b.returncode == 0, r_b.stderr
    flat_b = _convert_to_flat_no_manifest(ds_b, payload=pdf_v2)
    upd_b = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_b),
            "--update-materials",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_b.returncode == 0, upd_b.stderr
    assert not flat_b.exists()
    assert "Moved superseded revision" in upd_b.stderr
    assert "deselected" not in upd_b.stderr.lower()
    rej_b = list((ds_b / "docs" / "references" / "rejected").glob("*.pdf"))
    assert len(rej_b) == 1 and rej_b[0].read_bytes() == pdf_v2
    chk_b = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_references_links.py", "-q"],
        cwd=ds_b,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk_b.returncode == 0, chk_b.stdout + "\n" + chk_b.stderr

    # B5b: deselecting a different-SHA active copy into rejected/ gets _superseded_<YYYYMMDD> suffix
    upd_b_deselect = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_b),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_b_deselect.returncode == 0, upd_b_deselect.stderr
    rej_b2 = sorted(p.name for p in (ds_b / "docs" / "references" / "rejected").glob("*.pdf"))
    assert len(rej_b2) == 2
    assert any("_superseded_" in name for name in rej_b2)
    chk_b2 = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_references_links.py", "-q"],
        cwd=ds_b,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk_b2.returncode == 0, chk_b2.stdout + "\n" + chk_b2.stderr

    # Case C: upstream PDF absent (link-only) -> flat PDF migrated cleanly into datasheets/, nothing in rejected/
    ds_c = tmp_path / "ds_b1_absent"
    r_c = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_c),
            "--project-name",
            "B1_Absent",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert r_c.returncode == 0, r_c.stderr
    flat_c = _convert_to_flat_no_manifest(ds_c)
    fake_pdf.unlink()
    upd_c = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_c),
            "--update-materials",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_c.returncode == 0, upd_c.stderr
    assert not flat_c.exists()
    assert (ds_c / "docs" / "references" / "datasheets" / fake_pdf.name).is_file()
    assert list((ds_c / "docs" / "references" / "rejected").glob("*.pdf")) == []
    chk_c = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_references_links.py", "-q"],
        cwd=ds_c,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk_c.returncode == 0, chk_c.stdout + "\n" + chk_c.stderr

    # B5c: deselecting an absent link-only material drops its stale manifest entry
    upd_c_drop = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_c),
            "--update-materials",
            "--materials",
            "arnold_recoma_35e",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_c_drop.returncode == 0, upd_c_drop.stderr
    # vac_vacodur_49 wasn't selected here, verify absent link-only PDF (vac_vacoflux_48) drops when deselected
    upd_add_lo = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_c),
            "--update-materials",
            "--materials",
            "arnold_recoma_35e",
            "vac_vacoflux_48",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_add_lo.returncode == 0, upd_add_lo.stderr
    man_lo = yaml.safe_load((ds_c / "docs" / "references" / "references_links.yaml").read_text(encoding="utf-8"))
    assert any("VAC_VACOFLUX-48" in e["path"] for e in man_lo)
    upd_drop_lo = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_c),
            "--update-materials",
            "--materials",
            "arnold_recoma_35e",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_drop_lo.returncode == 0, upd_drop_lo.stderr
    man_after = yaml.safe_load((ds_c / "docs" / "references" / "references_links.yaml").read_text(encoding="utf-8"))
    assert not any("VAC_VACOFLUX-48" in e["path"] for e in man_after)


@_REQUIRES_GIT_CHECKOUT
def test_update_materials_no_prune_migrates_flat_pdfs_and_records_kept_pdfs(tmp_path: Path) -> None:
    """C1: --no-prune still migrates flat pre-v2.3 PDFs and records kept deselected PDFs in the manifest."""
    import shutil

    repo_copy = tmp_path / "upstream_c1"
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=REPO_ROOT)
    for rel_b in raw.split(b"\x00"):
        if not rel_b:
            continue
        rel = rel_b.decode("utf-8")
        src = REPO_ROOT / rel
        if src.is_file():
            dst = repo_copy / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo_copy, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo_copy, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local", "commit", "-qm", "snap"],
        cwd=repo_copy,
        check=True,
    )

    tata_rel = "datasheets/laminations/TataSteel_Hi-Lite-NO10-1270N_010mm.pdf"
    fake_pdf = repo_copy / tata_rel
    fake_pdf.parent.mkdir(parents=True, exist_ok=True)
    pdf_v1 = b"%PDF-1.4\n%tata-c1-v1\n" + b"0" * 1200
    pdf_v2 = b"%PDF-1.4\n%tata-c1-v2-different\n" + b"1" * 1200
    fake_pdf.write_bytes(pdf_v1)

    def _convert_to_flat_no_manifest(project_dir: Path, payload: bytes | None = None) -> Path:
        ds_pdf = project_dir / "docs" / "references" / "datasheets" / fake_pdf.name
        flat_pdf = project_dir / "docs" / "references" / fake_pdf.name
        flat_pdf.write_bytes(ds_pdf.read_bytes() if payload is None else payload)
        ds_pdf.unlink()
        lock_file = project_dir / "library_lock.json"
        lock = json.loads(lock_file.read_text(encoding="utf-8"))
        for rec in lock["files"]:
            if rec.get("target_path") == f"docs/references/datasheets/{fake_pdf.name}":
                rec["target_path"] = f"docs/references/{fake_pdf.name}"
        lock_file.write_text(json.dumps(lock, indent=2) + "\n", encoding="utf-8")
        (project_dir / "docs" / "references" / "references_links.yaml").unlink()
        return flat_pdf

    # 1. Exact C1 repro: same SHA, upstream present, --no-prune
    ds_same = tmp_path / "ds_c1_same"
    boot_same = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_same),
            "--project-name",
            "C1_Same",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot_same.returncode == 0, boot_same.stderr
    flat_same = _convert_to_flat_no_manifest(ds_same)
    upd_same = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_same),
            "--update-materials",
            "--materials",
            "tatasteel_no10_1270n",
            "--no-prune",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_same.returncode == 0, upd_same.stderr
    assert not flat_same.exists()
    assert (ds_same / "docs" / "references" / "datasheets" / fake_pdf.name).is_file()
    assert list((ds_same / "docs" / "references" / "rejected").glob("*.pdf")) == []
    assert "Removed flat duplicate" in upd_same.stderr
    chk_same = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_references_links.py", "-q"],
        cwd=ds_same,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk_same.returncode == 0, chk_same.stdout + "\n" + chk_same.stderr

    # 2. Different SHA flat PDF with --no-prune -> moved to rejected/ and manifest valid
    ds_diff = tmp_path / "ds_c1_diff"
    boot_diff = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_diff),
            "--project-name",
            "C1_Diff",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot_diff.returncode == 0, boot_diff.stderr
    flat_diff = _convert_to_flat_no_manifest(ds_diff, payload=pdf_v2)
    upd_diff = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_diff),
            "--update-materials",
            "--materials",
            "tatasteel_no10_1270n",
            "--no-prune",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_diff.returncode == 0, upd_diff.stderr
    assert not flat_diff.exists()
    assert "Moved superseded revision" in upd_diff.stderr
    rej_diff = list((ds_diff / "docs" / "references" / "rejected").glob("*.pdf"))
    assert len(rej_diff) == 1 and rej_diff[0].read_bytes() == pdf_v2
    chk_diff = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_references_links.py", "-q"],
        cwd=ds_diff,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk_diff.returncode == 0, chk_diff.stdout + "\n" + chk_diff.stderr

    # 3. Upstream PDF absent (link-only) with --no-prune -> moved to datasheets/
    ds_abs = tmp_path / "ds_c1_absent"
    boot_abs = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_abs),
            "--project-name",
            "C1_Absent",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot_abs.returncode == 0, boot_abs.stderr
    flat_abs = _convert_to_flat_no_manifest(ds_abs)
    fake_pdf.unlink()
    upd_abs = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_abs),
            "--update-materials",
            "--materials",
            "tatasteel_no10_1270n",
            "--no-prune",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_abs.returncode == 0, upd_abs.stderr
    assert not flat_abs.exists()
    assert (ds_abs / "docs" / "references" / "datasheets" / fake_pdf.name).is_file()
    assert list((ds_abs / "docs" / "references" / "rejected").glob("*.pdf")) == []
    chk_abs = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_references_links.py", "-q"],
        cwd=ds_abs,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk_abs.returncode == 0, chk_abs.stdout + "\n" + chk_abs.stderr

    # 4. Deselected PDF kept on disk with --no-prune and no prior manifest -> kept & recorded
    fake_pdf.write_bytes(pdf_v1)
    ds_kept = tmp_path / "ds_c1_kept"
    boot_kept = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_kept),
            "--project-name",
            "C1_Kept",
            "--materials",
            "tatasteel_no10_1270n",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot_kept.returncode == 0, boot_kept.stderr
    (ds_kept / "docs" / "references" / "references_links.yaml").unlink()
    tata_csvs = sorted((ds_kept / "data" / "materials").glob("tatasteel_no10_*.csv"))
    assert tata_csvs
    upd_kept = subprocess.run(
        [
            sys.executable,
            "scripts/init_project.py",
            "--target",
            str(ds_kept),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--no-prune",
            "--allow-dirty",
        ],
        cwd=repo_copy,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_kept.returncode == 0, upd_kept.stderr
    assert (ds_kept / "docs" / "references" / "datasheets" / fake_pdf.name).is_file()
    assert list((ds_kept / "docs" / "references" / "rejected").glob("*.pdf")) == []
    assert all(csv_path.is_file() for csv_path in tata_csvs)
    chk_kept = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_references_links.py", "-q"],
        cwd=ds_kept,
        capture_output=True,
        text=True,
        check=False,
    )
    assert chk_kept.returncode == 0, chk_kept.stdout + "\n" + chk_kept.stderr


def test_resolve_copy_plan_skips_same_source_and_raises_on_filename_collision(
    tmp_path: Path, monkeypatch
) -> None:
    import scripts.init_project as init_mod

    lam_pdf = tmp_path / "datasheets" / "laminations" / "Dup.pdf"
    mag_pdf = tmp_path / "datasheets" / "magnets" / "Dup.pdf"
    lam_pdf.parent.mkdir(parents=True, exist_ok=True)
    mag_pdf.parent.mkdir(parents=True, exist_ok=True)
    lam_pdf.write_bytes(b"%PDF-1.4\n%lam\n" + b"1" * 100)
    mag_pdf.write_bytes(b"%PDF-1.4\n%mag\n" + b"2" * 100)
    monkeypatch.setattr(init_mod, "REPO_ROOT", tmp_path)

    # Same source PDF cited by two materials -> deduplicated cleanly
    mats_same = {
        "m1": {"source_pdf": "datasheets/laminations/Dup.pdf", "curves": {}},
        "m2": {"source_pdf": "datasheets/laminations/Dup.pdf", "curves": {}},
    }
    plan_same, _ = init_mod._resolve_copy_plan(["m1", "m2"], [], mats_same, {}, {})
    assert len(plan_same) == 1

    # Different source PDFs sharing the same filename -> raises ValueError instead of silent drop
    mats_collide = {
        "m1": {"source_pdf": "datasheets/laminations/Dup.pdf", "curves": {}},
        "m2": {"source_pdf": "datasheets/magnets/Dup.pdf", "curves": {}},
    }
    with pytest.raises(ValueError, match="Target filename collision"):
        init_mod._resolve_copy_plan(["m1", "m2"], [], mats_collide, {}, {})


def test_bootstrap_gitignores_inbox_pdfs(tmp_path: Path) -> None:
    target = tmp_path / "inbox_ignore_proj"
    res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Inbox_Ignore",
            "--init-git",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert (target / "docs" / "references" / "inbox" / ".gitkeep").is_file()
    chk = subprocess.run(
        ["git", "check-ignore", "-q", "docs/references/inbox/dropped.pdf"],
        cwd=target,
        check=False,
    )
    assert chk.returncode == 0


def test_workflow_bundle_mission_brief_skills_and_refresh_flag(tmp_path: Path) -> None:
    """G1/G2/G7/N2: Bootstrap copies workflow, prompts, mission brief, skills, makes Day-1 commit, prints real path."""
    target = tmp_path / "wf_bundle_proj"
    res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Bundle_PMSM",
            "--init-git",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    # N2: real resolved path, never "<target>"
    assert str(target.resolve()) in res.stdout
    assert "<target>" not in res.stdout

    # G1: workflow bundle files exist and are tracked in scaffold_files
    assert (target / "docs" / "workflow" / "EM_Design_Workflow_Master.md").is_file()
    assert (target / "docs" / "workflow" / "prompts" / "1.1_mission_discovery.md").is_file()
    assert (target / "docs" / "workflow" / "prompts" / "1.2_compliance_matrix.md").is_file()
    assert (target / "docs" / "workflow" / "prompts" / "README.md").is_file()
    assert (target / "docs" / "workflow" / "catalog_summary.md").is_file()
    assert (target / "docs" / "mission_brief.md").is_file()
    assert "Bundle_PMSM" in (target / "docs" / "mission_brief.md").read_text(encoding="utf-8")
    assert (target / ".agents" / "skills" / "prompt-1-1" / "SKILL.md").is_file()
    assert (target / ".agents" / "skills" / "prompt-7-4" / "SKILL.md").is_file()

    p11_text = (target / "docs" / "workflow" / "prompts" / "1.1_mission_discovery.md").read_text(encoding="utf-8")
    assert "docs/mission_brief.md" in p11_text
    assert "[MISSION CONTEXT — FILL BEFORE RUNNING]" not in p11_text
    p21_text = (target / "docs" / "workflow" / "prompts" / "2.1_material_discovery.md").read_text(encoding="utf-8")
    assert "docs/workflow/catalog_summary.md" in p21_text
    assert "../EM-Design-Workflow/scripts/init_project.py" not in p21_text

    lock = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    sf_paths = {e["target_path"] for e in lock["scaffold_files"]}
    assert "docs/workflow/EM_Design_Workflow_Master.md" in sf_paths
    assert "docs/workflow/prompts/1.2_compliance_matrix.md" in sf_paths
    assert "docs/mission_brief.md" in sf_paths
    assert ".agents/skills/prompt-1-1/SKILL.md" in sf_paths

    # G7: Day-1 initial commit created
    log_msg = subprocess.check_output(
        ["git", "log", "-1", "--pretty=%s"], cwd=target, text=True
    ).strip()
    assert log_msg.startswith("Day 1: bootstrap from EM-Design-Workflow@")

    # G2: status.py on fresh bootstrap reports Stage 1 Prompt 1.1
    st_res = subprocess.run(
        [sys.executable, "scripts/status.py"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert st_res.returncode == 0, st_res.stderr
    assert st_res.stdout.startswith("Stage 1 – next: Prompt 1.1 (docs/workflow/prompts/1.1_mission_discovery.md)")

    # G1: --update-materials never refreshes docs/workflow/ silently
    p12 = target / "docs" / "workflow" / "prompts" / "1.2_compliance_matrix.md"
    p12.write_text("# local customization\n", encoding="utf-8")
    upd_silent = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_silent.returncode == 0, upd_silent.stderr
    assert p12.read_text(encoding="utf-8") == "# local customization\n"

    # K2: --refresh-workflow with local edit and UNCHANGED upstream keeps local silently (no copy, no warning)
    for _ in range(2):
        upd_keep_dry = subprocess.run(
            [
                sys.executable,
                str(INIT_SCRIPT),
                "--target",
                str(target),
                "--update-materials",
                "--refresh-workflow",
                "--dry-run",
                "--allow-dirty",
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert upd_keep_dry.returncode == 0, upd_keep_dry.stderr
        assert "Modified (skip ->" not in upd_keep_dry.stdout
        assert "locally tailored (upstream unchanged)" in upd_keep_dry.stdout

        upd_keep = subprocess.run(
            [
                sys.executable,
                str(INIT_SCRIPT),
                "--target",
                str(target),
                "--update-materials",
                "--refresh-workflow",
                "--allow-dirty",
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert upd_keep.returncode == 0, upd_keep.stderr
        assert "Locally modified workflow file skipped" not in upd_keep.stderr
        assert p12.read_text(encoding="utf-8") == "# local customization\n"
        assert not (target / "docs" / "workflow" / "_upstream").exists()

    st_clean = subprocess.run(
        [sys.executable, "scripts/status.py"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert "upstream prompt update" not in st_clean.stdout

    # J4 + K2: Simulate a true 3-way conflict (local != base and upstream != base)
    lock_path = target / "library_lock.json"
    lock_mut = json.loads(lock_path.read_text(encoding="utf-8"))
    for entry in lock_mut["scaffold_files"]:
        if entry["target_path"] == "docs/workflow/prompts/1.2_compliance_matrix.md":
            entry["sha256"] = "0" * 64
    lock_path.write_text(json.dumps(lock_mut, indent=2) + "\n", encoding="utf-8")

    upd_ref_dry = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--refresh-workflow",
            "--dry-run",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_ref_dry.returncode == 0, upd_ref_dry.stderr
    assert "Modified (skip -> docs/workflow/_upstream/prompts/1.2_compliance_matrix.md)" in upd_ref_dry.stdout

    upd_ref = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--refresh-workflow",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_ref.returncode == 0, upd_ref.stderr
    assert p12.read_text(encoding="utf-8") == "# local customization\n"
    p12_up = target / "docs" / "workflow" / "_upstream" / "prompts" / "1.2_compliance_matrix.md"
    assert p12_up.is_file() and "# Prompt 1.2:" in p12_up.read_text(encoding="utf-8")
    assert (
        "take upstream: mv docs/workflow/_upstream/prompts/1.2_compliance_matrix.md "
        "docs/workflow/prompts/1.2_compliance_matrix.md"
    ) in upd_ref.stderr
    assert "keep your version: merge what you want, then delete the _upstream copy" in upd_ref.stderr
    # Ensure docs/workflow/prompts/ has only ONE 1.2_*.md file (never shadowed by *.upstream.md)
    assert len(list((target / "docs" / "workflow" / "prompts").glob("1.2_*.md"))) == 1

    # status.py reports pending upstream prompt update
    st_up = subprocess.run(
        [sys.executable, "scripts/status.py"],
        cwd=target,
        capture_output=True,
        text=True,
        check=False,
    )
    assert "1 upstream prompt update pending review" in st_up.stdout
    assert (
        "take upstream: mv docs/workflow/_upstream/prompts/1.2_compliance_matrix.md "
        "docs/workflow/prompts/1.2_compliance_matrix.md"
    ) in st_up.stdout
    assert "keep your version: merge what you want, then delete the _upstream copy" in st_up.stdout

    # --force WITHOUT --refresh-workflow is rejected
    bad_force = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--force",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_force.returncode != 0

    # --refresh-workflow WITH --force overwrites the local edit, removes stale _upstream/ copy, and updates base SHA
    upd_force = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--refresh-workflow",
            "--force",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert upd_force.returncode == 0, upd_force.stderr
    assert "# Prompt 1.2:" in p12.read_text(encoding="utf-8")
    assert not p12_up.exists()
    lock_after_force = json.loads(lock_path.read_text(encoding="utf-8"))
    forced_sha = hashlib.sha256(p12.read_bytes()).hexdigest()
    recorded_entry = next(
        e for e in lock_after_force["scaffold_files"]
        if e["target_path"] == "docs/workflow/prompts/1.2_compliance_matrix.md"
    )
    assert recorded_entry["sha256"] == forced_sha

    # H4: zero .antigravity references in bootstrapped SKILL.md, DECISION_GATES.md, and docs/workflow/
    for check_file in (
        target / "SKILL.md",
        target / "docs" / "DECISION_GATES.md",
        target / "docs" / "workflow" / "EM_Design_Workflow_Master.md",
        target / "docs" / "workflow" / "prompts" / "7.2_consolidate_skills.md",
    ):
        assert ".antigravity" not in check_file.read_text(encoding="utf-8"), f"Found .antigravity in {check_file}"


def test_list_catalog_grouped_and_update_validates_before_removal_log(tmp_path: Path) -> None:
    """G3: --list-catalog groups by category with CSV-ready tags; unknown IDs suggest difflib matches before removal logs."""
    cat_res = subprocess.run(
        [sys.executable, str(INIT_SCRIPT), "--list-catalog"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert cat_res.returncode == 0
    assert "[laminations]" in cat_res.stdout
    assert "CSV-ready" in cat_res.stdout
    assert "Standards / Regulations: none registered" in cat_res.stdout

    target = tmp_path / "g3_proj"
    boot = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "G3_Proj",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert boot.returncode == 0, boot.stderr

    # Invalid replacement ID must NOT print "Removed material:" and must suggest close match
    bad_upd = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "vac_vacodur_99",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_upd.returncode != 0
    assert "Removed material:" not in bad_upd.stderr
    assert "Did you mean" in bad_upd.stderr
    assert "vac_vacodur_49" in bad_upd.stderr
    assert "dow_dowtherm_sr1_50pct" not in bad_upd.stderr  # does not dump all IDs

    # --dry-run prints plan without modifying library_lock.json
    lock_before = (target / "library_lock.json").read_text(encoding="utf-8")
    dry = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "arnold_recoma_35e",
            "--dry-run",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert dry.returncode == 0, dry.stderr
    assert "[DRY RUN]" in dry.stdout
    assert "Remove mat   : vac_vacodur_49" in dry.stdout
    assert (target / "library_lock.json").read_text(encoding="utf-8") == lock_before

    # H8: dry-run labels byte-identical CSVs as Unchanged (not Update)
    dry_same = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--dry-run",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert dry_same.returncode == 0, dry_same.stderr
    assert "Unchanged    : data/materials/vac_vacodur49_bh.csv" in dry_same.stdout

    # H8: unknown-ID error triggered via scripts/lock_materials.py hints lock_materials.py list
    import os

    env_proj = {**os.environ, "EM_LOCK_MATERIALS_CALLER": "1"}
    bad_proj = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "vac_vacodur_99",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        env=env_proj,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_proj.returncode != 0
    assert "python3 scripts/lock_materials.py list" in bad_proj.stderr


def test_absent_link_only_warning_points_to_inbox_ingest(tmp_path: Path, capsys) -> None:
    """G4: absent link-only PDF warning tells user to drop into docs/references/inbox/ and run ingest_references.py."""
    import scripts.init_project as init_mod

    mats = {
        "m_pub": {"source_pdf": "datasheets/laminations/Absent_Pub.pdf", "curves": {}},
    }
    links = {
        "datasheets/laminations/Absent_Pub.pdf": {
            "url": "https://example.org/absent.pdf",
            "access": "public_direct",
            "sha256": "0" * 64,
        }
    }
    _, link_only = init_mod._resolve_copy_plan(["m_pub"], [], mats, {}, links)
    err = capsys.readouterr().err
    assert len(link_only) == 1
    assert "docs/references/inbox/" in err
    assert "python3 scripts/ingest_references.py" in err
    assert "--fetch" in err


def test_decision_gates_all_tagged_auto_or_human() -> None:
    """Every top-level `- [ ]` criterion in DECISION_GATES.md uses [auto]/[agent]/[human], with 1-3 [human] items per gate."""
    import re

    gates_text = (REPO_ROOT / "workflow" / "checklists" / "DECISION_GATES.md").read_text(encoding="utf-8")
    top_items = [ln for ln in gates_text.splitlines() if ln.startswith("- [ ]")]
    assert top_items
    untagged = [ln for ln in top_items if not re.match(r"^- \[ \] `\[(auto|agent|human)\]` ", ln)]
    assert untagged == [], f"Untagged DECISION_GATES.md items: {untagged}"

    used_tags = {
        re.match(r"^- \[ \] `\[(auto|agent|human)\]` ", ln).group(1)  # type: ignore[union-attr]
        for ln in top_items
    }
    assert used_tags == {"auto", "agent", "human"}

    for gate_num in range(1, 8):
        sec = re.search(
            rf"^##\s+Gate\s+{gate_num}\b.*?(?=^##\s+Gate\s+|\Z)",
            gates_text,
            re.MULTILINE | re.DOTALL,
        )
        assert sec is not None, f"Missing Gate {gate_num} section in DECISION_GATES.md"
        human_items = [
            ln for ln in sec.group(0).splitlines() if re.match(r"^- \[ \] `\[human\]` ", ln)
        ]
        assert 1 <= len(human_items) <= 3, (
            f"Gate {gate_num} should have 1-3 [human] items, found {len(human_items)}: {human_items}"
        )


def test_create_venv_runs_post_rename_and_excluded_from_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """N4: --create-venv runs after staging rename so .venv never enters scaffold_files or Git commit."""
    import scripts.init_project as init_mod

    called_targets: list[Path] = []

    def _fake_create_venv(t: Path) -> tuple[bool, str]:
        called_targets.append(t)
        (t / ".venv").mkdir(exist_ok=True)
        return True, "Created .venv via fake"

    monkeypatch.setattr(init_mod, "_create_project_venv", _fake_create_venv)
    target = tmp_path / "venv_proj"
    lock_payload = init_mod.bootstrap_project(
        target=target,
        project_name="Venv_Proj",
        material_ids=[],
        standard_ids=[],
        init_git=True,
        allow_dirty=True,
        create_venv=True,
    )
    assert called_targets == [target]
    assert lock_payload.get("venv_created") is True
    assert all(not e["target_path"].startswith(".venv/") for e in lock_payload["scaffold_files"])
    tracked = subprocess.check_output(["git", "ls-files"], cwd=target, text=True)
    assert ".venv/" not in tracked


def test_every_prompt_has_completion_step_and_walks_22_in_order(tmp_path: Path) -> None:
    """J1 acceptance: Every split prompt file names its output and --complete command; executing them walks all 22 in order."""
    import re
    import shlex
    import scripts.init_project as init_mod

    target = tmp_path / "j1_walk_proj"
    init_mod.bootstrap_project(
        target=target,
        project_name="J1_Walk",
        material_ids=["vac_vacodur_49"],
        standard_ids=[],
        allow_dirty=True,
    )

    prompts_dir = target / "docs" / "workflow" / "prompts"
    # Verify Prompts 1.1, 2.1, 2.2, 5.3, and 7.4 explicitly name their output paths inside prompt text
    for pid, fname, expected_out in (
        ("1.1", "1.1_mission_discovery.md", "docs/stage_outputs/1.1_mission_discovery.md"),
        ("2.1", "2.1_material_discovery.md", "docs/stage_outputs/2.1_material_discovery.md"),
        ("2.2", "2.2_material_topology_brief.md", "docs/stage_outputs/2.2_material_topology_brief.md"),
        ("5.3", "5.3_gate5_audit.md", "docs/gate5_audit.md"),
        ("7.4", "7.4_final_compliance_audit.md", "docs/gate7_audit.md"),
    ):
        txt = (prompts_dir / fname).read_text(encoding="utf-8")
        assert expected_out in txt, f"Prompt {pid} missing output path {expected_out}"
        assert f"status.py --complete {pid}" in txt, f"Prompt {pid} missing --complete {pid}"

    # Verify AGENTS.md §5 mentions --complete
    assert "status.py --complete" in (target / "AGENTS.md").read_text(encoding="utf-8")

    # K3: Verify Prompt 4.1 stop rule permits saving its plan and recording completion
    p41_text = (prompts_dir / "4.1_env_audit_plan.md").read_text(encoding="utf-8")
    assert (
        "Saving the plan to docs/stage_outputs/4.1_env_audit_plan.md and recording completion are allowed; "
        "make no environment, dependency, or source changes until approval."
    ) in p41_text
    assert "before taking any write actions" not in p41_text

    # Walk all 22 prompts using each prompt file's own ## Completion Step command + prerequisite artifacts
    walk_env = {**os.environ, "EMDW_ASSUME_FEA_TOOLS": "1"}
    sys.path.insert(0, str(target))
    try:
        seen: list[str] = []
        # K1: Stub FEA tool availability via EMDW_ASSUME_FEA_TOOLS=1 so all 22 prompts walk without FEA extras
        for _ in range(25):
            st_json = json.loads(
                subprocess.check_output(
                    [sys.executable, "scripts/status.py", "--json"],
                    cwd=target,
                    env=walk_env,
                    text=True,
                )
            )
            pid = st_json["next_prompt_id"]
            if pid is None:
                break
            seen.append(pid)
            p_path = target / st_json["next_prompt_path"]
            p_text = p_path.read_text(encoding="utf-8")
            sec = p_text.split("## Completion Step", 1)[1]
            # Extract the completion command from backticks
            m = re.search(r"`(python3 scripts/status\.py [^`]+)`", sec)
            assert m, f"Missing completion command in {p_path}"
            cmd_tokens = shlex.split(m.group(1))
            if pid == "1.1":
                (target / "docs" / "mission_brief.md").write_text(
                    "# Mission Brief\n- **Application & Duty Class:** EV axle\n", encoding="utf-8"
                )
            elif pid == "1.3":
                bp = target / "docs" / "Baseline_Requirements_Master.md"
                bp.write_text(
                    bp.read_text(encoding="utf-8").replace(
                        "Baseline v1 (Draft — Stage 1)", "Baseline v1 (Stage 1 Complete)"
                    ),
                    encoding="utf-8",
                )
                s_out = target / "docs" / "stage_outputs" / "feasibility_screen_gate1.md"
                s_out.parent.mkdir(parents=True, exist_ok=True)
                s_out.write_text("# Gate 1 Screen\n", encoding="utf-8")
            elif pid == "2.3":
                bp = target / "docs" / "Baseline_Requirements_Master.md"
                bp.write_text(
                    bp.read_text(encoding="utf-8").replace(
                        "Baseline v1 (Stage 1 Complete)", "Baseline v2 (Stage 2 Locked)"
                    ),
                    encoding="utf-8",
                )
                s_out = target / "docs" / "stage_outputs" / "feasibility_screen_gate2.md"
                s_out.parent.mkdir(parents=True, exist_ok=True)
                s_out.write_text("# Gate 2 Screen\n", encoding="utf-8")
            elif pid == "3.2":
                cfg = json.loads(
                    (target / "config" / "design_requirements.example.json").read_text(encoding="utf-8")
                )
                cfg["project_metadata"]["project_name"] = "J1_Custom_PMSM"
                cfg["project_metadata"]["status"] = "FROZEN_BASE"
                cfg["machine_topology"]["rotor_type"] = "ipm_v"
                cfg["machine_topology"]["winding_type"] = "fractional_slot_concentrated"
                cfg["regulatory_envelope"]["max_outer_diameter_m"] = 0.240
                cfg["regulatory_envelope"]["stator_housing_radial_thickness_m"] = 0.012
                cfg["regulatory_envelope"]["max_axial_length_m"] = 0.310
                cfg["regulatory_envelope"]["max_active_mass_kg"] = 24.0
                cfg["regulatory_envelope"]["base_speed_rpm"] = 5500.0
                cfg["regulatory_envelope"]["max_operating_speed_rpm"] = 18000.0
                cfg["regulatory_envelope"]["overspeed_factor"] = 1.25
                cfg["regulatory_envelope"]["t_ambient_min_c"] = -40.0
                cfg["regulatory_envelope"]["mechanical_airgap_min_m"] = 0.0008
                cfg["regulatory_envelope"]["non_active_axial_allowance_m"] = 0.055
                cfg["regulatory_envelope"]["operating_altitude_m"] = 2000.0
                cfg["regulatory_envelope"]["banned_materials"] = ["beryllium", "cadmium"]
                cfg["duty_cycle_and_objectives"]["continuous_active_power_w"] = 100000.0
                cfg["duty_cycle_and_objectives"]["peak_regen_power_w"] = 180000.0
                cfg["duty_cycle_and_objectives"]["peak_pulse_duration_s"] = 15.0
                cfg["duty_cycle_and_objectives"]["mass_equivalence_kg_per_kw_loss"] = 0.8
                cfg["duty_cycle_and_objectives"]["housing_mass_overhead_ratio"] = 0.5
                cfg["duty_cycle_and_objectives"]["operating_points"] = [
                    {"point_id": "OP1", "speed_rpm": 5000.0, "torque_nm": 220.0, "weight": 0.5, "mode": "drive"},
                    {"point_id": "OP2", "speed_rpm": 12000.0, "torque_nm": 70.0, "weight": 0.35, "mode": "drive"},
                    {"point_id": "OP3", "speed_rpm": 10000.0, "torque_nm": -120.0, "weight": 0.15, "mode": "regen"},
                ]
                cfg["electrical_operating_limits"]["v_dc_bus_nominal_v"] = 700.0
                cfg["electrical_operating_limits"]["v_dc_bus_min_v"] = 600.0
                cfg["electrical_operating_limits"]["v_dc_bus_max_v"] = 850.0
                cfg["electrical_operating_limits"]["i_phase_max_arms"] = 650.0
                cfg["electrical_operating_limits"]["i_phase_cont_arms"] = 360.0
                cfg["electrical_operating_limits"]["f_switching_pwm_hz"] = 20000.0
                cfg["electrical_operating_limits"]["pdiv_min_v_pk"] = 2200.0
                cfg["electrical_operating_limits"]["peak_active_power_w"] = 180000.0
                cfg["permanent_magnet"]["catalog_id"] = None
                cfg["rotor_sleeve"] = None
                cfg["open_parameters_for_sweep"] = []
                cfg["winding_and_cooling"]["stator_bore_sleeve_thickness_m"] = 0.0
                cfg["winding_and_cooling"]["coolant_inlet_temp_c"] = 55.0
                cfg["winding_and_cooling"]["max_winding_hotspot_c"] = 180.0
                cfg["winding_and_cooling"]["max_current_density_a_m2"] = 18000000.0
                cfg["demagnetization_fault_cases"][0].update({"i_d_pk_a": -250.0, "i_q_pk_a": 700.0})
                cfg["demagnetization_fault_cases"][1].update({"i_d_pk_a": -300.0, "i_q_pk_a": -680.0})
                cfg["demagnetization_fault_cases"][2].update({"i_d_pk_a": -800.0, "i_q_pk_a": 0.0})
                cfg["demagnetization_fault_cases"][7].update({"i_d_pk_a": -550.0, "i_q_pk_a": 500.0})
                (target / "config" / "design_requirements.json").write_text(
                    json.dumps(cfg, indent=2), encoding="utf-8"
                )
            elif pid == "4.2":
                assert st_json["checks"]["smoke"]["fea_tools_available"] is True
                marker = target / "docs" / "workflow" / "smoke_status.json"
                marker.parent.mkdir(parents=True, exist_ok=True)
                marker.write_text(json.dumps({"passed": True, "status": "passed"}), encoding="utf-8")
                cmd_tokens = ["python3", "scripts/status.py", "--complete", "4.2"]
            elif pid == "5.2":
                (target / "docs" / "analytical_screening_results.md").write_text("# S5\n", encoding="utf-8")
            elif pid == "6.3a":
                (target / "docs" / "flux_map_lut.csv").write_text("id,iq\n", encoding="utf-8")
            elif pid == "6.3b":
                (target / "docs" / "fea_demag_audit_summary.md").write_text("# S6\n", encoding="utf-8")
            elif pid == "7.3":
                deliv = target / "docs" / "deliverables"
                deliv.mkdir(parents=True, exist_ok=True)
                (deliv / "design_report_v1.md").write_text("# Report\n", encoding="utf-8")
                bp = target / "docs" / "Baseline_Requirements_Master.md"
                bp.write_text(
                    bp.read_text(encoding="utf-8").replace(
                        "Baseline v2 (Stage 2 Locked)", "Baseline v3 (Design Freeze)"
                    ),
                    encoding="utf-8",
                )

            out_path = init_mod.PROMPT_OUTPUT_PATHS.get(pid)
            if out_path and not (target / out_path).exists():
                op = target / out_path
                op.parent.mkdir(parents=True, exist_ok=True)
                op.write_text("# stub\n", encoding="utf-8")

            cmd_tokens[0] = sys.executable
            subprocess.run(cmd_tokens, cwd=target, env=walk_env, check=True, capture_output=True)

        assert seen == [
            "1.1", "1.2", "1.3",
            "2.1", "2.2", "2.3",
            "3.1", "3.2",
            "4.1", "4.2",
            "5.1", "5.2", "5.2b", "5.3",
            "6.1", "6.2", "6.3a", "6.3b",
            "7.1", "7.2", "7.3", "7.4",
        ]
    finally:
        if str(target) in sys.path:
            sys.path.remove(str(target))


def test_refresh_workflow_three_way_compare(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """K2: Three-way compare on --refresh-workflow handles keep_local, auto-update, conflict, and resolved sync."""
    import scripts.init_project as init_mod

    target = tmp_path / "k2_three_way"
    init_mod.bootstrap_project(
        target=target,
        project_name="K2_Three_Way",
        material_ids=["vac_vacodur_49"],
        standard_ids=[],
        allow_dirty=True,
    )

    rel_11 = "docs/workflow/prompts/1.1_mission_discovery.md"
    rel_22 = "docs/workflow/prompts/2.2_material_topology_brief.md"
    p11 = target / rel_11
    p22 = target / rel_22
    up_22 = target / "docs" / "workflow" / "_upstream" / "prompts" / "2.2_material_topology_brief.md"

    tailored_22 = p22.read_text(encoding="utf-8") + "\n# tailored local note\n"
    p22.write_text(tailored_22, encoding="utf-8")
    capsys.readouterr()

    # 1. Tailored 2.2 + unchanged upstream, refreshed twice -> keep local silently, no copy, no warning
    for _ in range(2):
        init_mod.update_project_materials(
            target=target, allow_dirty=True, refresh_workflow=True
        )
        err = capsys.readouterr().err
        assert "Locally modified workflow file skipped" not in err
        assert p22.read_text(encoding="utf-8") == tailored_22
        assert not (target / "docs" / "workflow" / "_upstream").exists()

    st_clean = subprocess.run(
        [sys.executable, "scripts/status.py"], cwd=target, capture_output=True, text=True, check=False
    )
    assert "upstream prompt update" not in st_clean.stdout

    # 2. Unmodified 1.1 changes upstream -> auto-overwritten and recorded base SHA updated
    orig_render = init_mod._render_project_workflow_bundle
    upstream_11_v2 = p11.read_bytes() + b"\n# upstream v2 update for 1.1\n"
    upstream_22_v2 = (
        tailored_22.replace("\n# tailored local note\n", "\n# upstream v2 update for 2.2\n").encode("utf-8")
    )

    def _render_v2_only_11(mats, stds, sha):
        bundle = orig_render(mats, stds, sha)
        bundle[rel_11] = upstream_11_v2
        return bundle

    monkeypatch.setattr(init_mod, "_render_project_workflow_bundle", _render_v2_only_11)
    init_mod.update_project_materials(
        target=target, allow_dirty=True, refresh_workflow=True
    )
    err = capsys.readouterr().err
    assert "Locally modified workflow file skipped" not in err
    assert p11.read_bytes() == upstream_11_v2
    assert p22.read_text(encoding="utf-8") == tailored_22
    assert not (target / "docs" / "workflow" / "_upstream").exists()
    lock_after_v2_11 = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    rec_11 = next(e for e in lock_after_v2_11["scaffold_files"] if e["target_path"] == rel_11)
    assert rec_11["sha256"] == hashlib.sha256(upstream_11_v2).hexdigest()

    # 3. Tailored 2.2 + upstream changes 2.2 -> true conflict: write one _upstream copy and warn
    def _render_v2_both(mats, stds, sha):
        bundle = orig_render(mats, stds, sha)
        bundle[rel_11] = upstream_11_v2
        bundle[rel_22] = upstream_22_v2
        return bundle

    monkeypatch.setattr(init_mod, "_render_project_workflow_bundle", _render_v2_both)
    init_mod.update_project_materials(
        target=target, allow_dirty=True, refresh_workflow=True
    )
    err = capsys.readouterr().err
    assert f"Locally modified workflow file skipped: {rel_22}" in err
    assert (
        f"take upstream: mv docs/workflow/_upstream/prompts/2.2_material_topology_brief.md {rel_22}"
    ) in err
    assert "keep your version: merge what you want, then delete the _upstream copy" in err
    assert p22.read_text(encoding="utf-8") == tailored_22
    assert up_22.is_file() and up_22.read_bytes() == upstream_22_v2
    assert len([p for p in (target / "docs" / "workflow" / "_upstream").rglob("*") if p.is_file()]) == 1

    st_conflict = subprocess.run(
        [sys.executable, "scripts/status.py"], cwd=target, capture_output=True, text=True, check=False
    )
    assert "1 upstream prompt update pending review" in st_conflict.stdout
    assert (
        f"take upstream: mv docs/workflow/_upstream/prompts/2.2_material_topology_brief.md {rel_22}"
    ) in st_conflict.stdout
    assert "keep your version: merge what you want, then delete the _upstream copy" in st_conflict.stdout

    # L1/M2: Refreshing again WITHOUT deleting the copy keeps warning, does not re-skip, and reports pending count
    init_mod.update_project_materials(
        target=target, allow_dirty=True, refresh_workflow=True
    )
    err = capsys.readouterr().err
    assert "Locally modified workflow file skipped" not in err
    assert "0 updated, 0 conflict(s) skipped, 1 pending review in docs/workflow/_upstream/." in err
    assert up_22.is_file() and up_22.read_bytes() == upstream_22_v2
    st_still_pending = subprocess.run(
        [sys.executable, "scripts/status.py"], cwd=target, capture_output=True, text=True, check=False
    )
    assert "1 upstream prompt update pending review" in st_still_pending.stdout

    # L1/M2: Merge upstream into local (keeping tailoring) and delete _upstream copy -> silent refresh, no pending suffix
    merged_22 = tailored_22 + "\n# merged upstream v2 update for 2.2\n"
    p22.write_text(merged_22, encoding="utf-8")
    up_22.unlink()
    init_mod._remove_stale_upstream_copy(target, rel_22)
    if (target / "docs" / "workflow" / "_upstream").exists():
        import shutil as _shutil
        _shutil.rmtree(target / "docs" / "workflow" / "_upstream")
    init_mod.update_project_materials(
        target=target, allow_dirty=True, refresh_workflow=True
    )
    err = capsys.readouterr().err
    assert "Locally modified workflow file skipped" not in err
    assert "0 updated, 0 conflict(s) skipped." in err
    assert "pending review in docs/workflow/_upstream/" not in err
    assert p22.read_text(encoding="utf-8") == merged_22
    assert not (target / "docs" / "workflow" / "_upstream").exists()
    st_merged = subprocess.run(
        [sys.executable, "scripts/status.py"], cwd=target, capture_output=True, text=True, check=False
    )
    assert "upstream prompt update" not in st_merged.stdout

    # L1: A second upstream change (v3) triggers exactly one new _upstream copy
    upstream_22_v3 = upstream_22_v2 + b"\n# upstream v3 update for 2.2\n"

    def _render_v3(mats, stds, sha):
        bundle = orig_render(mats, stds, sha)
        bundle[rel_11] = upstream_11_v2
        bundle[rel_22] = upstream_22_v3
        return bundle

    monkeypatch.setattr(init_mod, "_render_project_workflow_bundle", _render_v3)
    init_mod.update_project_materials(
        target=target, allow_dirty=True, refresh_workflow=True
    )
    err = capsys.readouterr().err
    assert f"Locally modified workflow file skipped: {rel_22}" in err
    assert p22.read_text(encoding="utf-8") == merged_22
    assert up_22.is_file() and up_22.read_bytes() == upstream_22_v3
    assert len([p for p in (target / "docs" / "workflow" / "_upstream").rglob("*") if p.is_file()]) == 1
    st_v3 = subprocess.run(
        [sys.executable, "scripts/status.py"], cwd=target, capture_output=True, text=True, check=False
    )
    assert "1 upstream prompt update pending review" in st_v3.stdout

    # 4. M1: User takes upstream by moving _upstream copy over local -> status clears immediately before any refresh
    up_22.replace(p22)
    st_after_mv = subprocess.run(
        [sys.executable, "scripts/status.py"], cwd=target, capture_output=True, text=True, check=False
    )
    assert "upstream prompt update" not in st_after_mv.stdout

    init_mod.update_project_materials(
        target=target, allow_dirty=True, refresh_workflow=True
    )
    err = capsys.readouterr().err
    assert "0 updated, 0 conflict(s) skipped." in err
    assert "pending review in docs/workflow/_upstream/" not in err
    assert not [p for p in (target / "docs" / "workflow" / "_upstream").rglob("*") if p.is_file()]
    lock_resolved = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    rec_22 = next(e for e in lock_resolved["scaffold_files"] if e["target_path"] == rel_22)
    assert rec_22["sha256"] == hashlib.sha256(upstream_22_v3).hexdigest()

    st_resolved = subprocess.run(
        [sys.executable, "scripts/status.py"], cwd=target, capture_output=True, text=True, check=False
    )
    assert "upstream prompt update" not in st_resolved.stdout

    # Re-tailoring after resolution against unchanged upstream v3 is silent again
    p22.write_bytes(upstream_22_v3 + b"\n# second local tweak\n")
    init_mod.update_project_materials(
        target=target, allow_dirty=True, refresh_workflow=True
    )
    err = capsys.readouterr().err
    assert "Locally modified workflow file skipped" not in err
    assert "pending review in docs/workflow/_upstream/" not in err
    assert not [p for p in (target / "docs" / "workflow" / "_upstream").rglob("*") if p.is_file()]


def test_refresh_workflow_force_only_replaces_conflicts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """L2: --force with --refresh-workflow overwrites only conflicted files and preserves keep_local tailoring."""
    import scripts.init_project as init_mod

    target = tmp_path / "l2_force_scope"
    init_mod.bootstrap_project(
        target=target,
        project_name="L2_Force_Scope",
        material_ids=["vac_vacodur_49"],
        standard_ids=[],
        allow_dirty=True,
    )

    rel_12 = "docs/workflow/prompts/1.2_compliance_matrix.md"
    rel_22 = "docs/workflow/prompts/2.2_material_topology_brief.md"
    p12 = target / rel_12
    p22 = target / rel_22

    tailored_12 = p12.read_text(encoding="utf-8") + "\n# keep local 1.2\n"
    tailored_22 = p22.read_text(encoding="utf-8") + "\n# conflict local 2.2\n"
    p12.write_text(tailored_12, encoding="utf-8")
    p22.write_text(tailored_22, encoding="utf-8")

    orig_render = init_mod._render_project_workflow_bundle
    upstream_22_v2 = p22.read_bytes().replace(b"\n# conflict local 2.2\n", b"\n# upstream v2 2.2\n")

    def _render_conflict_22(mats, stds, sha):
        bundle = orig_render(mats, stds, sha)
        bundle[rel_22] = upstream_22_v2
        return bundle

    monkeypatch.setattr(init_mod, "_render_project_workflow_bundle", _render_conflict_22)
    capsys.readouterr()

    # Dry-run shows Overwrite (--force) only for conflicted 2.2, not keep_local 1.2
    init_mod.update_project_materials(
        target=target, allow_dirty=True, refresh_workflow=True, force_refresh=True, dry_run=True
    )
    dry_out = capsys.readouterr().out
    assert f"Overwrite (--force): {rel_22}" in dry_out
    assert f"Overwrite (--force): {rel_12}" not in dry_out
    assert "1 locally tailored (upstream unchanged)" in dry_out

    # Real --force run replaces only 2.2; 1.2 tailoring survives
    init_mod.update_project_materials(
        target=target, allow_dirty=True, refresh_workflow=True, force_refresh=True
    )
    capsys.readouterr()
    assert p22.read_bytes() == upstream_22_v2
    assert p12.read_text(encoding="utf-8") == tailored_12
    assert not (target / "docs" / "workflow" / "_upstream").exists()
    lock_after = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    rec_22 = next(e for e in lock_after["scaffold_files"] if e["target_path"] == rel_22)
    assert rec_22["sha256"] == hashlib.sha256(upstream_22_v2).hexdigest()

    # Full reset remains possible by deleting the local file and refreshing without --force
    p12.unlink()
    init_mod.update_project_materials(
        target=target, allow_dirty=True, refresh_workflow=True
    )
    capsys.readouterr()
    assert p12.is_file() and "# keep local 1.2" not in p12.read_text(encoding="utf-8")


def test_bootstrap_renders_readme_license_hygiene_and_scaffold_commit_sha(tmp_path: Path) -> None:
    """Group D: Bootstrapped project gets README banner, test_repo_hygiene, optional MIT LICENSE, and scaffold_commit_sha."""
    target = tmp_path / "hygiene_proj"
    res = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--project-name",
            "Hygiene_Test_PMSM",
            "--materials",
            "vac_vacodur_49",
            "--license",
            "MIT",
            "--license-holder",
            "Synthetic Holder",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    readme = (target / "README.md").read_text(encoding="utf-8")
    assert "Hygiene_Test_PMSM" in readme
    assert "HOLD_OPEN_ISSUES" in readme
    assert "Third-party documents and data" in readme
    assert "<PROJECT_NAME>" not in readme and "<UPSTREAM_SHA>" not in readme
    lic = (target / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in lic and "Synthetic Holder" in lic
    assert "Hygiene_Test_PMSM" not in lic
    assert (target / "tests" / "test_repo_hygiene.py").is_file()

    lock_before = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    assert lock_before["scaffold_commit_sha"] == lock_before["upstream_commit_sha"]

    # Simulate an older scaffold commit and ensure --update-materials preserves scaffold_commit_sha
    lock_before["scaffold_commit_sha"] = "0000000oldsha"
    (target / "library_lock.json").write_text(json.dumps(lock_before, indent=2) + "\n", encoding="utf-8")
    res_up = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(target),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_up.returncode == 0, res_up.stderr
    lock_after = json.loads((target / "library_lock.json").read_text(encoding="utf-8"))
    assert lock_after["scaffold_commit_sha"] == "0000000oldsha"


def test_t5_mit_license_holder_resolution_and_validation(tmp_path: Path) -> None:
    """T5: --license MIT prefers --license-holder, then git user.name, then project name; rejects bad flag combos."""
    import os

    # 1. Explicit --license-holder overrides git user.name
    t_explicit = tmp_path / "lic_explicit"
    res_exp = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(t_explicit),
            "--project-name",
            "Motor_Proj_A",
            "--license",
            "MIT",
            "--license-holder",
            "Ada Lovelace",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_exp.returncode == 0, res_exp.stderr
    lic_exp = (t_explicit / "LICENSE").read_text(encoding="utf-8")
    assert "Ada Lovelace" in lic_exp
    assert "Motor_Proj_A" not in lic_exp

    # 2. Without --license-holder, CLI reads git config user.name from repo/global config
    expected_git_name = subprocess.run(
        ["git", "config", "--get", "user.name"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    t_git = tmp_path / "lic_git_name"
    res_git = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(t_git),
            "--project-name",
            "Motor_Proj_B",
            "--license",
            "MIT",
            "--allow-dirty",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_git.returncode == 0, res_git.stderr
    lic_git = (t_git / "LICENSE").read_text(encoding="utf-8")
    if expected_git_name:
        assert expected_git_name in lic_git
        assert "Motor_Proj_B" not in lic_git
    else:
        assert "Motor_Proj_B" in lic_git

    # 3. Deterministic isolated checks of _resolve_license_holder (global config & empty fallback)
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    from scripts import init_project as init_mod

    gitconfig = tmp_path / "gitconfig_custom"
    gitconfig.write_text("[user]\n\tname = Grace Hopper\n", encoding="utf-8")
    isolated_dir = tmp_path / "no_git_repo"
    isolated_dir.mkdir()
    old_global = os.environ.get("GIT_CONFIG_GLOBAL")
    old_nosys = os.environ.get("GIT_CONFIG_NOSYSTEM")
    try:
        os.environ["GIT_CONFIG_GLOBAL"] = str(gitconfig)
        os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
        assert init_mod._resolve_license_holder(None, "Motor_Proj_C", cwd=isolated_dir) == "Grace Hopper"
        assert init_mod._resolve_license_holder("  Explicit Name  ", "Motor_Proj_C", cwd=isolated_dir) == "Explicit Name"

        os.environ["GIT_CONFIG_GLOBAL"] = "/dev/null"
        assert init_mod._resolve_license_holder(None, "Motor_Proj_C", cwd=isolated_dir) == "Motor_Proj_C"
    finally:
        if old_global is None:
            os.environ.pop("GIT_CONFIG_GLOBAL", None)
        else:
            os.environ["GIT_CONFIG_GLOBAL"] = old_global
        if old_nosys is None:
            os.environ.pop("GIT_CONFIG_NOSYSTEM", None)
        else:
            os.environ["GIT_CONFIG_NOSYSTEM"] = old_nosys

    # 4. --license-holder without --license MIT or with --update-materials fails
    res_no_mit = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(tmp_path / "bad_no_mit"),
            "--project-name",
            "Bad",
            "--license-holder",
            "Someone",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_no_mit.returncode != 0
    assert "--license MIT" in res_no_mit.stderr

    res_upd = subprocess.run(
        [
            sys.executable,
            str(INIT_SCRIPT),
            "--target",
            str(t_git),
            "--update-materials",
            "--materials",
            "vac_vacodur_49",
            "--license-holder",
            "Someone",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_upd.returncode != 0
    assert "--update-materials" in res_upd.stderr

