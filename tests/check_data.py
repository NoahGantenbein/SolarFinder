"""Checks the app's data file before it goes live. Notebook 03 loads this file as a module and calls check() on the data file it
has just written (its section 6). It also runs on its own, from the repository root:

    python -B tests/check_data.py                       # checks data/solarfinder.parquet
    python -B tests/check_data.py path/to/file.parquet  # checks another file, e.g. a new export of notebook 03

It needs pyarrow and pandas only, not Streamlit, and it reads the file's schema, metadata and two columns, not the whole table.

Why: the app reads everything from this one file, and a push to main redeploys the app. A data file written by an older
notebook, a truncated file or, worst, a file with addresses would otherwise reach the public app unnoticed.

What it checks (each failure is printed; the script exits with code 1 if there is any):
    1. the file has Solarfinder metadata with a schema version the app accepts;
    2. every column and metadata key the app reads is there (the lists are read from app.py, so the two never disagree);
    3. no column could hold address text, and the metadata says so too (decision E-048: the public file has no addresses);
    4. one row per building: the building number (egid) is present and unique;
    5. GitHub refuses files over 100 MB, so the file must stay below that;
    6. dates, years and adoption rates in the metadata are what the app computes with (the app's own function meta_problems);
    7. the signal "Neighbour got PV" (column pv_new_in_hectare: other buildings in the same 100 m square with a first PV system
       this year, decision E-054) is a whole number from 0 for every building, as the app's filter and talking points expect.
It does not judge whether the numbers are good; notebook 04 does that. Run as a script, it exits with code 1 on any problem;
notebook 03 reads the list of problems that check() returns instead. The exit code does not stop Streamlit Cloud from deploying a
pushed file.
"""
from __future__ import annotations

import ast
import datetime as dt
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

# The repository root (this file is tests/check_data.py), so the script works from any working directory.
ROOT = Path(__file__).resolve().parent.parent
# Words that would reveal address text in a column name (English and German, as the pipeline uses both).
ADDRESS_WORDS = ("address", "adresse", "street", "strasse", "house_number", "hausnummer", "deinr", "strname", "plz", "zip")


def contract() -> tuple[int, tuple[str, ...], tuple[str, ...], object]:
    """Reads MIN_SCHEMA, REQUIRED_COLUMNS, REQUIRED_META and the function meta_problems from app.py without running the app (no
    Streamlit needed). meta_problems is compiled on its own, with every constant of app.py that is a plain literal (it uses
    CLASSES) and the module dt, so it is the app's own check."""
    tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
    found, function = {}, None
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                found[node.targets[0].id] = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                pass   # not a plain literal (a path, a call); meta_problems must not need it
        elif isinstance(node, ast.FunctionDef) and node.name == "meta_problems":
            function = node
    # The function runs in a namespace with the literal constants of app.py and the module dt, nothing else: if meta_problems ever
    # uses another name, the call in check() raises NameError and says so.
    space = {**found, "dt": dt}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "app.py", "exec"), space)
    return found["MIN_SCHEMA"], tuple(found["REQUIRED_COLUMNS"]), tuple(found["REQUIRED_META"]), space["meta_problems"]


def check(path: Path) -> list[str]:
    """Runs checks 1 to 7 on one parquet file and returns the problems as readable lines (empty: the file is fine). Prints one
    summary line (size, rows, columns, schema, model, ranking date) once the file and its metadata could be read. Problems that make
    the further checks meaningless (no file, not parquet, no or broken metadata) end the check early, without that line."""
    problems = []
    if not path.exists():
        return [f"{path} does not exist"]
    # Check 5: GitHub refuses files of 100 MB or more, so a push of a larger file would fail.
    size_mb = path.stat().st_size / 1e6
    if size_mb >= 100:
        problems.append(f"file is {size_mb:.0f} MB; GitHub refuses files of 100 MB or more")
    # A file that is no parquet file, or whose metadata are no JSON object, ends the check with one clear line instead of a traceback.
    try:
        schema = pq.read_schema(path)
    except (OSError, ValueError) as problem:   # pyarrow raises OSError or ArrowInvalid, a ValueError
        return problems + [f"not a readable parquet file ({type(problem).__name__})"]
    raw = (schema.metadata or {}).get(b"solarfinder")
    if raw is None:
        return problems + ["no Solarfinder metadata (key 'solarfinder'); was the file written by notebook 03?"]
    try:
        meta = json.loads(raw.decode("utf-8"))
    except ValueError:
        return problems + ["the Solarfinder metadata are not valid JSON"]
    if not isinstance(meta, dict):
        return problems + ["the Solarfinder metadata are not a JSON object"]
    # The app's contract, read from app.py itself (checks 1, 2 and 6).
    min_schema, columns, keys, meta_problems = contract()
    # Check 1: the schema must be a whole number (a text such as "7" would break the app's comparison).
    version = meta.get("schema", 0)
    if not isinstance(version, int) or isinstance(version, bool) or version < min_schema:
        problems.append(f"schema {version!r}, the app needs a whole number of {min_schema} or later")
    # Check 2: every column and metadata key that the app reads.
    problems += [f"missing column: {c}" for c in columns if c not in schema.names]
    missing = [k for k in keys if k not in meta]
    problems += [f"missing metadata key: {k}" for k in missing]
    # Check 6, like the app's load(): the values are checked once every key is there, so a missing key is reported once, not twice.
    if not missing:
        try:
            problems += [f"metadata {p}" for p in meta_problems(meta)]
        except NameError as problem:   # meta_problems in app.py uses a name that is not a plain constant there
            problems.append(f"tests/check_data.py cannot run meta_problems from app.py ({problem}); give it that name in contract()")
    # Check 3: no column name that suggests address text, and the metadata must say has_addresses: false.
    risky = [c for c in schema.names if any(w in c.lower() for w in ADDRESS_WORDS)]
    problems += [f"column that may hold addresses: {c}" for c in risky]
    if meta.get("has_addresses", True) is not False:   # missing, true or a text such as "false" all fail
        problems.append("metadata 'has_addresses' is not false")
    # Check 4: one row per building. Only the column egid is read, which keeps the check fast.
    egid = pq.read_table(path, columns=["egid"]).column("egid").to_pandas() if "egid" in schema.names else None
    if egid is None or len(egid) == 0:
        problems.append("no rows, or no column 'egid'")
    else:
        if egid.isna().any():
            problems.append(f"{int(egid.isna().sum())} rows without a building number")
        if egid.duplicated().any():
            problems.append(f"{int(egid.duplicated().sum())} building numbers appear more than once")
    # Check 7: the count of other buildings in the same 100 m square with a first PV system this year. A gap or a fraction would break
    # the filter "Neighbour got PV", a negative count would be a fault in notebook 03. A missing column is reported above already.
    if "pv_new_in_hectare" in schema.names:
        counts = pq.read_table(path, columns=["pv_new_in_hectare"]).column("pv_new_in_hectare")
        if not pa.types.is_integer(counts.type):   # text, decimals, yes/no: the counts are not read further
            problems.append(f"column pv_new_in_hectare is {counts.type}, not a whole number")
        else:
            if counts.null_count:
                problems.append(f"{counts.null_count} rows without a value in pv_new_in_hectare")
            smallest = pc.min(counts).as_py()   # None when every value is missing (reported just above)
            if smallest is not None and smallest < 0:
                problems.append(f"pv_new_in_hectare has negative counts (smallest {smallest})")
    print(f"{path.name}: {size_mb:.1f} MB, {0 if egid is None else len(egid):,} rows, {len(schema.names)} columns, schema {meta.get('schema')}, "
          f"model {meta.get('model')}, ranking as of {meta.get('reference_date')}")
    return problems


if __name__ == "__main__":
    # The file named on the command line, or the app's data file. Exit code 1 if there is any problem, so that a shell or script
    # that runs this file sees the failure.
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "solarfinder.parquet"
    found = check(target)
    for p in found:
        print("FAIL", p)
    print("OK: the data file meets the app's contract" if not found else f"{len(found)} problem(s)")
    sys.exit(1 if found else 0)
