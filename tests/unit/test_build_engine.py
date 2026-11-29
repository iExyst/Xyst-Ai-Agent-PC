from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from xaa.runtime import frozen_archive

spec = spec_from_file_location(
    "xaa_build_engine", Path(__file__).parents[2] / "scripts" / "build_engine.py"
)
assert spec is not None and spec.loader is not None
build_engine: Any = module_from_spec(spec)
spec.loader.exec_module(build_engine)


def test_frozen_engine_copies_metadata_for_locked_runtime_distributions() -> None:
    arguments = build_engine.metadata_copy_arguments(
        "# generated lock export\n"
        "requests[security]>=2.0\n"
        'future-package>=1; python_version < "0"\n'
        "uvicorn[standard]==0.38.0\n"
    )

    assert arguments == [
        "--copy-metadata",
        "requests",
        "--copy-metadata",
        "uvicorn",
        "--copy-metadata",
        "xaa-engine",
    ]


def test_frozen_engine_metadata_export_rejects_invalid_requirement_lines() -> None:
    with pytest.raises(ValueError):
        build_engine.metadata_copy_arguments("not a valid requirement !!!\n")


class _Archive:
    def __init__(self, entries: dict[str, bytes], python_modules: set[str] | None = None) -> None:
        self.toc = dict.fromkeys(entries)
        self.entries = entries
        self.python_modules: set[str] = set() if python_modules is None else python_modules

    def extract(self, name: str) -> bytes:
        return self.entries[name]

    def open_embedded_archive(self, name: str) -> SimpleNamespace:
        assert name == "PYZ.pyz"
        return SimpleNamespace(toc=self.python_modules)


class _ReaderFactory:
    def __init__(self, archive: _Archive) -> None:
        self.archive = archive

    def __call__(self, _path: str) -> _Archive:
        return self.archive


def _use_archive(monkeypatch: pytest.MonkeyPatch, archive: _Archive) -> None:
    readers = SimpleNamespace(CArchiveReader=_ReaderFactory(archive))

    def _import_module(_name: str) -> Any:
        return readers

    monkeypatch.setattr(frozen_archive.importlib, "import_module", _import_module)


def _locked_audio_license_resources() -> dict[str, bytes]:
    specifications = {
        "_soundfile_data/COPYING": (
            "soundfile",
            "0.14.0",
            "_soundfile_data/COPYING",
        ),
        "soundfile-0.14.0.dist-info/LICENSE": (
            "soundfile",
            "0.14.0",
            "soundfile-0.14.0.dist-info/LICENSE",
        ),
    }
    result: dict[str, bytes] = {}
    for archive_path, (package_name, expected_version, source_path) in specifications.items():
        distribution = build_engine.importlib.metadata.distribution(package_name)
        assert distribution.version == expected_version
        matches = [
            item
            for item in distribution.files or []
            if item.as_posix().lower() == source_path.lower()
        ]
        assert len(matches) == 1
        result[archive_path] = Path(str(distribution.locate_file(str(matches[0])))).read_bytes()
    numpy = build_engine.importlib.metadata.distribution("numpy")
    assert numpy.version == "2.5.5"
    numpy_licenses = [
        item for item in numpy.files or [] if ".dist-info/licenses/" in item.as_posix()
    ]
    for item in numpy_licenses:
        archive_path = item.as_posix().lower()
        result[archive_path] = Path(str(numpy.locate_file(str(item)))).read_bytes()
    return result


def _audio_archive_entries() -> dict[str, bytes]:
    return {
        "_soundfile_data/libsndfile_x64.dll": b"decoder",
        **_locked_audio_license_resources(),
    }


def test_frozen_runtime_size_verifier_sums_uncompressed_archive_members(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _use_archive(monkeypatch, _Archive({"first": b"abc", "second": b"defg"}))

    expanded_bytes = frozen_archive.verify_frozen_runtime_size(tmp_path / "engine.exe")

    assert expanded_bytes == 7


def test_frozen_runtime_size_verifier_fails_above_shared_appcontainer_limit(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(frozen_archive, "MAX_SHIM_RUNTIME_BYTES", 3)
    _use_archive(monkeypatch, _Archive({"runtime": b"four"}))

    with pytest.raises(RuntimeError, match="Windows AppContainer runtime limit"):
        frozen_archive.verify_frozen_runtime_size(tmp_path / "engine.exe")


def test_frozen_audio_resources_require_dynamic_soundfile_module(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    resources = {
        "_soundfile_data\\libsndfile_x64.dll": b"decoder",
        "_soundfile_data\\COPYING": b"decoder license",
        "soundfile-0.14.0.dist-info\\LICENSE": b"soundfile license",
        "numpy-2.5.5.dist-info\\licenses\\LICENSE.txt": b"numpy license",
    }
    _use_archive(monkeypatch, _Archive(resources))

    with pytest.raises(RuntimeError, match="dynamically imported _soundfile binding"):
        build_engine.verify_audio_decoder_resources(tmp_path / "engine.exe")


def test_frozen_audio_resources_reject_numpy_runtime_modules(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    resources = {
        "_soundfile_data/libsndfile_x64.dll": b"decoder",
        "_soundfile_data/COPYING": b"decoder license",
        "soundfile-0.14.0.dist-info/LICENSE": b"soundfile license",
        "numpy-2.5.5.dist-info/licenses/LICENSE.txt": b"numpy license",
    }
    _use_archive(monkeypatch, _Archive(resources, {"_soundfile", "numpy.core.multiarray"}))

    with pytest.raises(RuntimeError, match="unexpectedly bundles NumPy runtime modules"):
        build_engine.verify_audio_decoder_resources(tmp_path / "engine.exe")


def test_frozen_audio_resources_reject_openblas_binaries(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    resources = {
        "_soundfile_data/libsndfile_x64.dll": b"decoder",
        "_soundfile_data/COPYING": b"decoder license",
        "soundfile-0.14.0.dist-info/LICENSE": b"soundfile license",
        "numpy-2.5.5.dist-info/licenses/LICENSE.txt": b"numpy license",
        "numpy.libs/libopenblas.dll": b"runtime",
    }
    _use_archive(monkeypatch, _Archive(resources, {"_soundfile"}))

    with pytest.raises(RuntimeError, match="unexpectedly bundles OpenBLAS binaries"):
        build_engine.verify_audio_decoder_resources(tmp_path / "engine.exe")


def test_frozen_audio_resources_allow_decoder_and_numpy_license_only(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    binding = tmp_path / "_soundfile.pyd"
    binding.write_bytes(b"soundfile binding")
    monkeypatch.setattr(
        build_engine.importlib.util,
        "find_spec",
        lambda _name: SimpleNamespace(origin=str(binding)),
    )
    resources = _audio_archive_entries()
    _use_archive(monkeypatch, _Archive(resources, {"_soundfile"}))

    fingerprints = build_engine.verify_audio_decoder_resources(tmp_path / "engine.exe")

    numpy_license_paths = {
        item.as_posix().lower()
        for item in build_engine.importlib.metadata.distribution("numpy").files or []
        if ".dist-info/licenses/" in item.as_posix()
    }
    assert (
        set(fingerprints)
        == {
            "_soundfile",
            "_soundfile_data/libsndfile_x64.dll",
            "_soundfile_data/copying",
            "soundfile-0.14.0.dist-info/license",
        }
        | numpy_license_paths
    )


def test_frozen_audio_resources_reject_changed_locked_license_copy(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    binding = tmp_path / "_soundfile.pyd"
    binding.write_bytes(b"soundfile binding")
    monkeypatch.setattr(
        build_engine.importlib.util,
        "find_spec",
        lambda _name: SimpleNamespace(origin=str(binding)),
    )
    resources = _audio_archive_entries()
    resources["_soundfile_data/COPYING"] += b" modified"
    _use_archive(monkeypatch, _Archive(resources, {"_soundfile"}))

    with pytest.raises(RuntimeError, match="differs from its locked source"):
        build_engine.verify_audio_decoder_resources(tmp_path / "engine.exe")


def test_frozen_audio_resources_require_every_numpy_license_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    binding = tmp_path / "_soundfile.pyd"
    binding.write_bytes(b"soundfile binding")
    monkeypatch.setattr(
        build_engine.importlib.util,
        "find_spec",
        lambda _name: SimpleNamespace(origin=str(binding)),
    )
    resources = _audio_archive_entries()
    removed = next(path for path in resources if "numpy-2.5.5.dist-info/licenses/" in path)
    resources.pop(removed)
    _use_archive(monkeypatch, _Archive(resources, {"_soundfile"}))

    with pytest.raises(
        RuntimeError, match="Frozen NumPy license files differ from the locked wheel"
    ):
        build_engine.verify_audio_decoder_resources(tmp_path / "engine.exe")


def test_frozen_audio_resources_reject_changed_numpy_component_license(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    binding = tmp_path / "_soundfile.pyd"
    binding.write_bytes(b"soundfile binding")
    monkeypatch.setattr(
        build_engine.importlib.util,
        "find_spec",
        lambda _name: SimpleNamespace(origin=str(binding)),
    )
    resources = _audio_archive_entries()
    component = next(
        path
        for path in resources
        if "numpy-2.5.5.dist-info/licenses/numpy/_core/src/highway/license" in path
    )
    resources[component] += b" modified"
    _use_archive(monkeypatch, _Archive(resources, {"_soundfile"}))

    with pytest.raises(
        RuntimeError, match="Frozen NumPy license resource differs from its locked source"
    ):
        build_engine.verify_audio_decoder_resources(tmp_path / "engine.exe")
