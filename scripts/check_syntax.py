"""Fail on Python constructs that Ruff and Pyright cannot ban."""

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

SKIPPED = {"databench-dev", "graphify-out", "node_modules", "target"}
BANNED = {
    ast.IfExp: "conditional expression",
    ast.Lambda: "lambda",
    ast.NamedExpr: "assignment expression",
}
Function = ast.FunctionDef | ast.AsyncFunctionDef


def source_files(root: Path) -> Iterator[Path]:
    """Yield project Python files, skipping vendored and hidden folders."""
    for path in sorted(root.rglob("*.py")):
        parts = path.relative_to(root).parts
        if SKIPPED.isdisjoint(parts) and not any(p.startswith(".") for p in parts):
            yield path


def statements(function: Function) -> list[ast.stmt]:
    """Return the body without its docstring."""
    start = int(ast.get_docstring(function) is not None)
    return function.body[start:]


def fingerprint(function: Function) -> str:
    """Describe a function's arguments and body, ignoring name and docstring."""
    body = statements(function)
    return ast.dump(function.args) + "".join(ast.dump(node) for node in body)


def is_placeholder(statement: ast.stmt) -> bool:
    """Tell whether a statement only stands in for missing code."""
    if isinstance(statement, ast.Raise):
        names = (n.id for n in ast.walk(statement) if isinstance(n, ast.Name))
        return "NotImplementedError" in names
    if isinstance(statement, ast.Expr):
        return ast.unparse(statement) == "..."
    return isinstance(statement, ast.Pass)


def short_name(node: ast.expr) -> str:
    """Reduce `typing.Protocol[T]` and similar to `Protocol`."""
    return ast.unparse(node).split("[")[0].split(".")[-1]


def declared_methods(node: ast.AST) -> list[ast.stmt]:
    """Return the members of a Protocol class, which have no bodies by design."""
    if isinstance(node, ast.ClassDef) and "Protocol" in map(short_name, node.bases):
        return node.body
    return []


def is_stub(function: Function) -> bool:
    """Tell whether a function does nothing and is not a declaration."""
    decorators = set(map(short_name, function.decorator_list))
    if decorators & {"abstractmethod", "overload"}:
        return False
    return all(map(is_placeholder, statements(function)))


def project_nodes(root: Path) -> Iterator[tuple[Path, ast.AST]]:
    """Yield every syntax node with the file it came from."""
    for path in source_files(root):
        tree = ast.parse(path.read_bytes(), filename=str(path))
        yield from ((path, node) for node in ast.walk(tree))


def check(root: Path) -> list[str]:
    """Return one message for each violation under root."""
    problems: list[str] = []
    seen: dict[str, str] = {}
    declared: set[ast.AST] = set()
    for path, node in project_nodes(root):
        declared.update(declared_methods(node))
        if isinstance(node, (ast.IfExp, ast.Lambda, ast.NamedExpr)):
            problems.append(f"{path}:{node.lineno}: banned {BANNED[type(node)]}")
        if isinstance(node, Function) and node not in declared:
            where = f"{path}:{node.lineno}: {node.name}"
            stub = f"{path}:{node.lineno}: stub {node.name}"
            problems.extend([stub] * is_stub(node))
            first = seen.setdefault(fingerprint(node), where)
            problems.extend([f"{where} duplicates {first}"] * (first != where))
    return problems


def main() -> None:
    """Exit non-zero when the tree under the given root has violations."""
    problems = check(Path(sys.argv[1]))
    _ = sys.stdout.write("".join(f"{problem}\n" for problem in problems))
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
