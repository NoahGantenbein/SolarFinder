"""Opens every page of the app without a browser and fails if any page raises an exception or shows a wrong number. Runs on
every push (.github/workflows/check_app.yml) and locally, from the repository root:

    python -B tests/smoke_test.py

Why: a push to main redeploys the public app. This catches a page that breaks after a change to app.py or to the data file,
before visitors see it. It drives the app with Streamlit's own test runner (streamlit.testing), so no browser and no server
are needed. Custom components (lists, funnel, board, calendar) are not drawn by the runner; their Python side runs.

How it works: each block below starts a session (fresh()), sets session-state keys the way the app's own buttons do (most often
"goto", the page to open on the next run), reruns the app (run()) and reads the result from the runner's element tree or the
HTML the page wrote. The app runs with "--workspace none", so it reads and writes no workspace file; only the two tests of old
workspaces name a file, in a temporary folder that is deleted afterwards.

Output: one line per run with its label and duration, "FAIL <label> | <message>" for each problem, and as the last line
"DONE: <runs> runs, <failures> failures". The exit code is 1 if there is any failure, so the workflow fails too.

Coverage, kept short so that the job stays within the 20 minutes the workflow allows:
    - a new session starts with the demo workspace (decision E-050);
    - whole canton: every page, empty workspace and demo workspace, the tabs of the building page;
    - a large city (many areas) and a small municipality (areas under 300 buildings get no number): leads with its map as dots
      and as hotspots and with one area chosen, areas;
    - the parts of decision E-054: the lead view "Neighbour got PV", the new builds switched on, the filters for buildings without
      PV and the button "Save" greyed out in the view "Best leads for PV expansion" (and usable elsewhere), and the building page
      of a new build of the current year, whose Facts tab must say where its grid operator, tariff and area come from;
    - that heritage-protected buildings follow one switch for the whole app (decision E-058, D-1): the view "Best leads for PV
      expansion" against a count from the data file (all of it, and the top 1 % by unused roof within each building type, D-5),
      and the same buildings and expected numbers on Marketing home, Leads ("All"), Audiences and a new campaign, in the
      canton and in one municipality, with the switch off and on;
    - that the area forecast is named so on Areas and adds up to the canton's expected number there (D-2), and that "Against a
      random pick" reads 1.0× for all buildings (D-4);
    - the five built-in lead views (D-5), the switches for new builds and heritage-protected buildings in every popover "More"
      and not in the sidebar, with one value for the whole app (D-1, D-7 B), and that a session or workspace of App 4 still opens:
      an old view name and an old tile name;
    - that the page Map is gone (D-6): no link to it, hotspots on the map of Leads with the buildings of the chosen square, and
      "Leads in this area" on Areas opening Leads on as many buildings as the area's profile counts;
    - Marketing (D-8, D-9): Areas without a size filter, with two orders (an App 4 order falls back) and key figures as numbers;
      Audiences built like Campaigns: open, change, rename (campaigns follow), save, plan a campaign on as many buildings, refuse a
      name already taken, delete;
    - the writing rules of version 5 (E-058): no semicolon, no dash as punctuation and no "e.g." in what the app shows, read
      from app.py by tests/check_texts.py;
    - the tests added in the last step of version 5: a building opened from the search starts on Overview, and every way to the
      building page goes through open_building(); the map of Leads draws exactly the matching buildings, also after a filter
      changes; a campaign on one city district addresses as many buildings as the data file counts there (N-3); buildings added
      to a campaign by hand are recipients (N-1); a campaign's curve never runs beyond its potential contacts and the campaign
      page has no control group (App 5.3.0, E-063); a workspace exported by App 4.4.1 loads and every
      page opens with it;
    - findings of the tenth app test (T10-…): a campaign that starts later counts nothing yet, a launched campaign cannot go back
      to Draft, a customer without roof data says so, a saved view named like a built-in one is kept under a new name, and the
      area forecast of several areas says how many small areas it counts;
    - that every key figure of Sales home, Pipeline and Customers equals the entries of its list (App 5.1.2), also after alerts
      are marked done (the figure drops by as many, no new alert comes up: App 5.1.3), in an older workspace, with another stall limit and in one municipality;
    - deal values and the money tiles (App 5.2.0, decision E-062): the default tiles of both homes in their order, the suggested
      value of a deal against the price study and a typed value kept when the size changes, the year's revenue on its tile and
      under its key figure, the parts of the sales velocity, the marketing spend and the cost per campaign against the campaigns,
      and the campaign alerts of the demo;
    - on every run: no widget gets a value both from its default and through the session state (N-4, the warning on "l_page"),
      and every tooltip of the page has the common form (one to four paragraphs, each opening with a bold keyword).
"""
from __future__ import annotations

import ast
import datetime as dt
import json
import logging
import re
import sys
import tempfile
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

# The repository root (this file is tests/smoke_test.py): app.py and data/solarfinder.parquet are found from here.
ROOT = Path(__file__).resolve().parent.parent
# The app reads its options from sys.argv. "--workspace none" keeps the test from writing any file.
sys.argv = ["app.py", "--workspace", "none"]
from streamlit.testing.v1 import AppTest  # noqa: E402  (must come after sys.argv is set)
from streamlit.elements.lib import policies  # noqa: E402

# Streamlit logs once per process when a widget gets a value both from its default and through the session state (N-4 of the
# ninth app test: "l_page"). run() resets that "once" before every run and fails on any such message.
doubled: list[str] = []


class Doubled(logging.Handler):
    """Collects the warning about a widget value set twice."""
    def emit(self, record: logging.LogRecord) -> None:
        """Called by logging for every message of Streamlit's policies module; keeps only the one about a value set twice."""
        if "created with a default value" in record.getMessage():
            doubled.append(record.getMessage())


logging.getLogger("streamlit.elements.lib.policies").addHandler(Doubled())

# The keys of every page of the app (PAGES in app.py): the nine pages of the menu (Sales and Marketing, each with its home) and the
# building and customer pages, which are opened from a list or the search, not from the menu.
PAGES = ["home", "mhome", "leads", "customers", "pipeline", "calendar", "areas", "audiences", "campaigns", "building", "customer"]
# (label of the run, message) of every problem found, and the number of runs; both are printed at the end.
failures: list[tuple[str, str]] = []
runs = 0

# Tooltips (owner's review of 4.12.2026, App 5.0.1, tightened in App 5.3.0, decision E-063): every tooltip, Streamlit's help= and the
# app's own (i) boxes, has one to three paragraphs, and each opens with a bold keyword and a colon: "**Which:** …" in Markdown,
# "<p><b>Which:</b> …</p>" in HTML.
# run() checks every tooltip of every page the test opens, the texts the app fills in from the data included, which a check of the
# source alone (tests/check_texts.py) cannot see. The one list allowed in a box is the attribution of the data sources (<ul>).
TIP_MARKDOWN = re.compile(r"^\*\*[^*\n]+:\*\* \S")
TIP_HTML = re.compile(r"^<b>[^<]+:</b> \S")
INFOBOX = re.compile(r"<div id='sf-info-\d+' popover class='sf-infobox'[^>]*>(.*?)</div>", re.S)
TIP_MAX_PARAGRAPHS = 3
tip_seen: set[str] = set()   # each text is checked and reported once, however many pages show it


def helps(node, found: list[str]) -> list[str]:
    """The help texts (tooltips) of all widgets and popovers below `node`. The runner has no accessor for them: widgets carry the text
    in proto.help, a popover in proto.popover.help (a block's proto has the oneof "type", an element's proto has none)."""
    proto = getattr(node, "proto", None)
    text = ""
    try:
        if proto is not None and proto.WhichOneof("type") == "popover":
            text = proto.popover.help
    except (AttributeError, ValueError, TypeError):   # an element's proto, or a wrapper without one
        pass
    text = text or getattr(proto, "help", "") or ""
    if isinstance(text, str) and text:
        found.append(text)
    for child in getattr(node, "children", {}).values():
        helps(child, found)
    return found


def tooltip_findings(at: AppTest) -> list[str]:
    """The tooltips of the page that break the form: no paragraph, a paragraph without its bold keyword, or more than three."""
    texts = [("help", t) for t in helps(at.main, []) + helps(at.sidebar, [])]
    texts += [("(i)", m) for h in at.get("html") for m in INFOBOX.findall(str(h.value))]
    out = []
    for kind, text in texts:
        if text in tip_seen:
            continue
        tip_seen.add(text)
        if kind == "help":
            paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
            bad = [p for p in paragraphs if not TIP_MARKDOWN.match(p)]
        else:
            body = re.sub(r"<ul.*?</ul>", "", text, flags=re.S)
            paragraphs = re.findall(r"<p>(.*?)</p>", body, re.S)
            outside = re.sub(r"<p>.*?</p>", "", body, flags=re.S).strip()
            bad = [p for p in paragraphs if not TIP_HTML.match(p)] + ([outside] if outside else [])
        if not paragraphs or bad or len(paragraphs) > TIP_MAX_PARAGRAPHS:
            out.append(f"tooltip {kind} with {len(paragraphs)} paragraphs: {(bad or [text])[0][:90]}")
    return out


def run(at: AppTest, label: str) -> None:
    """One rerun of the app; any exception on the page is recorded with the step that caused it, and so is a tooltip that breaks the
    common form (tooltip_findings())."""
    global runs
    runs += 1
    started = time.time()
    # Streamlit shows the warning about a value set twice only once per process; resetting its flag makes every run report it.
    policies._shown_default_value_warning = False
    at.run()
    for e in at.exception:
        failures.append((label, e.message))
        print("FAIL", label, "|", e.message[:300])
    for message in doubled:
        failures.append((label, message))
        print("FAIL", label, "|", message)
    doubled.clear()
    for message in tooltip_findings(at):
        failures.append((label, message))
        print("FAIL", label, "|", message)
    # No range around an expected number on any page, neither in a note nor in an (i) box (owner's wish of 5.12.2026, decision E-064).
    # The lists and boards (components) count too: the areas list showed "17 forecast (8 to 34)" (independent test of App 5.4.0, U1).
    shown = " ".join(str(h.value) for h in at.get("html")) + " ".join(e.proto.json for e in at.get("bidi_component"))
    if re.search(r"12 months · [0-9.']+–", shown) or "<b>Range:</b>" in shown or re.search(r"forecast \\?\(\d", shown):
        failures.append((label, "an expected number still shows a range"))
        print("FAIL", label, "| an expected number still shows a range")
    print(f"{label:55} {time.time() - started:5.1f} s")


def fresh(municipality: str | None = None, empty: bool = False) -> AppTest:
    """A new browser session, optionally with one municipality as the territory. A new session loads the demo workspace on its
    first run; empty=True marks that step as done, so the session starts with an empty workspace instead."""
    # default_timeout: a run that takes longer than 180 s stops the test with an error.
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

# Whole canton: every page, first with an empty workspace, then with the demo workspace (customers, deals, campaigns). "do_demo"
# loads the demo as the sidebar button "Load demo data" does; "goto" opens the page on the next run, as the menu does.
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
    for page, switches in (("leads", [("l_mode", "Map"), ("l_view", "No PV nearby yet"), ("l_dots", "Hotspots"), ("l_min", 2),
                                      ("l_area", None), ("l_dots", "Dots")]),   # None: the first area Leads offers
                           ("areas", [("a_measure", "Expected installations"), ("a_show", "Opportunity matrix")]),
                           ("mhome", [])):
        at.session_state["goto"] = page
        run(at, f"{place} {page}")
        for key, value in switches:
            if value is None:   # an area that exists in this territory: the first one after "Whole territory"
                value = at.selectbox(key=key).options[1]
            at.session_state[key] = value
            run(at, f"{place} {page}/{key}={value}")


def fail(label: str, message: str) -> None:
    """Records a wrong result found by a check (as opposed to an exception, which run() records) and prints it at once."""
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
# `count`: what the label of the popover "More" must count, the values of the steps before included (a signal filter, then the new
# builds as well, then the new builds alone).
for label, values, count in (("view Neighbour got PV", {"l_view": "Neighbour got PV", "l_newpv": True, "l_strength": "Top 20%"}, 1),
                             ("new builds on", {"t_new": True}, 2),
                             ("view Best leads for PV expansion", {"l_view": "Best leads for PV expansion", "l_newpv": False, "l_strength": "All"}, 1)):
    for key, value in values.items():
        at.session_state[key] = value
    run(at, f"canton leads/{label}")
    toggles = {t.key: t for t in at.toggle if t.key in NO_PV_ONLY}
    greyed = label.startswith("view Best leads for PV")
    if len(toggles) != len(NO_PV_ONLY):
        fail(f"canton leads/{label}", f"filters for buildings without PV found: {sorted(toggles)}")
    elif any(t.disabled != greyed for t in toggles.values()):
        fail(f"canton leads/{label}", f"filters for buildings without PV should be {'greyed out' if greyed else 'usable'}")
    elif greyed and not all("only for buildings without solar panels" in (t.help or "").lower() for t in toggles.values()):
        fail(f"canton leads/{label}", "a greyed-out filter does not say why")
    # A saved view reopens the list of buildings without PV, so "Save" is greyed out in "Best leads for PV expansion" as well.
    save = popovers(at.main, {}).get("Save")
    # The popover "More" counts the settings in it that differ from their defaults.
    more = [k for k in popovers(at.main, {}) if k.startswith("More")]
    if more != [f"More ({count})"]:
        fail(f"canton leads/{label}", f"the popover More reads {more}, not More ({count})")
    if save is None:
        fail(f"canton leads/{label}", "the button Save was not found")
    elif save[0] != greyed:
        fail(f"canton leads/{label}", f"the button Save should be {'greyed out' if greyed else 'usable'}")
    elif greyed and "only for buildings without solar panels" not in save[1].lower():
        fail(f"canton leads/{label}", "the greyed-out button Save does not say why")

# The switch "Include heritage-protected buildings" must act in "Best leads for PV expansion" too. The number of buildings the view
# shows, with the switch off and on, against a count from the data file by the rule of that view: PV, at least ROOM_MIN kWp of unused
# roof, roof data not above ROOF_FACTOR times the footprint (both read from app.py); heritage-protected buildings count only with the
# switch on. "All" shows every such building; "Top 1%" those whose rank by unused roof within their building type (1 or 2 dwellings,
# the rest), the most first and protected buildings ranked too, is at most 1 % of the type's count.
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


roof_factor, room_min = constant("ROOF_FACTOR"), constant("ROOM_MIN")
if not isinstance(roof_factor, (int, float)) or not isinstance(room_min, (int, float)):
    fail("canton leads/view PV expansion", "ROOF_FACTOR or ROOM_MIN in app.py is not a plain number; the count from the data file needs them")
else:
    pv = pq.read_table(data, columns=["stage", "building_type", "expansion_kwp", "roof_to_footprint", "protected", "protected_location"]).to_pandas()
    pv = pv[(pv["stage"] == "has_pv") & (pv["expansion_kwp"] >= room_min) & ~(pv["roof_to_footprint"].astype("float64") > roof_factor)]
    listed = (pv["protected"].fillna(False).astype(bool) | pv["protected_location"].fillna(False).astype(bool)).to_numpy()
    # Rank by unused roof within the building type, the most first, ties in file order (as room_ranks() in app.py).
    kind = pv["building_type"].isin(["1 dwelling", "2 dwellings"])
    top1 = (pv.groupby(kind)["expansion_kwp"].rank(method="first", ascending=False) / pv.groupby(kind)["expansion_kwp"].transform("size") <= 0.01).to_numpy()
    for strength in ("All", "Top 1%"):
        for include in (False, True):
            at.session_state["l_strength"] = strength
            at.session_state["t_protected"] = include
            run(at, f"canton leads/view PV expansion {strength}, protected included={include}")
            # Label and value of a key figure: the label sits in a wrapper (<div class='lh'>) with an optional (i) button and its box.
            shown = [m.group(1) for h in at.get("html") if (m := re.search(r"<div class='l'>Buildings</div>(?:<button.*?</div>)?</div><div class='v'[^>]*>([0-9']+)<", str(h.value)))]
            chosen = top1 if strength == "Top 1%" else (listed == listed)   # all of them for "All"
            wanted = f"{int(chosen.sum() if include else (chosen & ~listed).sum()):,}".replace(",", "'")
            if not shown:
                fail(f"canton leads/view PV expansion {strength}, protected included={include}", "the key figure Buildings was not found")
            elif shown != [wanted]:
                fail(f"canton leads/view PV expansion {strength}, protected included={include}", f"the view shows {', '.join(shown)} buildings, the data file gives {wanted}")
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
# home, Leads ("All") and Audiences (no filter); a new campaign on the whole territory can address as many
# buildings; Areas names its number "Area forecast" and, for the whole canton with every area shown, it equals the canton's expected
# number; "Against a random pick" reads 1.0× for all buildings. The count of buildings is also checked against the data file.
def addressable(at: AppTest) -> list[str]:
    """How many buildings the open campaign's target holds, counted as the other pages count them: the field "Potential contacts"
    (App 5.3.0, decision E-063) plus the buildings its help names as already in the pipeline (a campaign does not draw buildings with
    a sales deal, R-05 of the independent review), in the app's format, e.g. ["1'186"]."""
    for f_ in at.text_input:
        if f_.label == "Potential contacts" and f_.value not in (None, "–"):
            piped = re.search(r"([0-9']+) already in your pipeline", f_.help or "")
            n_ = int(f_.value.replace("'", "")) + (int(piped.group(1).replace("'", "")) if piped else 0)
            return [f"{n_:,}".replace(",", "'")]
    return []


def chart_frames(at_: AppTest, column: str) -> list:
    """The data of the charts on the page that have the column `column`, one DataFrame per dataset."""
    out = []
    for e in at_.get("vega_lite_chart"):
        for d in e.proto.datasets:
            frame = pa.ipc.open_stream(d.data.data).read_all().to_pandas()
            if column in frame.columns:
                out.append(frame)
    return out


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
        for page, count_label in (("mhome", "Buildings without PV"), ("leads", "Matching buildings"), ("audiences", "Buildings")):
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
            reach = addressable(at)
            if reach[:1] != seen["mhome"][0]:
                fail(f"same numbers/{tag}/campaigns", f"the campaign can address {reach} buildings, the other pages count {seen['mhome'][0]}")
        if place is None:
            at.session_state["goto"] = "areas"
            run(at, f"same numbers/{tag}/areas")
            # The first match is the key figure at the top; the area profile below has a fact box of the same name.
            if figure(at, "Area forecast")[:1] != seen["mhome"][1]:
                fail(f"same numbers/{tag}/areas", f"the area forecast of all areas is {figure(at, 'Area forecast')[:1]}, the canton expects {seen['mhome'][1]}")
            if figure(at, "Expected first installations"):
                fail(f"same numbers/{tag}/areas", "Areas still calls its number Expected first installations")

# Version 5, first step (decision E-058): Sales home (every key figure Alerts has a note, the Agenda no longer says "next 7 days"),
# Marketing home (the key figure "Reached by campaigns"), the quick view of Leads (no line on the model) and the building page
# (a building opened with Next starts on Overview).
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

# Version 5, third step (decision E-058, D-1, D-5, D-7 B): five built-in views; the switches for new builds and heritage-protected
# buildings in the popover "More" of Leads, Areas, Audiences and Campaigns, not in the sidebar, with one value for the whole app.
VIEWS = ["Best leads without PV", "Best leads for PV expansion", "Heat pump added recently", f"Neighbour got PV in {meta['pv_new_year']}", "No PV nearby yet"]
SWITCHES = {"t_new", "t_protected"}
at = fresh(empty=True)
if any(t.label == "Include new builds" for t in at.sidebar.toggle):
    fail("v5 sidebar", "the switch Include new builds is still in the sidebar")
counts = {}
for page in ("areas", "leads", "audiences", "campaigns"):
    at.session_state["goto"] = page
    run(at, f"v5 switches/{page}")
    if page == "campaigns":   # the settings of a campaign, with their popover, show once a campaign is open
        new = [b for b in at.button if b.label == "New campaign"]
        if new:
            new[0].click()
            run(at, "v5 switches/campaigns new")
    if page == "areas":   # switched on here, it must hold on every later page
        at.session_state["t_new"] = True
        run(at, "v5 switches/areas new builds on")
    found = {t.key: t.value for t in at.toggle if t.key in SWITCHES}
    if set(found) != SWITCHES:
        fail(f"v5 switches/{page}", f"switches of the whole app found: {sorted(found)}")
    elif found["t_new"] is not True:
        fail(f"v5 switches/{page}", "the new builds switched on on Areas are off here")
    if not any(k.startswith("More") for k in popovers(at.main, {})):
        fail(f"v5 switches/{page}", "the popover More was not found")
    if page == "leads":
        pills = [p.options for p in at.get("pills")]
        if not pills or list(pills[0]) != VIEWS:
            fail("v5 leads/views", f"the built-in views read {pills[:1]}")
# A session of App 4: an old view name opens the view that took its place; a saved tile under its old name still shows.
at = fresh(empty=True)
at.session_state["_sticky"]["l_view"] = "Has PV, room to expand"
at.session_state["ws"]["settings"]["tiles_marketing"] = ["Heating replaced recently by area"]
at.session_state["goto"] = "leads"
run(at, "v5 old view name")
if at.session_state["l_view"] != "Best leads for PV expansion":
    fail("v5 old view name", f"the old view opened {at.session_state['l_view']}")
at.session_state["goto"] = "mhome"
run(at, "v5 old tile name")
if "Heat pump added recently by area" not in page_text(at):
    fail("v5 old tile name", "a tile saved under its old name is gone")

# Version 5, fourth step (decision E-058, D-6): the page Map is gone, its map lives in Leads; Leads draws hotspots and lists the
# chosen square; Areas opens Leads on one area. "All" so that Leads counts every building of the area, as its profile on Areas does.
at = fresh(empty=True)
if any(link.proto.label == "Map" for link in at.sidebar.get("page_link")):
    fail("v5 map gone", "the sidebar still links to the page Map")
at.session_state["goto"] = "leads"
at.session_state["_sticky"].update(l_strength="All", l_dots="Hotspots", l_mode="Map")
run(at, "v5 leads/hotspots")
if not any("this square" in str(h.value) for h in at.get("html")):
    fail("v5 leads/hotspots", "the buildings of the chosen square are not listed")
if [n.label for n in at.number_input].count("Per square, at least") != 1:
    fail("v5 leads/hotspots", "Per square, at least is missing with hotspots")
at.session_state["l_dots"] = "Dots"
run(at, "v5 leads/dots")
if "Per square, at least" in [n.label for n in at.number_input]:
    fail("v5 leads/dots", "Per square, at least shows without hotspots")
at.session_state["goto"] = "areas"
run(at, "v5 areas")
profile = figure(at, "Buildings")[:1]   # the first fact box of the area's profile (buildings without PV)
button = [b for b in at.button if b.label == "Leads in this area"]
if not button:
    fail("v5 areas", "the button Leads in this area was not found")
else:
    button[0].click()
    run(at, "v5 areas/Leads in this area")
    if at.session_state["here"] != "leads" or figure(at, "Matching buildings") != profile:
        fail("v5 areas/Leads in this area", f"Leads shows {figure(at, 'Matching buildings')} buildings for the area, its profile {profile}")

# Version 5, fifth step (decision E-058, D-8 and D-9). Areas: no size filter, two orders, key figures as numbers. Audiences: built like
# Campaigns. The runner does not draw the lists, so the test opens an audience the way a click in a list does (s_pending).
at = fresh()
at.session_state["goto"] = "areas"
at.session_state["_sticky"]["a_measure"] = "Strong leads"   # an order of App 4 and step 4: falls back to the rate
run(at, "v5 marketing/areas")
rank = [s_ for s_ in at.get("segmented_control") if s_.label == "Rank by"]
if not rank or list(rank[0].options) != ["Per 100 buildings", "Expected installations"] or rank[0].value != "Per 100 buildings":
    fail("v5 marketing/areas", f"Rank by offers {rank[0].options if rank else None}, chosen {rank[0].value if rank else None}")
if [n.label for n in at.number_input if n.label.startswith("Hide areas")]:
    fail("v5 marketing/areas", "the size filter Hide areas below is still there")
for label in ("Best per 100 buildings", "Most installations", "Planned buildings"):
    if not figure(at, label):
        fail("v5 marketing/areas", f"{label} shows no number")
at.session_state["a_measure"] = "Expected installations"
run(at, "v5 marketing/areas expected")
# Audiences: a new audience can be neither saved without a name nor planned nor deleted.
at.session_state["goto"] = "audiences"
run(at, "v5 marketing/audiences")


def buttons(at_: AppTest) -> dict:
    """Label -> greyed out, for the buttons of the page."""
    return {b_.label: b_.disabled for b_ in at_.button}


def badge(at_: AppTest) -> list[str]:
    """The pill that says whether the open audience is saved."""
    return [p_ for p_ in ("Not saved yet", "Saved", "Unsaved changes") if any(f">{p_}<" in str(h.value) for h in at_.get("html"))]


if [buttons(at).get(k) for k in ("Save", "Plan a campaign", "Delete this audience")] != [True, True, True] or badge(at) != ["Not saved yet"]:
    fail("v5 marketing/audiences new", f"buttons {buttons(at)}, badge {badge(at)}")
# Open the demo audience (spec keys -> widget keys as in AUDIENCE_KEYS of app.py), change it, rename it, save it.
own = at.session_state["ws"]["audiences"]
first = next(iter(own))
keys = {"types": "s_type", "built": "s_built", "heating": "s_heat", "strength": "s_strength", "roof_min": "s_roof", "new_ground": "s_new", "recent_heating": "s_recent"}
at.session_state["s_pending"] = {"open": first, "widgets": {keys[k]: v for k, v in own[first].items() if k in keys}, "label": first}
run(at, "v5 marketing/audiences open")
if badge(at) != ["Saved"] or buttons(at).get("Plan a campaign") or buttons(at).get("Delete this audience") or not buttons(at).get("Save"):
    fail("v5 marketing/audiences open", f"buttons {buttons(at)}, badge {badge(at)}")
using = sum(k.get("audience") == first for k in at.session_state["ws"]["campaigns"].values())   # campaigns that aim at it
# A strength the opened audience does not have, so that the change is a change (the first demo audience of App 5.0.1 is "Top 5%").
changed_strength = "Top 1%" if own[first].get("strength") == "Top 5%" else "Top 5%"
at.session_state["s_strength"] = changed_strength
run(at, "v5 marketing/audiences change")
if badge(at) != ["Unsaved changes"] or buttons(at).get("Save") or not buttons(at).get("Plan a campaign"):
    fail("v5 marketing/audiences change", f"buttons {buttons(at)}, badge {badge(at)}")
at.text_input(key="s_name").set_value("Smoke test audience")
run(at, "v5 marketing/audiences rename")
[b for b in at.button if b.label == "Save"][0].click()
run(at, "v5 marketing/audiences save")
own = at.session_state["ws"]["audiences"]
if first in own or own.get("Smoke test audience", {}).get("strength") != changed_strength or sum(k.get("audience") == "Smoke test audience" for k in at.session_state["ws"]["campaigns"].values()) != using:
    fail("v5 marketing/audiences save", "the renamed audience, its filter or the campaigns that use it are wrong")
size = figure(at, "Buildings")
[b for b in at.button if b.label == "Plan a campaign"][0].click()
run(at, "v5 marketing/audiences plan")
reach = addressable(at)
if at.session_state["here"] != "campaigns" or reach[:1] != size[:1]:
    fail("v5 marketing/audiences plan", f"the campaign can address {reach[:1]} buildings, the audience has {size[:1]}")
# A new audience may not take the name of a saved one; the saved one can be deleted.
at.session_state["goto"] = "audiences"
at.session_state["s_pending"] = {"open": None, "widgets": {}, "label": ""}
run(at, "v5 marketing/audiences new again")
at.text_input(key="s_name").set_value("Smoke test audience")
run(at, "v5 marketing/audiences name taken")
if not buttons(at).get("Save"):
    fail("v5 marketing/audiences name taken", "Save would overwrite another audience")
at.session_state["s_pending"] = {"open": "Smoke test audience", "widgets": {"s_strength": "Top 5%", "s_recent": True}, "label": "Smoke test audience"}
run(at, "v5 marketing/audiences reopen")
[b for b in at.button if b.label == "Delete this audience"][0].click()
run(at, "v5 marketing/audiences delete")
if "Smoke test audience" in at.session_state["ws"]["audiences"] or badge(at) != ["Not saved yet"]:
    fail("v5 marketing/audiences delete", "the audience was not deleted")

# Version 5, last step. A building opened from the search starts on Overview, though Calculator was open before. The lists cannot
# be clicked in the runner, so the source is checked too: only open_building() sends the app to the building page, so that every
# way there remembers where the user came from and starts on Overview.
at = fresh()
at.session_state["goto"] = "leads"
run(at, "v5 search/leads")
egid = int(at.session_state["worklist"][0])   # the building number is not printed
at.session_state["goto"], at.session_state["egid"], at.session_state["b_tab"] = "building", int(at.session_state["worklist"][1]), "Calculator"
run(at, "v5 search/another building on Calculator")
at.sidebar.text_input(key="q").set_value(str(egid))
run(at, "v5 search/typed")
hit = [b for b in at.sidebar.button if b.key == f"hit_{egid}"]
if not hit:
    fail("v5 search", "the search did not find a building by its number")
else:
    hit[0].click()
    run(at, "v5 search/opened")
    # The building page is the one with the control "Section" (the app does not store it as "here", see the shell).
    section_ = [s_.value for s_ in at.get("segmented_control") if s_.label == "Section"]
    if at.session_state["egid"] != egid or section_ != ["Overview"]:
        fail("v5 search", f"the hit opened the section {section_} of the building page")
source = (ROOT / "app.py").read_text(encoding="utf-8")
if len(re.findall(r"goto\s*=\s*\"building\"|\[\"goto\"\]\s*=\s*\"building\"", source)) != 1:
    fail("v5 building", "another way to the building page than open_building() sets goto")


def dots(at_: AppTest) -> int:
    """Buildings drawn as dots on the map of Leads: this page's buildings and the further matches (layers "buildings" and "context")."""
    spec = json.loads(at_.get("deck_gl_json_chart")[0].proto.json)
    return sum(len(layer["data"]) for layer in spec["layers"] if layer.get("id", "").split("~")[0] in ("buildings", "context"))


# The map of Leads follows the filters: it draws as many buildings as "Matching buildings" counts, before and after a change.
at = fresh("Uster", empty=True)
at.session_state["goto"] = "leads"
at.session_state["_sticky"].update(l_mode="Map", l_dots="Dots", l_strength="Top 5%")
run(at, "v5 leads/map Top 5%")
for step, change in (("Top 5%", None), ("All", ("l_strength", "All")), ("All, with heat pump", ("l_recent", True))):
    if change:
        at.session_state[change[0]] = change[1]
        run(at, f"v5 leads/map {step}")
    drawn = f"{dots(at):,}".replace(",", "'")
    if figure(at, "Matching buildings") != [drawn]:
        fail(f"v5 leads/map {step}", f"the map draws {drawn} buildings, the list counts {figure(at, 'Matching buildings')}")

# N-3 and N-1 (findings of an earlier app test): a campaign on one city district of Zurich. Its "Potential contacts" are as many
# buildings as the data file counts there (without new builds and heritage-protected buildings); with a budget for all of them the
# curve "Expected installations by number of contacts" ends exactly there (owner's wish of 4.12.2026, decision E-063: never more
# contacts than the target holds); buildings added by hand are recipients at launch.
districts = pq.read_table(data, columns=["stage", "year_built", "area", "protected", "protected_location"]).to_pandas()
districts = districts[(districts["stage"] == "no_pv") & ~(districts["year_built"].astype("float64") > int(meta["reference_date"][:4]) - meta.get("new_build_years", constant("NEW_BUILD_YEARS")))
                      & ~(districts["protected"].fillna(False).astype(bool) | districts["protected_location"].fillna(False).astype(bool))]
at = fresh("Zürich", empty=True)
at.session_state["goto"] = "leads"
run(at, "v5 campaign areas/leads")
picked = [int(e) for e in at.session_state["worklist"]]   # the best leads of Zurich, also among the first the budget buys
at.session_state["goto"] = "campaigns"
run(at, "v5 campaign areas/campaigns")
[b for b in at.button if b.label == "New campaign"][0].click()
run(at, "v5 campaign areas/new")
kid = next(iter(at.session_state["ws"]["campaigns"]))
at.selectbox(key=f"k_target_{kid}").set_value("Areas")
run(at, "v5 campaign areas/target Areas")
area = sorted(a_ for a_ in districts.loc[districts["area"].astype(str).str.startswith("Zürich"), "area"].astype(str).unique())[0]
at.multiselect(key=f"k_areas_{kid}").set_value([area])
run(at, "v5 campaign areas/one district")
reach = addressable(at)[:1]
wanted = f"{int((districts['area'].astype(str) == area).sum()):,}".replace(",", "'")
if reach != [wanted]:
    fail("v5 campaign areas", f"the campaign on one district can address {reach} buildings, the data file counts {wanted}")
# The curve with a budget below the target: it may run further than the budget, but never beyond the potential contacts.
pool_n = int(wanted.replace("'", ""))
at.number_input(key=f"k_budget_{kid}").set_value(10_000_000)
run(at, "v5 campaign areas/budget for all")
curve_ = [f_ for f_ in chart_frames(at, "contacts") if "pick" in f_.columns]
if not curve_ or int(curve_[0]["contacts"].max()) != pool_n:
    fail("v5 campaign curve", f"with a budget for all, the curve ends at {int(curve_[0]['contacts'].max()) if curve_ else None} contacts, the target holds {pool_n}")
if figure(at, "Contacts in budget")[:1] != [wanted]:
    fail("v5 campaign potential", f"a budget for all buys {figure(at, 'Contacts in budget')}, the target holds {wanted}")
# The plan's three tiles (App 5.4.0, decision E-064): no notes, no lift against a random pick among them.
if [x for x in (note_of(at, "Contacts in budget") + note_of(at, "Expected first installations in the next 12 months") + note_of(at, "Cost per potential customer")) if x] \
        or figure(at, "Against a random pick"):
    fail("v5 campaign tiles", f"the plan's tiles carry notes or a random pick: {note_of(at, 'Contacts in budget')}, {figure(at, 'Against a random pick')}")
at.number_input(key=f"k_budget_{kid}").set_value(1000)
run(at, "v5 campaign areas/small budget")
curve_ = [f_ for f_ in chart_frames(at, "contacts") if "pick" in f_.columns]
if not curve_ or int(curve_[0]["contacts"].max()) > pool_n:
    fail("v5 campaign curve", f"the curve runs to {int(curve_[0]['contacts'].max()) if curve_ else None} contacts, the target holds {pool_n}")
# A cost with a third decimal: contacts and spending count the same Rappen, and amounts below CHF 100 show Rappen (independent test
# of App 5.3.0, U2 and U3: CHF 100 at 0.011 bought 10'000 contacts for CHF 110, and cheap channels read "CHF 0 per likely installer").
at.number_input(key=f"k_cost_{kid}").set_value(0.011)
at.number_input(key=f"k_budget_{kid}").set_value(1)
run(at, "v5 campaign cost/third decimal")
html_ = page_text(at)
row_ = re.search(r"<tr><td>This budget</td><td>([^<]+)</td>", html_)
per_ = re.search(r"<div class='l'>Cost per potential customer</div>(?:<button.*?</div>)?</div><div class='v'[^>]*>CHF ([0-9'.]+)<", html_)
if figure(at, "Contacts in budget")[:1] != [str(min(pool_n, 100))] or not row_ or float(row_.group(1).replace("'", "")) > 1:
    fail("v5 campaign cost", f"CHF 1 at CHF 0.011 per contact buys {figure(at, 'Contacts in budget')} contacts for CHF {row_.group(1) if row_ else None}")
if not per_ or (float(per_.group(1).replace("'", "")) < 100 and "." not in per_.group(1)):
    fail("v5 campaign cost", f"the cost per potential customer reads CHF {per_.group(1) if per_ else None}, without Rappen")
at.number_input(key=f"k_cost_{kid}").set_value(8.0)
at.number_input(key=f"k_budget_{kid}").set_value(1000)
run(at, "v5 campaign cost/back")
# With a budget that buys contacts again: a channel that cannot be aimed at single buildings says in the (i) of the expected number that it is an upper limit (App 5.3.1, N2
# of the independent test of App 5.3.0; since App 5.4.0 in the (i) box, not in a note); a letter does not.
for ch_, says_ in (("Social media ads", True), ("Letter", False)):
    at.selectbox(key=f"k_channel_{kid}").set_value(ch_)
    run(at, f"v5 campaign channel/{ch_}")
    tile_ = [c_ for h in at.get("html") for c_ in str(h.value).split("<div class='sf-kpi")[1:] if "<div class='l'>Expected first installations in the next 12 months</div>" in c_]
    if not tile_ or ("<b>Untargeted:</b>" in tile_[0]) != says_:
        fail("v5 campaign channel", f"on {ch_} the (i) of the expected number {'lacks' if says_ else 'has'} the note on untargeted channels")
if any(f_.label == "Control group (%)" for f_ in at.number_input) or "control group" in page_text(at).lower():
    fail("v5 campaign potential", "the campaign page still shows a control group")
at.session_state["ws"]["campaigns"][kid]["manual"] = picked
run(at, "v5 campaign hand/added by hand")
launch = [b for b in at.button if b.label == "Launch"]
if not launch:
    fail("v5 campaign hand", "the button Launch was not found")
else:
    launch[0].click()
    run(at, "v5 campaign hand/launched")
    k_ = at.session_state["ws"]["campaigns"][kid]
    if not set(picked) <= set(k_["recipients"]) or "control_group" in k_:
        fail("v5 campaign hand", f"{len(set(picked) - set(k_['recipients']))} of {len(picked)} buildings added by hand are not recipients, or a control group was drawn")

# A workspace exported by App 4.4.1 (its fields, read from an export of that version): a saved view with the filter "l_listed" of
# App 4, a saved audience, a draft campaign on it, a customer with a deal and an appointment, tiles under their old names. The
# app reads it through the checks of every imported file (clean_workspace), here from a file named with --workspace.
old = {"version": 1,
       "customers": {"c0a1b2c3d": {"id": "c0a1b2c3d", "name": "Test cooperative", "kind": "Cooperative", "contact": "", "phone": "", "email": "", "note": "",
                                   "created": "2026-11-20"}},
       "deals": {str(egid): {"stage": "Contacted", "owner": "Test", "customer": "c0a1b2c3d", "kwp": None, "note": "", "lost_reason": "", "created": "2026-11-20",
                             "stage_since": "2026-11-20", "updated": "2026-11-20"}},
       "activities": {"a0a1b2c3d": {"id": "a0a1b2c3d", "kind": "Call", "title": "First call", "date": "2026-12-10", "time": "10:00", "egid": egid,
                                    "customer": "c0a1b2c3d", "done": False, "note": "", "auto": False, "created": "2026-11-20"}},
       "audiences": {"Old audience": {"types": [], "built": [], "heating": [], "strength": "Top 5%", "roof_min": 0, "new_ground": False, "recent_heating": True}},
       "campaigns": {"k0a1b2c3d": {"id": "k0a1b2c3d", "name": "Old campaign", "status": "Draft", "channel": "Letter", "budget": 5000, "cost": 2.5, "start": "",
                                   "end": "", "target": "Audience", "areas": [], "audience": "Old audience", "manual": [], "recipients": [], "control": 10,
                                   "control_group": [], "expected": 0.0, "launched": ""}},
       "views": {"Old view": {"l_strength": "Top 5%", "l_type": [], "l_status": "Any", "l_built": "Any", "l_heat": [], "l_roof": 0, "l_new": True,
                              "l_recent": False, "l_newpv": False, "l_listed": True, "l_covered": True, "l_order": "Rank in building type"}},
       "settings": {"tiles_marketing": ["Heating replaced recently by area", "Expected installations by area"], "stall_days": 14}}
with tempfile.TemporaryDirectory() as folder:
    file = Path(folder) / "workspace_4_4_1.json"
    file.write_text(json.dumps(old), encoding="utf-8")
    sys.argv = ["app.py", "--workspace", str(file)]
    at = fresh(empty=True)
    if "Old view" not in at.session_state["ws"]["views"] or at.session_state.get("ws_error"):
        fail("v5 workspace 4.4.1", f"the workspace was not read: {at.session_state.get('ws_error', '')}")
    for page in PAGES:
        if page == "building":
            at.session_state["egid"] = egid
        if page == "customer":
            at.session_state["customer"] = "c0a1b2c3d"
        at.session_state["goto"] = page
        run(at, f"v5 workspace 4.4.1/{page}")
    # The saved view of App 4 opens with its filters; "l_listed" is no longer a filter (decision E-058, D-1).
    at.session_state["goto"] = "leads"
    run(at, "v5 workspace 4.4.1/leads again")
    at.get("pills")[0].set_value("Old view")
    run(at, "v5 workspace 4.4.1/old view")
    if (at.session_state["l_strength"], at.session_state["l_new"]) != ("Top 5%", True):
        fail("v5 workspace 4.4.1/old view", f"the saved view opened with {at.session_state['l_strength']} and l_new={at.session_state['l_new']}")
    # The draft campaign on the saved audience can address buildings.
    at.session_state["goto"] = "campaigns"
    run(at, "v5 workspace 4.4.1/campaign on the old audience")
    if not [m.group(1) for h in at.get("html") if (m := re.search(r"of ([0-9']+) buildings", str(h.value)))]:
        fail("v5 workspace 4.4.1/campaign", "the campaign on the saved audience shows no buildings it can address")
    sys.argv = ["app.py", "--workspace", "none"]

# Tenth app test, one workspace for its findings:
#   T10-02  a launched campaign cannot be set back to Draft (only "Reopen planning" does that, so that a draft is always a
#           campaign without recipients);
#   T10-01  a campaign counts only deals that moved since it started: one launched today to start in 20 days shows nothing reached
#           and nothing won, though a recipient's deal was won before;
#   T10-03  a campaign of an older version with a control group opens without it (App 5.3.0, decision E-063);
#   T10-05  a customer whose building has no roof data shows "no roof data", not "0 kWp";
#   T10-10  a saved view named like a built-in view is kept as "… (saved)"; a view saved with heritage-protected buildings says so.
roof_ = pq.read_table(data, columns=["egid", "stage", "year_built", "roof_potential_kwp", "protected", "protected_location"]).to_pandas()
roof_ = roof_[(roof_["stage"] == "no_pv") & roof_["roof_potential_kwp"].isna() & ~(roof_["year_built"].astype("float64") > int(meta["reference_date"][:4]) - meta.get("new_build_years", constant("NEW_BUILD_YEARS")))
              & ~(roof_["protected"].fillna(False).astype(bool) | roof_["protected_location"].fillna(False).astype(bool))]
bare = int(roof_["egid"].iloc[0])   # a building without roof data (not printed)
today_ = dt.date.today()
later = (today_ + dt.timedelta(days=20)).isoformat()
others_ = [int(e) for e in picked[:4]]   # four buildings of Zurich from above: recipients, an old control group, added by hand
ten = {"version": 1,
       "customers": {"c1a1b2c3d": {"id": "c1a1b2c3d", "name": "Test owner", "kind": "Owner", "contact": "", "phone": "", "email": "", "note": "", "created": "2026-11-20"}},
       "deals": {str(bare): {"stage": "New", "owner": "Test", "customer": "c1a1b2c3d", "kwp": None, "note": "", "lost_reason": "", "created": "2026-11-20", "stage_since": "2026-11-20", "updated": "2026-11-20"},
                 str(others_[0]): {"stage": "Won", "owner": "Test", "customer": "", "kwp": None, "note": "", "lost_reason": "", "created": "2026-11-01", "stage_since": "2026-11-20", "updated": "2026-11-20"}},
       "activities": {},
       "audiences": {},
       "campaigns": {"k1a1b2c3d": {"id": "k1a1b2c3d", "name": "Later campaign", "status": "Planned", "channel": "Letter", "budget": 50, "cost": 2.5, "start": later, "end": "",
                                   "target": "Whole territory", "areas": [], "audience": "", "manual": [others_[2]], "recipients": [others_[0], others_[1]], "control": 50,
                                   "control_group": [others_[2], others_[3]], "expected": 0.1, "launched": today_.isoformat()}},
       "views": {"Heat pump added recently": {"l_strength": "Top 20%", "l_recent": True},
                 "With protected": {"l_strength": "Top 5%", "l_listed": False}},
       "settings": {}}
with tempfile.TemporaryDirectory() as folder:
    file = Path(folder) / "workspace_t10.json"
    file.write_text(json.dumps(ten), encoding="utf-8")
    sys.argv = ["app.py", "--workspace", str(file)]
    at = fresh("Zürich", empty=True)
    views_ = at.session_state["ws"]["views"]
    if "Heat pump added recently (saved)" not in views_ or "Heat pump added recently" in views_:
        fail("v5 T10-10", f"a saved view named like a built-in view was not kept under a new name: {sorted(views_)}")
    at.session_state["goto"] = "campaigns"
    at.session_state["k_open"] = "k1a1b2c3d"
    run(at, "v5 T10-01/campaign starting later")
    if (figure(at, "Reached"), figure(at, "Won")) != (["0"], ["0"]):
        fail("v5 T10-01", f"a campaign that has not started shows reached {figure(at, 'Reached')} and won {figure(at, 'Won')}")
    # Since App 5.3.0 (decision E-063) the app no longer reads a control group: an older campaign with one opens without it.
    if "control group" in page_text(at).lower():
        fail("v5 T10-03", "a campaign of an older version still shows its control group")
    if "Draft" in at.selectbox(key="k_status_k1a1b2c3d").options:
        fail("v5 T10-02", "a launched campaign can be set back to Draft")
    at.session_state["goto"], at.session_state["customer"] = "customer", "c1a1b2c3d"
    run(at, "v5 T10-05/customer without roof data")
    if note_of(at, "Roof potential") != ["no roof data"]:
        fail("v5 T10-05", f"a customer whose building has no roof data shows {figure(at, 'Roof potential')} {note_of(at, 'Roof potential')}")
    at.session_state["goto"] = "leads"
    run(at, "v5 T10-10/leads")
    at.get("pills")[0].set_value("With protected")
    run(at, "v5 T10-10/view saved with protected buildings")
    if not any("saved with heritage-protected buildings" in str(i_.value) for i_ in at.info):
        fail("v5 T10-10", "a view saved with heritage-protected buildings does not say where they went")
    sys.argv = ["app.py", "--workspace", "none"]

# T10-04: the area forecast of several areas counts the small areas too (so that the canton's total stays the canton's expected
# number, checked above), and its (i) says how many small areas it counts (Winterthur, counted on the data file: buildings without
# PV, not new builds, not heritage-protected; areas under the minimum size).
at = fresh("Winterthur", empty=True)
at.session_state["goto"] = "areas"
run(at, "v5 T10-04/areas Winterthur")
wi = districts.loc[districts["area"].astype(str).str.startswith("Winterthur"), "area"].astype(str).value_counts()
small_ = int((wi < meta["area_ranges"]["too_small_below"]).sum())
if small_ and f"still counts the {small_} smaller area" not in page_text(at):
    fail("v5 T10-04", f"the (i) of the area forecast does not say that it counts {small_} smaller areas")

# Every key figure equals the entries of its list (owner's report of 4.12.2026, App 5.1.2: "if I have 8 entries under Alerts, the figure
# at the top must be 8 too"). The runner does not draw the lists, but it holds the rows each list was given (the component's data), and
# the test counts those. Sales home: "Alerts" against the rows of the tile Alerts plus its "and n more", and against "n open" in its
# head; "Appointments today" against the agenda's rows of today; "Deals in progress" and "Won in <year>" against the tile Sales
# pipeline. Pipeline: "Open deals" against the cards of the open stages, and "Without next step" against the cards without one, each
# of them amber. Customers: "Without next step" against the amber rows. In five states: the demo as loaded; every overdue alert marked
# done the way its button "Done" does it (the alert gives way, the figure follows the list); the workspace two days older (more
# alerts than the tile shows, so "and n more" counts); deals stalled after 3 days; and a session in one municipality.
def component_data(at_: AppTest, key: str) -> dict | None:
    """The data the list or board whose key starts with `key` got in the last run, or None if the page has none."""
    for e in at_.get("bidi_component"):
        if re.search(rf"-{re.escape(key)}[^-]*$", e.proto.id):
            return json.loads(e.proto.json)
    return None


def number(text) -> int:
    """A figure as the app writes it ("1'234") as a whole number."""
    return int(str(text).replace("'", ""))


def figures_match(at_: AppTest, label: str) -> None:
    """Sales home, Pipeline and Customers of the session `at_`: each key figure against the entries of its list."""
    at_.session_state["goto"] = "home"
    # The agenda opens as a calendar since App 5.4.0; the count of today's entries is read from its list view.
    at_.session_state["h_agenda_view"] = "List"
    run(at_, f"{label} sales home")
    html_ = page_text(at_)
    alert_rows = (component_data(at_, "h_alerts") or {}).get("rows", [])
    more = re.search(r"<div class='sf-note'>and (\d+) more</div>", html_)
    listed = len(alert_rows) + (number(more.group(1)) if more else 0)
    if figure(at_, "Alerts") != [str(listed)]:
        fail(f"{label} sales home", f"the key figure Alerts reads {figure(at_, 'Alerts')}, the tile lists {listed} ({len(alert_rows)} rows)")
    agenda = (component_data(at_, "h_agenda") or {}).get("rows", [])
    today_rows = sum(str(r.get("time", "")).startswith("Today") for r in agenda)
    appointments = number(figure(at_, "Appointments today")[0])
    # The agenda lists at most eight entries, today's first; more than eight today fill all eight rows.
    if today_rows != min(appointments, 8):
        fail(f"{label} sales home", f"Appointments today reads {appointments}, the agenda lists {today_rows} entries of today")
    pipe = component_data(at_, "h_pipe") or {}
    in_progress = sum(number(x["value"]) for x in pipe.get("steps", []) if x["id"] != "New")
    if figure(at_, "Deals in progress") != [str(in_progress)]:
        fail(f"{label} sales home", f"Deals in progress reads {figure(at_, 'Deals in progress')}, the tile Sales pipeline adds up to {in_progress}")
    won_box = [x["value"] for x in pipe.get("closed", []) if x["id"] == "Won"]
    if figure(at_, f"Won in {dt.date.today().year}") != won_box:
        fail(f"{label} sales home", f"Won in {dt.date.today().year} reads {figure(at_, f'Won in {dt.date.today().year}')}, the tile {won_box}")
    at_.session_state["goto"] = "pipeline"
    run(at_, f"{label} pipeline")
    cards = [k for col in (component_data(at_, "p_board_") or {}).get("columns", []) for k in col["cards"]]
    without = [k for k in cards if k["right"] in ("no next step", "not contacted yet")]
    if figure(at_, "Open deals") and figure(at_, "Open deals") != [str(len(cards))]:
        fail(f"{label} pipeline", f"Open deals reads {figure(at_, 'Open deals')}, the board holds {len(cards)} open cards")
    if figure(at_, "Without next step") and (figure(at_, "Without next step") != [str(len(without))] or not all(k["warn"] for k in without)):
        fail(f"{label} pipeline", f"Without next step reads {figure(at_, 'Without next step')}, the board marks {sum(k['warn'] for k in without)} of {len(without)} such cards amber")
    at_.session_state["goto"] = "customers"
    run(at_, f"{label} customers")
    amber = sum(bool(r.get("rwarn")) for r in (component_data(at_, "c_rows") or {}).get("rows", []))
    if figure(at_, "Without next step") and figure(at_, "Without next step") != [str(amber)]:
        fail(f"{label} customers", f"Without next step reads {figure(at_, 'Without next step')}, the list marks {amber} customers amber")


def older(workspace: dict, days: int) -> None:
    """Moves every date of the workspace's activities and deals `days` days into the past, as if the demo had been loaded earlier."""
    def back(iso):
        return (dt.date.fromisoformat(iso) - dt.timedelta(days=days)).isoformat() if iso else iso
    for a in workspace["activities"].values():
        a["date"] = back(a["date"])
    for d in workspace["deals"].values():
        for field in ("stage_since", "created", "updated"):
            d[field] = back(d.get(field))


at = fresh()
figures_match(at, "figures/demo")
at.session_state["goto"] = "home"
run(at, "figures/done before")
overdue = [r["id"] for r in (component_data(at, "h_alerts") or {}).get("rows", []) if r["chips"][0][0] == "Overdue"]
if not overdue:
    fail("figures/done", "the demo shows no overdue alert to mark done")
# An overdue activity is no next step (App 5.1.3): its deal already shows as without one, so marking it done takes its alert away
# and brings up none: the figure drops by the number marked done. (The tile lists eight rows at most, so the ids of all alerts are not at hand;
# the figure, which figures_match() holds equal to the list, is the check.)
figure_before = figure(at, "Alerts")
for aid in overdue:
    at.session_state["ws"]["activities"][aid]["done"] = True
at.session_state["goto"] = "home"
run(at, "figures/done after")
after = {r["id"] for r in (component_data(at, "h_alerts") or {}).get("rows", [])}
if after & set(overdue):
    fail("figures/overdue done", "an alert marked done is still listed")
if figure(at, "Alerts") != [str(number(figure_before[0]) - len(overdue))]:
    fail("figures/overdue done", f"Alerts went from {figure_before} to {figure(at, 'Alerts')} after {len(overdue)} marked done")
figures_match(at, "figures/overdue done")
at = fresh()
older(at.session_state["ws"], 2)
figures_match(at, "figures/two days older")
at = fresh()
at.session_state["ws"]["settings"]["stall_days"] = 3
figures_match(at, "figures/stalled after 3 days")
figures_match(fresh("Winterthur"), "figures/Winterthur")


# App 5.2.0 (decision E-062): deal values and the money tiles. The default tiles of both homes in their order; the value of a deal
# suggested from the price study and overwritten in the deal form; the year's revenue on the tile and under the key figure; the parts
# of the sales velocity against the workspace; the marketing spend against the campaigns' costs; the campaign alerts of the demo.
def tile_titles(at_: AppTest) -> list[str]:
    """The titles of the cards on the page, in their order (section() writes them)."""
    return re.findall(r"<div class='sf-h'><div class='lh'>([^<]+)", " ".join(str(h.value) for h in at_.get("html")))


def chf_short(v: float) -> str:
    """The short amount of app.py's fmt_chf(short=True), written again here: "CHF 84k", "CHF 1.2M"."""
    if abs(v) >= 1e6:
        return f"CHF {v / 1e6:.1f}M"
    return f"CHF {round(v / 1000):,}k".replace(",", "'") if abs(v) >= 1e4 else f"CHF {round(v):,}".replace(",", "'")


def price(size: float) -> float:
    """The system price of app.py's system_price, written again from the price study without VAT (decision E-062, App 5.2.1):
    1'628 × size + 5'278, rounded to CHF 100."""
    return round(1628 * size + 5278, -2) if size > 0 else 0.0


at = fresh()
at.session_state["goto"] = "home"
run(at, "money/sales home")
if tile_titles(at) != ["Agenda", "Sales pipeline", "Alerts", "Next best leads", "Revenue by month", "Sales velocity"]:
    fail("money/sales home", f"the default tiles are {tile_titles(at)}")
# The sales home after the owner's review of 5.12.2026 (App 5.4.0, decision E-064): the agenda opens as a calendar, with Calendar
# first; Revenue by month has a bare title; the (i) of Alerts says nothing about the next step, Deals in progress nothing about the
# deal value, and "Won in <year>" has none; the pool of strong leads has no note.
html_ = page_text(at)
if at.session_state["h_agenda_view"] != "Calendar":
    fail("v540/agenda", f"the agenda opens as {at.session_state['h_agenda_view']}")
if not re.search(r"<div class='sf-h'><div class='lh'>Revenue by month</div><span></span></div>", html_):
    fail("v540/revenue", "Revenue by month still has a note or an (i) box")
kpi_chunks = {re.search(r"<div class='l'>([^<]+)</div>", c_).group(1): c_ for h in at.get("html") for c_ in str(h.value).split("<div class='sf-kpi")[1:] if re.search(r"<div class='l'>([^<]+)</div>", c_)}
if "Next step:" in kpi_chunks.get("Alerts", "") or "Deal value:" in kpi_chunks.get("Deals in progress", "") or "sf-infobox" in kpi_chunks.get(f"Won in {dt.date.today().year}", "x sf-infobox"):
    fail("v540/sales figures", "an (i) box of the sales figures still has the removed paragraphs")
# The year's revenue by month against the won deals: with CHF 10'000 on every won deal, each month's bar is CHF 10'000 per deal
# marked won in that month, over the current month and the five before it.
for d in at.session_state["ws"]["deals"].values():
    if d["stage"] == "Won":
        d["value"] = 10_000
run(at, "money/sales home, won deals at CHF 10'000")
first_ = dt.date.today().replace(day=1)
months_ = set()
for i_ in range(6):
    months_.add(first_.isoformat()[:7])
    first_ = (first_ - dt.timedelta(days=1)).replace(day=1)
want_ = 10_000 * sum(d["stage"] == "Won" and str(d.get("stage_since", ""))[:7] in months_ for d in at.session_state["ws"]["deals"].values())
rev_ = [f_ for f_ in chart_frames(at, "CHF") if "month" in f_.columns]
if not rev_ or round(float(rev_[0]["CHF"].sum())) != want_:
    fail("money/revenue", f"Revenue by month adds up to {float(rev_[0]['CHF'].sum()) if rev_ else None}, the won deals of six months to {want_}")
# Sales velocity: open deals, and won of closed in the last 365 days, as the workspace holds them.
deals_ = at.session_state["ws"]["deals"]
year_ago = (dt.date.today() - dt.timedelta(days=365)).isoformat()
closed_ = [d for d in deals_.values() if d["stage"] in ("Won", "Lost") and d["stage_since"] >= year_ago]
html_ = page_text(at)
open_shown = re.search(r"<div class='l'>Open deals</div><div class='v'>([0-9']+)</div>", html_)
rate_shown = re.search(r"<div class='s'>(\d+) of (\d+) closed</div>", html_)
open_ = sum(d["stage"] not in ("Won", "Lost") for d in deals_.values())
if not (open_shown and number(open_shown.group(1)) == open_) or not (rate_shown and (int(rate_shown.group(1)), int(rate_shown.group(2))) == (sum(d["stage"] == "Won" for d in closed_), len(closed_))):
    fail("money/velocity", f"open deals {open_shown.group(1) if open_shown else None} (workspace {open_}), closed {rate_shown.groups() if rate_shown else None}")

# The deal form: the suggested value is the system price at the deal's size; a typed value is kept when the size changes; the
# suggestion typed again is not stored, so the value follows the size once more.
egid = next(int(e) for e, d in deals_.items() if d["stage"] == "Contacted")
at.session_state["egid"], at.session_state["goto"], at.session_state["b_tab"] = egid, "building", "Overview"
run(at, "money/deal form")


def form_numbers(at_: AppTest) -> dict:
    """The deal form's number fields by label."""
    return {n.label: n.value for n in at_.number_input if n.label in ("Size (kWp)", "Value (CHF)")}


def save_deal(at_: AppTest, label: str, **values) -> None:
    """Sets the deal form's fields `values` (by label) and presses Save."""
    for n in at_.number_input:
        if n.label in values:
            n.set_value(values[n.label])
    next(b for b in at_.button if b.label == "Save").click()
    run(at_, label)


f = form_numbers(at)
if f.get("Value (CHF)") != price(f.get("Size (kWp)", 0)):
    fail("money/deal form", f"the suggested value is {f.get('Value (CHF)')} for {f.get('Size (kWp)')} kWp, the price study gives {price(f.get('Size (kWp)', 0))}")
save_deal(at, "money/deal form/larger, value untouched", **{"Size (kWp)": f["Size (kWp)"] + 5})
if at.session_state["ws"]["deals"][str(egid)].get("value") is not None or form_numbers(at).get("Value (CHF)") != price(f["Size (kWp)"] + 5):
    fail("money/deal form", f"an untouched value did not follow the size: {at.session_state['ws']['deals'][str(egid)].get('value')}, field {form_numbers(at)}")
save_deal(at, "money/deal form/own value", **{"Value (CHF)": 61_000})
save_deal(at, "money/deal form/own value, smaller", **{"Size (kWp)": f["Size (kWp)"]})
if at.session_state["ws"]["deals"][str(egid)].get("value") != 61_000:
    fail("money/deal form", f"a typed value was not kept when the size changed: {at.session_state['ws']['deals'][str(egid)].get('value')}")
# A typed figure that equals the suggestion of another size stays the deal's own when the size moves there untouched (independent
# test of 4.12.2026: it was dropped).
save_deal(at, "money/deal form/typed, another size's price", **{"Value (CHF)": int(price(f["Size (kWp)"] + 5))})
save_deal(at, "money/deal form/typed, size moved there", **{"Size (kWp)": f["Size (kWp)"] + 5})
if at.session_state["ws"]["deals"][str(egid)].get("value") != int(price(f["Size (kWp)"] + 5)):
    fail("money/deal form", f"a typed figure was dropped when the size moved to one with the same price: {at.session_state['ws']['deals'][str(egid)].get('value')}")
save_deal(at, "money/deal form/back to suggested", **{"Size (kWp)": f["Size (kWp)"], "Value (CHF)": int(price(f["Size (kWp)"]))})
if at.session_state["ws"]["deals"][str(egid)].get("value") is not None:
    fail("money/deal form", "the suggested value typed again was stored as the deal's own figure")

# Marketing home: default tiles, the spend per month against the campaigns' costs (all demo campaigns lie within the six months shown),
# the cost per campaign, and the campaign alerts of the demo (the tile is an option since App 5.2.0).
at = fresh()
at.session_state["goto"] = "mhome"
run(at, "money/marketing home")
if tile_titles(at) != ["Campaigns", "Coming up", "Campaign funnel", "Where to go next", "Marketing spend by month", "Cost and deal value by campaign"]:
    fail("money/marketing home", f"the default tiles are {tile_titles(at)}")
camps = at.session_state["ws"]["campaigns"].values()
cost = {k["name"]: len(k["recipients"]) * k["cost"] if k.get("launched") else k["budget"] for k in camps}
spent = chart_frames(at, "kind")
if not spent or abs(spent[0]["CHF"].sum() - sum(cost[k["name"]] for k in camps if k.get("start"))) > 0.01:
    fail("money/spend", f"the months add up to {spent[0]['CHF'].sum() if spent else None}, the campaigns cost {sum(cost.values())}")
parts = chart_frames(at, "part")
shown_cost = {r.campaign: r.CHF for r in parts[0].itertuples() if r.part == "Cost"} if parts else {}
if not shown_cost or any(abs(v - cost[n]) > 0.01 for n, v in shown_cost.items()):
    fail("money/campaign value", f"cost by campaign {shown_cost} against {cost}")
# Findings of the independent test of 4.12.2026: two launched campaigns with one name get a row each; a recipient whose building is not
# in the data file (a newer data file) does not stop the tile; won deals without an opening date leave the sales velocity empty.
launched = [k for k in at.session_state["ws"]["campaigns"].values() if k.get("launched")]
for k in launched:
    k["name"] = "New campaign"
launched[0]["recipients"].append(999_999_999)
at.session_state["ws"]["deals"]["999999999"] = {"stage": "Won", "owner": "", "customer": "", "kwp": None, "value": None, "note": "", "lost_reason": "",
                                                 "created": launched[0]["launched"], "stage_since": dt.date.today().isoformat(), "updated": dt.date.today().isoformat()}
run(at, "money/same names, recipient outside the data")
parts = chart_frames(at, "part")
if not parts or parts[0]["campaign"].nunique() != len(launched[:5]):
    fail("money/campaign value", f"{len(launched)} launched campaigns with one name drew {parts[0]['campaign'].nunique() if parts else 0} rows")
del at.session_state["ws"]["deals"]["999999999"]
launched[0]["recipients"].pop()
for d in at.session_state["ws"]["deals"].values():
    if d["stage"] == "Won":
        d["created"] = ""
at.session_state["goto"] = "home"
run(at, "money/won deals without an opening date")
if "Shows once a deal added in this app has been won" not in page_text(at):
    fail("money/velocity", "won deals without an opening date still give a sales velocity")
at.session_state["goto"] = "mhome"
at.session_state["ws"]["settings"]["tiles_marketing"] = ["Alerts"]
run(at, "money/marketing alerts")
chips = {r["chips"][0][0] for r in (component_data(at, "h_malerts") or {}).get("rows", [])}
if not {"Ends soon", "Starts soon, not launched"} <= chips:
    fail("money/marketing alerts", f"the demo's campaign alerts are {chips}")
# Once launched, a campaign that starts later is Planned with recipients and no longer "not launched" (independent test of App 5.3.0, U5).
soon_ = [r["id"] for r in (component_data(at, "h_malerts") or {}).get("rows", []) if r["chips"][0][0] == "Starts soon, not launched"]
for id_ in soon_:
    at.session_state["ws"]["campaigns"][id_].update(recipients=launched[0]["recipients"][:1], launched=dt.date.today().isoformat(), status="Planned")
run(at, "money/marketing alerts after launch")
still_ = [r["id"] for r in (component_data(at, "h_malerts") or {}).get("rows", []) if r["id"] in soon_ and r["chips"][0][0] == "Starts soon, not launched"]
if still_:
    fail("money/marketing alerts", f"{len(still_)} launched campaigns still read 'Starts soon, not launched'")

# The writing rules of version 5 (decision E-058), checked on the source of app.py by tests/check_texts.py; each finding names its
# line. Then the summary line; the exit code tells the workflow whether anything failed.
sys.path.insert(0, str(ROOT / "tests"))
from check_texts import findings  # noqa: E402  (tests/ is not a package)
for line, rule, text in findings(ROOT / "app.py"):
    fail("v5 texts", f"app.py:{line}: {rule}: {text[:80]}")

print(f"\nDONE: {runs} runs, {len(failures)} failures")
sys.exit(1 if failures else 0)
