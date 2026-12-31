"""Write the licences of every library in the app to one file."""

import re
import sys
import tomllib
from collections import defaultdict
from collections.abc import Iterable, Iterator
from importlib.metadata import Distribution, distribution, packages_distributions
from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter

ROOT = Path(__file__).parent.parent
BUILD = ROOT / "target" / "third_party"
REPORT = ROOT / "target" / "THIRD-PARTY-LICENCES.txt"
TEXTS = Path(__file__).parent / "licence_texts"
FILE_NAME = re.compile(r"(un)?licen[cs]e|copying|copyright|notice", re.IGNORECASE)
CODE = {".js", ".json", ".py", ".rs", ".ts"}
TOP_LEVEL = re.compile(r"\('([^'./\\]+)")
WORDS = {"AND", "OR", "WITH"}
RULE = "=" * 78
INTRODUCTION = """DataWorkbench AI includes the libraries below.
Each one keeps its own licence.
The address after a library is where its source code is available."""


class Library(BaseModel):
    """A library inside the app and the terms it comes with."""

    name: str
    version: str = ""
    licence: str
    source: str = ""
    text: str = Field(min_length=1)

    def title(self) -> str:
        """Describe the library in one line."""
        named = f"{self.name} {self.version}".strip()
        return f"{named} ({self.licence}) {self.source}".strip()


class InterfacePackage(BaseModel):
    """A package as `pnpm licenses list` describes it."""

    name: str
    versions: list[str]
    paths: list[Path]
    license: str
    author: str = ""
    homepage: str = ""


class Crate(BaseModel):
    """A package as `cargo metadata` describes it."""

    id: str
    name: str
    version: str
    license: str | None = None
    authors: list[str]
    repository: str | None = None
    manifest_path: Path


class Need(BaseModel):
    """Why one crate needs another; no kind means the app contains it."""

    kind: str | None


class Dependency(BaseModel):
    """A crate that another one needs."""

    pkg: str
    dep_kinds: list[Need]


class Node(BaseModel):
    """A crate and what it needs."""

    id: str
    deps: list[Dependency]


class Resolve(BaseModel):
    """The crates chosen for this system."""

    nodes: list[Node]


class CargoMetadata(BaseModel):
    """The part of `cargo metadata` that this script reads."""

    packages: list[Crate]
    workspace_members: list[str]
    resolve: Resolve


class BuiltIn(BaseModel):
    """A library compiled into Python or Rust, which no tool lists."""

    name: str
    licence: str
    source: str
    holders: str


class BuiltInList(BaseModel):
    """The contents of `built_in.toml`."""

    library: list[BuiltIn] = Field(min_length=1)


def standard_text(licence: str, holders: str) -> str:
    """Return the standard text of every licence that an expression names."""
    names = [name for name in re.findall(r"[\w.-]+", licence) if name not in WORDS]
    files = [TEXTS / f"{name}.txt" for name in names]
    if not files or not all(file.is_file() for file in files):
        message = f"No text is known for the licence {licence!r} of {holders!r}."
        raise LookupError(message)
    texts = [file.read_text(encoding="utf-8").strip() for file in files]
    return "\n\n".join([f"Copyright holders: {holders}", *texts])


def joined(files: Iterable[Path]) -> str:
    """Join the text of licence files, leaving out code."""
    readable = sorted(file for file in files if file.suffix not in CODE)
    texts = [file.read_text(encoding="utf-8", errors="replace") for file in readable]
    return "\n\n".join(text.strip() for text in texts)


def licence_files(folder: Path) -> Iterator[Path]:
    """Yield the licence files at the top of a package or in a licence folder."""
    for entry in folder.iterdir():
        if FILE_NAME.match(entry.name):
            yield from (file for file in [entry, *entry.rglob("*")] if file.is_file())


def python_text(package: Distribution) -> str:
    """Return the licence files that a Python package installed."""
    inside = [file for file in package.files or [] if ".dist-info" in file.parts[0]]
    return joined(
        Path(str(file.locate()))
        for file in inside
        if FILE_NAME.match(file.name) or "licenses" in file.parts
    )


def python_library(name: str) -> Library:
    """Describe an installed Python package."""
    package = distribution(name)
    details = package.metadata
    licence = details.get("License-Expression") or "see its text"
    text = python_text(package) or standard_text(licence, name)
    source = f"https://pypi.org/project/{name}/{package.version}"
    return Library(
        name=name, version=package.version, licence=licence, source=source, text=text
    )


def python_libraries(packed: str) -> list[Library]:
    """Describe the packages behind the modules that PyInstaller packed."""
    owners = packages_distributions()
    modules = set(TOP_LEVEL.findall(packed))
    names = {owner for module in modules for owner in owners.get(module, [])}
    return [python_library(name) for name in sorted(names)]


def interface_library(package: InterfacePackage) -> Library:
    """Describe a package of the interface."""
    files = {file for path in package.paths for file in licence_files(path)}
    holders = package.author or f"the {package.name} contributors"
    return Library(
        name=package.name,
        version=", ".join(package.versions),
        licence=package.license,
        source=f"https://www.npmjs.com/package/{package.name}",
        text=joined(files) or standard_text(package.license, holders),
    )


def interface_libraries(listing: str) -> list[Library]:
    """Describe the packages that `pnpm licenses list` found."""
    adapter = TypeAdapter(dict[str, list[InterfacePackage]])
    groups = adapter.validate_json(listing).values()
    return [interface_library(package) for group in groups for package in group]


def shell_library(crate: Crate) -> Library:
    """Describe a crate of the desktop shell."""
    licence = crate.license or "see its text"
    holders = ", ".join(crate.authors) or f"the {crate.name} contributors"
    files = licence_files(crate.manifest_path.parent)
    return Library(
        name=crate.name,
        version=crate.version,
        licence=licence,
        source=crate.repository or f"https://crates.io/crates/{crate.name}",
        text=joined(files) or standard_text(licence, holders),
    )


def shipped(node: Node) -> list[str]:
    """Return the crates that a crate brings into the app."""
    return [
        dependency.pkg
        for dependency in node.deps
        if any(need.kind is None for need in dependency.dep_kinds)
    ]


def shell_libraries(listing: str) -> list[Library]:
    """Describe the crates in the app, without itself and its build tools."""
    metadata = CargoMetadata.model_validate_json(listing)
    needs = {node.id: shipped(node) for node in metadata.resolve.nodes}
    found = set(metadata.workspace_members)
    waiting = list(found)
    while waiting:
        new = set(needs[waiting.pop()]) - found
        found |= new
        waiting.extend(new)
    wanted = found - set(metadata.workspace_members)
    return [shell_library(crate) for crate in metadata.packages if crate.id in wanted]


def python_itself() -> Library:
    """Describe the Python that runs the engine."""
    version = sys.version.split()[0]
    home = Path(sys.base_prefix)
    folder = f"python{sys.version_info.major}.{sys.version_info.minor}"
    places = [home / "LICENSE.txt", home / "lib" / folder / "LICENSE.txt"]
    return Library(
        name="Python",
        version=version,
        licence="PSF-2.0",
        source=f"https://www.python.org/downloads/release/python-{version}",
        text=joined(place for place in places if place.is_file()),
    )


def built_in_libraries() -> list[Library]:
    """Describe Python, the packager and what is compiled into them and Rust."""
    listed = tomllib.loads((TEXTS / "built_in.toml").read_text(encoding="utf-8"))
    compiled = [
        Library(
            name=entry.name,
            licence=entry.licence,
            source=entry.source,
            text=standard_text(entry.licence, entry.holders),
        )
        for entry in BuiltInList.model_validate(listed).library
    ]
    packager = python_library("pyinstaller").model_copy(update={"name": "PyInstaller"})
    return [python_itself(), packager, *compiled]


def report(libraries: Iterable[Library]) -> str:
    """List every library, then each text once with the libraries it covers."""
    ordered = sorted(libraries, key=Library.title)
    covered: defaultdict[str, list[str]] = defaultdict(list)
    for library in ordered:
        covered[library.text].append(f"{library.name} {library.version}".strip())
    index = "\n".join(library.title() for library in ordered)
    texts = [
        f"{RULE}\n{', '.join(names)}\n{RULE}\n\n{text}"
        for text, names in covered.items()
    ]
    return "\n\n".join([INTRODUCTION, index, *texts]) + "\n"


def main() -> None:
    """Read what the build tools listed and write the file."""
    packed = [
        (ROOT / "target" / "pyinstaller" / "engine" / name).read_text(encoding="utf-8")
        for name in ("PYZ-00.toc", "COLLECT-00.toc")
    ]
    interface = (BUILD / "interface.json").read_text(encoding="utf-8")
    shell = (BUILD / "shell.json").read_text(encoding="utf-8")
    libraries = [
        *built_in_libraries(),
        *python_libraries("\n".join(packed)),
        *interface_libraries(interface),
        *shell_libraries(shell),
    ]
    _ = REPORT.write_text(report(libraries), encoding="utf-8")


if __name__ == "__main__":
    main()
