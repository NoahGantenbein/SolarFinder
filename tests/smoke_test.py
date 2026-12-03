"""Opens every page of the app without a browser and fails if any page raises an exception. Runs on every push and locally:

    python tests/smoke_test.py

Why: a push to main redeploys the public app. This catches a page that breaks after a change to app.py or to the data file,
before visitors see it. It drives the app with Streamlit's own test runner (streamlit.testing), so no browser and no server
are needed. Custom components (lists, funnel, board, calendar) are not drawn by the runner; their Python side runs.

Coverage, kept short so the check takes a few minutes (the full run of the project has more than 300 runs):
    - a new session starts with the demo workspace (decision E-050);
    - whole canton: every page, empty workspace and demo workspace, the tabs of the building page;
    - a large city (many areas) and a small municipality (areas under 300 buildings get no number): leads, map, areas;
    - the parts of decision E-054: the lead view "New PV nearby", the new builds switched on, the filters for buildings without
      PV greyed out in the view "Has PV, room to expand" (and usable elsewhere), and the building page of a new build of the
      current year, whose Facts tab must say where its grid operator, tariff and area come from.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
# The app reads its options from sys.argv. "--workspace none" keeps the test from writing any file.
sys.argv = ["app.py", "--workspace", "none"]
from streamlit.testing.v1 import AppTest  # noqa: E402  (must come after sys.argv is set)

PAGES = ["home", "mhome", "leads", "map", "customers", "pipeline", "calendar", "areas", "audiences", "campaigns", "building", "customer"]
failures: list[tuple[str, str]] = []
runs = 0


def run(at: AppTest, label: str) -> None:
    """One rerun of the app; any exception on the page is recorded with the step that caused it."""
    global runs
    runs += 1
    started = time.time()
    at.run()
    for e in at.exception:
        failures.append((label, e.message))
        print("FAIL", label, "|", e.message[:300])
    print(f"{label:55} {time.time() - started:5.1f} s")


def fresh(municipality: str | None = None, empty: bool = False) -> AppTest:
    """A new browser session, optionally with one municipality as the territory. A new session loads the demo workspace on its
    first run; empty=True marks that step as done, so the session starts with an empty workspace instead."""
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
    if empty:
        at.session_state["demo_checked"] = True
    if municipality:
        at.session_state["t_kind"] = "Municipalities"
        at.session_state["t_mun"] = [municipality]
    run(at, f"start {municipality or 'canton'}")
    return at


# A new session starts with the demo workspace, so that the dashboards show at once how the app is used.
at = fresh()
if not at.session_state["ws"]["customers"]:
    failures.append(("start canton", "a new session did not load the demo workspace"))
    print("FAIL start canton | a new session did not load the demo workspace")

# Whole canton: every page, first with an empty workspace, then with the demo workspace (customers, deals, campaigns).
at = fresh(empty=True)
for demo in (False, True):
    if demo:
        at.session_state["do_demo"] = True
        run(at, "load demo workspace")
    for page in PAGES:
        if page == "building":   # the first building of the current work list
            at.session_state["egid"] = int(at.session_state["worklist"][0])
        if page == "customer":
            if not demo:
                continue   # a customer page needs a customer; the demo workspace has some
            at.session_state["customer"] = next(iter(at.session_state["ws"]["customers"]))
        at.session_state["goto"] = page
        run(at, f"canton demo={demo} {page}")
        if page == "building":
            for tab in ("Activity", "Make the trip worth it", "Calculator", "Facts", "Overview"):
                at.session_state["b_tab"] = tab
                run(at, f"canton demo={demo} building/{tab}")

# A large city and a small municipality: the pages whose numbers depend on the size of the areas.
for place in ("Zürich", "Regensberg"):
    at = fresh(place)
    for page, switches in (("leads", [("l_mode", "Map"), ("l_view", "New ground")]),
                           ("map", [("m_layer", "Hotspots"), ("m_focus", None)]),   # None: the first area the map offers
                           ("areas", [("a_min", 0), ("a_show", "Opportunity matrix")]),
                           ("mhome", [])):
        at.session_state["goto"] = page
        run(at, f"{place} {page}")
        for key, value in switches:
            if value is None:   # an area that exists in this territory: the first one after "Whole territory"
                value = at.selectbox(key=key).options[1]
            at.session_state[key] = value
            run(at, f"{place} {page}/{key}={value}")


def fail(label: str, message: str) -> None:
    failures.append((label, message))
    print("FAIL", label, "|", message)


# Decision E-054. Choosing a view sets its filters through a callback; the test sets the view through the session state, which
# skips the callback, so it sets the view's filters itself.
NO_PV_ONLY = ("l_recent", "l_new", "l_newpv", "l_covered")   # the filters that only apply to buildings without PV
at = fresh(empty=True)
at.session_state["goto"] = "leads"
for label, values in (("view New PV nearby", {"l_view": "New PV nearby", "l_newpv": True, "l_strength": "Top 20%"}),
                      ("new builds on", {"t_new": True}),
                      ("view Has PV, room to expand", {"l_view": "Has PV, room to expand", "l_newpv": False, "l_strength": "Top 5%"})):
    for key, value in values.items():
        at.session_state[key] = value
    run(at, f"canton leads/{label}")
    toggles = {t.key: t for t in at.toggle if t.key in NO_PV_ONLY}
    greyed = label.startswith("view Has PV")
    if len(toggles) != len(NO_PV_ONLY):
        fail(f"canton leads/{label}", f"filters for buildings without PV found: {sorted(toggles)}")
    elif any(t.disabled != greyed for t in toggles.values()):
        fail(f"canton leads/{label}", f"filters for buildings without PV should be {'greyed out' if greyed else 'usable'}")
    elif greyed and not all("Only for buildings without PV" in (t.help or "") for t in toggles.values()):
        fail(f"canton leads/{label}", "a greyed-out filter does not say why")

# The building page of a new build of the current year (its building number is not printed).
data = ROOT / "data" / "solarfinder.parquet"
year = json.loads(pq.read_schema(data).metadata[b"solarfinder"])["new_build_facts"]["year_built"]
rows = pq.read_table(data, columns=["egid", "stage", "year_built"]).to_pandas()
newest = rows.loc[(rows["stage"] == "no_pv") & (rows["year_built"] == year), "egid"]
if newest.empty:
    fail("new build", f"no building without PV built in {year} in the data file")
else:
    at.session_state["egid"] = int(newest.iloc[0])
    at.session_state["goto"] = "building"
    at.session_state["b_tab"] = "Facts"
    run(at, f"canton building/Facts of a new build of {year}")
    if not any("taken from the nearest building" in str(h.value) for h in at.get("html")):
        fail("new build", "the Facts tab does not say where the facts of a new build come from")

print(f"\nDONE: {runs} runs, {len(failures)} failures")
sys.exit(1 if failures else 0)
