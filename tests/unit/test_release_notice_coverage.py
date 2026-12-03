import importlib.metadata
import shutil
from pathlib import Path
from runpy import run_path

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "verify_release_notice_coverage.py"
read_notice_references = run_path(str(_SCRIPT))["read_notice_references"]
count_unknown_additional_notice_placeholders = run_path(str(_SCRIPT))[
    "count_unknown_additional_notice_placeholders"
]
notice_document_errors = run_path(str(_SCRIPT))["notice_document_errors"]
pdfium_notice_source_errors = run_path(str(_SCRIPT))["pdfium_notice_source_errors"]
python_notice_source_errors = run_path(str(_SCRIPT))["python_notice_source_errors"]
npm_notice_source_errors = run_path(str(_SCRIPT))["npm_notice_source_errors"]
audio_dependency_notice_source_errors = run_path(str(_SCRIPT))[
    "audio_dependency_notice_source_errors"
]
cargo_notice_source_errors = run_path(str(_SCRIPT))["cargo_notice_source_errors"]
project_license_inventory_errors = run_path(str(_SCRIPT))["project_license_inventory_errors"]
inventory_metadata_errors = run_path(str(_SCRIPT))["inventory_metadata_errors"]
inventory_set_mismatches = run_path(str(_SCRIPT))["inventory_set_mismatches"]


def project_fixture(root: Path, *, cargo_license: str = "MIT") -> Path:
    (root / "apps/desktop/src-tauri").mkdir(parents=True)
    (root / "docs/releases").mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        '[project]\nname="xaa-engine"\nversion="0.1.1"\nlicense="MIT"\n',
        encoding="utf-8",
    )
    (root / "apps/desktop/src-tauri/Cargo.toml").write_text(
        f'[package]\nname="xaa-desktop"\nversion="0.1.1"\nlicense="{cargo_license}"\n',
        encoding="utf-8",
    )
    (root / "package.json").write_text(
        '{"name":"xaa-workspace","version":"0.1.1","license":"MIT"}',
        encoding="utf-8",
    )
    (root / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (root / "docs/releases/dependency-inventory.md").write_text(
        "| Python | xaa-engine | 0.1.1 | MIT (project metadata) | — |\n"
        "| npm | xaa-workspace | 0.1.1 | MIT | — |\n"
        "| Rust/Cargo | xaa-desktop | 0.1.1 | MIT | — |\n",
        encoding="utf-8",
    )
    return root


def test_project_license_inventory_matches_first_party_metadata(workspace_tmp_path: Path):
    root = project_fixture(workspace_tmp_path / "project-license")

    assert project_license_inventory_errors(root) == []


def test_project_license_inventory_reports_manifest_inventory_mismatch(workspace_tmp_path: Path):
    root = project_fixture(
        workspace_tmp_path / "project-license-mismatch", cargo_license="Apache-2.0"
    )

    assert project_license_inventory_errors(root) == [
        "Rust/Cargo: xaa-desktop@0.1.1 declares Apache-2.0, but inventory records MIT."
    ]


def test_inventory_metadata_rejects_unknown_license_expression(workspace_tmp_path: Path):
    inventory = workspace_tmp_path / "dependency-inventory.md"
    inventory.write_text(
        "| Python | conditional-package | 1.2.3 | UNKNOWN | https://pypi.org/project/conditional-package/ |\n",
        encoding="utf-8",
    )

    assert inventory_metadata_errors(inventory) == [
        "Python: conditional-package@1.2.3 has no declared license expression (line 1)."
    ]


def test_inventory_metadata_rejects_missing_source_reference(workspace_tmp_path: Path):
    inventory = workspace_tmp_path / "dependency-inventory.md"
    inventory.write_text("| Python | conditional-package | 1.2.3 | MIT | — |\n", encoding="utf-8")

    assert inventory_metadata_errors(inventory) == [
        "Python: conditional-package@1.2.3 has no source reference (line 1)."
    ]


def test_inventory_set_mismatches_reports_missing_and_stale_rows():
    expected = {("current-package", "1.0"), ("another-package", "2.0")}
    inventory = {
        "Python": {("current-package", "1.0"), ("removed-package", "0.9")},
        "npm": set(),
        "Rust/Cargo": set(),
    }

    missing, stale = inventory_set_mismatches("Python", expected, inventory)

    assert missing == {("another-package", "2.0")}
    assert stale == {("removed-package", "0.9")}


def test_notice_coverage_reads_only_explicit_package_attributions(workspace_tmp_path: Path):
    notice = workspace_tmp_path / "notices.md"
    notice.write_text(
        """License text mentions a decoy@9.9 package that is not attributed here.

**Packages:** `python-lib@1.2.3`, `@scope/npm-lib@2.3.4`, `rust_lib@3.4.5`

## Conditional source archive
**Verified source files:**
- `setuptools@84.2.1` — `setuptools-84.2.1/LICENSE` (archive SHA-256 `abc`)
""",
        encoding="utf-8",
    )

    result = read_notice_references(notice)

    common = {("python-lib", "1.2.3"), ("@scope/npm-lib", "2.3.4"), ("setuptools", "84.2.1")}
    assert result["Python"] == common | {("rust-lib", "3.4.5")}
    assert result["npm"] == common | {("rust_lib", "3.4.5")}
    assert result["Rust/Cargo"] == common | {("rust-lib", "3.4.5")}


def test_notice_coverage_keeps_alternate_license_notes_out_of_version(workspace_tmp_path: Path):
    notice = workspace_tmp_path / "alternate-notices.md"
    notice.write_text(
        "**Packages:** `multi-license@4.5.6` (Apache-2.0 alternative; MIT text follows)\n",
        encoding="utf-8",
    )

    result = read_notice_references(notice)

    assert result["Python"] == {("multi-license", "4.5.6")}


def test_notice_coverage_detects_only_scanner_unknown_placeholders(workspace_tmp_path: Path):
    notice = workspace_tmp_path / "notices.md"
    notice.write_text(
        """An unrelated license contains UNKNOWN text.

```text
Additional notice:
UNKNOWN
```

```text
Additional notice:
Apache-2.0
```
""",
        encoding="utf-8",
    )

    assert count_unknown_additional_notice_placeholders(notice) == 1


def test_notice_document_rejects_duplicate_sections_and_replacement_characters(
    workspace_tmp_path: Path,
):
    notice = workspace_tmp_path / "notices.md"
    notice.write_text(
        "## Dependency licenses\n\nMIT text\n\n## Dependency licenses\n\n�\n",
        encoding="utf-8",
    )

    assert notice_document_errors(notice) == [
        "Third-party notices repeat top-level section '## Dependency licenses'.",
        "Third-party notices contain 1 Unicode replacement character(s); restore the source text.",
    ]


def test_notice_document_ignores_heading_like_text_inside_license_blocks(
    workspace_tmp_path: Path,
):
    notice = workspace_tmp_path / "notices-with-license-heading.md"
    notice.write_text(
        "## SoundFile\n\n```text\n## The MIT License\n\nlicense words\n```\n",
        encoding="utf-8",
    )

    assert notice_document_errors(notice) == []


def test_pdfium_notice_text_matches_locked_wheel_sources():
    root = _SCRIPT.parents[1]

    assert pdfium_notice_source_errors(root) == []


def test_selected_python_notice_text_matches_locked_wheel_sources():
    root = _SCRIPT.parents[1]

    assert python_notice_source_errors(root) == []


def test_python_notice_source_check_rejects_changed_pillow_license_text(
    workspace_tmp_path: Path, monkeypatch
):
    root = workspace_tmp_path / "pillow-notice"
    notice_path = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    notice_path.parent.mkdir(parents=True)
    source_notice = (_SCRIPT.parents[1] / "docs/releases/THIRD_PARTY_NOTICES.md").read_text(
        encoding="utf-8"
    )
    notice_path.write_text(
        source_notice.replace(
            "The Python Imaging Library (PIL) is", "The altered Python Imaging Library (PIL) is", 1
        ),
        encoding="utf-8",
    )
    monkeypatch.setitem(
        python_notice_source_errors.__globals__,
        "expected_python_inventory",
        lambda _root: {
            (name.casefold(), importlib.metadata.version(name))
            for name in (
                "pyinstaller",
                "pyinstaller-hooks-contrib",
                "Pillow",
                "playwright",
                "agent-client-protocol",
                "PyYAML",
                "croniter",
                "python-dateutil",
                "uritemplate",
                "tzdata",
                "packaging",
            )
        },
    )

    errors = python_notice_source_errors(root)

    assert errors == [
        "Third-party notice must reproduce Pillow LICENSE exactly once; found 0 matching text block(s)."
    ]


def test_npm_notice_text_matches_locked_runtime_package_sources():
    root = _SCRIPT.parents[1]

    assert npm_notice_source_errors(root) == []


def test_audio_dependency_notice_text_matches_locked_wheel_sources():
    root = _SCRIPT.parents[1]

    assert audio_dependency_notice_source_errors(root) == []


def test_cargo_notice_text_matches_captured_source_snapshots():
    root = _SCRIPT.parents[1]

    assert cargo_notice_source_errors(root) == []


def test_cargo_notice_source_check_rejects_changed_notice_text(workspace_tmp_path: Path):
    source_root = _SCRIPT.parents[1]
    root = workspace_tmp_path / "cargo-notice"
    shutil.copytree(
        source_root / "docs/releases/evidence/cargo-license-sources",
        root / "docs/releases/evidence/cargo-license-sources",
    )
    (root / "docs/releases").mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        source_root / "docs/releases/THIRD_PARTY_NOTICES.md",
        root / "docs/releases/THIRD_PARTY_NOTICES.md",
    )
    (root / "apps/desktop/src-tauri").mkdir(parents=True)
    shutil.copy2(
        source_root / "apps/desktop/src-tauri/Cargo.lock",
        root / "apps/desktop/src-tauri/Cargo.lock",
    )
    notice = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    text = notice.read_text(encoding="utf-8")
    start = text.index("### 232.")
    end = text.index("### 233.", start)
    section = text[start:end]
    original = '1.1. "Contributor"'
    assert section.count(original) == 1
    edited = section.replace(original, '1.1. "Changed contributor"', 1)
    notice.write_text(text[:start] + edited + text[end:], encoding="utf-8")

    errors = cargo_notice_source_errors(root)

    assert len(errors) == 1
    assert "selectors-0.38.0-MPL-2.0.txt" in errors[0]


def test_npm_notice_source_check_rejects_changed_license_text(
    workspace_tmp_path: Path, monkeypatch
):
    root = workspace_tmp_path / "npm-notice"
    sources = {
        "@tauri-apps/api": {
            "LICENSE.spdx": "Tauri SPDX metadata\n",
            "LICENSE-APACHE-2.0": "Tauri Apache text\n",
            "LICENSE-MIT": "Tauri MIT text\n",
        },
        "@tauri-apps/plugin-dialog": {"LICENSE.spdx": "Dialog SPDX metadata\n"},
        "react": {"LICENSE": "React MIT text\n"},
        "react-dom": {"LICENSE": "React MIT text\n"},
        "scheduler": {"LICENSE": "React MIT text\n"},
    }
    versions = {
        "@tauri-apps/api": "2.12.4",
        "@tauri-apps/plugin-dialog": "2.8.4",
        "react": "19.3.1",
        "react-dom": "19.3.1",
        "scheduler": "0.28.0",
    }
    locked = {(name, version) for name, version in versions.items()}
    monkeypatch.setitem(npm_notice_source_errors.__globals__, "expected_npm", lambda _root: locked)
    for package, files in sources.items():
        package_root = root / "node_modules" / Path(*package.split("/"))
        package_root.mkdir(parents=True, exist_ok=True)
        for filename, content in files.items():
            (package_root / filename).write_text(content, encoding="utf-8")

    def block(text: str) -> str:
        return f"```text\n{text.rstrip()}\n```"

    notice = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    notice.parent.mkdir(parents=True, exist_ok=True)
    notice.write_text(
        "\n\n".join(
            (
                "### Tauri API\n\n**Packages:** `@tauri-apps/api@2.12.4`\n\n"
                + block(sources["@tauri-apps/api"]["LICENSE.spdx"]),
                "### Tauri dialog\n\n**Packages:** `@tauri-apps/plugin-dialog@2.8.4`\n\n"
                + block(sources["@tauri-apps/plugin-dialog"]["LICENSE.spdx"]),
                "### Shared Tauri texts\n\n**Packages:** `@tauri-apps/api@2.12.4`, "
                "`@tauri-apps/plugin-dialog@2.8.4`\n\n"
                + block(sources["@tauri-apps/api"]["LICENSE-APACHE-2.0"])
                + "\n\n"
                + block(sources["@tauri-apps/api"]["LICENSE-MIT"]),
                "### React\n\n**Packages:** `react@19.3.1`, `react-dom@19.3.1`, "
                "`scheduler@0.28.0`\n\n" + block(sources["react"]["LICENSE"]),
            )
        ),
        encoding="utf-8",
    )

    assert npm_notice_source_errors(root) == []

    notice.write_text(
        notice.read_text(encoding="utf-8").replace("React MIT text", "Edited"), encoding="utf-8"
    )
    errors = npm_notice_source_errors(root)
    assert len(errors) == 3
    assert all("LICENSE exactly once" in error and "found 0" in error for error in errors)


def test_audio_dependency_notice_source_check_rejects_changed_license_text(
    workspace_tmp_path: Path, monkeypatch
):
    root = workspace_tmp_path / "audio-notice"
    notice = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    notice.parent.mkdir(parents=True, exist_ok=True)
    source_notice = _SCRIPT.parents[1] / "docs/releases/THIRD_PARTY_NOTICES.md"
    content = source_notice.read_text(encoding="utf-8")
    marker = "Copyright (c) 2005-2025, NumPy Developers."
    assert content.count(marker) == 1
    notice.write_text(content.replace(marker, "Edited NumPy license"), encoding="utf-8")
    locked = {("soundfile", "0.14.0"), ("numpy", "2.5.5")}
    monkeypatch.setitem(
        audio_dependency_notice_source_errors.__globals__,
        "expected_python_inventory",
        lambda _root: locked,
    )

    errors = audio_dependency_notice_source_errors(root)

    assert len(errors) == 1
    assert "numpy@2.5.5" in errors[0]
    assert "found 0 matching text block(s)" in errors[0]


def test_audio_dependency_notice_source_check_rejects_changed_component_attributions(
    workspace_tmp_path: Path, monkeypatch
):
    root = workspace_tmp_path / "audio-component-notice"
    notice = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    notice.parent.mkdir(parents=True, exist_ok=True)
    source_notice = _SCRIPT.parents[1] / "docs/releases/THIRD_PARTY_NOTICES.md"
    content = source_notice.read_text(encoding="utf-8")
    marker = "Copyright: 1994-2013, Free Software Foundation, Inc"
    assert content.count(marker) == 1
    notice.write_text(content.replace(marker, "Edited decoder attribution"), encoding="utf-8")
    locked = {("soundfile", "0.14.0"), ("numpy", "2.5.5")}
    monkeypatch.setitem(
        audio_dependency_notice_source_errors.__globals__,
        "expected_python_inventory",
        lambda _root: locked,
    )

    errors = audio_dependency_notice_source_errors(root)

    assert len(errors) == 1
    assert "soundfile@0.14.0" in errors[0]
    assert "licensing/license_notes.md exactly once" in errors[0]
    assert "found 0 matching text block(s)" in errors[0]
