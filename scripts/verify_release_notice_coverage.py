"""Check release dependency inventory and scoped third-party notice references."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import re
import shutil
import subprocess
import sys
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any, NotRequired, TypedDict, cast

TARGET = "x86_64-pc-windows-msvc"
PYTHON_PROJECTS = {"xaa-engine"}
RUST_PROJECTS = {"xaa-desktop"}


class NpmPackage(TypedDict):
    version: NotRequired[str]
    dependencies: NotRequired[dict[str, NpmPackage]]


class NpmTree(TypedDict):
    dependencies: NotRequired[dict[str, NpmPackage]]


class CargoPackage(TypedDict):
    id: str
    name: str
    version: str
    source: NotRequired[str | None]


class CargoNode(TypedDict):
    id: str


class CargoResolve(TypedDict):
    nodes: NotRequired[list[CargoNode]]


class CargoMetadata(TypedDict):
    packages: list[CargoPackage]
    resolve: NotRequired[CargoResolve | None]


def python_key(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def npm_key(name: str) -> str:
    return name


def cargo_key(name: str) -> str:
    return name.replace("_", "-").lower()


KEYS = {"Python": python_key, "npm": npm_key, "Rust/Cargo": cargo_key}


def read_inventory(path: Path) -> dict[str, set[tuple[str, str]]]:
    result: dict[str, set[tuple[str, str]]] = {ecosystem: set() for ecosystem in KEYS}
    row = re.compile(r"^\| (Python|npm|Rust/Cargo) \| (.+?) \| ([^|]+) \|")
    for line in path.read_text(encoding="utf-8").splitlines():
        match = row.match(line)
        if match:
            ecosystem, name, version = match.groups()
            result[ecosystem].add((KEYS[ecosystem](name.strip()), version.strip()))
    return result


def inventory_metadata_errors(path: Path) -> list[str]:
    """Reject package rows without a declared license expression or source."""
    row = re.compile(r"^\| (Python|npm|Rust/Cargo) \| (.+?) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|")
    errors: list[str] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        match = row.match(line)
        if match is None:
            continue
        ecosystem, name, version, license_expression, source = match.groups()
        package = f"{ecosystem}: {name.strip()}@{version.strip()}"
        license_value = license_expression.strip()
        if not license_value or license_value.casefold() in {"unknown", "noassertion"}:
            errors.append(f"{package} has no declared license expression (line {line_number}).")
        if not source.strip() or source.strip() in {"—", "-"}:
            errors.append(f"{package} has no source reference (line {line_number}).")
    return errors


def project_license_inventory_errors(root: Path) -> list[str]:
    """Ensure the release table agrees with each first-party package manifest."""
    python_project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    rust_project = tomllib.loads(
        (root / "apps/desktop/src-tauri/Cargo.toml").read_text(encoding="utf-8")
    )["package"]
    npm_project = json.loads((root / "package.json").read_text(encoding="utf-8"))

    declared = [
        (
            "Python",
            str(python_project["name"]),
            str(python_project["version"]),
            _license_expression(python_project["license"], "pyproject.toml"),
        ),
        (
            "Rust/Cargo",
            str(rust_project["name"]),
            str(rust_project["version"]),
            _license_expression(rust_project["license"], "Cargo.toml"),
        ),
        (
            "npm",
            str(npm_project["name"]),
            str(npm_project["version"]),
            _license_expression(npm_project["license"], "package.json"),
        ),
    ]
    rows: dict[tuple[str, str, str], str] = {}
    pattern = re.compile(r"^\| (Python|npm|Rust/Cargo) \| (.+?) \| ([^|]+) \| ([^|]+) \|")
    inventory = (root / "docs/releases/dependency-inventory.md").read_text(encoding="utf-8")
    for line in inventory.splitlines():
        match = pattern.match(line)
        if match:
            ecosystem, name, version, license_expression = match.groups()
            rows[(ecosystem, name.strip(), version.strip())] = license_expression.strip()

    errors: list[str] = []
    license_lines = (root / "LICENSE").read_text(encoding="utf-8").lstrip().splitlines()
    license_heading = license_lines[0].strip() if license_lines else ""
    if license_heading != "MIT License":
        errors.append("Root LICENSE does not identify the configured MIT project license.")
    for ecosystem, name, version, expected_license in declared:
        key = (ecosystem, name, version)
        recorded = rows.get(key)
        if recorded is None:
            errors.append(
                f"{ecosystem}: first-party package {name}@{version} is missing from inventory."
            )
        elif recorded.split(maxsplit=1)[0] != expected_license:
            errors.append(
                f"{ecosystem}: {name}@{version} declares {expected_license}, "
                f"but inventory records {recorded}."
            )
    return errors


def _license_expression(value: object, source: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, dict):
        text_value = cast(dict[str, object], value).get("text")
        if isinstance(text_value, str) and text_value.strip():
            return text_value.strip()
    raise RuntimeError(f"First-party license metadata is missing or unsupported in {source}.")


def read_notice_references(path: Path) -> dict[str, set[tuple[str, str]]]:
    """Read package/version pairs from explicit package or verified-source lists."""
    result: dict[str, set[tuple[str, str]]] = {ecosystem: set() for ecosystem in KEYS}
    package_line = re.compile(r"^\*\*Packages:\*\*\s*(.*)$")
    reference = re.compile(r"(?<![\w./-])([@\w./+-]+?)(?:@|==)([0-9][\w.+!-]*)")
    source_section = False
    for line in path.read_text(encoding="utf-8").splitlines():
        package_attribution = package_line.match(line)
        if package_attribution is not None:
            source_section = False
            values = reference.findall(package_attribution.group(1))
        elif line.startswith(("**Packages and source files:**", "**Verified source files:**")):
            source_section = True
            continue
        elif line.startswith(("**", "##")):
            source_section = False
            values = []
        elif source_section:
            source = re.match(r"^\s*-\s+`([^`]+)`", line)
            if source is not None:
                values = reference.findall(source.group(1))
            else:
                source_section = not line.strip()
                values = []
        else:
            values = []
        for name, version in values:
            for ecosystem, normalize in KEYS.items():
                result[ecosystem].add((normalize(name), version))
    return result


def count_unknown_additional_notice_placeholders(path: Path) -> int:
    """Count scanner placeholders that are not verbatim third-party notices."""
    text = path.read_text(encoding="utf-8")
    return len(re.findall(r"(?m)^Additional notice:\r?\nUNKNOWN\r?$", text))


def notice_document_errors(path: Path) -> list[str]:
    """Reject duplicate top-level notice sections and corrupted replacement characters."""
    text = path.read_text(encoding="utf-8")
    markdown_text = re.sub(r"(?ms)^```[^\n]*\n.*?^```[ \t]*$", "", text)
    headings = re.findall(r"(?m)^## .+$", markdown_text)
    duplicate_headings = sorted(
        heading for heading, count in Counter(headings).items() if count > 1
    )
    errors = [
        f"Third-party notices repeat top-level section {heading!r}."
        for heading in duplicate_headings
    ]
    replacement_count = text.count("\ufffd")
    if replacement_count:
        errors.append(
            "Third-party notices contain "
            f"{replacement_count} Unicode replacement character(s); restore the source text."
        )
    return errors


def pdfium_notice_source_errors(root: Path) -> list[str]:
    """Compare each bundled PDFium license text with the locked installed wheel."""
    try:
        distribution = importlib.metadata.distribution("pypdfium2")
    except importlib.metadata.PackageNotFoundError:
        return ["The locked pypdfium2 distribution is unavailable for notice verification."]

    expected_inventory = expected_python_inventory(root)
    version = distribution.version
    if (python_key("pypdfium2"), version) not in expected_inventory:
        return [f"Installed pypdfium2@{version} does not match the Python lockfile."]

    license_files: dict[str, Path] = {}
    for package_path in distribution.files or []:
        package_path_text = package_path.as_posix()
        if ".dist-info/licenses/" in package_path_text:
            relative = package_path_text.split(".dist-info/licenses/", maxsplit=1)[-1]
            license_files[relative] = Path(str(distribution.locate_file(str(package_path))))
    if not license_files:
        return ["The locked pypdfium2 wheel contains no discoverable license files."]

    notice_path = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    text = notice_path.read_text(encoding="utf-8")
    heading = f"## PDFium binary license texts included by pypdfium2 {version}"
    if text.count(heading) != 1:
        return [f"Third-party notices must contain exactly one {heading!r} section."]
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    section = text[start : end if end >= 0 else len(text)]

    entry_pattern = re.compile(
        r"(?m)^### `[^`]+` \(`pypdfium2-[^`]+\.dist-info/licenses/([^`]+)`\)\n"
    )
    entries = list(entry_pattern.finditer(section))
    documented_paths = [match.group(1) for match in entries]
    errors: list[str] = []
    if len(documented_paths) != len(set(documented_paths)):
        errors.append("The PDFium notice section repeats one or more source license paths.")
    missing = sorted(set(license_files) - set(documented_paths))
    stale = sorted(set(documented_paths) - set(license_files))
    if missing:
        errors.append("PDFium notice files missing from the wheel: " + ", ".join(missing))
    if stale:
        errors.append("PDFium notice files absent from the wheel: " + ", ".join(stale))

    for index, match in enumerate(entries):
        relative = match.group(1)
        source_path = license_files.get(relative)
        if source_path is None or not source_path.is_file():
            continue
        section_end = entries[index + 1].start() if index + 1 < len(entries) else len(section)
        body = section[match.end() : section_end]
        code_block = re.search(r"```text\n(.*?)\n```", body, re.DOTALL)
        if code_block is None:
            errors.append(f"PDFium notice {relative} has no fenced text block.")
            continue
        raw = source_path.read_bytes()
        try:
            source_text = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                source_text = raw.decode("cp1252")
            except UnicodeDecodeError:
                source_text = raw.decode("latin-1")
        source_text = "\n".join(
            line.rstrip(" \t")
            for line in source_text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
        ).rstrip("\n")
        notice_text = "\n".join(
            line.rstrip(" \t") for line in code_block.group(1).replace("\r\n", "\n").splitlines()
        ).rstrip("\n")
        if notice_text != source_text:
            errors.append(f"PDFium notice text does not match locked wheel file {relative}.")
    return errors


def normalize_license_text(value: str) -> str:
    """Normalize license text for the whitespace used by Markdown fences."""
    lines = [
        line.rstrip(" \t") for line in value.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    ]
    while lines and not lines[0]:
        lines.pop(0)
    if lines:
        lines[0] = lines[0].lstrip(" \t")
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def cargo_notice_source_errors(root: Path) -> list[str]:
    """Verify captured upstream license texts for Windows crates missing archive copies."""
    evidence_root = root / "docs/releases/evidence/cargo-license-sources"
    manifest_path = evidence_root / "manifest.json"
    notice_path = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    lock_path = root / "apps/desktop/src-tauri/Cargo.lock"
    try:
        manifest = cast(dict[str, Any], json.loads(manifest_path.read_text(encoding="utf-8")))
        lock = tomllib.loads(lock_path.read_text(encoding="utf-8"))
        notice = notice_path.read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError, tomllib.TOMLDecodeError) as exc:
        return [f"Cargo license evidence could not be read: {exc}."]

    raw_packages = manifest.get("packages")
    if not isinstance(raw_packages, list):
        return ["Cargo license evidence manifest has no package list."]
    packages = cast(list[Any], raw_packages)
    expected = {
        "alloc-stdlib",
        "selectors",
        "tauri-plugin",
        "webview2-com",
        "webview2-com-macros",
        "webview2-com-sys",
    }
    by_name: dict[tuple[str, str], dict[str, Any]] = {}
    for item in packages:
        if not isinstance(item, dict):
            continue
        package = cast(dict[str, Any], item)
        by_name[(str(package.get("name")), str(package.get("version")))] = package
    errors: list[str] = []
    if len(by_name) != len(packages):
        errors.append("Cargo license evidence manifest contains duplicate package/version entries.")
    found = {name for name, _version in by_name}
    if found != expected:
        errors.append(
            "Cargo license evidence must cover exactly the six documented archive omissions."
        )
    lock_packages: dict[tuple[str, str], dict[str, Any]] = {
        (str(item.get("name")), str(item.get("version"))): item
        for item in cast(list[dict[str, Any]], lock.get("package", []))
    }
    section_pattern = re.compile(r"(?ms)^### ([^\n]+)\n(.*?)(?=^### |\Z)")
    sections = list(section_pattern.finditer(notice))
    for (name, version), item in sorted(by_name.items()):
        package_id = f"{name}@{version}"
        locked = lock_packages.get((name, version))
        if locked is None or locked.get("checksum") != item.get("cargo_lock_sha256"):
            errors.append(
                f"Cargo license evidence checksum does not match Cargo.lock for {package_id}."
            )
        if item.get("archive_license_files") != []:
            errors.append(
                f"Cargo license evidence no longer records an archive omission for {package_id}."
            )
        refs = [
            section
            for section in sections
            if f"`{package_id}`" in section.group(2).split("```", 1)[0]
        ]
        source_files = cast(list[Any], item.get("license_texts", []))
        if not refs:
            errors.append(f"Third-party notices do not attribute {package_id}.")
            continue
        if not source_files:
            errors.append(f"Cargo license evidence has no source texts for {package_id}.")
            continue
        for source_value in source_files:
            if not isinstance(source_value, dict):
                errors.append(
                    f"Cargo license evidence has an invalid source entry for {package_id}."
                )
                continue
            source = cast(dict[str, Any], source_value)
            relative = source.get("path")
            if not isinstance(relative, str):
                errors.append(
                    f"Cargo license evidence has an invalid source path for {package_id}."
                )
                continue
            source_path = evidence_root / relative
            if not source_path.resolve().is_relative_to(evidence_root.resolve()):
                errors.append(f"Cargo license evidence path escapes its directory: {relative}.")
                continue
            try:
                raw = source_path.read_bytes()
                text_value = raw.decode("utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                errors.append(f"Cargo license source {relative} is unavailable: {exc}.")
                continue
            if hashlib.sha256(raw).hexdigest() != source.get("sha256"):
                errors.append(f"Cargo license source hash does not match its manifest: {relative}.")
                continue
            normalized_source = normalize_license_text(text_value)
            matched = False
            for section in refs:
                body = section.group(2)
                for block in re.findall(r"```text\n(.*?)\n```", body, re.DOTALL):
                    if normalize_license_text(block) == normalized_source:
                        matched = True
                        break
                if matched:
                    break
            if not matched:
                errors.append(
                    f"Third-party notices do not reproduce {relative} under {package_id}'s attribution."
                )
    return errors


def python_notice_source_errors(root: Path) -> list[str]:
    """Compare selected Python runtime/build license blocks with locked distributions."""
    notice_path = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    notice = notice_path.read_text(encoding="utf-8")
    locked = expected_python_inventory(root)
    errors: list[str] = []
    targets = (
        ("pyinstaller", "COPYING.txt"),
        ("pyinstaller-hooks-contrib", "LICENSE"),
        ("Pillow", "LICENSE"),
        ("playwright", "LICENSE"),
        ("agent-client-protocol", "LICENSE"),
        ("PyYAML", "LICENSE"),
        ("croniter", "LICENSE"),
        ("python-dateutil", "LICENSE"),
        ("uritemplate", "LICENSE"),
        ("tzdata", "LICENSE"),
        ("tzdata", "LICENSE_APACHE"),
        ("packaging", "LICENSE"),
        ("packaging", "LICENSE.APACHE"),
        ("packaging", "LICENSE.BSD"),
    )
    for package_name, license_filename in targets:
        try:
            distribution = importlib.metadata.distribution(package_name)
        except importlib.metadata.PackageNotFoundError:
            errors.append(
                f"The locked {package_name} distribution is unavailable for notice verification."
            )
            continue
        version = distribution.version
        if (python_key(package_name), version) not in locked:
            errors.append(f"Installed {package_name}@{version} does not match the Python lockfile.")
            continue
        package_reference = f"{package_name}@{version}"
        attribution = re.search(
            rf"(?m)^\*\*Packages:\*\*[^\n]*`{re.escape(package_reference)}`[^\n]*$",
            notice,
        )
        if attribution is None:
            errors.append(f"Third-party notices do not attribute {package_reference}.")
            continue
        section_start = notice.rfind("\n### ", 0, attribution.start()) + 1
        section_ends = [
            end
            for end in (
                notice.find("\n### ", attribution.end()),
                notice.find("\n## ", attribution.end()),
            )
            if end >= 0
        ]
        section = notice[section_start : min(section_ends) if section_ends else len(notice)]
        source_files = [
            path
            for path in distribution.files or []
            if path.name == license_filename and ".dist-info/licenses/" in path.as_posix()
        ]
        if len(source_files) != 1:
            errors.append(
                f"Expected one locked {package_name} license source {license_filename}; "
                f"found {len(source_files)}."
            )
            continue
        source = Path(str(distribution.locate_file(str(source_files[0]))))
        if not source.is_file():
            errors.append(f"Locked {package_name} license source {license_filename} is missing.")
            continue
        raw = source.read_bytes()
        try:
            source_text = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                source_text = raw.decode("cp1252")
            except UnicodeDecodeError:
                source_text = raw.decode("latin-1")
        expected_text = normalize_license_text(source_text)
        code_blocks = re.findall(r"```text\n(.*?)\n```", section, re.DOTALL)
        matching_blocks = sum(
            normalize_license_text(block) == expected_text for block in code_blocks
        )
        if matching_blocks != 1:
            errors.append(
                f"Third-party notice must reproduce {package_name} {license_filename} exactly once; "
                f"found {matching_blocks} matching text block(s)."
            )
    return errors


def npm_notice_source_errors(root: Path) -> list[str]:
    """Compare shipped npm runtime notice blocks with locked installed package files."""
    packages = expected_npm(root)
    notice_path = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    notice = notice_path.read_text(encoding="utf-8")
    references = (
        ("@tauri-apps/api", "2.12.4", "@tauri-apps/api", "LICENSE.spdx"),
        ("@tauri-apps/api", "2.12.4", "@tauri-apps/api", "LICENSE-APACHE-2.0"),
        ("@tauri-apps/api", "2.12.4", "@tauri-apps/api", "LICENSE-MIT"),
        ("@tauri-apps/plugin-dialog", "2.8.4", "@tauri-apps/plugin-dialog", "LICENSE.spdx"),
        ("@tauri-apps/plugin-dialog", "2.8.4", "@tauri-apps/api", "LICENSE-APACHE-2.0"),
        ("@tauri-apps/plugin-dialog", "2.8.4", "@tauri-apps/api", "LICENSE-MIT"),
        ("react", "19.3.1", "react", "LICENSE"),
        ("react-dom", "19.3.1", "react-dom", "LICENSE"),
        ("scheduler", "0.28.0", "scheduler", "LICENSE"),
    )
    package_sections: dict[tuple[str, str], list[str]] = {}
    package_pattern = re.compile(r"(?m)^\*\*Packages:\*\*\s*(.*)$")
    for attribution in package_pattern.finditer(notice):
        section_start = notice.rfind("\n### ", 0, attribution.start()) + 1
        section_ends = [
            end
            for end in (
                notice.find("\n### ", attribution.end()),
                notice.find("\n## ", attribution.end()),
            )
            if end >= 0
        ]
        section_end = min(section_ends) if section_ends else len(notice)
        section = notice[section_start:section_end]
        for name, version in re.findall(
            r"(?<![\w./-])([@\w./+-]+?)(?:@|==)([0-9][\w.+!-]*)", attribution.group(1)
        ):
            package_sections.setdefault((name, version), []).append(section)

    errors: list[str] = []
    for notice_package, version, source_package, filename in references:
        source_version = version
        if source_package != notice_package:
            source_version = next(
                (resolved for name, resolved in packages if name == npm_key(source_package)), ""
            )
        if (npm_key(notice_package), version) not in packages:
            errors.append(f"Locked npm runtime package {notice_package}@{version} is unavailable.")
            continue
        if not source_version or (npm_key(source_package), source_version) not in packages:
            errors.append(
                f"Locked npm license source package {source_package}@{source_version or '<missing>'} is unavailable."
            )
            continue
        source_path = root / "node_modules" / Path(*source_package.split("/")) / filename
        if not source_path.is_file():
            errors.append(
                f"Locked npm license source is missing: {source_package}@{source_version}/{filename}."
            )
            continue
        sections = package_sections.get((npm_key(notice_package), version), [])
        if not sections:
            errors.append(f"Third-party notices do not attribute {notice_package}@{version}.")
            continue
        expected_text = normalize_license_text(source_path.read_text(encoding="utf-8"))
        matching_blocks = sum(
            normalize_license_text(block) == expected_text
            for section in sections
            for block in re.findall(r"```text\n(.*?)\n```", section, re.DOTALL)
        )
        if matching_blocks != 1:
            errors.append(
                f"Third-party notices must reproduce {source_package}@{source_version}/{filename} "
                f"exactly once for {notice_package}@{version}; found {matching_blocks} matching block(s)."
            )
    return errors


def audio_dependency_notice_source_errors(root: Path) -> list[str]:
    """Compare bundled audio license and component-attribution text with locked wheel files."""
    locked = expected_python_inventory(root)
    notice_path = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    notice = notice_path.read_text(encoding="utf-8")
    heading = "### Python locked runtime — SoundFile and NumPy"
    if notice.count(heading) != 1:
        return [f"Third-party notices must contain exactly one {heading!r} section."]
    start = notice.index(heading)
    section_end = notice.find("\n### ", start + len(heading))
    section = notice[start : section_end if section_end >= 0 else len(notice)]

    package_refs = read_notice_references(notice_path)["Python"]
    errors: list[str] = []
    code_blocks = re.findall(r"```text\n(.*?)\n```", section, re.DOTALL)
    normalized_blocks = [normalize_license_text(block) for block in code_blocks]

    targets: list[tuple[str, str, str]] = [
        ("soundfile", "0.14.0", "soundfile-0.14.0.dist-info/LICENSE"),
        ("soundfile", "0.14.0", "_soundfile_data/COPYING"),
        ("soundfile", "0.14.0", "licensing/license_notes.md"),
    ]
    try:
        numpy = importlib.metadata.distribution("numpy")
    except importlib.metadata.PackageNotFoundError:
        numpy = None
    if numpy is None:
        errors.append("Locked audio license source numpy@2.5.5 is unavailable.")
    elif numpy.version != "2.5.5":
        errors.append(f"Installed numpy@{numpy.version} does not match locked version 2.5.5.")
    else:
        numpy_license_files = [
            path for path in numpy.files or [] if ".dist-info/licenses/" in path.as_posix()
        ]
        if not numpy_license_files:
            errors.append("The locked NumPy wheel contains no license files.")
        targets.extend(("numpy", "2.5.5", path.as_posix()) for path in numpy_license_files)

    for package_name, expected_version, source_relative in targets:
        package = python_key(package_name)
        if (package, expected_version) not in locked:
            errors.append(
                f"Installed audio license source {package_name}@{expected_version} "
                "does not match the Python lockfile."
            )
            continue
        if (package, expected_version) not in package_refs:
            errors.append(
                f"Third-party notices do not attribute {package_name}@{expected_version}."
            )
            continue
        if f"{package_name}@{expected_version}:{source_relative}" not in section:
            errors.append(
                f"Third-party notices do not list the source file "
                f"{package_name}@{expected_version}:{source_relative}."
            )
            continue
        try:
            distribution = importlib.metadata.distribution(package_name)
        except importlib.metadata.PackageNotFoundError:
            errors.append(
                f"Locked audio license source {package_name}@{expected_version} is unavailable."
            )
            continue
        if distribution.version != expected_version:
            errors.append(
                f"Installed {package_name}@{distribution.version} does not match locked "
                f"version {expected_version}."
            )
            continue
        source_files = [
            path
            for path in distribution.files or []
            if path.as_posix().lower() == source_relative.lower()
        ]
        if len(source_files) != 1:
            errors.append(
                f"Expected one locked {package_name} audio license source ending in "
                f"{source_relative}; found {len(source_files)}."
            )
            continue
        source_path = Path(str(distribution.locate_file(str(source_files[0]))))
        if not source_path.is_file():
            errors.append(f"Locked audio license source is missing: {source_path.name}.")
            continue
        raw = source_path.read_bytes()
        try:
            source_text = raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                source_text = raw.decode("cp1252")
            except UnicodeDecodeError:
                source_text = raw.decode("latin-1")
        expected_text = normalize_license_text(source_text)
        matching_blocks = sum(block == expected_text for block in normalized_blocks)
        if matching_blocks != 1:
            errors.append(
                f"Third-party notices must reproduce {package_name}@{expected_version}/"
                f"{source_relative} exactly once; found {matching_blocks} matching text block(s)."
            )
    return errors


def run_json(command: list[str], *, cwd: Path) -> Any:
    executable = shutil.which(command[0])
    if executable is None:
        raise RuntimeError(f"Required command not found: {command[0]}")
    command = [executable, *command[1:]]
    completed = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        check=False,
        shell=executable.lower().endswith((".cmd", ".bat")),
    )
    if completed.returncode:
        stderr = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"Command failed ({completed.returncode}): {' '.join(command)}\n{stderr}"
        )
    try:
        return json.loads(completed.stdout.decode("utf-8"))
    except json.JSONDecodeError as error:
        raise RuntimeError(f"Command returned invalid JSON: {' '.join(command)}") from error


def expected_python(root: Path) -> set[tuple[str, str]]:
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    return {
        (python_key(package["name"]), str(package["version"]))
        for package in lock.get("package", [])
        if python_key(package["name"]) not in PYTHON_PROJECTS
    }


def expected_python_inventory(root: Path) -> set[tuple[str, str]]:
    """Return every locked Python package, including the first-party engine."""
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    return {
        (python_key(package["name"]), str(package["version"]))
        for package in lock.get("package", [])
    }


def expected_npm(root: Path) -> set[tuple[str, str]]:
    tree = cast(NpmTree, run_json(["npm", "ls", "--omit=dev", "--all", "--json"], cwd=root))
    packages: set[tuple[str, str]] = set()

    def visit(dependencies: dict[str, NpmPackage]) -> None:
        for name, data in dependencies.items():
            version = data.get("version")
            if not version:
                raise RuntimeError(f"npm dependency has no resolved version: {name}")
            packages.add((npm_key(name), version))
            visit(data.get("dependencies", {}))

    visit(tree.get("dependencies", {}))
    return packages


def expected_npm_inventory(root: Path) -> set[tuple[str, str]]:
    """Return the complete npm dependency tree installed for this build host."""
    tree = cast(NpmTree, run_json(["npm", "ls", "--all", "--json"], cwd=root))
    packages: set[tuple[str, str]] = set()

    def visit(dependencies: dict[str, NpmPackage]) -> None:
        for name, data in dependencies.items():
            version = data.get("version")
            if not version:
                # npm ls reports platform-incompatible optional packages without versions.
                continue
            packages.add((npm_key(name), version))
            visit(data.get("dependencies", {}))

    visit(tree.get("dependencies", {}))
    project = json.loads((root / "package.json").read_text(encoding="utf-8"))
    packages.add((npm_key(project["name"]), str(project["version"])))
    return packages


def expected_cargo(root: Path) -> set[tuple[str, str]]:
    metadata = cast(
        CargoMetadata,
        run_json(
            [
                "cargo",
                "metadata",
                "--format-version",
                "1",
                "--locked",
                "--filter-platform",
                TARGET,
            ],
            cwd=root / "apps" / "desktop" / "src-tauri",
        ),
    )
    packages_by_id = {package["id"]: package for package in metadata["packages"]}
    active_ids = {
        package_id
        for node in (metadata.get("resolve") or {}).get("nodes", [])
        for package_id in [node["id"]]
    }
    return {
        (cargo_key(package["name"]), str(package["version"]))
        for package_id in active_ids
        if (package := packages_by_id[package_id]).get("source")
        and cargo_key(package["name"]) not in RUST_PROJECTS
    }


def expected_cargo_inventory(root: Path) -> set[tuple[str, str]]:
    """Return all pinned Cargo packages, including non-Windows target entries."""
    lock = tomllib.loads(
        (root / "apps" / "desktop" / "src-tauri" / "Cargo.lock").read_text(encoding="utf-8")
    )
    return {
        (cargo_key(package["name"]), str(package["version"])) for package in lock.get("package", [])
    }


def missing_inventory_rows(
    ecosystem: str,
    expected: set[tuple[str, str]],
    inventory: dict[str, set[tuple[str, str]]],
) -> set[tuple[str, str]]:
    return expected - inventory[ecosystem]


def inventory_set_mismatches(
    ecosystem: str,
    expected: set[tuple[str, str]],
    inventory: dict[str, set[tuple[str, str]]],
) -> tuple[set[tuple[str, str]], set[tuple[str, str]]]:
    """Return missing and stale rows against the complete build inventory."""
    return expected - inventory[ecosystem], inventory[ecosystem] - expected


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.root.resolve()
    inventory = read_inventory(root / "docs/releases/dependency-inventory.md")
    notice_path = root / "docs/releases/THIRD_PARTY_NOTICES.md"
    notices = read_notice_references(notice_path)
    expected = {
        "Python": expected_python(root),
        "npm": expected_npm(root),
        "Rust/Cargo": expected_cargo(root),
    }
    expected_inventory = {
        "Python": expected_python_inventory(root),
        "npm": expected_npm_inventory(root),
        "Rust/Cargo": expected_cargo_inventory(root),
    }

    errors: list[str] = []
    errors.extend(inventory_metadata_errors(root / "docs/releases/dependency-inventory.md"))
    errors.extend(project_license_inventory_errors(root))
    errors.extend(notice_document_errors(notice_path))
    errors.extend(pdfium_notice_source_errors(root))
    errors.extend(python_notice_source_errors(root))
    errors.extend(npm_notice_source_errors(root))
    errors.extend(audio_dependency_notice_source_errors(root))
    errors.extend(cargo_notice_source_errors(root))
    for ecosystem, packages in expected_inventory.items():
        missing_rows, stale_rows = inventory_set_mismatches(ecosystem, packages, inventory)
        if missing_rows:
            errors.append(
                f"{ecosystem}: {len(missing_rows)} build package(s) missing from inventory: "
                + ", ".join(f"{name}@{version}" for name, version in sorted(missing_rows))
            )
        if stale_rows:
            errors.append(
                f"{ecosystem}: {len(stale_rows)} stale or non-target package row(s) in inventory: "
                + ", ".join(f"{name}@{version}" for name, version in sorted(stale_rows))
            )
    unknown_notice_placeholders = count_unknown_additional_notice_placeholders(notice_path)
    if unknown_notice_placeholders:
        errors.append(
            f"Third-party notices contain {unknown_notice_placeholders} scanner-generated "
            "`Additional notice: UNKNOWN` placeholder(s); replace them with verified source text."
        )
    for ecosystem, packages in expected.items():
        missing_rows = missing_inventory_rows(ecosystem, packages, inventory)
        missing_notices = packages - notices[ecosystem]
        if missing_rows:
            errors.append(
                f"{ecosystem}: {len(missing_rows)} scoped lock package(s) missing from inventory: "
                + ", ".join(f"{name}@{version}" for name, version in sorted(missing_rows))
            )
        if missing_notices:
            errors.append(
                f"{ecosystem}: {len(missing_notices)} scoped package(s) missing a notice reference: "
                + ", ".join(f"{name}@{version}" for name, version in sorted(missing_notices))
            )

    if errors:
        print("Release notice coverage check failed:", file=sys.stderr)
        print("\n".join(f"- {error}" for error in errors), file=sys.stderr)
        return 1
    print(
        "Release notice coverage references all scoped locked packages: "
        + ", ".join(f"{ecosystem}={len(packages)}" for ecosystem, packages in expected.items())
    )
    print(
        "This check compares captured Cargo, PDFium, selected Python runtime/build, npm runtime, and audio license and component-attribution text with locked package sources; it does not verify other license texts or legal completeness."
    )
    print(
        "Release inventory exactly matches its resolution sources: "
        + ", ".join(
            f"{ecosystem}={len(packages)}" for ecosystem, packages in expected_inventory.items()
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
