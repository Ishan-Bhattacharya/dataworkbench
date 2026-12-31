"""Check the file that lists the licences of the libraries in the app."""

import json
from pathlib import Path

import pytest

from scripts import third_party
from scripts.third_party import Library


def folder(path: Path, **files: str) -> Path:
    """Create a package folder that holds these files."""
    path.mkdir()
    for name, text in files.items():
        _ = (path / name).write_text(text, encoding="utf-8")
    return path


def test_python_libraries_come_from_the_packed_modules() -> None:
    """The list follows what is really in the package."""
    packed = "[('scipy.stats', 'a', 'PYMODULE'), ('numpy\\\\core.pyd', 'b', 'DATA')]"
    libraries = third_party.python_libraries(packed)
    assert [library.name for library in libraries] == ["numpy", "scipy"]
    assert "Redistribution and use" in libraries[1].text


def test_interface_libraries_are_read_from_their_folders(tmp_path: Path) -> None:
    """Every licence file of a package is kept."""
    package = folder(tmp_path / "chart", LICENSE="Chart terms", NOTICE="Chart notice")
    entry = {"name": "chart", "versions": ["2.0"], "paths": [str(package)]}
    listing = json.dumps({"MIT": [entry | {"license": "MIT"}]})
    (library,) = third_party.interface_libraries(listing)
    assert (library.name, library.version) == ("chart", "2.0")
    assert library.text == "Chart terms\n\nChart notice"


def shell_listing(root: Path) -> str:
    """Describe an app that ships one library and builds with another."""
    packages = [
        {
            "id": name,
            "name": name,
            "version": "1.0",
            "license": "MIT",
            "authors": ["Ada"],
            "repository": f"https://example.com/{name}",
            "manifest_path": str(folder(root / name) / "Cargo.toml"),
        }
        for name in ("app", "shipped", "tool")
    ]
    needs: list[object] = [
        {"pkg": "shipped", "dep_kinds": [{"kind": None}]},
        {"pkg": "tool", "dep_kinds": [{"kind": "build"}]},
    ]
    nodes: list[object] = [
        {"id": "app", "deps": needs},
        {"id": "shipped", "deps": []},
        {"id": "tool", "deps": []},
    ]
    return json.dumps({
        "packages": packages,
        "workspace_members": ["app"],
        "resolve": {"nodes": nodes},
    })


def test_shell_libraries_leave_out_the_app_and_build_tools(tmp_path: Path) -> None:
    """Only crates inside the app are listed."""
    (library,) = third_party.shell_libraries(shell_listing(tmp_path))
    assert library.name == "shipped"
    assert library.source == "https://example.com/shipped"


def test_a_library_without_a_licence_file_gets_the_standard_text() -> None:
    """Every licence that the package names is included."""
    text = third_party.standard_text("Apache-2.0/MIT", "Ada")
    assert text.startswith("Copyright holders: Ada")
    assert "Apache License" in text
    assert "Permission is hereby granted" in text


def test_the_licence_of_the_mac_libraries_has_a_text() -> None:
    """The Mac libraries offer three licences and bring no licence file."""
    text = third_party.standard_text("Zlib OR Apache-2.0 OR MIT", "Mads Marquart")
    assert "This software is provided 'as-is'" in text


def test_a_licence_without_any_text_stops_the_build() -> None:
    """No library is shipped with its terms missing."""
    with pytest.raises(LookupError, match=r"Secret-1\.0"):
        _ = third_party.standard_text("Secret-1.0", "Ada")


def test_the_report_lists_every_library_and_prints_a_shared_text_once() -> None:
    """The file starts with a sorted list."""
    libraries = [
        Library(name="b", version="1", licence="MIT", source="https://b", text="Same"),
        Library(name="a", version="2", licence="MIT", source="", text="Same"),
    ]
    report = third_party.report(libraries)
    assert report.index("a 2 (MIT)") < report.index("b 1 (MIT) https://b")
    assert report.count("Same") == 1


def test_libraries_inside_python_and_rust_are_listed() -> None:
    """Libraries that no tool reports are not forgotten."""
    names = {library.name for library in third_party.built_in_libraries()}
    assert {"Python", "OpenSSL", "PyInstaller", "Rust standard library"} <= names
