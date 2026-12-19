"""Map imports and find duplicated functions across kaiyou-app, fl-companion, project-board and dev. Reads only.

    python dev/module_map.py            print the report
    python dev/module_map.py --json     the same data as JSON
"""
import ast
import collections
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FOLDERS = ("kaiyou-app/kaiyou", "fl-companion", "project-board", "dev")
MIN_NODES = 40  # smaller functions are alike by accident


def sources():
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob("*.py*")):
            rel = path.relative_to(ROOT).as_posix()
            if path.suffix in (".py", ".pyw") and "/engines/" not in rel and "__pycache__" not in rel \
                    and not path.name.startswith("test_"):
                yield rel, path


def module_name(rel):
    name = rel.rsplit(".", 1)[0]
    if name.startswith("kaiyou-app/"):
        name = name[len("kaiyou-app/"):]
    return name.replace("/", ".").removesuffix(".__init__")


def imports(tree, name, is_package, known):
    """{module: True when imported at load time, False when only inside a function}"""
    found = {}

    def visit(node, top):
        for child in ast.iter_child_nodes(node):
            names = []
            if isinstance(child, ast.Import):
                names = [a.name for a in child.names]
            elif isinstance(child, ast.ImportFrom):
                base = child.module or ""
                if child.level:
                    parts = name.split(".")
                    parts = parts[:len(parts) - child.level + (1 if is_package else 0)]
                    base = ".".join(parts + ([base] if base else []))
                names = [f"{base}.{a.name}" if f"{base}.{a.name}" in known else base for a in child.names]
            folder = name.split(".")[0]
            for n in names:
                if f"{folder}.{n.split('.')[0]}" in known and not name.startswith("kaiyou"):
                    n = f"{folder}.{n}"  # scripts import the files next to them by bare name
                while n and n not in known:
                    n = n.rpartition(".")[0]
                if n and n != name:
                    found[n] = found.get(n, False) or top
            visit(child, top and not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)))

    visit(tree, True)
    return found


class _Shape(ast.NodeTransformer):
    """Names of arguments and variables do not matter for a copy; called names and constants do."""

    def __init__(self, local):
        self.local = local

    def visit_Name(self, node):
        return ast.Name(id="v" if node.id in self.local else node.id, ctx=node.ctx)

    def visit_arg(self, node):
        return ast.arg(arg="v", annotation=None)


def shape(fn):
    body = fn.body[1:] if ast.get_docstring(fn) else fn.body
    local = {a.arg for a in ast.walk(fn) if isinstance(a, ast.arg)} | {
        n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    nodes = sum(1 for b in body for _ in ast.walk(b))
    return nodes, "|".join(ast.dump(_Shape(local).visit(ast.parse(ast.unparse(b)))) for b in body)


def cycles(graph):
    """Groups of modules that import each other at load time (Tarjan)."""
    index, low, stack, on, out = {}, {}, [], set(), []

    def walk(v):
        index[v] = low[v] = len(index)
        stack.append(v)
        on.add(v)
        for w in graph.get(v, ()):
            if w not in index:
                walk(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            group = []
            while True:
                w = stack.pop()
                on.discard(w)
                group.append(w)
                if w == v:
                    break
            if len(group) > 1:
                out.append(sorted(group))

    for v in graph:
        if v not in index:
            walk(v)
    return out


def build():
    files = {module_name(rel): (rel, path) for rel, path in sources()}
    modules, functions, names = {}, collections.defaultdict(list), collections.defaultdict(list)
    for name, (rel, path) in files.items():
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        modules[name] = {"file": rel, "lines": text.count("\n") + 1,
                         "imports": imports(tree, name, path.name == "__init__.py", files)}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                nodes, key = shape(node)
                where = f"{rel}:{node.lineno} {node.name}"
                if nodes >= MIN_NODES:
                    functions[key].append((nodes, where))
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                names[node.name].append(f"{rel}:{node.lineno}")
    used = collections.Counter(i for m in modules.values() for i in m["imports"])
    return {
        "modules": modules,
        "used_by": dict(used),
        "not_imported": sorted(m for m in modules if not used[m]),
        "cycles": cycles({m: [i for i, top in d["imports"].items() if top] for m, d in modules.items()}),
        "copies": sorted(([w for _, w in v] for v in functions.values() if len(v) > 1), key=len, reverse=True),
        "same_name": {n: w for n, w in sorted(names.items(), key=lambda x: -len(x[1])) if len(w) >= 3},
    }


def main():
    data = build()
    if "--json" in sys.argv:
        print(json.dumps(data, indent=1))
        return
    mods = data["modules"]
    print(f"{len(mods)} modules, {sum(m['lines'] for m in mods.values())} lines")
    print("\nMost used:", ", ".join(f"{m} ({n})" for m, n in sorted(data["used_by"].items(), key=lambda x: -x[1])[:12]))
    print("\nLargest:", ", ".join(f"{m} ({d['lines']})" for m, d in sorted(mods.items(), key=lambda x: -x[1]["lines"])[:12]))
    print("\nLoad-time import cycles:", data["cycles"] or "none")
    print("\nImported by no other module:", ", ".join(data["not_imported"]))
    print("\nIdentical functions:")
    for group in data["copies"]:
        print("  " + "\n    = ".join(group))
    print("\nSame function name in 3+ modules:")
    for name, where in data["same_name"].items():
        print(f"  {name} ({len(where)}): " + ", ".join(where))


if __name__ == "__main__":
    main()
