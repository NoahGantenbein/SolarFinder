"""Checks the texts the app shows for the writing rules of version 5 (decision E-058, plan section 4), without running the app:

    python tests/check_texts.py

Why: the rules are easy to break again in a later change, and a reader notices them at once. The check reads app.py as Python
source (ast) and looks at every string the app can show: labels, help texts, (i) boxes, notes and the HTML the pages write.
It leaves out what nobody sees: comments, docstrings, the style sheet and the code of the components, widget keys and other
strings without a space. HTML tags and their attributes are removed before the check, so that inline styles do not count.

Rules (each finding names the line of app.py and the rule):
    - no semicolon;
    - no dash as a punctuation mark: no em dash, no spaced en dash or hyphen. An en dash without spaces stays allowed, because
      it marks a range (1946–1980, 12 months · 88–134);
    - no "e.g.", "i.e." or "etc.".

Limits: texts the app builds from the data file (area names, metadata) and texts of Streamlit itself are not checked, and the
rules on length and wording (plan section 4, rules 1 to 3 and 5) need a reader.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app.py"
# Module-level names whose strings are code, not text: the style sheet and the CSS and JavaScript of the components.
CODE_NAMES = re.compile(r"(_CSS|_JS)$")
# Functions whose strings are code (the style sheet).
CODE_FUNCTIONS = {"style"}
# Strings that are JavaScript inside Python code (a few lines passed to st.html or a component), not text.
JS = re.compile(r"=>|\bconst\b|document\.|querySelector")
RULES = [("semicolon", re.compile(r";")),
         ("dash as punctuation", re.compile(r"—|\s–\s|\s-\s|\s–$|^–\s")),
         ("abbreviation", re.compile(r"\b(e\.g\.|i\.e\.|etc\.)"))]


def pieces(node: ast.AST) -> str | None:
    """The text of a string constant or f-string; each {…} part becomes "{}"."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    return None


def visible(text: str) -> str:
    """The part of a string a reader sees: HTML tags and entities removed, Markdown bold markers removed."""
    text = re.sub(r"<[^>]*>", " ", text)
    return re.sub(r"&[a-z]+;|&#\d+;", " ", text).replace("**", "")


def findings(path: Path = APP) -> list[tuple[int, str, str]]:
    """(line, rule, text) for every string of app.py that breaks a rule."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip: set[int] = set()
    # Docstrings: the first statement of the module, a class or a function, if it is a string.
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                skip.add(id(first.value))
        # Code: assignments to *_CSS and *_JS, and the body of the style sheet function.
        code = (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and CODE_NAMES.search(t.id) for t in node.targets)) or \
               (isinstance(node, ast.FunctionDef) and node.name in CODE_FUNCTIONS)
        if code:
            skip.update(id(n) for n in ast.walk(node))
    out, seen = [], set()
    for node in ast.walk(tree):
        if id(node) in skip or not isinstance(node, (ast.Constant, ast.JoinedStr)):
            continue
        # The parts of an f-string are checked with the f-string.
        if isinstance(node, ast.JoinedStr):
            skip.update(id(v) for v in node.values)
        raw = pieces(node)
        if raw is None or " " not in raw or JS.search(raw) or (node.lineno, raw) in seen:
            continue
        seen.add((node.lineno, raw))
        text = visible(raw)
        for rule, pattern in RULES:
            if pattern.search(text):
                out.append((node.lineno, rule, text.strip()))
    return sorted(out)


if __name__ == "__main__":
    found = findings()
    for line, rule, text in found:
        print(f"app.py:{line}: {rule}: {text[:160]}")
    print(f"\n{len(found)} findings")
    sys.exit(1 if found else 0)
