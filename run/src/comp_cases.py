"""Decode Comp intermediate positional arguments without running dataset code.

The collector stored tuple reprs, occasionally with physical newlines in a
quoted string. A top-level list instead records stdin and belongs to the caller.
Only the observed literal and standard-library value grammar is accepted.
This module validates test *data*. Generated solutions still need isolation.
"""

import ast
import builtins
import json
import keyword
import math
import re


DRIVER_IMPORTS = (
    "import builtins as _cf_builtins\n"
    "import collections as _cf_collections\n"
    "import math as _cf_math\n"
)

# Skip quoted text, so an ordinary argument containing a repr stays untouched.
_FACTORY = re.compile(
    r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|\bdefaultdict\(<class '(int|list)'>(?=,)"""
)
_MULTILINE = re.compile(r"""\(\s*(['"])([^'"\\]*)\1\s*,\s*\)""")


def _parse_tuple(raw):
    try:
        tree = ast.parse(raw, mode="eval")
    except SyntaxError:
        # 1777A and 2011A record the single string argument with raw LFs.
        match = _MULTILINE.fullmatch(raw)
        if match and "\n" in match[2]:
            raw = repr((match[2],))
        elif "defaultdict(<class " in raw:
            raw = _FACTORY.sub(
                lambda m: "defaultdict(" + m[1] if m[1] else m[0], raw
            )
        else:
            raise
        tree = ast.parse(raw, mode="eval")
    if not isinstance(tree.body, ast.Tuple):
        raise ValueError("expected a positional argument tuple")
    return tree.body


def _tuple(items):
    return "(" + ", ".join(items) + ("," if len(items) == 1 else "") + ")"


def _arguments(raw, driver):
    if not isinstance(raw, str):
        raise ValueError("argument record must be a string")
    raw = raw.strip()
    if not raw.startswith("(") or not raw.endswith(")"):
        raise ValueError("expected a positional argument tuple, not stdin")
    try:
        # 1975D contains two 200k-element arrays per record. Never build a
        # Python AST that large. Only accept decimal integers and nested lists.
        if len(raw) > 64 * 1024:
            if len(raw) > 2 * 1024 * 1024 or not re.fullmatch(r"\([0-9, \[\]-]+\)", raw):
                raise ValueError("unsupported large argument record")
            if "," not in raw or re.search(r"[0-9]{1024}", raw):
                raise ValueError("unsupported large argument record")
            values = json.loads("[" + raw[1:-1] + "]")
            if len(values) < 2:
                raise ValueError("expected a positional argument tuple")
            return [repr(value) for value in values]
        tree = _parse_tuple(raw)
        return [_render(item, driver) for item in tree.elts]
    except (SyntaxError, RecursionError, OverflowError) as exc:
        raise ValueError("invalid argument record") from exc


def _render(node, driver, as_key=False):
    """Rebuild from a positive list of AST shapes. Never splice source text."""
    if isinstance(node, ast.Constant):
        if type(node.value) in (str, bytes, int, bool, type(None)):
            return repr(node.value)
        if type(node.value) is float and math.isfinite(node.value):
            return repr(node.value)
    if isinstance(node, ast.Name) and node.id == "inf":
        return "_cf_math.inf" if driver else "inf"
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        operand = node.operand
        if (isinstance(operand, ast.Constant) and type(operand.value) in (int, float)) or (
            isinstance(operand, ast.Name) and operand.id == "inf"
        ):
            sign = "-" if isinstance(node.op, ast.USub) else ""
            return sign + _render(operand, driver)
    if isinstance(node, ast.Tuple):
        return _tuple([_render(item, driver, as_key) for item in node.elts])
    if as_key:
        raise ValueError("unsupported dictionary key or set element")
    if isinstance(node, ast.List):
        return "[" + ", ".join(_render(item, driver) for item in node.elts) + "]"
    if isinstance(node, ast.Set):
        return "{" + ", ".join(_render(item, driver, True) for item in node.elts) + "}"
    if isinstance(node, ast.Dict):
        pairs = [
            _render(k, driver, True) + ": " + _render(v, driver)
            for k, v in zip(node.keys, node.values)
        ]
        return "{" + ", ".join(pairs) + "}"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
        name, args = node.func.id, node.args
        builtins_prefix = "_cf_builtins." if driver else ""
        collections_prefix = "_cf_collections." if driver else ""
        if name == "set" and not args:
            return builtins_prefix + "set()"
        if name == "Counter" and len(args) == 1 and isinstance(args[0], ast.Dict):
            return collections_prefix + "Counter(" + _render(args[0], driver) + ")"
        if (
            name == "defaultdict" and len(args) == 2
            and isinstance(args[0], ast.Name) and args[0].id in ("int", "list")
            and isinstance(args[1], ast.Dict)
        ):
            factory = builtins_prefix + args[0].id
            mapping = _render(args[1], driver)
            return f"{collections_prefix}defaultdict({factory}, {mapping})"
    raise ValueError("unsupported argument expression")


def argument_key(raw: str) -> str:
    """Return a reusable canonical tuple repr, retaining types and item order."""
    return _tuple(_arguments(raw, driver=False))


def normalize_call(name: str, raw: str) -> str:
    """Return one driver expression; install DRIVER_IMPORTS after model imports."""
    # Comp 1841C uses a function called 'id'. Other builtin names are excluded
    # to avoid accidentally invoking e.g. eval when a definition is missing.
    if (
        not isinstance(name, str) or not name.isascii() or not name.isidentifier()
        or keyword.iskeyword(name) or name.startswith(("__", "_cf_"))
        or (name != "id" and hasattr(builtins, name))
    ):
        raise ValueError("invalid target function name")
    return name + "(" + ", ".join(_arguments(raw, driver=True)) + ")"
