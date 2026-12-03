"""Opens every page of the app without a browser and fails if any page raises an exception. Runs on every push and locally:

    python tests/smoke_test.py

Why: a push to main redeploys the public app. This catches a page that breaks after a change to app.py or to the data file,
before visitors see it. It drives the app with Streamlit's own test runner (streamlit.testing), so no browser and no server
are needed. Custom components (lists, funnel, board, calendar) are not drawn by the runner; their Python side runs.

Coverage, kept short so the check takes a few minutes (the full run of the project has more than 300 runs):
    - a new session starts with the demo workspace (decision E-050);
    - whole canton: every page, empty workspace and demo workspace, the tabs of the building page;
    - a large city (many areas) and a small municipality (areas under 300 buildings get no number): leads, map, areas.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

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

print(f"\nDONE: {runs} runs, {len(failures)} failures")
sys.exit(1 if failures else 0)
