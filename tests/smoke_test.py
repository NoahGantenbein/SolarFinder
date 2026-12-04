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
      PV and the button "Save" greyed out in the view "Has PV, room to expand" (and usable elsewhere), and the building page of a
      new build of the current year, whose Facts tab must say where its grid operator, tariff and area come from;
    - that heritage-protected buildings follow one switch for the whole app (decision E-058, D-1): the view "Has PV, room to
      expand" against a count from the data file, and the same buildings and expected numbers on Marketing home, Leads ("All"),
      Map, Audiences and a new campaign, in the canton and in one municipality, with the switch off and on;
    - that the area forecast is named so on Areas and adds up to the canton's expected number there (D-2), and that "Against a
      random pick" reads 1.0× for all buildings (D-4).
"""
from __future__ import annotations

import ast
import json
import re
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


def popovers(node, found: dict) -> dict:
    """The popover buttons on the page, by label: (greyed out, help). The test runner has no accessor for them, so the page's
    tree is walked and each block asked for its type."""
    try:
        kind = node.proto.WhichOneof("type")
    except (AttributeError, ValueError):   # an element, a block the runner wraps (column, tab, ...) or the root: not a popover
        kind = None
    if kind == "popover":
        found[node.proto.popover.label] = (node.proto.popover.disabled, node.proto.popover.help)
    for child in getattr(node, "children", {}).values():
        popovers(child, found)
    return found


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
    # A saved view reopens the list of buildings without PV, so "Save" is greyed out in "Has PV, room to expand" as well.
    save = popovers(at.main, {}).get("Save")
    if save is None:
        fail(f"canton leads/{label}", "the button Save was not found")
    elif save[0] != greyed:
        fail(f"canton leads/{label}", f"the button Save should be {'greyed out' if greyed else 'usable'}")
    elif greyed and "Only for buildings without PV" not in save[1]:
        fail(f"canton leads/{label}", "the greyed-out button Save does not say why")

# The switch "Include heritage-protected buildings" must act in "Has PV, room to expand" too. The number of buildings the view shows,
# with the switch off and on, against a count from the data file by the rule of that view: PV, at least 10 kWp of unused roof, roof
# data not above ROOF_FACTOR times the footprint (read from app.py); heritage-protected buildings count only with the switch on.
data = ROOT / "data" / "solarfinder.parquet"


def constant(name: str):
    """A constant of app.py that is a plain literal, with or without a type annotation, read without running the app; None if
    there is none."""
    for node in ast.parse((ROOT / "app.py").read_text(encoding="utf-8")).body:
        target = node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else getattr(node, "target", None)
        if isinstance(target, ast.Name) and target.id == name and getattr(node, "value", None) is not None:
            try:
                return ast.literal_eval(node.value)
            except ValueError:
                return None
    return None


roof_factor = constant("ROOF_FACTOR")
if not isinstance(roof_factor, (int, float)):
    fail("canton leads/view Has PV", "ROOF_FACTOR in app.py is not a plain number; the count from the data file needs it")
else:
    pv = pq.read_table(data, columns=["stage", "expansion_kwp", "roof_to_footprint", "protected", "protected_location"]).to_pandas()
    pv = pv[(pv["stage"] == "has_pv") & (pv["expansion_kwp"] >= 10) & ~(pv["roof_to_footprint"].astype("float64") > roof_factor)]
    listed = (pv["protected"].fillna(False).astype(bool) | pv["protected_location"].fillna(False).astype(bool)).to_numpy()
    for include in (False, True):
        at.session_state["t_protected"] = include
        run(at, f"canton leads/view Has PV, protected included={include}")
        # Label and value of a key figure: the label sits in a wrapper (<div class='lh'>) with an optional (i) button and its box.
        shown = [m.group(1) for h in at.get("html") if (m := re.search(r"<div class='l'>Buildings</div>(?:<button.*?</div>)?</div><div class='v'[^>]*>([0-9']+)<", str(h.value)))]
        wanted = f"{len(listed) if include else int((~listed).sum()):,}".replace(",", "'")
        if not shown:
            fail(f"canton leads/view Has PV, protected included={include}", "the key figure Buildings was not found")
        elif shown != [wanted]:
            fail(f"canton leads/view Has PV, protected included={include}", f"the view shows {', '.join(shown)} buildings, the data file gives {wanted}")
    at.session_state["t_protected"] = False

# The building page of a new build of the current year (its building number is not printed).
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

# One switch for heritage-protected buildings, the same numbers on every page (decision E-058, D-1 to D-4). In the canton and in one
# municipality, with the switch off and on: the buildings without PV and the expected first installations must be the same on Marketing
# home, Leads ("All"), Map (whole territory) and Audiences (no filter); a new campaign on the whole territory can address as many
# buildings; Areas names its number "Area forecast" and, for the whole canton with every area shown, it equals the canton's expected
# number; "Against a random pick" reads 1.0× for all buildings. The count of buildings is also checked against the data file.
def figure(at: AppTest, label: str) -> list[str]:
    """The value of the key figure `label` on the page (same markup as above)."""
    return [m.group(1) for h in at.get("html") if (m := re.search(rf"<div class='l'>{label}</div>(?:<button.*?</div>)?</div><div class='v'[^>]*>([0-9'.×–]+)<", str(h.value)))]


# New builds are left out by default; the data file has no column for them, so they are marked by the rule of load() in app.py:
# built in the last NEW_BUILD_YEARS years before the reference date (the data file may state its own number of years).
meta = json.loads(pq.read_schema(data).metadata[b"solarfinder"])
no_pv = pq.read_table(data, columns=["stage", "year_built", "municipality", "protected", "protected_location"]).to_pandas()
new_build = no_pv["year_built"].astype("float64") > int(meta["reference_date"][:4]) - meta.get("new_build_years", constant("NEW_BUILD_YEARS"))
no_pv = no_pv[(no_pv["stage"] == "no_pv") & ~new_build]
no_pv["listed"] = no_pv["protected"].fillna(False).astype(bool) | no_pv["protected_location"].fillna(False).astype(bool)
for place in (None, "Uster"):
    for include in (False, True):
        tag = f"{place or 'canton'}, protected included={include}"
        at = fresh(place, empty=True)
        at.session_state["_sticky"]["t_protected"] = include
        seen = {}
        for page, count_label in (("mhome", "Buildings without PV"), ("leads", "Matching buildings"), ("map", "Buildings without PV"), ("audiences", "Buildings")):
            at.session_state["goto"] = page
            if page == "leads":
                at.session_state["_sticky"]["l_strength"] = "All"
            run(at, f"same numbers/{tag}/{page}")
            seen[page] = (figure(at, count_label), figure(at, "Expected first installations"))
            if page in ("leads", "audiences") and figure(at, "Against a random pick") != ["1.0×"]:
                fail(f"same numbers/{tag}/{page}", f"all buildings read {figure(at, 'Against a random pick')} against a random pick, not 1.0×")
        if len({str(v) for v in seen.values()}) != 1 or any(len(c_) != 1 or len(e_) != 1 for c_, e_ in seen.values()):
            fail(f"same numbers/{tag}", f"buildings and expected numbers differ between pages: {seen}")
        part = no_pv if place is None else no_pv[no_pv["municipality"] == place]
        wanted = f"{len(part) if include else int((~part['listed']).sum()):,}".replace(",", "'")
        if seen["mhome"][0] != [wanted]:
            fail(f"same numbers/{tag}", f"Marketing home counts {seen['mhome'][0]} buildings without PV, the data file gives {wanted}")
        at.session_state["goto"] = "campaigns"
        run(at, f"same numbers/{tag}/campaigns")
        new = [b for b in at.button if b.label == "New campaign"]
        if not new:
            fail(f"same numbers/{tag}/campaigns", "the button New campaign was not found")
        else:
            new[0].click()
            run(at, f"same numbers/{tag}/campaigns new")
            reach = [m.group(1) for h in at.get("html") if (m := re.search(r"of ([0-9']+) buildings", str(h.value)))]
            if reach[:1] != seen["mhome"][0]:
                fail(f"same numbers/{tag}/campaigns", f"the campaign can address {reach} buildings, the other pages count {seen['mhome'][0]}")
        if place is None:
            at.session_state["goto"] = "areas"
            at.session_state["_sticky"]["a_min"] = 0
            run(at, f"same numbers/{tag}/areas")
            # The first match is the key figure at the top; the area profile below has a fact box of the same name.
            if figure(at, "Area forecast")[:1] != seen["mhome"][1]:
                fail(f"same numbers/{tag}/areas", f"the area forecast of all areas is {figure(at, 'Area forecast')[:1]}, the canton expects {seen['mhome'][1]}")
            if figure(at, "Expected first installations"):
                fail(f"same numbers/{tag}/areas", "Areas still calls its number Expected first installations")

# Version 5, step 1 (decision E-058).
def note_of(at: AppTest, label: str) -> list[str]:
    """The note under the key figure `label` ("" if the tile has none)."""
    out = []
    for h in at.get("html"):
        for chunk in str(h.value).split("<div class='sf-kpi")[1:]:
            if re.search(rf"<div class='l'>{re.escape(label)}</div>", chunk):
                m = re.search(r"<div class='s'[^>]*>(.*?)</div>", chunk)
                out.append(m.group(1) if m else "")
    return out


def page_text(at: AppTest) -> str:
    """All HTML and Markdown of the page as one string."""
    return " ".join(str(h.value) for h in at.get("html")) + " ".join(str(m.value) for m in at.markdown)


at = fresh()   # with the demo workspace: alerts, deals and launched campaigns
at.session_state["goto"] = "home"
run(at, "v5 sales home")
alert_notes = note_of(at, "Alerts")
if alert_notes != [] and not all(alert_notes):
    fail("v5 sales home", "the key figure Alerts has no note")
if "next 7 days" in page_text(at):
    fail("v5 sales home", "the Agenda still says next 7 days")
at.session_state["goto"] = "mhome"
run(at, "v5 marketing home")
if not note_of(at, "Reached by campaigns"):
    fail("v5 marketing home", "the key figure Reached by campaigns was not found")
at.session_state["goto"] = "leads"
run(at, "v5 leads with quick view")
if "Model: " in page_text(at):
    fail("v5 leads", "the quick view still shows the line Model: ▲ …")
# A building opened with Next starts on Overview, though the section Calculator was open for the building before.
two = [int(e) for e in rows.loc[rows["stage"] == "no_pv", "egid"].head(2)]
at.session_state["worklist"] = two
at.session_state["egid"] = two[0]
at.session_state["goto"] = "building"
run(at, "v5 building/first of two")
at.session_state["b_tab"] = "Calculator"
run(at, "v5 building/Calculator")
nxt = [b for b in at.button if b.label == "Next"]
if not nxt:
    fail("v5 building", "the button Next was not found")
else:
    nxt[0].click()
    run(at, "v5 building/Next")
    if at.session_state["egid"] != two[1] or at.session_state["b_tab"] != "Overview":
        fail("v5 building", f"Next opened section {at.session_state['b_tab']} instead of Overview")

print(f"\nDONE: {runs} runs, {len(failures)} failures")
sys.exit(1 if failures else 0)
