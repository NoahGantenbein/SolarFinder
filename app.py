"""Solarfinder: a work platform for the sales and marketing teams of solar installers and utilities in the canton of Zurich.

What it does
    Sales sees which residential buildings without solar panels are most likely to install a first PV system within the next
    12 months: leads, map, building page, customers, pipeline and calendar. Marketing sees where a campaign is worth it: areas,
    audiences and campaigns. The page "Model & data" says how good the ranking is, how to read it and where its limits are.

How it works
    The app runs no model. Notebook 03 fits the model, ranks every residential building and writes the results into one data
    file, data/solarfinder.parquet: one row per building (no address text) plus metadata (hit rates per lead-strength class,
    results of the final test, ranges per area, outlines of areas and municipalities). The app reads that file once, keeps it in
    memory for all visitors (st.cache_resource), and from then on only filters, sums and draws. That keeps it fast for users.
    `load()` checks the file against the data contract below (REQUIRED_COLUMNS, REQUIRED_META) and stops with a clear message if
    something is missing; tests/check_data.py runs the same check on every push.

    A new year changes the data file, not this code: run notebooks 01 to 03 with the new reference date, commit the new
    data/solarfinder.parquet to the main branch, and Streamlit Community Cloud redeploys the app with it.

What users enter
    Customers, deals, activities, campaigns, audiences and saved views form the "workspace". By default it lives in the browser
    session only, because on a public server all visitors share one file system. The sidebar exports it as a JSON file and imports
    it again; locally `--workspace <file>` keeps it in a file instead.

Run
    streamlit run app.py
    streamlit run app.py -- --data path/to/other.parquet              (another data file, e.g. a local one that has addresses)
    streamlit run app.py -- --workspace data/workspace_local.json     (keep the workspace in a local file; it is git-ignored)

Structure of this file (sections are marked by a line "# ---- name")
    design             colours, style sheet, number formats, small HTML pieces
    data               reading the data file, expected numbers from observed hit rates, rank within the chosen territory
    workspace          customers, deals, activities, campaigns; saving, demo workspace
    components         five small custom components (HTML, CSS, JavaScript): list, pipeline funnel, board, calendar, pipeline strip
    maps and charts    clickable maps (pydeck), shared chart helpers (Altair)
    building           pieces shared by the building page and the quick view
    Home               one dashboard for sales, one for marketing, each with tiles to choose
    Sales              leads, map, building, customers, pipeline, calendar
    Marketing          areas, audiences, campaigns
    Model & data       how good the ranking is, how to read it, data and limits
    shell              page setup, loading, sidebar (territory, search, navigation, workspace), then the chosen page runs

Version
    4.0.0  2026-12-03  First version in the repository. Slimmed from version 3.8.1 of the project folder: the preview mode for
                       test-year files and the branches for older data files are gone; the data contract is checked on load;
                       the workspace stays in the browser session unless a file is named; a notice on every page says what
                       the app cannot know (decision E-048). Versions 0.1.0 to 3.8.1 (21 Nov to 3 Dec 2026) were built in the
                       project folder; docs/project_documentation.md summarises them.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import re
import string
import sys
import uuid
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

import altair as alt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pydeck as pdk
import streamlit as st

APP_VERSION = "4.0.0"
HERE = Path(__file__).resolve().parent
# The data file the app reads unless `--data` names another one. Streamlit Community Cloud always starts the app from the root
# of the repository, so the path is built from the location of this file, not from the working directory.
DATA_FILE = HERE / "data" / "solarfinder.parquet"
MIN_SCHEMA = 7   # the data file states its schema version in its metadata; version 7 is the first with area ranges and the evaluation block
# The data contract: every column and every metadata key the app reads. `load()` refuses a data file that lacks one of them, and the
# check on every push (tests/check_data.py) reads these two lists from this file, so app and check can never disagree.
REQUIRED_COLUMNS = (
    "egid", "stage", "lat", "lon", "municipality", "district", "area", "grid_area", "p_expected", "rank_canton",
    "building_type", "dwellings", "year_built", "storeys", "footprint_m2", "roof_area_m2", "roof_yield_kwh", "roof_orientation",
    "roof_potential_kwp", "roof_to_footprint", "pv_in_hectare",
    "heating_system", "heating_source", "heating_group", "heating_year", "protected",
    "townscape", "core_zone", "tariff_rp_kwh", "pv_first_year", "pv_kwp", "expansion_kwp", "segment", "pct_segment", "class_segment",
    "r01", "r02", "r03", "r04", "r05", "r06", "r07", "r08", "r09", "ha_id", "ha_lon", "ha_lat", "year_estimated", "hp_recent", "pv_in_complex",
    "roof_shared", "protected_location", "tariff_change_1y_pct", "tariff_change_3y_pct", "pv_on_parcel")
REQUIRED_META = (
    "area_model", "area_outlines", "area_ranges", "election", "evaluation", "expected_canton", "facts_as_of", "final_test",
    "gain_curves", "gain_curves_established", "generated", "has_reasons", "heating_groups", "hp_recent_rule", "installed_since_reference_date",
    "kwp_per_m2", "learned_on", "level", "level_actual_to_expected", "level_check_2025", "lift_by_segment", "lift_by_segment_established", "looks",
    "main_measure_established_validation", "model", "model_features", "model_text", "municipality_outlines", "new_build_years",
    "outcome_year", "parcel", "performance", "planned_by_area", "pv_register_as_of", "rates", "rates_expected_year", "rates_range_years",
    "reason_levels", "reasons_compared_with", "reference_date", "removed_demolished", "reporting_delay", "schema", "segments", "tariff",
    "test_years", "test_years_by_segment", "themes", "top_of_list", "typical_kwp", "typical_kwp_year")
# The five lead strength classes, strongest first. class_of() turns a building's percentile within its building type into one of them.
CLASSES = ["Top 1%", "Top 5%", "Top 10%", "Top 20%", "Other"]
STRENGTHS = {"Top 1%": 0.01, "Top 5%": 0.05, "Top 10%": 0.10, "Top 20%": 0.20, "All": 1.0}   # cumulative: Top 10% contains Top 5% and Top 1%
# Building types used in filters and charts. The model ranks two segments, 1–2 dwellings and 3 and more, each on its own.
TYPES = ["1 dwelling", "2 dwellings", "3+ dwellings", "Other"]
# Construction periods for filters; load() gives every building one of them ("Any" is the filter value for no restriction).
BUILT = ["Any", "Before 1946", "1946–1980", "1981–2000", "Since 2001"]
# Six open stages, from the first entry to the decision; won and lost are the two ways a deal closes and stand apart from them.
STAGES = ["New", "Contacted", "Qualified", "Site visit", "Offer", "Negotiation", "Won", "Lost"]
OPEN_STAGES = STAGES[:6]
CLOSED_STAGES = STAGES[6:]
# Qualified, Site visit, Offer, Negotiation and Won: a campaign recipient counts as "qualified" once its deal is in one of these stages.
QUALIFIED_OR_FURTHER = STAGES[2:7]
# Kinds of activities. The first four are contacts with the owner: logging one as done moves a new deal to "Contacted", and the tile
# "Activities per week" counts only them. Tasks and notes are not contacts; notes never appear in the agenda or the calendar.
KINDS = ["Call", "Visit", "Meeting", "Letter", "Task", "Note"]
# Choices for customers and campaigns. The order of CAMPAIGN_STATES also sorts the campaign list (drafts first).
CUSTOMER_KINDS = ["Owner", "Property manager", "Cooperative", "Company"]
CHANNELS = ["Letter", "Door to door", "Phone", "Event"]
CAMPAIGN_STATES = ["Draft", "Planned", "Running", "Done"]
# Sort orders of the lead list; the first one is the default.
ORDERS = ["Rank in building type", "Rank overall", "Likelihood × roof"]
RADII = [1, 2, 5, 10, 20]                 # km, straight line
# Optional parts of each row in the lead list; the user picks them under "Columns", and the choice is kept in the workspace.
LEAD_COLUMNS = ["Type and year", "Roof", "Signals", "Status", "Next step"]
# On the sales home unless the user changes it: two per row, so the agenda sits above the alerts and the pipeline above the leads.
SALES_TILES = ["Agenda", "Sales pipeline", "Alerts", "Next best leads"]
# Further tiles the user can add to the sales home.
SALES_EXTRA = ["Installations per year", "Leads by strength and type", "Activities per week", "Pipeline value by stage", "Won and lost by month", "Strong leads by area", "Days in stage", "Strong leads by heating"]
# The same for the marketing home: the default tiles, then the optional ones. TILES and MTILES (section Home) map each name to the
# function that draws the tile.
MARKETING_TILES = ["Campaigns", "Coming up", "Where to go next", "Alerts"]
MARKETING_EXTRA = ["Installations per year", "Solar share by area", "Leads by strength and type", "Heating replaced recently by area", "Expected installations by area", "Untapped roof potential by area",
                   "Buildings without PV by period", "Campaign funnel"]
CHANNEL_COST = {"Letter": 2.5, "Door to door": 12.0, "Phone": 6.0, "Event": 20.0}   # CHF per contact: starting values, assumptions
NEW_BUILD_YEARS = 3    # a building counts as a new build if it was built in the last three years before the reference date
ROOF_FACTOR = 2.0      # roof data above this multiple of the footprint probably include neighbouring roofs (assumption)
MAX_DOTS = 20_000      # clickable dots on one map
RATE_YEAR_COLUMNS = ("rate_y1", "rate_y2", "rate_y3", "rate_y4")   # hit rates of the years of the range, one column per year (load)
# Swiss VAT of 8.1 %, as a factor on prices without VAT (used for the cost of a system in calculation()).
VAT = 1.081
# Defaults of the calculation for the owner, each with its source (read on 1 Dec 2026).
SOURCES = {"subsidy": "Federal one-off payment for attached systems (Energy Promotion Ordinance, Annex 2.1): CHF 360 per kW below 30 kW and CHF 300 from 30 kW; CHF 400 and CHF 340 for systems commissioned from 1 April 2027 (Federal Council, 25 Nov 2026).",
           "own": "Reference systems of the Swiss Federal Office of Energy (explanatory report on the Energy Ordinance, 19 Feb 2025): 35 % for a 15 kW system on a single-family house, 47 % for 60 kW shared in a multi-family building.",
           "cost": "Price monitoring study 2025 (EnergieSchweiz, 3 Aug 2026): cost of a rooftop system = CHF 1'628 per kW + CHF 5'278, plus 8.1 % VAT.",
           "feed_in": "Assumption between the legal minimum of 6 Rp/kWh below 30 kW (Energy Ordinance, Art. 12) and the 2026 tariff of ewz (9.5 to 13.5 Rp/kWh).",
           "tax": "In the Canton of Zurich the investment in an existing building is deductible from taxable income, after the subsidy (Zurich tax manual 30.4, 30.8). Enter the owner's marginal tax rate; 0 leaves it out."}
# Two more defaults of the calculation: the feed-in remuneration in Rp/kWh (its source is SOURCES["feed_in"]) and the yearly running
# cost as a percentage of the investment.
ASSUMPTIONS = {"feed_in_rp": 8.0, "operating_share": 1.0}
# No background map: an empty map style, handed over as text, so that nothing is loaded from the internet
EMPTY_MAP_STYLE = "data:application/json," + quote(json.dumps({"version": 8, "sources": {}, "layers": []}))

# ----------------------------------------------------------------------------------------------------- design
# Colours, the style sheet, number and date formats, and small helpers that write pieces of HTML. Every page uses them.
# Each palette has a light and a dark variant; the shell picks the variant of the viewer's theme.
#
# One blue, dark to light, for everything the model says; grey for context. Checked for both themes.
CLASS_COLOURS = {"light": {"Top 1%": "#0d366b", "Top 5%": "#1c5cab", "Top 10%": "#3987e5", "Top 20%": "#86b6ef", "Other": "#898781"},
                 "dark": {"Top 1%": "#cde2fb", "Top 5%": "#86b6ef", "Top 10%": "#3987e5", "Top 20%": "#1c5cab", "Other": "#898781"}}
# Five steps of blue for maps that show "fewer" to "more" (hotspot squares, areas); steps_legend() draws the matching legend.
RAMP = {"light": ["#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#0d366b"], "dark": ["#1c5cab", "#3987e5", "#6da7ec", "#9ec5f4", "#cde2fb"]}
# Three blues for up to three series side by side (years, horizons, groups of buildings), mostly on the page "Model & data".
YEAR_COLOURS = {"light": ["#86b6ef", "#2a78d6", "#0d366b"], "dark": ["#1c5cab", "#6da7ec", "#cde2fb"]}
# ACCENT: the blue of single-series charts, links and highlights. SUN: yellow for PV and for the chosen building. GREY: context.
ACCENT = {"light": "#2a78d6", "dark": "#3987e5"}
SUN = "#f2b632"
GREY = "#898781"
# Small grey dots on maps: buildings shown for orientation, not as leads.
CONTEXT_DOT = {"light": "#c3c2b7", "dark": "#52514e"}
# One meaning per colour, everywhere. Blue: what the model says, and what is planned. Grey: not started, context. Violet, light
# to dark: a deal moving on (contacted to negotiation). Green: won, done, running. Red: lost, overdue. Amber: needs attention.
# Yellow: has PV, this building; the building chosen on a map is yellow with a ring in the text colour. Checked for both themes, with and without colour-vision deficiency; a label always goes with it.
STAGE_PALETTE = {"light": {"New": "#b4b2aa", "Contacted": "#c2b4f0", "Qualified": "#a08ae6", "Site visit": "#7f60d6", "Offer": "#5f3dba", "Negotiation": "#3f2284", "Won": "#2fa866", "Lost": "#c9372f"},
                 "dark": {"New": "#a8a69f", "Contacted": "#5a3aa8", "Qualified": "#7654ca", "Site visit": "#9474de", "Offer": "#b49fee", "Negotiation": "#d9cdfb", "Won": "#2fa866", "Lost": "#f0756b"}}
SIGNAL_PALETTE = {"light": {"bad": "#c9372f", "warn": "#c98a0b", "good": "#2fa866", "info": "#2a78d6", "off": "#b4b2aa"}, "dark": {"bad": "#f0756b", "warn": "#e0a62a", "good": "#2fa866", "info": "#3987e5", "off": "#a8a69f"}}
STAGE_COLOURS, SIG = STAGE_PALETTE["light"], SIGNAL_PALETTE["light"]   # replaced by the palette of the theme in the shell
# Campaign status -> key of SIGNAL_PALETTE: drafts and finished campaigns grey, planned ones blue, running ones green.
STATE_KEYS = {"Draft": "off", "Planned": "info", "Running": "good", "Done": "off"}
# Fixed card, surface and text colours per theme, for what the style sheet cannot reach: outlines of map dots, chart strokes and chart text.
TOKENS = {"light": {"card": "#ffffff", "surface": "#fcfcfb", "ink": "#31302c"}, "dark": {"card": "#171614", "surface": "#171614", "ink": "#e8e6e1"}}
# Number format of Altair charts in Swiss style: apostrophe as thousands separator (9'387), point as decimal mark, CHF as currency.
SWISS = alt.Locale(number=alt.NumberLocale(decimal=".", thousands="'", grouping=[3], currency=["CHF ", ""]))


def style(theme: str) -> None:
    """Writes the app's style sheet into the page. The shell calls it once per run with the viewer's theme ("light" or "dark")."""
    # Surfaces, lines and muted text are mixed from the current text colour, so they are right in the light and in the dark theme.
    st.html(f"""<style>
    :root {{ --sf-card:color-mix(in srgb, currentColor 2.5%, transparent); --sf-line:color-mix(in srgb, currentColor 15%, transparent); --sf-muted:color-mix(in srgb, currentColor 62%, transparent);
             --sf-soft:color-mix(in srgb, currentColor 6%, transparent); --sf-accent:{ACCENT[theme]}; --sf-bad:{SIGNAL_PALETTE[theme]['bad']}; --sf-warn:{SIGNAL_PALETTE[theme]['warn']}; --sf-good:{SIGNAL_PALETTE[theme]['good']}; }}
    .block-container {{ padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1500px; }}
    [data-testid="stSidebar"] .block-container {{ padding-top: 1.2rem; }}
    .sf-brand {{ display:flex; align-items:center; gap:10px; font-size:1.25rem; font-weight:700; letter-spacing:-.01em; margin-bottom:2px; }}
    .sf-logo {{ width:22px; height:22px; border-radius:6px; background:linear-gradient(135deg,var(--sf-accent) 0 50%,{SUN} 50% 100%); display:inline-block; }}
    .sf-nav {{ font-size:.7rem; letter-spacing:.08em; text-transform:uppercase; color:var(--sf-muted); margin:12px 0 2px 2px; }}
    .sf-head {{ display:flex; justify-content:space-between; align-items:flex-end; gap:16px; flex-wrap:wrap; margin-bottom:8px; }}
    .sf-title {{ font-size:1.6rem; font-weight:700; letter-spacing:-.02em; line-height:1.15; }}
    .sf-sub {{ color:var(--sf-muted); font-size:.9rem; margin-top:2px; }}
    .sf-chips {{ display:flex; gap:6px; flex-wrap:wrap; }}
    .sf-pill {{ display:inline-flex; align-items:center; gap:6px; padding:2px 10px; border-radius:999px; font-size:.76rem; border:1px solid var(--sf-line); background:var(--sf-card); white-space:nowrap; line-height:1.5; }}
    .sf-dot {{ width:8px; height:8px; border-radius:50%; display:inline-block; }}
    .sf-kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin:2px 0 14px; }}
    .sf-kpi {{ border:1px solid var(--sf-line); border-radius:12px; padding:12px 16px 11px; background:var(--sf-card); min-width:0; }}
    .sf-kpi .l {{ font-size:.7rem; letter-spacing:.06em; text-transform:uppercase; color:var(--sf-muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .sf-kpi .v {{ font-size:1.5rem; font-weight:680; line-height:1.25; margin-top:3px; letter-spacing:-.01em; font-variant-numeric:tabular-nums; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .sf-kpi .s {{ font-size:.8rem; color:var(--sf-muted); margin-top:1px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .sf-kpi.model {{ border-top:3px solid var(--sf-accent); padding-top:10px; }}
    .sf-kpi.alert .v {{ color:var(--sf-bad); }}
    .sf-kpi.warn .v {{ color:var(--sf-warn); }}
    .sf-kpi.good .v {{ color:var(--sf-good); }}
    .sf-h {{ font-size:.98rem; font-weight:650; margin:2px 0 6px; display:flex; justify-content:space-between; align-items:baseline; gap:10px; }}
    .sf-h span {{ font-size:.78rem; font-weight:400; color:var(--sf-muted); }}
    .sf-facts {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:10px; }}
    .sf-fact {{ background:var(--sf-soft); border-radius:10px; padding:9px 12px; min-width:0; }}
    .sf-fact .l {{ font-size:.68rem; letter-spacing:.06em; text-transform:uppercase; color:var(--sf-muted); }}
    .sf-fact .v {{ font-size:.98rem; font-weight:600; margin-top:1px; overflow:hidden; text-overflow:ellipsis; }}
    .sf-fact .s {{ font-size:.78rem; color:var(--sf-muted); }}
    .sf-point {{ display:flex; gap:10px; align-items:flex-start; padding:7px 0; border-bottom:1px solid var(--sf-line); font-size:.93rem; }}
    .sf-point:last-child {{ border-bottom:none; }}
    .sf-point b {{ color:var(--sf-accent); font-weight:700; min-width:14px; }}
    .sf-note {{ color:var(--sf-muted); font-size:.8rem; }}
    .sf-legend {{ font-size:.8rem; color:var(--sf-muted); margin-top:4px; }}
    .sf-table {{ width:100%; border-collapse:collapse; font-size:.86rem; margin-bottom:12px; }}
    .sf-table th {{ text-align:left; font-size:.68rem; letter-spacing:.06em; text-transform:uppercase; color:var(--sf-muted); font-weight:500; padding:4px 8px 6px 0; border-bottom:1px solid var(--sf-line); }}
    .sf-table td {{ padding:7px 8px 7px 0; border-bottom:1px solid var(--sf-line); vertical-align:top; }}
    .sf-table td:nth-child(n+2) {{ color:var(--sf-muted); }}
    .sf-tl {{ border-left:2px solid var(--sf-line); margin-left:6px; padding:0 0 10px 14px; position:relative; font-size:.88rem; }}
    .sf-tl:before {{ content:""; position:absolute; left:-6px; top:4px; width:10px; height:10px; border-radius:50%; background:var(--c, var(--sf-muted)); }}
    .sf-tl .m {{ color:var(--sf-muted); font-size:.78rem; }}
    .sf-tl.open .t {{ font-weight:600; }}
    .sf-tl.late .m {{ color:var(--sf-bad); }}
    </style>""")


def fmt_int(x) -> str:
    """Whole number with the Swiss thousands separator, e.g. 9387.4 -> "9'387"."""
    return f"{int(round(float(x))):,}".replace(",", "'")


def fmt_count(x: float, like: float | None = None) -> str:
    """Expected counts: whole numbers from 10 upwards, one decimal below. `like` sets the style of a range by its centre."""
    return fmt_int(x) if (x if like is None else like) >= 10 else f"{x:.1f}"


def fmt_mwp(kwp: float) -> str:
    """Capacity from kWp: MWp, or GWp for whole territories."""
    return f"{kwp / 1e6:.2f} GWp" if kwp >= 1e6 else f"{kwp / 1000:.1f} MWp"


def fmt_date(iso: str, weekday: bool = False) -> str:
    """One date format everywhere: 03.12.2026, or 'Thu 03.12.' in agendas."""
    if not iso:
        return ""
    d = dt.date.fromisoformat(iso)
    return f"{d:%a %d.%m.}" if weekday else f"{d:%d.%m.%Y}"


def fmt_day(iso: str) -> str:
    """Today, Tomorrow, or the weekday with the date."""
    delta = (dt.date.fromisoformat(iso) - dt.date.today()).days
    return "Today" if delta == 0 else ("Tomorrow" if delta == 1 else ("Yesterday" if delta == -1 else fmt_date(iso, weekday=True)))


def known(x) -> bool:
    """True if `x` holds a value: not None, not pd.NA and not NaN. Used before a fact is formatted, because many register fields can be empty."""
    return x is not None and x is not pd.NA and not pd.isna(x)


def rgb(hex_colour: str) -> list[int]:
    """Hex colour to the list pydeck expects, e.g. "#2a78d6" -> [42, 120, 214]."""
    return [int(hex_colour[i:i + 2], 16) for i in (1, 3, 5)]


def pill(text: str, colour: str | None = None) -> str:
    """A small rounded label as HTML, with a coloured dot in front if `colour` is given."""
    dot = f"<span class='sf-dot' style='background:{colour}'></span>" if colour else ""
    return f"<span class='sf-pill'>{dot}{text}</span>"


def head(title: str, subtitle: str = "", chips: list[str] | None = None) -> None:
    """Page title with an optional grey subtitle on the left and pills (`chips`, HTML strings) on the right."""
    st.html(f"<div class='sf-head'><div><div class='sf-title'>{title}</div>{f'<div class=sf-sub>{subtitle}</div>' if subtitle else ''}</div><div class='sf-chips'>{''.join(chips or [])}</div></div>")


def kpis(items: list[tuple]) -> None:
    """Tiles: (label, value, note) or (label, value, note, 'model' | 'alert' | 'warn' | 'good'). A blue top edge marks figures that come from the model."""
    st.html("<div class='sf-kpis'>" + "".join(f"<div class='sf-kpi {i[3] if len(i) > 3 else ''}'><div class='l'>{i[0]}</div><div class='v' title='{tip(i[1])}'>{i[1]}</div><div class='s' title='{tip(i[2])}'>{i[2]}</div></div>" for i in items) + "</div>")


def facts(items: list[tuple[str, str, str]]) -> None:
    """A grid of small fact boxes; each item is (label, value, note)."""
    st.html("<div class='sf-facts'>" + "".join(f"<div class='sf-fact'><div class='l'>{l}</div><div class='v'>{v}</div><div class='s'>{s}</div></div>" for l, v, s in items) + "</div>")


def section(title: str, aside: str = "") -> None:
    """Heading of a card, with a short grey note on the right."""
    st.html(f"<div class='sf-h'>{title}<span>{aside}</span></div>")


def esc(text) -> str:
    """Escapes &, < and > so that text from the data file or from the workspace is shown as text, not read as HTML."""
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def tip(text) -> str:
    """Text for a title attribute in single quotes: an apostrophe (9'387) would end it. Tags are dropped and text that is already
    escaped is read back first, so that the tooltip shows the text once, as the user typed it."""
    return esc(html.unescape(re.sub(r"<[^>]*>", "", str(text)))).replace("'", "&#39;")


def md_plain(text) -> str:
    """Text for a widget label or option. Streamlit reads these as Markdown (links and images included), so every punctuation mark is
    escaped with a backslash: a saved name such as "![x](http://…)" is then shown as typed and loads nothing."""
    return "".join("\\" + ch if ch in string.punctuation else ch for ch in str(text))


def csv_bytes(frame: pd.DataFrame) -> bytes:
    """A table as CSV for a download button (use as frame.pipe(csv_bytes)). A text cell that starts with =, +, -, @, a tab or a carriage
    return could run as a formula when the file is opened in a spreadsheet, so such cells get a leading apostrophe (CSV injection)."""
    out = frame.copy()
    for col in out.columns:
        if not pd.api.types.is_numeric_dtype(out[col]):
            out[col] = out[col].map(lambda v: "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v)
    return out.to_csv(index=False).encode("utf-8")


def sticky(key: str, default):
    """Keeps a widget's value when the user leaves the page and comes back, and when the app itself changes the page
    (st.switch_page clears the state of every widget, those of the sidebar included). Use as key=sticky('name', default), without value=."""
    store = st.session_state.setdefault("_sticky", {})
    if key not in st.session_state:
        st.session_state[key] = store.get(key, default)
    store[key] = st.session_state[key]
    return key


# ----------------------------------------------------------------------------------------------------- data
# Reading the data file, and the arithmetic behind expected numbers and ranks. The data file holds the model's results; the app only adds
# what depends on the user's choices: the rank within the chosen territory and sums of hit rates over a selection. Every page uses this
# section. load() and ranks() are cached, so the heavy work runs once per data file and once per territory.
def poisson_range(mean: float, coverage: float = 0.90) -> tuple[float, float]:
    """Central range of a count that scatters randomly around `mean` (Poisson); needs no further package."""
    if mean <= 0:
        return 0.0, 0.0
    # For a large mean the normal approximation is close enough: 1.645 standard deviations on each side cover 90 %.
    if mean > 500:
        half = 1.645 * mean ** 0.5
        return max(0.0, mean - half), mean + half
    # Otherwise the exact Poisson distribution: the probability of k = 0, 1, 2, … events, built from logarithms (log k! is a running sum of
    # log k) so that large k cannot overflow, then summed to a cumulative distribution. k reaches far into the upper tail.
    k = np.arange(0, int(mean + 12 * mean ** 0.5 + 25))
    cdf = np.cumsum(np.exp(k * np.log(mean) - mean - np.cumsum(np.log(np.maximum(k, 1)))))
    # 90 % coverage leaves 5 % in each tail; e.g. a mean of 10 gives the range 5 to 15.
    tail = (1 - coverage) / 2
    return float(k[np.searchsorted(cdf, tail)]), float(k[min(np.searchsorted(cdf, 1 - tail), len(k) - 1)])


def expected(frame: pd.DataFrame) -> tuple[float, float, float]:
    """Expected first installations in a selection: observed hit rate of each building's class, summed. Range: the selection's
    total with the hit rates of each year of the range (2023 to 2025), lowest and highest, widened by random scatter. The totals
    are taken per year, not per building: a selection never had all its classes at their best or worst year at once."""
    # Central number: the sum of the buildings' hit rates; e.g. three buildings with rates 0.02, 0.05 and 0.01 -> 0.08 expected installations.
    e = float(frame["rate"].sum())
    # The same selection summed with the hit rates of each year of the range (columns rate_y1 … made by load()), and the central number.
    totals = [float(frame[c].sum()) for c in RATE_YEAR_COLUMNS if c in frame.columns] + [e]
    low, high = min(totals), max(totals)
    # The range is the wider of the two: the spread between the years and the random scatter of a count around e.
    p_low, p_high = poisson_range(e)
    return e, min(low, p_low), max(high, p_high)


def exp_text(frame: pd.DataFrame) -> tuple[str, str]:
    """The expected number of a selection and its range, formatted for a tile: the number, and "range <low> to <high>"."""
    e, low, high = expected(frame)
    return fmt_count(e), f"range {fmt_count(low, e)} to {fmt_count(high, e)}"


def level_span() -> tuple[float, float]:
    """Lowest and highest canton total with the hit rates of the last three years, each as a multiple of the central number."""
    # Canton totals per year, computed in load() with and without new builds; "central" is the total behind the expected numbers.
    # e.g. totals of 3'500 and 4'700 around a central 3'800 give (0.92, 1.24).
    ly = CTX.extras["level_years"]["all" if CTX.include_new else "established"]
    years = [v for k, v in ly.items() if k != "central"]
    return (min(years) / ly["central"], max(years) / ly["central"]) if ly["central"] > 0 and years else (1.0, 1.0)


def area_span(e: float, buildings: float) -> tuple[float, float]:
    """Range for one area (Model plan 12.11): how far areas of this size lay from what the area model expected in the validation
    years (10 % and 90 % quantile), times the level of the last three years. Below the smallest class there is no number."""
    ar = CTX.meta["area_ranges"]
    if buildings < ar["too_small_below"]:
        return np.nan, np.nan
    # The size class of the area. Classes have a "from" and a "to" number of buildings; the largest has no upper end ("to" is None).
    band = next(x for x in ar["classes"] if buildings >= x["from"] and (x["to"] is None or buildings <= x["to"]))
    # The quantiles of the size class scale the area's expected number, and the level span widens them by the spread of the market level.
    lo, hi = level_span()
    return band["low"] * e * lo, band["high"] * e * hi


def argument(name: str) -> str | None:
    """The value after a command-line option, or None. Options come after "--": streamlit run app.py -- --data other.parquet."""
    args = sys.argv[1:]
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None


def data_path() -> Path:
    """The data file: `--data <path>` if given (relative paths start at this file's folder), else data/solarfinder.parquet."""
    given = argument("--data")
    if given:
        return Path(given) if Path(given).is_absolute() else HERE / given
    return DATA_FILE


@st.cache_resource(show_spinner="Loading data …")
def load(path: str, modified: float) -> tuple[pd.DataFrame, dict, dict]:
    """Reads the data file and prepares it for all pages. Returns the buildings (one row per building, index = building number), the
    metadata written by notebook 03, and `extras`: figures derived once from the whole canton. Raises ValueError if the file breaks
    the data contract. `modified` (the file's modification time) is only part of the cache key, so that a new file is read again."""
    # The metadata travel inside the parquet file, as JSON under the key "solarfinder". Fail early and say what is wrong, instead of failing
    # later on some page with a KeyError. The messages leave out the file's path, which would show the server's folders to visitors.
    try:
        table = pq.read_table(path)
    except (OSError, ValueError) as problem:   # pyarrow raises OSError or ArrowInvalid, a ValueError
        raise ValueError("It is not a readable parquet file.") from problem
    raw = (table.schema.metadata or {}).get(b"solarfinder")
    if raw is None:
        raise ValueError("This parquet file carries no Solarfinder metadata; it was not written by notebook 03.")
    try:
        meta = json.loads(raw.decode("utf-8"))
    except ValueError as problem:
        raise ValueError("Its Solarfinder metadata are not valid JSON.") from problem
    if not isinstance(meta, dict):
        raise ValueError("Its Solarfinder metadata are not a JSON object.")
    if not _is_int(meta.get("schema", 0)) or meta.get("schema", 0) < MIN_SCHEMA:
        raise ValueError(f"This data file has schema {meta.get('schema', 0)!r}; the app needs schema {MIN_SCHEMA} or later.")
    missing = [c for c in REQUIRED_COLUMNS if c not in table.schema.names] + [f"metadata '{k}'" for k in REQUIRED_META if k not in meta]
    if missing:
        raise ValueError("This data file lacks what the app reads: " + ", ".join(missing[:12]) + (" …" if len(missing) > 12 else ""))
    frame = table.to_pandas()
    # Pages look a building up by its number and expect one row back, so the numbers must be filled in and unique.
    if frame.empty or frame["egid"].isna().any() or frame["egid"].duplicated().any():
        raise ValueError("It needs one row per building, each with its own building number (egid); this file has no rows, rows without a number or numbers that repeat.")
    # The label of a building: its address where a local data file has one, otherwise "Building <number>". The public data file has no
    # address column (decision E-048). `search` is the lower-case label for the search in the sidebar.
    building = "Building " + frame["egid"].astype(str)
    frame["label"] = (frame["address"].fillna(building) if "address" in frame.columns else building).astype(object)
    frame["search"] = frame["label"].str.lower()
    # Pages look buildings up by their building number (egid), so it becomes the index; the column stays as well.
    frame = frame.set_index("egid", drop=False)
    frame.index.name = None
    ref_year = int(meta["reference_date"][:4])
    # Hit rates per class and building type; where the data file has them, separately for new builds and all other buildings.
    # Key: (segment, class, outcome year, new build). new_build None stands for the whole class, new builds included. Value: share per year.
    rates = {(r["segment"], r["class"], int(r["outcome_year"]), r.get("new_build")): r["per_100"] / 100 for r in meta["rates"]}
    year = frame["year_built"].astype("float64")
    # New build: built in the last NEW_BUILD_YEARS years before the reference date (the data file may state its own number of years).
    frame["new_build"] = (year > ref_year - meta.get("new_build_years", NEW_BUILD_YEARS)).fillna(False).to_numpy()
    # Each building's hit rate in each year: the rate of its segment and class, separately for new builds where the file has that, else the
    # rate of the whole class. Buildings with PV have no segment and get NaN.
    keys = list(zip(frame["segment"], frame["class_segment"], frame["new_build"]))
    per_year = {y: np.array([rates.get((s, c, y, bool(n)), rates.get((s, c, y, None), np.nan)) for s, c, n in keys]) for y in sorted(set(meta["rates_range_years"]) | {meta["rates_expected_year"]})}
    level = float((meta.get("level") or {}).get("factor", 1.0))   # market level the expected numbers are set to; 1 = the hit rates as observed
    # The hit rate behind every expected number of lists, maps, audiences and campaigns: the rate of the chosen year, times the level.
    frame["rate"] = per_year[meta["rates_expected_year"]] * level
    for i, y in enumerate(meta["rates_range_years"][:len(RATE_YEAR_COLUMNS)]):
        frame[RATE_YEAR_COLUMNS[i]] = per_year[y]   # hit rate of the building's class in each year of the range, for the range of a selection
    # Construction period; buildings without a year of construction get "Unknown".
    frame["built_band"] = np.select([year < 1946, year <= 1980, year <= 2000, year > 2000], BUILT[1:], default="Unknown")
    # Expected kWp: likelihood times roof potential, for the sort order "Likelihood × roof".
    frame["kwp_score"] = (frame["rate"] * frame["roof_potential_kwp"].astype("float64")).fillna(0.0)
    # Roof data that cover more than ROOF_FACTOR times the footprint are marked as doubtful (see the constant).
    frame["doubtful_roof"] = (frame["roof_to_footprint"].astype("float64") > ROOF_FACTOR).fillna(False).to_numpy()
    # Listed: protected as a building, or protected only through its location.
    frame["listed"] = (frame["protected"].fillna(False).astype(bool) | frame["protected_location"]).to_numpy()
    # Larger buildings whose building complex already carries PV hardly ever add their own (observed 2022 to 2024).
    frame["covered"] = (frame["pv_in_complex"] & (frame["segment"] == meta["segments"][1])).to_numpy()
    # Another building on the same parcel has PV (register of today); among buildings with 1 or 2 dwellings such buildings installed about a
    # third as often in the validation years, among other residential buildings only somewhat less often (data file, "parcel").
    frame["pv_on_parcel"] = frame["pv_on_parcel"].fillna(False).astype(bool).to_numpy()
    # Set back: moved to the end of the lead list (while "PV next to it: list last" is on) and of every campaign, and left out of the tile
    # "Next best leads".
    frame["set_back"] = (frame["covered"] | frame["pv_on_parcel"]).to_numpy()
    # Share of residential buildings with PV in each municipality, for talking points and reasons.
    by_municipality = frame.groupby("municipality")["stage"].agg(lambda s: float((s == "has_pv").mean()))
    # Buildings without PV today: the ones the model ranks and expected numbers count.
    leads = (frame["stage"] == "no_pv").to_numpy()
    # Expected first installations in the canton with the hit rates of each year of the range: the level of the last years (Model plan 12.11)
    # "all" counts every building without PV, "established" leaves out new builds (the default in the sidebar). Each holds the total per
    # year of the range and the "central" total; level_span() divides them.
    level_years = {key: {int(y): float(np.nansum(per_year[y][leads & mask])) for y in meta["rates_range_years"]} | {"central": float(np.nansum(frame["rate"].to_numpy()[leads & mask]))}
                   for key, mask in (("all", np.ones(len(frame), dtype=bool)), ("established", ~frame["new_build"].to_numpy()))}
    # Figures derived once from the whole canton: PV share per municipality, median yield per kWp of roof potential (kWh), the rates and
    # the level, the number of new builds without PV, the 95th percentile of roof potential (a full roof bar in lists), the totals per year
    # and the share of heat pumps per area.
    extras = {"pv_share_municipality": by_municipality.to_dict(), "yield_per_kwp": float((frame["roof_yield_kwh"] / frame["roof_potential_kwp"]).replace([np.inf, -np.inf], np.nan).median()),
              "rates": rates, "level": level, "new_builds": int((frame["new_build"] & (frame["stage"] == "no_pv")).sum()), "roof_p95": float(frame["roof_potential_kwp"].astype("float64").quantile(0.95)),
              "level_years": level_years, "hp_share_area": frame.groupby("area")["heating_group"].agg(lambda s: float((s == "Heat pump").mean())).to_dict()}
    return frame, meta, extras


# cache_resource, not cache_data: the result is shared by all visitors and only read, so no run gets its own copy. Copies per run let
# the server's memory grow with every visit (measured 3.12.2026: about 150 MB more per new browser session).
@st.cache_resource(show_spinner=False, max_entries=12)
def ranks(path: str, modified: float, include_new: bool, column: str, chosen: tuple) -> pd.DataFrame:
    """Where a building stands among buildings of its type: in the canton and in the chosen territory. New builds only count
    if the user includes them, so the rank matches the lists. Read only: the frame is shared."""
    frame = load(path, modified)[0]
    # Only buildings without PV are ranked; new builds only if the user includes them.
    base = frame[(frame["stage"] == "no_pv") & (frame["new_build"].eq(False) | include_new)]
    out = pd.DataFrame(index=base.index)
    # Rank in the canton: the buildings of one segment ordered by the percentile the model gave them in the canton (pct_segment); "first"
    # gives ties different ranks. pct_canton = rank / size, e.g. rank 50 of 10'000 -> 0.005, which is in the Top 1 %.
    g = base.groupby("segment")["pct_segment"]
    out["rank_can"], out["size_can"] = g.rank(method="first"), g.transform("size")
    out["pct_canton"] = (out["rank_can"] / out["size_can"]).astype("float64")
    # Rank in the territory: the same within the chosen municipalities or grid areas. Without a territory it equals the rank in the canton.
    # Buildings outside the territory get NaN (no rank in it).
    part = base if not column else base[base[column].isin(chosen)]
    gp = part.groupby("segment")["pct_segment"]
    out["rank_terr"], out["size_terr"] = gp.rank(method="first").reindex(out.index), gp.transform("size").reindex(out.index)
    out["pct_terr"] = out["rank_terr"] / out["size_terr"]
    return out


def class_of(pct: pd.Series) -> np.ndarray:
    """Lead strength class from a percentile within the building type: up to 1 % "Top 1%", up to 5 % "Top 5%", up to 10 % "Top 10%",
    up to 20 % "Top 20%", else "Other"."""
    return np.select([pct <= 0.01, pct <= 0.05, pct <= 0.10, pct <= 0.20], CLASSES[:4], default="Other")


def with_ranks(frame: pd.DataFrame) -> pd.DataFrame:
    """Adds the rank the user works with: `pct` and `cls` refer to the territory or to the canton (CTX.scope)."""
    r = CTX.ranks.reindex(frame.index)
    local = CTX.scope == "territory"
    # pct, rank and size follow the chosen scope; pct_canton and pct_terr are kept for pages that need both.
    out = frame.assign(pct_canton=r["pct_canton"].to_numpy(), pct_terr=r["pct_terr"].to_numpy(), pct=r["pct_terr" if local else "pct_canton"].to_numpy(), rank=r["rank_terr" if local else "rank_can"].to_numpy(),
                       size=r["size_terr" if local else "size_can"].to_numpy())
    out["cls"] = pd.Series(class_of(out["pct"]), index=out.index, dtype=object).where(out["pct"].notna(), None)   # no class for buildings outside the ranking (new builds left out, buildings with PV)
    # Strong lead: in the Top 5 % of the chosen scope (Top 1 % included).
    out["strong"] = (out["pct"] <= 0.05).to_numpy()
    return out


@st.cache_resource(show_spinner=False, max_entries=12)
def ranked_pool(path: str, modified: float, include_new: bool, column: str, chosen: tuple, scope: str) -> pd.DataFrame:
    """The pool of the pages (buildings without PV in the territory, with their ranks, best first), built once per data file, territory,
    setting of new builds and scope, and shared by all visitors. Read only. The arguments are the cache key; the work itself reads CTX,
    which this run has set to exactly these values (territory from column and chosen, ranks, include_new, scope)."""
    return with_ranks(no_pv(CTX.territory)).sort_values("pct", kind="stable")


def no_pv(frame: pd.DataFrame, everything: bool = False) -> pd.DataFrame:
    """Buildings without PV. New builds are left out unless the user includes them: roof data are often still missing for them."""
    return frame[frame["stage"] == "no_pv"] if everything or CTX.include_new else frame[(frame["stage"] == "no_pv") & ~frame["new_build"]]


def distance_km(lat: float, lon: float, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
    """Straight-line distance (haversine)."""
    # Haversine formula on a sphere with the Earth's mean radius of 6'371 km.
    p1, p2 = np.radians(lat), np.radians(lats)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lons - lon) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def find_buildings(text: str, limit: int = 8) -> list[int]:
    """Building numbers that match a search text, at most `limit`. Digits match the start of the building number; other text matches any
    part of the label (the address, where the data file has one)."""
    text = text.strip().lower()
    if not text:
        return []
    df = CTX.df
    hits = df[df["egid"].astype(str).str.startswith(text)] if text.isdigit() else df[df["search"].str.contains(text, regex=False)]
    return [int(e) for e in hits["egid"].head(limit)]


def default_size(row: pd.Series) -> float:
    """A typical system for this building: the median first installation of its type, at most what the roof carries."""
    # The median first installation of this building type from the data file; 12 kWp if the file has none for the type.
    typical = CTX.meta["typical_kwp"].get(row["building_type"], {}).get("median_kwp", 12.0)
    # Room on the roof: the unused part for buildings with PV, the roof potential otherwise, the typical size if roof data are missing.
    room = float(row["expansion_kwp"]) if row["stage"] == "has_pv" and known(row["expansion_kwp"]) else (float(row["roof_potential_kwp"]) if known(row["roof_potential_kwp"]) else typical)
    # At least 1 kWp, rounded to 0.1 kWp.
    return float(max(1.0, min(round(room, 1), typical)))


# ----------------------------------------------------------------------------------------------------- workspace
# Everything the user enters (the "workspace"). Customers: who decides about a building; one customer can hold several buildings. Deals:
# the sales case of one building (stage, owner, customer). Activities: calls, visits, meetings, letters, tasks and notes, with date, time
# and a done mark. Campaigns, audiences, saved views and settings. One dictionary in the browser session (st.session_state); save() also
# writes it to a JSON file after every change, but only if `--workspace` names one (see workspace_path).
# The empty workspace. ws() and an import start from a deep copy of it, so every part exists even if a file lacks it.
EMPTY = {"version": 1, "customers": {}, "deals": {}, "activities": {}, "campaigns": {}, "audiences": {}, "views": {}, "settings": {}}


# Checks for a workspace that comes from outside the app: an imported file, or the workspace file named with --workspace. Such a file may
# be hand-edited, from an older version or broken; without these checks one wrong value would make a page fail later, again on every run.
# Each check returns True if the value is acceptable.
def _is_text(v) -> bool:
    return isinstance(v, str) and len(v) <= 10_000


def _is_date(v) -> bool:
    """"" or an ISO date (YYYY-MM-DD): the workspace stores dates as text, and the app compares them as text."""
    if v == "":
        return True
    try:
        return isinstance(v, str) and len(v) == 10 and dt.date.fromisoformat(v).isoformat() == v
    except ValueError:
        return False


def _is_time(v) -> bool:
    """"" or a time of day as HH:MM."""
    return v == "" or (isinstance(v, str) and len(v) == 5 and v[2] == ":" and v[:2].isdigit() and v[3:].isdigit() and int(v[:2]) < 24 and int(v[3:]) < 60)


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _number(low: float, high: float):
    """A check for a finite number between `low` and `high` (True and False do not count as numbers)."""
    return lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and low <= v <= high


def _whole(low: int, high: int):
    """A check for a whole number between `low` and `high`: number inputs with whole-number limits refuse decimals."""
    return lambda v: _is_int(v) and low <= v <= high


def _among(options):
    return lambda v: isinstance(v, (str, int)) and not isinstance(v, bool) and v in options


def _some_of(options):
    """A check for a list whose items all come from `options` (a multiselect refuses anything else)."""
    return lambda v: isinstance(v, list) and all(isinstance(x, str) and x in options for x in v)


def workspace_rules(heating: list[str]) -> dict:
    """For each part of the workspace: the fields the app reads, each with its default (used if the field is missing) and its check.
    `heating` lists the heating groups of the data file, which saved audiences and views may name."""
    text, date, flag = ("", _is_text), ("", _is_date), (False, lambda v: isinstance(v, bool))
    buildings = ([], lambda v: isinstance(v, list) and all(_is_int(x) for x in v))
    return {
        "customers": {"name": text, "kind": ("Owner", _among(CUSTOMER_KINDS)), "contact": text, "phone": text, "email": text, "note": text, "created": date, "demo": flag},
        "deals": {"stage": ("New", _among(STAGES)), "owner": text, "customer": text, "kwp": (None, lambda v: v is None or _number(0, 100_000)(v)), "note": text, "lost_reason": text,
                  "created": date, "stage_since": date, "updated": date, "demo": flag},
        "activities": {"kind": ("Note", _among(KINDS)), "title": text, "date": date, "time": ("", _is_time), "egid": (None, lambda v: v is None or _is_int(v)), "customer": text,
                       "done": flag, "note": text, "auto": flag, "created": date, "demo": flag},
        "campaigns": {"name": text, "status": ("Draft", _among(CAMPAIGN_STATES)), "channel": ("Letter", _among(CHANNELS)), "budget": (0, _number(0, 1e9)), "cost": (8.0, _number(0.1, 1e6)),
                      "start": date, "end": date, "target": ("Whole territory", _among(["Whole territory", "Areas", "Audience"])), "areas": ([], _some_of_text),
                      "audience": text, "manual": buildings, "recipients": buildings, "control": (10, _number(0, 50)), "control_group": buildings, "expected": (0.0, _number(0, 1e9)),
                      "launched": date, "deal_value": (0, _number(0, 1e9)), "demo": flag},
        "audiences": {"types": ([], _some_of(TYPES)), "built": ([], _some_of(BUILT[1:])), "heating": ([], _some_of(heating)), "strength": ("All", _among(STRENGTHS)),
                      "roof_min": (0, _whole(0, 500)), "new_ground": flag, "recent_heating": flag, "demo": flag},
        "views": {"l_strength": ("Top 5%", _among(STRENGTHS)), "l_type": ([], _some_of(TYPES)), "l_status": ("Any", _among(LEAD_STATUS)), "l_built": ("Any", _among(BUILT)),
                  "l_heat": ([], _some_of(heating)), "l_roof": (0, _whole(0, 500)), "l_new": flag, "l_recent": flag, "l_listed": (True, flag[1]), "l_covered": (True, flag[1]),
                  "l_order": (ORDERS[0], _among(ORDERS))},
    }


def _some_of_text(v) -> bool:
    """A list of names (the areas of a campaign may name areas outside the current territory)."""
    return isinstance(v, list) and all(_is_text(x) for x in v)


# Fields the app reads with .get(), so a record may lack them: they are checked if present but not added.
OPTIONAL_FIELDS = {"demo", "deal_value"}

# Settings the app reads, each with its check; other settings are kept as they are, since the app never reads them.
SETTING_RULES = {"me": _is_text, "scope": _among(["My territory", "Canton"]), "per_page": _among([10, 25, 50]), "stall_days": _whole(3, 120),
                 "lead_cols": lambda v: _some_of(LEAD_COLUMNS)(v), "tiles_sales": _some_of_text, "tiles_marketing": _some_of_text, "agenda_view": _is_text,
                 "demo": lambda v: isinstance(v, bool)}


def clean_workspace(data, heating: list[str]) -> dict:
    """Checks a workspace from outside and returns it complete: every part present, every record with the fields the app reads (missing ones
    take their default). Raises ValueError, naming the first problem, if anything has a wrong type or value; nothing is then changed."""
    if not isinstance(data, dict) or not {"customers", "deals", "activities"} <= set(data):
        raise ValueError("it is not a Solarfinder workspace (customers, deals and activities are missing)")
    out = json.loads(json.dumps(EMPTY))
    for part, fields in workspace_rules(heating).items():
        records = data.get(part, {})
        if not isinstance(records, dict):
            raise ValueError(f"'{part}' is not a set of entries")
        for key, record in records.items():
            # Keys: a deal is filed under its building number, written as digits; customers, activities and campaigns also carry their key as "id".
            if not isinstance(record, dict) or not _is_text(key) or (part == "deals" and not (key.isdigit() and str(int(key)) == key)):
                raise ValueError(f"an entry in '{part}' is not valid")
            if part in ("customers", "activities", "campaigns") and record.get("id", key) != key:
                raise ValueError(f"an entry in '{part}' carries another id than its key")
            clean = {**record}
            for name, (default, check) in fields.items():
                if name in record:
                    if not check(record[name]):
                        raise ValueError(f"the field '{name}' of an entry in '{part}' has a value the app cannot use")
                elif name not in OPTIONAL_FIELDS:
                    clean[name] = default   # a file exported by the app has every field, so its import is unchanged
            if part in ("customers", "activities", "campaigns"):
                clean["id"] = key
            out[part][key] = clean
    settings = data.get("settings", {})
    if not isinstance(settings, dict):
        raise ValueError("'settings' is not a set of entries")
    for name, check in SETTING_RULES.items():
        if name in settings and not check(settings[name]):
            raise ValueError(f"the setting '{name}' has a value the app cannot use")
    out["settings"] = dict(settings)
    return out



def workspace_path() -> Path | None:
    """Where entries are saved. Default: nowhere, they live in the browser session only. On Streamlit Community Cloud all visitors
    share one file system, so a file would mix the customers of different visitors; export and import move a workspace instead.
    Locally, `--workspace data/workspace_local.json` keeps entries in a file (the .gitignore keeps that file out of the repository)."""
    given = argument("--workspace")
    if not given or given == "none":
        return None
    return Path(given) if Path(given).is_absolute() else HERE / given


def ws() -> dict:
    """The workspace of this browser session, created on first use: from the workspace file if one is named and readable, else empty."""
    if "ws" not in st.session_state:
        path, stored = workspace_path(), None
        # A file that cannot be read or fails the checks is renamed (".unreadable" before the suffix), so that the next save does not
        # overwrite it; the sidebar shows a message, and the workspace starts empty.
        if path is not None and path.exists():
            try:
                stored = clean_workspace(json.loads(path.read_text(encoding="utf-8")), CTX.meta["heating_groups"])
            except (OSError, ValueError, RecursionError) as problem:
                aside = path.with_name(f"{path.stem}.unreadable-{dt.datetime.now():%Y%m%d-%H%M%S}{path.suffix}")
                try:
                    os.replace(path, aside)
                    st.session_state["ws_error"] = f"The workspace file could not be used ({problem}). It was kept as {aside.name}; starting with an empty workspace."
                except OSError:
                    st.session_state["ws_error"] = "The workspace file could not be used. Starting with an empty workspace."
        # A deep copy of EMPTY (through JSON) if there is no usable file.
        st.session_state["ws"] = stored or json.loads(json.dumps(EMPTY))
    return st.session_state["ws"]


def save() -> None:
    """Writes the workspace to its file if one is named. Without a file it does nothing: the session state already holds every change."""
    path = workspace_path()
    if path is None:
        return
    try:
        # Write a temporary file first and then replace the old file in one step, so an interrupted write cannot leave a broken workspace file.
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(ws(), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
        st.session_state.pop("ws_error", None)
    except OSError:
        st.session_state["ws_error"] = "Entries could not be written to the workspace file. They live in this window only."


def setting(name: str, default):
    """A user setting from the workspace (e.g. "scope", "per_page", "stall_days"), or `default` if it was never set."""
    return ws()["settings"].get(name, default)


def keep(name: str, key: str) -> None:
    """Widget callback: remember a choice in the workspace."""
    ws()["settings"][name] = st.session_state[key]
    save()


def today() -> str:
    """Today's date as ISO text (YYYY-MM-DD). The workspace stores dates as such text, so they sort and compare as strings."""
    return dt.date.today().isoformat()


def new_id(prefix: str) -> str:
    """A short random id with a prefix: "c" customer, "k" campaign, "a" activity; e.g. "k3f9a01bc" (prefix and eight characters)."""
    return f"{prefix}{uuid.uuid4().hex[:8]}"


def deal(egid) -> dict | None:
    """The deal of a building, or None. Deals are keyed by the building number as text, because JSON keys are text."""
    return ws()["deals"].get(str(int(egid)))


def stage_of(egid) -> str | None:
    """The pipeline stage of a building ("New" to "Lost"), or None if it is not in the pipeline."""
    d = deal(egid)
    return d["stage"] if d else None


def add_activity(kind: str, title: str, date: str = "", time: str = "", egid=None, customer: str = "", done: bool = False, note: str = "", auto: bool = False, demo: bool = False, store: bool = True) -> str:
    """Adds an activity and returns its id. Without a customer it takes the customer of the building's deal; a done activity without a date
    gets today. `auto` marks entries the app writes itself (stage changes); `store=False` leaves saving to the caller."""
    aid = new_id("a")
    if egid is not None and not customer:
        customer = (deal(egid) or {}).get("customer", "")
    ws()["activities"][aid] = {"id": aid, "kind": kind, "title": title, "date": date or (today() if done else ""), "time": time, "egid": int(egid) if egid is not None else None, "customer": customer, "done": bool(done),
                               "note": note, "auto": auto, "created": today(), **({"demo": True} if demo else {})}
    if store:
        save()
    return aid


def set_deal(egid, **fields) -> dict:
    """Creates the deal if the building has none. A change of stage is written to the timeline."""
    # A new deal: the owner is the user's name from the settings; its stage is set just below.
    d = ws()["deals"].setdefault(str(int(egid)), {"stage": None, "owner": setting("me", ""), "customer": "", "kwp": None, "note": "", "lost_reason": "", "created": today(), "stage_since": today()})
    old = d["stage"]
    d.update(fields)
    # Without a stage in `fields` a new deal starts as "New".
    d["stage"] = d["stage"] or "New"
    if d["stage"] != old:
        d["stage_since"] = today()
        add_activity("Note", "Added to the pipeline" if old is None else f"Stage: {old} → {d['stage']}", egid=egid, done=True, auto=True, store=False)
    d["updated"] = today()
    save()
    return d


def activities(egid=None, customer: str | None = None) -> list[dict]:
    """Sorted by date and time. For a customer: everything on the customer and on the customer's buildings."""
    def mine(a: dict) -> bool:
        """True if the activity matches the building (if one is asked for) and the customer (if one is asked for), directly or through one of
        the customer's buildings."""
        if egid is not None and a["egid"] != int(egid):
            return False
        return customer is None or a["customer"] == customer or (a["egid"] is not None and (deal(a["egid"]) or {}).get("customer") == customer)
    # Undated entries sort last ("9999"), entries without a time last within their day ("99").
    return sorted((a for a in ws()["activities"].values() if mine(a)), key=lambda a: (a["date"] or "9999", a["time"] or "99"))


def next_activity(egid) -> dict | None:
    """The earliest open activity of a building that has a date (overdue ones included), or None."""
    return next((a for a in activities(egid=egid) if not a["done"] and a["date"]), None)


def when(a: dict) -> str:
    """Date and time of an activity as text, e.g. "Today · 09:30", "Thu 03.12." or "No date"."""
    return (fmt_day(a["date"]) if a["date"] else "No date") + (f" · {a['time']}" if a["time"] else "")


def customer_name(cid: str) -> str:
    """The name of a customer, or "" if the id is empty or unknown."""
    c = ws()["customers"].get(cid)
    return c["name"] if c else ""


def buildings_of(cid: str) -> list[int]:
    """The buildings linked to a customer through their deals, as far as they are in the data file."""
    return [int(e) for e, d in ws()["deals"].items() if d.get("customer") == cid and int(e) in CTX.df.index]


def deal_kwp(egid: int) -> float:
    """The size of a deal in kWp: the size entered on the deal, else the typical size for the building (default_size)."""
    d = deal(egid) or {}
    return float(d["kwp"]) if d.get("kwp") is not None else default_size(CTX.df.loc[egid])


def alerts() -> list[dict]:
    """What needs attention: overdue activities, open deals without a next step, deals that sit too long in one stage."""
    t, out, stall = today(), [], int(setting("stall_days", 14))
    # Overdue: open and dated before today. Activities on buildings that are no longer in the data file are skipped.
    for a in activities():
        if not a["done"] and a["date"] and a["date"] < t and (a["egid"] is None or a["egid"] in CTX.df.index):
            out.append({"id": a["id"], "type": "overdue", "egid": a["egid"], "customer": a["customer"], "title": f"Overdue: {a['kind'].lower()} · {a['title'] or 'no subject'}", "when": fmt_day(a["date"]), "sort": a["date"]})
    # Open deals on buildings in the data file: no next step planned (for a new deal: no first contact planned), or longer than
    # `stall_days` in one stage (a setting: 14 days unless the user changes it on the sales home).
    for e, d in ws()["deals"].items():
        egid = int(e)
        if d["stage"] not in OPEN_STAGES or egid not in CTX.df.index:
            continue
        days = (dt.date.today() - dt.date.fromisoformat(d.get("stage_since") or t)).days
        if next_activity(egid) is None:
            first = d["stage"] == "New"   # in the pipeline, but nobody has been in touch yet
            out.append({"id": f"n{e}", "type": "first" if first else "no_next", "egid": egid, "customer": d.get("customer", ""), "title": "First contact not planned" if first else "No next step planned", "when": d["stage"], "sort": "9998"})
        if days > stall:
            out.append({"id": f"s{e}", "type": "stalled", "egid": egid, "customer": d.get("customer", ""), "title": f"{days} days in {d['stage']}", "when": d["stage"], "sort": "9999"})
    # Overdue activities first, by date; then deals without a next step ("9998"), then stalled deals ("9999").
    return sorted(out, key=lambda x: x["sort"])


def remove_demo(store: bool = True) -> None:
    """Removes everything marked as demo, any activity logged on a demo deal, and the demo flag in the settings."""
    w = ws()
    gone = {int(e) for e, d in w["deals"].items() if d.get("demo")}   # what was logged on demo deals goes with them
    w["activities"] = {k: a for k, a in w["activities"].items() if a["egid"] not in gone}
    for part in ("customers", "deals", "activities", "campaigns", "audiences"):
        w[part] = {k: v for k, v in w[part].items() if not v.get("demo")}
    w["settings"].pop("demo", None)
    if store:
        save()


# Invented names. Any likeness to real people or firms is a coincidence; every entry carries "(demo customer)".
DEMO_CUSTOMERS = [("Cooperative", "Wohnbaugenossenschaft Sonnenhang", "Petra Vontobel"), ("Property manager", "Lindenblatt Verwaltungen AG", "Marco Stauffacher"), ("Owner", "Selina Aebersold", ""), ("Owner", "Reto Zollinger", ""),
                  ("Owner", "Daniela Hürlimann", ""), ("Company", "Schreinerei Tannegg GmbH", "Urs Tannegg"), ("Owner", "Nora Wyssmann", ""), ("Owner", "Beat Rüegsegger", ""), ("Cooperative", "Baugenossenschaft Morgenwies", "Lea Brandenberger"),
                  ("Property manager", "Seerose Immobilien AG", "Jonas Kellenberger"), ("Owner", "Claudia Ineichen", ""), ("Company", "Gärtnerei Blumenau AG", "Stefan Oberholzer")]


def load_demo() -> None:
    """Invented customers, deals, appointments and campaigns on buildings of the current territory, so that the app can be shown
    with a filled dashboard. Everything is marked as demo and can be removed again."""
    remove_demo(store=False)
    w, t = ws(), dt.date.today()

    def day(n: int) -> str:
        """The ISO date `n` days from today (negative: in the past)."""
        return (t + dt.timedelta(days=n)).isoformat()

    # Buildings of the ranked pool that are not in the pipeline yet: up to six from each of the three municipalities with the most strong
    # leads, so that the demo deals lie close together. If that gives fewer than 18, simply the 18 best-ranked; with fewer than 6, no demo.
    free = CTX.pool[~CTX.pool["egid"].astype(str).isin(w["deals"])]
    towns = free[free["strong"]].groupby("municipality").size().sort_values(ascending=False).head(3).index.tolist()
    picks = [int(e) for town in towns for e in free[free["municipality"] == town]["egid"].head(6)]
    picks = picks if len(picks) >= 18 else [int(e) for e in free["egid"].head(18)]
    if len(picks) < 6:
        return
    # Spread the deals over all stages (3 New, 3 Contacted, 2 Qualified, 2 Site visit, 2 Offer, 1 Negotiation, 3 Won, 2 Lost).
    stages = (["New"] * 3 + ["Contacted"] * 3 + ["Qualified"] * 2 + ["Site visit"] * 2 + ["Offer"] * 2 + ["Negotiation"] + ["Won"] * 3 + ["Lost"] * 2)[:len(picks)]
    cids = []
    # Up to twelve invented customers with fake phone numbers and example.com email addresses.
    for i, (kind_, name_, contact_) in enumerate(DEMO_CUSTOMERS[:min(12, len(picks))]):
        cid = new_id("c")
        cids.append(cid)
        w["customers"][cid] = {"id": cid, "name": f"{name_} (demo customer)", "kind": kind_, "contact": contact_, "phone": f"+41 00 000 00 {i + 1:02d}", "email": f"contact{i + 1:02d}@example.com", "note": "Invented for the demo.",
                               "created": day(-40), "demo": True}
    # One deal per building; with more deals than customers the customers are used again from the start. Each deal gets the history its
    # stage implies: added; a first call unless it is still new; for offer, negotiation and won also a site visit and an offer letter. The
    # sixth deal (i == 5) has sat 20 days in its stage, longer than the default alert limit of 14 days.
    for i, (egid, stage) in enumerate(zip(picks, stages)):
        w["deals"][str(egid)] = {"stage": stage, "owner": "Demo", "customer": cids[i if i < len(cids) else i - len(cids)], "kwp": None, "note": "", "lost_reason": "No budget this year" if stage == "Lost" else "", "created": day(-30),
                                 "stage_since": day(-20 if i == 5 else -1 - i % 9), "updated": day(-1), "demo": True}
        add_activity("Note", "Added to the pipeline", date=day(-30), egid=egid, done=True, auto=True, demo=True, store=False)
        if stage != "New":
            add_activity("Call", "First call", date=day(-12 - i % 5), time="10:00", egid=egid, done=True, note="Interested in a first estimate.", demo=True, store=False)
        if stage in ("Offer", "Negotiation", "Won"):
            add_activity("Visit", "Site visit", date=day(-6 - i % 4), time="14:00", egid=egid, done=True, note="Roof in good condition, meter cabinet has room.", demo=True, store=False)
            add_activity("Letter", "Offer sent", date=day(-3 - i % 3), egid=egid, done=True, demo=True, store=False)
    # (deal, kind, title, days from today, time); the deals are in the order of the stages above
    # Negative offsets are open tasks in the past, so that the alerts show overdue examples too.
    plan = [(6, "Visit", "Site visit", 0, "09:30"), (10, "Meeting", "Offer review", 0, "11:00"), (3, "Call", "Call back", 0, "15:15"), (4, "Visit", "First visit", 1, "10:00"), (12, "Meeting", "Contract signing", 1, "16:00"),
            (7, "Call", "Follow-up call", 2, "09:00"), (8, "Visit", "Roof and meter check", 3, "13:30"), (11, "Meeting", "Offer review", 5, "10:30"), (0, "Call", "First call", 1, "08:30"), (1, "Call", "First call", 2, "08:45"),
            (9, "Task", "Send offer", -3, ""), (5, "Call", "Call back", -1, "")]
    for i, kind, title, offset, time in plan:
        if i < len(picks):
            add_activity(kind, title, date=day(offset), time=time, egid=picks[i], demo=True, store=False)
    # Recipients of the running demo campaign: ten of the demo deals, plus buildings with a recently replaced heating, of which every tenth
    # is held back as control group.
    recent = CTX.pool[CTX.pool["hp_recent"]]["egid"].head(300).tolist()
    others = [int(e) for e in recent if int(e) not in picks[4:14]]
    held = others[::10]   # every tenth is held back as the control group
    recipients = [int(e) for e in picks[4:14]] + [e for e in others if e not in set(held)]
    part = CTX.pool[CTX.pool["egid"].isin(recipients)]
    # Two demo campaigns: a running letter campaign with these recipients, and a planned door-to-door campaign without recipients yet.
    c1, c2 = new_id("k"), new_id("k")
    w["campaigns"][c1] = {"id": c1, "name": "Demo · Heating replaced recently", "status": "Running", "channel": "Letter", "budget": 1000, "cost": 2.5, "start": day(-10), "end": day(20), "target": "Whole territory", "areas": [], "audience": "",
                          "manual": [], "recipients": recipients, "control": 10, "control_group": held, "expected": float(part["rate"].sum()), "launched": day(-10), "demo": True}
    w["campaigns"][c2] = {"id": c2, "name": f"Demo · Door to door in {towns[0] if towns else 'the territory'}", "status": "Planned", "channel": "Door to door", "budget": 6000, "cost": 12.0, "start": day(14), "end": day(28), "target": "Whole territory",
                          "areas": [], "audience": "", "manual": [], "recipients": [], "control": 10, "control_group": [], "expected": 0.0, "launched": "", "demo": True}
    # A saved demo audience, and the flag that turns the sidebar button into "Remove demo data".
    w["audiences"]["Demo · Heating replaced recently"] = {"types": [], "built": [], "heating": [], "strength": "All", "roof_min": 0, "new_ground": False, "recent_heating": True, "demo": True}
    w["settings"]["demo"] = True
    save()


# ----------------------------------------------------------------------------------------------------- components
# Five small custom components (Streamlit components v2: HTML, CSS and JavaScript in this file). They draw lists, the pipeline board,
# the calendar, the funnel of a campaign and the pipeline strip of the sales home, and report clicks and drags back. Colours come from
# the style sheet above, so both themes work. Each component receives one dict (`data`) and answers with setTriggerValue (an event, such
# as a click, for the run it causes) or setStateValue (a value that stays, such as the ticked rows); Python reads both with got().
# JavaScript helper E(s), included in every component: turns & < > and both kinds of quote marks into HTML entities, so that text from
# the data file or the workspace is shown as text.
_ESC = "const E = s => String(s ?? '').replace(/[&<>\"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c]));"
# CSS shared by all components. Each component is a size container, so the @container rules below adapt it to narrow columns.
_BASE_CSS = ":host{display:block;container-type:inline-size} .root{font-size:.86rem;line-height:1.4} .empty{color:var(--sf-muted);padding:12px 4px;font-size:.84rem}"

# Component "sf_rows", used through rows() below: a designed list. data["rows"] holds one dict per row with an id and, optionally, n
# (number on the left), time, title, sub (grey second line), chips ([text, colour, "soft"]), bar ([share from 0 to 1, label]), right (text
# on the right; rbad and rwarn colour it red or amber) and actions ([key, label] buttons). Further keys of `data`: sel (id of the
# highlighted row), checks (tick boxes), actions (buttons on every row), empty (text when there are no rows) and dense. In narrow columns
# the bar and the soft chips are hidden. It sends back "pick" (id of a clicked row) and "act" ({id, a}: a clicked button) as events, and
# "checked" (the ticked ids) as state.
ROWS_CSS = _BASE_CSS + """
.row{display:flex;align-items:center;gap:12px;padding:8px 12px;border:1px solid var(--sf-line);border-radius:10px;background:var(--sf-card);margin-bottom:6px;cursor:pointer;min-width:0;overflow:hidden}
@container (max-width: 560px){.bar{display:none} .time{flex-basis:96px}}
@container (max-width: 430px){.chip.soft{display:none} .right{min-width:0} .row{gap:8px}}
.row:hover{border-color:var(--sf-accent)} .row.sel{border-color:var(--sf-accent);box-shadow:inset 3px 0 0 var(--sf-accent)}
.dense .row{padding:5px 10px;margin-bottom:4px}
.n{min-width:24px;color:var(--sf-muted);font-variant-numeric:tabular-nums;text-align:right}
.time{flex:0 0 118px;color:var(--sf-muted);font-variant-numeric:tabular-nums;white-space:nowrap;font-size:.8rem}
.main{flex:1 1 110px;min-width:100px} .t{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.s{color:var(--sf-muted);font-size:.78rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chips{display:flex;gap:5px;flex-wrap:nowrap;justify-content:flex-start;flex:0 0 auto;overflow:hidden;max-width:60%}
.chip{display:inline-flex;align-items:center;gap:5px;padding:1px 8px;border-radius:999px;font-size:.72rem;border:1px solid var(--sf-line);white-space:nowrap;line-height:1.5}
.chip i{width:7px;height:7px;border-radius:50%;display:inline-block} .chip.soft{border-color:transparent;background:var(--sf-soft)}
.bar{flex:0 0 86px} .bl{font-size:.72rem;color:var(--sf-muted);margin-bottom:3px;white-space:nowrap}
.bt{height:4px;border-radius:2px;background:var(--sf-soft)} .bt div{height:4px;border-radius:2px;background:var(--sf-accent)}
.right{flex:0 0 auto;min-width:74px;text-align:right;color:var(--sf-muted);font-size:.78rem;white-space:nowrap} .right.rw{color:var(--sf-warn)} .right.rb{color:var(--sf-bad)}
.acts{display:flex;gap:6px}
button{font:inherit;font-size:.74rem;color:inherit;background:transparent;border:1px solid var(--sf-line);border-radius:7px;padding:2px 9px;cursor:pointer;white-space:nowrap}
button:hover{border-color:var(--sf-accent);color:var(--sf-accent)}
input{accent-color:var(--sf-accent);width:15px;height:15px;cursor:pointer;flex:0 0 auto}
"""
ROWS_JS = """export default function(component) {
  const { data, setTriggerValue, setStateValue, parentElement } = component;
  """ + _ESC + """
  const root = parentElement.querySelector('.root'); const d = data || {}; const rows = d.rows || [];
  root.className = 'root' + (d.dense ? ' dense' : '');
  if (!rows.length) { root.innerHTML = `<div class="empty">${E(d.empty)}</div>`; return; }
  const ids = new Set(rows.map(r => r.id));
  const checked = new Set([...(root.__checked || [])].filter(x => ids.has(x))); root.__checked = checked;
  root.innerHTML = rows.map((r, i) => {
    const chips = (r.chips || []).map(c => `<span class="chip ${E(c[2] || '')}">${c[1] ? `<i style="background:${E(c[1])}"></i>` : ''}${E(c[0])}</span>`).join('');
    const bar = r.bar ? `<div class="bar"><div class="bl">${E(r.bar[1])}</div><div class="bt"><div style="width:${Math.round(100 * Math.max(0.02, Math.min(1, r.bar[0])))}%"></div></div></div>` : '';
    const acts = (d.actions || []).concat(r.actions || []).map(a => `<button data-a="${E(a[0])}">${E(a[1])}</button>`).join('');
    return `<div class="row${r.id === d.sel ? ' sel' : ''}" data-i="${i}">` + (d.checks ? `<input type="checkbox" ${checked.has(r.id) ? 'checked' : ''} aria-label="Select">` : '') +
      (r.n != null ? `<span class="n">${E(r.n)}</span>` : '') + (r.time != null ? `<span class="time">${E(r.time)}</span>` : '') +
      `<div class="main"><div class="t">${E(r.title)}</div>${r.sub ? `<div class="s">${E(r.sub)}</div>` : ''}</div>` + (chips ? `<div class="chips">${chips}</div>` : '') + bar +
      (r.right ? `<div class="right${r.rbad ? ' rb' : (r.rwarn ? ' rw' : '')}">${E(r.right)}</div>` : '') + (acts ? `<div class="acts">${acts}</div>` : '') + `</div>`;
  }).join('');
  root.querySelectorAll('.row').forEach(el => {
    const id = rows[Number(el.getAttribute('data-i'))].id;
    el.onclick = ev => {
      const t = ev.target;
      if (t.tagName === 'INPUT') { if (t.checked) checked.add(id); else checked.delete(id); setStateValue('checked', Array.from(checked)); return; }
      if (t.tagName === 'BUTTON') { setTriggerValue('act', { id: id, a: t.getAttribute('data-a') }); return; }
      root.querySelectorAll('.row.sel').forEach(x => x.classList.remove('sel')); el.classList.add('sel');
      setTriggerValue('pick', id);
    };
  });
}"""

# Component "sf_funnel" (C_FUNNEL, results of a launched campaign): one horizontal bar per step. data["stages"] holds id, label, note,
# value, sub, w (bar width from 0 to 1) and color; a stage with pool set is drawn striped. It sends back "pick" (id of a clicked step),
# which the campaign page does not use.
FUNNEL_CSS = _BASE_CSS + """
@container (max-width: 430px){.st{grid-template-columns:120px 1fr 84px!important} .l span{display:none!important}}
.st{display:grid;grid-template-columns:190px 1fr 104px;align-items:center;gap:10px;padding:5px 6px;border-radius:8px;cursor:pointer}
.st:hover{background:var(--sf-soft)} .l{font-weight:600} .l span,.v span{display:block;font-weight:400;font-size:.74rem;color:var(--sf-muted)}
.track{display:flex;justify-content:center} .fill{height:26px;border-radius:6px;min-width:10px}
.pool .fill{background:repeating-linear-gradient(135deg,var(--sf-accent) 0 6px,transparent 6px 10px)!important;opacity:.55}
.pool{border-bottom:1px dashed var(--sf-line);border-radius:8px 8px 0 0;margin-bottom:4px;padding-bottom:9px}
.v{text-align:right;font-weight:650;font-variant-numeric:tabular-nums}
"""
FUNNEL_JS = """export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  """ + _ESC + """
  const root = parentElement.querySelector('.root'); const stages = (data || {}).stages || [];
  root.innerHTML = stages.map(s => `<div class="st${s.pool ? ' pool' : ''}" data-id="${E(s.id)}"><div class="l">${E(s.label)}<span>${E(s.note)}</span></div>` +
    `<div class="track"><div class="fill" style="width:${Math.max(2, Math.round(100 * s.w))}%;background:${E(s.color)}"></div></div><div class="v">${E(s.value)}<span>${E(s.sub)}</span></div></div>`).join('');
  root.querySelectorAll('.st').forEach(el => el.onclick = () => setTriggerValue('pick', el.getAttribute('data-id')));
}"""

# Component "sf_board" (C_BOARD, pipeline page): one column per open stage (data["columns"]) and, below, the closed stages won and lost
# (data["closed"], at most 8 cards each). A column has id, title, color, meta and cards; a card has id, title, sub, left, right, bad (red)
# and warn (amber). Cards can be dragged onto another column. It sends back "move" ({id, to}: a card dropped on a column) and "open"
# (id of a clicked card).
BOARD_CSS = _BASE_CSS + """
.open{display:grid;grid-template-columns:repeat(var(--n,6),minmax(140px,1fr));gap:8px;overflow-x:auto;align-items:start}
.cap{font-size:.7rem;letter-spacing:.06em;text-transform:uppercase;color:var(--sf-muted);margin:16px 2px 6px}
.shut{display:grid;grid-template-columns:1fr 1fr;gap:10px;align-items:start}
.shut .col{min-height:74px;border-left:4px solid var(--c)} .shut .cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:7px} .shut .card{margin-bottom:0}
.col{background:var(--sf-soft);border-radius:12px;padding:8px 7px;min-height:180px;border:1px solid transparent;min-width:0}
.col.over{border-color:var(--sf-accent)}
.h{display:flex;justify-content:space-between;align-items:baseline;font-weight:650;margin:2px 3px 8px;gap:5px} .h i{width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:5px}
.h span:first-child{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0} .h .m{font-weight:400;font-size:.7rem;color:var(--sf-muted);white-space:nowrap}
.card{background:var(--st-background-color, var(--sf-card));border:1px solid var(--sf-line);border-radius:10px;padding:8px 10px;margin-bottom:7px;cursor:grab}
.card:hover{border-color:var(--sf-accent)} .card.drag{opacity:.4}
.t{font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis} .s{color:var(--sf-muted);font-size:.76rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.f{display:flex;justify-content:space-between;gap:6px;font-size:.74rem;color:var(--sf-muted);margin-top:5px;white-space:nowrap} .f .w{color:var(--sf-warn)} .f .b{color:var(--sf-bad)}
.none,.more{color:var(--sf-muted);font-size:.76rem;padding:4px}
"""
BOARD_JS = """export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  """ + _ESC + """
  const root = parentElement.querySelector('.root'); const cols = (data || {}).columns || [];
  const shut = (data || {}).closed || [];
  const card = k => `<div class="card" draggable="true" data-id="${E(k.id)}"><div class="t">${E(k.title)}</div><div class="s">${E(k.sub)}</div>` +
      `<div class="f"><span>${E(k.left)}</span><span class="${k.bad ? 'b' : (k.warn ? 'w' : '')}">${E(k.right)}</span></div></div>`;
  const column = (c, limit) => `<div class="col" data-col="${E(c.id)}" style="--c:${E(c.color)}"><div class="h"><span><i style="background:${E(c.color)}"></i>${E(c.title)}</span><span class="m">${E(c.meta)}</span></div>` +
    (c.cards.length ? `<div class="cards">` + c.cards.slice(0, limit).map(card).join('') + `</div>` + (c.cards.length > limit ? `<div class="more">and ${c.cards.length - limit} more, see the list</div>` : '') : `<div class="none">${E(c.empty || 'Drop a card here')}</div>`) + `</div>`;
  root.innerHTML = `<div class="open" style="--n:${cols.length}">` + cols.map(c => column(c, 999)).join('') + `</div>` +
    (shut.length ? `<div class="cap">${E((data || {}).closedTitle || 'Closed')}</div><div class="shut">` + shut.map(c => column(c, 8)).join('') + `</div>` : '');
  root.querySelectorAll('.card').forEach(el => {
    el.ondragstart = ev => { ev.dataTransfer.setData('text/plain', el.getAttribute('data-id')); ev.dataTransfer.effectAllowed = 'move'; el.classList.add('drag'); };
    el.ondragend = () => el.classList.remove('drag');
    el.onclick = () => setTriggerValue('open', el.getAttribute('data-id'));
  });
  root.querySelectorAll('.col').forEach(el => {
    el.ondragover = ev => { ev.preventDefault(); el.classList.add('over'); };
    el.ondragleave = () => el.classList.remove('over');
    el.ondrop = ev => { ev.preventDefault(); el.classList.remove('over'); const id = ev.dataTransfer.getData('text/plain'); if (id) setTriggerValue('move', { id: id, to: el.getAttribute('data-col') }); };
  });
}"""

# Component "sf_calendar" (C_CAL, calendar page and agenda tile): a grid of days, seven per row, under the weekday names. Each day in
# data["days"] has date, label, out (outside the month: dimmed), today and items (id, time, title, color, done, late, tip); at most
# data["max"] items show per day. Modes "Week" and "Strip" make the cells taller. It sends back "item" (id of a clicked entry) or "day"
# (date of a click elsewhere in a day).
CAL_CSS = _BASE_CSS + """
.grid{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));border:1px solid var(--sf-line);border-radius:12px;overflow:hidden}
.wd{font-size:.7rem;letter-spacing:.06em;text-transform:uppercase;color:var(--sf-muted);padding:6px 8px;border-bottom:1px solid var(--sf-line);background:var(--sf-soft)}
.day{min-height:104px;padding:5px 6px;border-right:1px solid var(--sf-line);border-bottom:1px solid var(--sf-line);cursor:pointer;min-width:0}
.week .day{min-height:330px} .strip .day{min-height:212px;padding:5px 4px} .strip .it{white-space:normal;padding:3px 4px} .strip .it span{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;white-space:normal;overflow:hidden;overflow-wrap:anywhere;line-height:1.25}
.strip .wd{padding:6px 5px} .day:nth-child(7n){border-right:none} .day:hover{background:var(--sf-soft)} .day.out .dn{opacity:.4}
.dn{font-size:.78rem;color:var(--sf-muted);margin-bottom:3px;font-variant-numeric:tabular-nums}
.today .dn{color:#fff;background:var(--sf-accent);display:inline-block;border-radius:999px;padding:0 7px;font-weight:650}
.it{font-size:.74rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding:2px 5px;border-radius:5px;margin-bottom:2px;background:var(--sf-card);border:1px solid var(--sf-line)}
.it:hover{border-color:var(--sf-accent)} .it i{width:7px;height:7px;border-radius:50%;display:inline-block;margin-right:5px} .it b{font-weight:600;font-variant-numeric:tabular-nums}
.it.done{opacity:.5;text-decoration:line-through} .it.late{border-color:var(--sf-bad)} .more{font-size:.72rem;color:var(--sf-muted)}
"""
CAL_JS = """export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  """ + _ESC + """
  const root = parentElement.querySelector('.root'); const d = data || {}; const max = d.max || 4;
  const head = (d.weekdays || []).map(w => `<div class="wd">${E(w)}</div>`).join('');
  const cells = (d.days || []).map(x => `<div class="day${x.out ? ' out' : ''}${x.today ? ' today' : ''}" data-date="${E(x.date)}"><div class="dn">${E(x.label)}</div>` +
    x.items.slice(0, max).map(i => `<div class="it${i.done ? ' done' : ''}${i.late ? ' late' : ''}" data-id="${E(i.id)}" title="${E(i.tip)}"><i style="background:${E(i.color)}"></i><b>${E(i.time)}</b> <span>${E(i.title)}</span></div>`).join('') +
    (x.items.length > max ? `<div class="more">+ ${x.items.length - max} more</div>` : '') + `</div>`).join('');
  root.innerHTML = `<div class="grid${d.mode === 'Week' ? ' week' : (d.mode === 'Strip' ? ' strip' : '')}">${head}${cells}</div>`;
  root.querySelectorAll('.day').forEach(el => el.onclick = ev => {
    const it = ev.target.closest('.it');
    if (it) setTriggerValue('item', it.getAttribute('data-id')); else setTriggerValue('day', el.getAttribute('data-date'));
  });
}"""

# Component "sf_pipeline" (C_PIPE, tile "Sales pipeline" on the sales home): the pool of strong leads not yet in the pipeline on top,
# a chain of arrow-shaped steps for the open stages, and boxes for won and lost below. Steps and boxes carry a value, a label, a sub
# line, a colour and a note shown as tooltip. It sends back "pick": "pool", or the id of a clicked step or box.
PIPE_CSS = _BASE_CSS + """
.pool{display:flex;align-items:center;gap:14px;padding:10px 14px;border:1px dashed var(--sf-line);border-radius:12px;cursor:pointer;margin-bottom:12px}
.pool:hover,.step:hover{filter:brightness(1.08)} .pool:hover{border-color:var(--sf-accent)}
.pv{font-size:1.5rem;font-weight:680;font-variant-numeric:tabular-nums;color:var(--sf-accent);letter-spacing:-.01em}
.pl{flex:1;font-weight:600} .pl span{display:block;font-weight:400;font-size:.76rem;color:var(--sf-muted)}
.go{font-size:.78rem;color:var(--sf-accent);white-space:nowrap}
.chain{display:grid;grid-template-columns:repeat(var(--n,5),minmax(0,1fr));gap:3px}
.step{position:relative;padding:10px 3px 11px 15px;cursor:pointer;background:color-mix(in srgb,var(--c) 24%,transparent);box-shadow:inset 0 -4px 0 var(--c);min-width:0;
  clip-path:polygon(0 0,calc(100% - 10px) 0,100% 50%,calc(100% - 10px) 100%,0 100%,10px 50%)}
.step:first-child{clip-path:polygon(0 0,calc(100% - 10px) 0,100% 50%,calc(100% - 10px) 100%,0 100%);border-radius:8px 0 0 8px;padding-left:10px}
.step:last-child{clip-path:polygon(0 0,calc(100% - 10px) 0,100% 50%,calc(100% - 10px) 100%,0 100%,10px 50%);border-radius:0 8px 8px 0}
.n{font-size:1.35rem;font-weight:680;line-height:1.15;font-variant-numeric:tabular-nums}
.l{font-weight:600;font-size:clamp(.68rem,2.2cqi,.8rem);white-space:nowrap;overflow:hidden;text-overflow:ellipsis} .s{font-size:.72rem;color:var(--sf-muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cap{font-size:.7rem;letter-spacing:.06em;text-transform:uppercase;color:var(--sf-muted);margin:14px 2px 6px}
.closed{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.box{display:flex;align-items:center;gap:12px;padding:9px 12px;border:1px solid var(--sf-line);border-left:4px solid var(--c);border-radius:10px;cursor:pointer;min-width:0}
.box:hover{border-color:var(--c)} .bn{font-size:1.35rem;font-weight:680;font-variant-numeric:tabular-nums;color:var(--c);line-height:1.1}
.bt{min-width:0} .bl{font-weight:600;font-size:.8rem} .bs{font-size:.74rem;color:var(--sf-muted);line-height:1.3;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}
@container (max-width: 470px){.s{display:none} .n{font-size:1.1rem} .step{padding-left:14px} .closed{grid-template-columns:1fr}}
"""
PIPE_JS = """export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  """ + _ESC + """
  const root = parentElement.querySelector('.root'); const d = data || {}; const steps = d.steps || [];
  root.innerHTML = (d.pool ? `<div class="pool" data-id="pool"><div class="pv">${E(d.pool.value)}</div><div class="pl">${E(d.pool.label)}<span>${E(d.pool.note)}</span></div><div class="go">${E(d.pool.go)}</div></div>` : '') +
    `<div class="chain" style="--n:${steps.length}">` + steps.map(s => `<div class="step" data-id="${E(s.id)}" style="--c:${E(s.color)}" title="${E(s.note)}"><div class="n">${E(s.value)}</div><div class="l">${E(s.label)}</div><div class="s">${E(s.sub)}</div></div>`).join('') + `</div>` +
    ((d.closed || []).length ? `<div class="cap">${E(d.closedTitle)}</div><div class="closed">` + d.closed.map(b => `<div class="box" data-id="${E(b.id)}" style="--c:${E(b.color)}" title="${E(b.note)}"><div class="bn">${E(b.value)}</div>` +
      `<div class="bt"><div class="bl">${E(b.label)}</div><div class="bs" title="${E(b.sub)}">${E(b.sub)}</div></div></div>`).join('') + `</div>` : '');
  root.querySelectorAll('[data-id]').forEach(el => el.onclick = () => setTriggerValue('pick', el.getAttribute('data-id')));
}"""

# Every component starts from the same empty root element, which its JavaScript fills. The five components are registered here, at
# module level, so that every page can use them.
_ROOT = "<div class='root'></div>"
C_ROWS = st.components.v2.component("sf_rows", html=_ROOT, css=ROWS_CSS, js=ROWS_JS)
C_FUNNEL = st.components.v2.component("sf_funnel", html=_ROOT, css=FUNNEL_CSS, js=FUNNEL_JS)
C_BOARD = st.components.v2.component("sf_board", html=_ROOT, css=BOARD_CSS, js=BOARD_JS)
C_CAL = st.components.v2.component("sf_calendar", html=_ROOT, css=CAL_CSS, js=CAL_JS)
C_PIPE = st.components.v2.component("sf_pipeline", html=_ROOT, css=PIPE_CSS, js=PIPE_JS)


def _noop() -> None:
    """Empty callback for the on_<event>_change arguments of the components: the pages read the values from the result (got) instead."""
    pass


def got(result, name: str):
    """A value a component reported in this run, or None."""
    try:
        return getattr(result, name)
    except Exception:  # noqa: BLE001  (the result object differs between Streamlit versions)
        try:
            return result[name]
        except Exception:  # noqa: BLE001
            return None


def rows(key: str, items: list[dict], selected=None, checks: bool = False, actions: tuple = (), empty: str = "Nothing here yet.", dense: bool = False) -> SimpleNamespace:
    """A designed list. Returns what the user did in this run: `pick` (id of a clicked row), `act` ({id, a} of a clicked action),
    `checked` (ids with a tick)."""
    r = C_ROWS(key=key, data={"rows": items, "sel": selected, "checks": checks, "actions": [list(a) for a in actions], "empty": empty, "dense": dense}, on_pick_change=_noop, on_act_change=_noop, on_checked_change=_noop)
    # The component keeps ticks across runs; only ids that are still in the list count.
    ids = {i["id"] for i in items}
    return SimpleNamespace(pick=got(r, "pick"), act=got(r, "act"), checked=[x for x in (got(r, "checked") or []) if x in ids])


def signals(row: pd.Series) -> list[str]:
    """Short facts that make a lead worth a call now."""
    out = []
    # Signals about heating, neighbours and new builds only for buildings without PV; "Listed" for every building.
    if row["stage"] == "no_pv":
        if row["hp_recent"]:
            out.append(f"Heat pump {int(row['heating_year'])}" if known(row["heating_year"]) else "Heat pump, recent")
        # The PV situation around the building, only the closest that applies: same building complex, same parcel, same 100 m square.
        if row["covered"]:
            out.append("Probably covered")
        elif row.get("pv_on_parcel", False):
            out.append("PV on the parcel")
        elif known(row["pv_in_hectare"]):
            out.append("PV next door" if int(row["pv_in_hectare"]) > 0 else "New ground")
        if row["new_build"]:
            out.append("New build")
    if row["listed"]:
        out.append("Listed")
    return out


def lead_row(row: pd.Series, n: int | None = None, cols: tuple | list = tuple(LEAD_COLUMNS), distance: float | None = None) -> dict:
    """One building as a row for rows(): label, municipality, class or "Has PV", signals, stage, roof bar and, on the right, the distance or
    the next step. `cols` are the parts the user chose (LEAD_COLUMNS); `n` is the position in the list."""
    c, egid, has_pv = CTX, int(row["egid"]), row["stage"] == "has_pv"
    # First chip: "Has PV" in yellow, or the lead strength class in its colour ("Other" reads "Below top 20%"); none without a class.
    chips = [["Has PV", SUN, ""]] if has_pv else ([[row["cls"] if row["cls"] != "Other" else "Below top 20%", CLASS_COLOURS[c.theme][row["cls"]], ""]] if known(row.get("cls")) else [])
    if "Signals" in cols:
        chips += [[s, None, "soft"] for s in signals(row)]
    stage = stage_of(egid)
    if "Status" in cols and stage:
        chips.append([stage, STAGE_COLOURS[stage], ""])
    sub = [str(row["municipality"])] + ([str(row["building_type"]) + (f" · {int(row['year_built'])}" if known(row["year_built"]) else "")] if "Type and year" in cols else [])
    out = {"id": egid, "n": n, "title": str(row["label"]), "sub": " · ".join(sub), "chips": chips}
    # Roof bar: unused roof for buildings with PV, roof potential otherwise, measured against the 95th percentile of the canton (larger
    # roofs fill the bar).
    if "Roof" in cols and known(row["roof_potential_kwp"]):
        value = float(row["expansion_kwp"]) if has_pv and known(row["expansion_kwp"]) else float(row["roof_potential_kwp"])
        out["bar"] = [value / c.extras["roof_p95"], f"{'Unused' if has_pv else 'Potential'} {value:.0f} kWp"]
    # Right side: the distance where the list is about a place (nearby leads), else the next step of an open deal: its date (red if
    # overdue), "not contacted yet" for a new deal, or an amber "no next step".
    if distance is not None:
        out["right"] = f"{distance * 1000:.0f} m" if distance < 1 else f"{distance:.1f} km"
    elif "Next step" in cols and stage in OPEN_STAGES:
        nxt = next_activity(egid)
        if nxt:
            out["right"], out["rbad"] = when(nxt), nxt["date"] < today()
        elif stage == "New":
            out["right"] = "not contacted yet"
        else:
            out["right"], out["rwarn"] = "no next step", True
    return out


def lead_rows(frame: pd.DataFrame, start: int = 1, cols: tuple | list = tuple(LEAD_COLUMNS), distances: dict | None = None) -> list[dict]:
    """Rows for a whole frame, numbered from `start`; `distances` maps building number to km where the list is about a place."""
    return [lead_row(r, start + i, cols, None if distances is None else distances.get(int(r["egid"]))) for i, (_, r) in enumerate(frame.iterrows())]


def activity_colour(a: dict) -> str:
    """The colour says the state of an activity, the label says its kind: done green, overdue red, planned blue."""
    return SIG["good"] if a["done"] else (SIG["bad"] if a["date"] and a["date"] < today() else SIG["info"])


def state_colour(status: str) -> str:
    """The colour of a campaign status (Draft, Planned, Running, Done), through STATE_KEYS."""
    return SIG[STATE_KEYS[status]]


def activity_row(a: dict, show_day: bool = True) -> dict:
    """One activity as a row for rows(): when, subject, building and customer, a chip with its kind ("overdue" added if late) and a
    "Done" button while it is open. With show_day=False only the time is shown ("all day" without one)."""
    place = " · ".join(([str(CTX.df.at[a["egid"], "label"]), str(CTX.df.at[a["egid"], "municipality"])] if a["egid"] in CTX.df.index else []) + ([customer_name(a["customer"])] if customer_name(a["customer"]) else []))
    late = bool(a["date"]) and a["date"] < today() and not a["done"]
    return {"id": a["id"], "time": when(a) if show_day else (a["time"] or "all day"), "title": a["title"] or a["kind"], "sub": place, "chips": [[a["kind"] + (" · overdue" if late else ""), activity_colour(a), ""]],
            "actions": [] if a["done"] else [["done", "Done"]]}


def open_building(egid: int) -> None:
    """Opens the building page on the next run: remembers the building, the page the user came from (for "Back to …") and asks the page to
    scroll to the top. The shell does the switch (goto)."""
    st.session_state.update(egid=int(egid), goto="building", scroll_top=True, came_from=st.session_state.get("here", "leads"))


def open_customer(cid: str) -> None:
    """Opens the customer page for a customer on the next run (the shell does the switch)."""
    st.session_state.update(customer=cid, goto="customer", scroll_top=True)


def open_found(kind: str, ident) -> None:
    """A hit of the search in the sidebar: open it and empty the search field, here and in the store that restores it after the page change."""
    st.session_state["q"] = ""
    st.session_state.setdefault("_sticky", {})["q"] = ""
    if kind == "building":
        open_building(int(ident))
    else:
        open_customer(str(ident))


def handle_activity(result: SimpleNamespace) -> None:
    """What a list of activities does on a click: 'Done' closes it, a click on the row opens it."""
    if result.act and result.act.get("a") == "done" and result.act.get("id") in ws()["activities"]:
        ws()["activities"][result.act["id"]]["done"] = True
        save()
        st.rerun()
    if result.pick in ws()["activities"]:
        activity_dialog(aid=result.pick)


@st.dialog("Activity")
def activity_dialog(aid: str | None = None, egid: int | None = None, customer: str = "", date: dt.date | None = None, kind: str = "Meeting", done: bool = False) -> None:
    """Dialog to add or edit an activity. With `aid` it edits that activity; otherwise it creates one, pre-filled with the building,
    customer, date, kind and done mark passed in. Saving puts the building into the pipeline and moves a new deal to "Contacted" once
    a contact (call, visit, meeting or letter) is marked done."""
    w = ws()
    a = w["activities"].get(aid, {}) if aid else {}
    # An existing activity keeps its building; a new one without a building lets the user search for one (optional).
    egid = a.get("egid", egid)
    if egid is None:
        found = find_buildings(st.text_input("Building", placeholder=f"{SEARCH_HINT} (optional)", icon=":material/search:"))
        if found:
            egid = st.selectbox("Match", found, format_func=lambda e: f"{CTX.df.at[e, 'label']} · {CTX.df.at[e, 'municipality']}")
    elif egid in CTX.df.index:
        st.html(f"<div class='sf-note'>{esc(CTX.df.at[egid, 'label'])} · {esc(CTX.df.at[egid, 'municipality'])}</div>")
    kind = st.segmented_control("Type", KINDS, default=a.get("kind", kind), width="stretch") or a.get("kind", kind)
    title = st.text_input("Subject", a.get("title", ""), placeholder="e.g. Site visit, call back, send offer")
    c1, c2 = st.columns(2)
    day = c1.date_input("Date", value=dt.date.fromisoformat(a["date"]) if a.get("date") else (date or dt.date.today()), format="DD.MM.YYYY")
    time = c2.time_input("Time", value=dt.time.fromisoformat(a["time"]) if a.get("time") else None, step=900)
    # Customer: the one of the activity, the one passed in, or the customer of the building's deal.
    names = {"": "No customer", **{k: v["name"] for k, v in w["customers"].items()}}
    preset = a.get("customer") or customer or ((deal(egid) or {}).get("customer", "") if egid is not None else "")
    who = st.selectbox("Customer", list(names), index=list(names).index(preset) if preset in names else 0, format_func=names.get)
    note = st.text_area("Note", a.get("note", ""), height=80, placeholder="What was said, what was agreed")
    is_done = st.checkbox("Done", value=a.get("done", done))
    b1, b2 = st.columns(2)
    if b1.button("Save", type="primary", width="stretch"):
        fields = {"kind": kind, "title": title.strip(), "date": day.isoformat() if day else "", "time": time.strftime("%H:%M") if time else "", "customer": who, "note": note.strip(), "done": is_done}
        if aid:
            w["activities"][aid].update(fields)
        else:
            add_activity(egid=egid, store=False, **fields)
        if egid is not None:  # an activity puts the building into the pipeline; a first contact moves it on
            d = deal(egid) or set_deal(egid)
            if who and not d.get("customer"):
                d["customer"] = who
            if is_done and kind in ("Call", "Visit", "Meeting", "Letter") and d["stage"] == "New":
                set_deal(egid, stage="Contacted")
        save()
        st.rerun()
    # Delete exists only for an activity that was saved before.
    if aid and b2.button("Delete", width="stretch", icon=":material/delete:"):
        w["activities"].pop(aid, None)
        save()
        st.rerun()
    if aid and a.get("egid") in CTX.df.index:
        st.button("Open building", on_click=open_building, args=(a["egid"],), type="tertiary", icon=":material/open_in_new:")


@st.dialog("Customer")
def customer_dialog(cid: str | None = None, egid: int | None = None) -> None:
    """Dialog to create or edit a customer. With `egid`, a new customer is linked to that building's deal (created if needed)."""
    w = ws()
    c = w["customers"].get(cid, {}) if cid else {}
    name = st.text_input("Name", c.get("name", ""), placeholder="Owner, property manager, cooperative or company")
    kind = st.selectbox("Type", CUSTOMER_KINDS, index=CUSTOMER_KINDS.index(c.get("kind", "Owner")))
    contact = st.text_input("Contact person", c.get("contact", ""))
    c1, c2 = st.columns(2)
    phone, email = c1.text_input("Phone", c.get("phone", "")), c2.text_input("E-mail", c.get("email", ""))
    note = st.text_area("Note", c.get("note", ""), height=80)
    if st.button("Save", type="primary", width="stretch", disabled=not name.strip()):
        cid = cid or new_id("c")
        # `**c` keeps fields the dialog does not show (e.g. the demo mark) and the date the customer was created.
        w["customers"][cid] = {**c, "id": cid, "name": name.strip(), "kind": kind, "contact": contact.strip(), "phone": phone.strip(), "email": email.strip(), "note": note.strip(), "created": c.get("created", today())}
        if egid is not None:
            set_deal(egid, customer=cid)
        save()
        st.rerun()


def timeline(items: list[dict], limit: int = 12) -> None:
    """Upcoming and overdue first, then the past, newest first."""
    t = today()
    # Open entries in the order they come (activities() sorts by date, so overdue ones lead), then done ones, newest first, at most `limit`.
    ahead = [a for a in items if not a["done"]]
    past = sorted((a for a in items if a["done"]), key=lambda a: (a["date"], a["time"]), reverse=True)
    if not ahead and not past:
        st.html("<div class='sf-note'>No activity yet.</div>")
        return
    html = ""
    for a in ahead + past[:limit]:
        late = (not a["done"]) and bool(a["date"]) and a["date"] < t
        html += (f"<div class='sf-tl {'open' if not a['done'] else ''} {'late' if late else ''}' style='--c:{activity_colour(a)}'><div class='t'>{esc(a['kind'])}{' · ' + esc(a['title']) if a['title'] else ''}</div>"
                 f"<div class='m'>{when(a)}{' · overdue' if late else ''}{' · planned' if not a['done'] and not late else ''}{' · ' + esc(customer_name(a['customer'])) if customer_name(a['customer']) else ''}</div>"
                 f"{'<div>' + esc(a['note']) + '</div>' if a['note'] else ''}</div>")
    st.html(html)
    if len(past) > limit:
        st.html(f"<div class='sf-note'>and {len(past) - limit} earlier entries</div>")


# ----------------------------------------------------------------------------------------------------- maps and charts
# Maps (pydeck) and charts (Altair) shared by the pages, and helpers that switch pages. Maps have no background map: they show the
# outlines of municipalities or areas from the data file, and every dot, square or area can be clicked.
def on_map_pick(key: str, how: dict) -> None:
    """A click on a map: `how` says what to do with a building ('egid'), a 100 m square ('ha') or an area ('area'). The counter
    makes the map forget its own selection afterwards (see deck)."""
    # pydeck reports the clicked object per layer; the first layer with a hit decides. Building dots carry "egid", hotspot squares "ha",
    # area outlines a "name".
    for found in st.session_state.get(key, {}).get("selection", {}).get("objects", {}).values():
        if not found:
            continue
        o = found[0]
        name = o.get("name") or (o.get("properties") or {}).get("name")
        if "egid" in o and "egid" in how:
            how["egid"](int(o["egid"]))
        elif "ha" in o and "ha" in how:
            how["ha"](int(o["ha"]))
        elif name and "area" in how:
            how["area"](str(name))
        st.session_state[f"{key}_n"] = st.session_state.get(f"{key}_n", 0) + 1
        return


def remember(name: str, value) -> None:
    """Callback: stores a value in the session state (e.g. the building clicked on a map, or the area to zoom into)."""
    st.session_state[name] = value


def deck(layers: list, extent: pd.DataFrame, tooltip: str, key: str, height: int = 470, pick: dict | None = None) -> None:
    """Draws a pydeck map with the given layers, framed around the points in `extent`. `tooltip` is a pydeck text template with
    {column} placeholders. With `pick`, a click calls pick["egid"], pick["ha"] or pick["area"] through on_map_pick."""
    # On a large map a few outliers may fall off the edge. With few points every one stays in view, and a single building gets the scale of a neighbourhood.
    view = pdk.data_utils.compute_view(extent[["lon", "lat"]], view_proportion=0.98 if len(extent) >= 100 else 1)
    # Never closer than zoom level 14, and always seen straight from above (no tilt, north up).
    view.zoom = min(view.zoom, 14)
    view.pitch, view.bearing = 0, 0
    if pick is not None:
        # Streamlit remembers a clicked object by its position in the layer and dims everything else. That contradicts the app as soon
        # as the open building is chosen elsewhere, or the dots change. So the app shows the choice itself (mark, outline, zoom), and
        # after every click the layers get new ids: the browser then drops its own selection, while zoom and position stay.
        for layer in layers:
            layer.id = f"{layer.id}~{st.session_state.get(f'{key}_n', 0)}"
    # The mouse wheel moves the page, not the map; zoom with the buttons, a double click or a pinch.
    d = pdk.Deck(layers=layers, initial_view_state=view, tooltip={"text": tooltip}, map_provider=None, map_style=None, views=[pdk.View(type="MapView", controller={"scrollZoom": False, "dragPan": True, "doubleClickZoom": True, "touchZoom": True})])
    d.map_style = EMPTY_MAP_STYLE
    d.picking_radius = 7   # a click near a small dot still hits it
    if pick is None:
        st.pydeck_chart(d, height=height, key=key)
    else:
        st.pydeck_chart(d, height=height, on_select=partial(on_map_pick, key, pick), selection_mode="single-object", key=key)


def borders() -> pdk.Layer:
    """Outlines of all municipalities as thin grey lines, not clickable: the base of most maps."""
    return pdk.Layer("GeoJsonLayer", CTX.meta["municipality_outlines"], id="borders", stroked=True, filled=False, get_line_color=rgb(GREY) + [150], line_width_min_pixels=1, pickable=False)


def dot_layer(points: pd.DataFrame, colours: dict, layer: str = "buildings", small: bool = False) -> pdk.Layer:
    """Buildings as dots, each one clickable. `points` needs egid, lon, lat, label and group; `colours` maps group to colour."""
    p = points[["egid", "lon", "lat", "label", "group"]].copy()
    shades = np.array([rgb(colours[g]) for g in p["group"]], dtype="int64").reshape(-1, 3)   # also right for a layer without points
    p["r"], p["g"], p["b"] = shades[:, 0], shades[:, 1], shades[:, 2]
    # `small` (for many dots): a smaller radius and no outline.
    return pdk.Layer("ScatterplotLayer", p, id=layer, get_position="[lon, lat]", get_fill_color="[r, g, b]", get_line_color=rgb(TOKENS[CTX.theme]["surface"]), stroked=not small, line_width_min_pixels=1,
                     get_radius=16 if small else 30, radius_min_pixels=3 if small else 5, radius_max_pixels=6 if small else 10, pickable=True)


def selected_layer(egid, name: str = "Selected building") -> list:
    """The building that is open next to the map (or the building of the page): a larger yellow dot with a ring in the text colour,
    drawn on top, so that it stands out among dots of every colour. An empty list if there is none."""
    if egid is None or egid not in CTX.df.index:
        return []
    point = CTX.df.loc[[egid], ["egid", "lon", "lat", "label"]].assign(group=name)
    return [pdk.Layer("ScatterplotLayer", point, id="selected", get_position="[lon, lat]", get_fill_color=rgb(SUN), get_line_color=rgb(TOKENS[CTX.theme]["ink"]), stroked=True, filled=True, line_width_min_pixels=3,
                      get_radius=45, radius_min_pixels=8, radius_max_pixels=13, pickable=True)]


def legend(colours: dict, used, extra: str = "", selected: str = "") -> None:
    """Legend under a map: a dot for each group in `used`, led by the mark of the chosen building if `selected` names it, then a note."""
    mark = f"<span class='sf-dot' style='background:{SUN};outline:2px solid {TOKENS[CTX.theme]['ink']};margin:0 4px 0 2px'></span> {selected} &nbsp; " if selected else ""
    st.html("<div class='sf-legend'>" + mark + " &nbsp; ".join(f"<span class='sf-dot' style='background:{colours[k]}'></span> {k}" for k in colours if k in set(used)) + (f" &nbsp;·&nbsp; {extra}" if extra else "") + "</div>")


def steps_legend(theme: str, low: str = "fewer", high: str = "more") -> None:
    """Legend for the five steps of RAMP: the `low` text, five colour boxes, the `high` text."""
    st.html(f"<div class='sf-legend'>{low} " + "".join(f"<span style='display:inline-block;width:22px;height:10px;background:{c}'></span>" for c in RAMP[theme]) + f" {high}</div>")


def chart(c: alt.Chart, height: int = 260) -> None:
    """Draws an Altair chart at full width with the app's common settings: Swiss number format, no frame, small axis labels, theme text colour."""
    st.altair_chart(c.properties(height=height).configure(locale=SWISS).configure_view(strokeWidth=0).configure_axis(labelFontSize=11, titleFontSize=11, gridOpacity=0.5).configure_text(color=TOKENS[CTX.theme]["ink"]), width="stretch")


def hbars(data: pd.DataFrame, label: str, value: str, theme: str, fmt: str = ",.0f", height: int = 260, title: str = "") -> None:
    """Thin horizontal bars with the value at the end; one series, so no legend."""
    base = alt.Chart(data).encode(y=alt.Y(f"{label}:N", sort=None, title=None, axis=alt.Axis(labelLimit=220)), x=alt.X(f"{value}:Q", title=title or None, axis=alt.Axis(grid=False, labels=False, ticks=False, domain=False)),
                                  tooltip=[alt.Tooltip(f"{label}:N"), alt.Tooltip(f"{value}:Q", format=fmt)])
    chart(base.mark_bar(color=ACCENT[theme], cornerRadiusEnd=4, size=14) + base.mark_text(align="left", dx=5, fontSize=11).encode(text=alt.Text(f"{value}:Q", format=fmt)), height)


def compare_bars(rows_: list[tuple[str, float, float]], names: tuple[str, str], theme: str, height: int = 300) -> None:
    """Two series side by side per row (shares in percent): the selection in blue, the reference in grey."""
    data = pd.DataFrame([{"what": r[0], "who": names[i], "value": r[i + 1]} for r in rows_ for i in (0, 1)])
    c = alt.Chart(data).mark_bar(cornerRadiusEnd=3, size=9).encode(
        y=alt.Y("what:N", sort=None, title=None, axis=alt.Axis(labelLimit=220)), yOffset=alt.YOffset("who:N", sort=list(names)), x=alt.X("value:Q", title="Share of buildings (%)"),
        color=alt.Color("who:N", sort=list(names), scale=alt.Scale(domain=list(names), range=[ACCENT[theme], GREY]), legend=alt.Legend(orient="top", title=None)), tooltip=["what:N", "who:N", alt.Tooltip("value:Q", format=".1f")])
    chart(c, height)


def composition(a: pd.DataFrame, b: pd.DataFrame) -> list[tuple[str, float, float]]:
    """Shares of residential buildings without PV: this selection against a reference."""
    # Rows: the three main building types, the four construction periods, the first four heating groups of the data file, recently
    # replaced heating, listed buildings.
    out = [(f"Type: {k}", 100 * float((a["building_type"] == k).mean()), 100 * float((b["building_type"] == k).mean())) for k in TYPES[:3]]
    out += [(f"Built: {k.lower()}", 100 * float((a["built_band"] == k).mean()), 100 * float((b["built_band"] == k).mean())) for k in BUILT[1:]]
    out += [(f"Heating: {k.lower()}", 100 * float((a["heating_group"] == k).mean()), 100 * float((b["heating_group"] == k).mean())) for k in CTX.meta["heating_groups"][:4]]
    return out + [("Heating replaced recently", 100 * float(a["hp_recent"].mean()), 100 * float(b["hp_recent"].mean())), ("Listed buildings", 100 * float(a["listed"].mean()), 100 * float(b["listed"].mean()))]


def go(page: str, **state) -> None:
    """Switch to another page from inside a page."""
    st.session_state.update(goto=page, **state)
    st.rerun()


def preset(**values) -> None:
    """Set filters of a page the user is about to open (see `sticky`)."""
    # The values go into the store of sticky() and the widget keys are dropped, so that sticky() sets the widgets from the store when the
    # page draws them.
    store = st.session_state.setdefault("_sticky", {})
    for k, v in values.items():
        store[k] = v
        st.session_state.pop(k, None)


def preset_view(name: str, **more) -> None:
    """Open the lead list in a named view: every filter of the view is set, not only its name, so that nothing of the view before is left."""
    preset(l_view=name, **{**LEAD_DEFAULTS, **VIEWS.get(name, ws()["views"].get(name, {})), **more}, l_page=1)


# ----------------------------------------------------------------------------------------------------- building: shared pieces
# Pieces used by the building page and by the quick view next to lists and maps (preview): talking points, the model's reasons,
# the pills of a building, the rank of one building and the stage control.
def parcel_rate(segment: str) -> str:
    """How often buildings with PV on the same parcel installed in the validation years, against others of their type (data file)."""
    # Rows of the data file per segment and PV-on-parcel flag; only the row that pools all validation years is used.
    rows_ = {(q["segment"], q["pv_on_parcel"]): q for q in (CTX.meta.get("parcel") or {}).get("validation", []) if q["reference_year"] == "zusammen"}
    a, b = rows_.get((segment, True)), rows_.get((segment, False))
    if not a or not b or not b["per_100"]:
        return "less often than others"
    # Reference dates 2021 to 2023, so the outcome years 2022 to 2024 are named.
    return f"{a['per_100']:.1f} in 100 a year against {b['per_100']:.1f} for other buildings of this type ({', '.join(str(y + 1) for y in (2021, 2022, 2023))})"


def talking_points(row: pd.Series) -> list[str]:
    """Up to six sentences for a sales conversation: recent heat pump, roof, PV on or around the building, heating, PV share of the
    municipality, electricity price, heritage protection. Built only from facts of the data file."""
    c, out = CTX, []
    # Recent heat pump: with the figure from the final test, how many times as often as the average building such buildings installed.
    if row["stage"] == "no_pv" and row["hp_recent"]:
        ql, ft = (c.meta.get("final_test") or {}).get("qualified_leads"), c.meta.get("final_test") or {}
        often = f"about {ql['signal_per_100'] / ft['base_rate_per_100']:.1f} times as often as the average building ({ql['signal_per_100']:.1f} against {ft['base_rate_per_100']:.1f} in 100 in {ft['outcome_year']}; the entry date is sometimes set later)" if ql and ft.get("base_rate_per_100") else "more often than others"
        out.append(f"Heat pump entered in the register in {int(row['heating_year'])}: owners of older buildings who have just replaced their heating installed solar {often}." if known(row["heating_year"]) else "Heat pump entered in the register recently.")
    # Roof: suitable area, potential and the orientation of the best face.
    if known(row["roof_potential_kwp"]) and row["roof_potential_kwp"] >= 1:
        side = str(row["roof_orientation"]) if known(row["roof_orientation"]) else ""
        face = "; flat roof" if side == "Flat" else (f"; the best roof face points {side.lower()}" if side else "")
        out.append(f"{fmt_int(row['roof_area_m2'])} m² of suitable roof, room for up to {row['roof_potential_kwp']:.0f} kWp{face}.")
    # PV: on the building itself, in the same building complex, on the same parcel, or in the same 100 m square (the first that applies).
    if row["stage"] == "has_pv":
        out.append(f"PV since {int(row['pv_first_year'])}: {row['pv_kwp']:.1f} kWp installed" + (f", about {row['expansion_kwp']:.0f} kWp of roof still unused." if known(row["expansion_kwp"]) and row["expansion_kwp"] >= 1 else "."))
    elif row["covered"]:
        out.append("Another building of the same complex already has PV. This roof may be covered by that system: ask before you offer.")
    elif row.get("pv_on_parcel", False):
        out.append(f"Another building on the same parcel already has PV{' (it lies in a neighbouring 100 m square)' if known(row['pv_in_hectare']) and int(row['pv_in_hectare']) == 0 else ''}, perhaps a barn or garage of the same owner. Buildings like this installed {parcel_rate(row['segment'])}: ask what the existing system covers.")
    elif known(row["pv_in_hectare"]):
        out.append(f"{int(row['pv_in_hectare'])} PV installation{'s' if int(row['pv_in_hectare']) != 1 else ''} within the same 100 m square." if int(row["pv_in_hectare"]) > 0 else "No PV within the same 100 m square yet: new ground.")
    # Heating from the register, unless the heat pump point above already covers it.
    if not row["hp_recent"] and known(row["heating_group"]) and row["heating_group"] not in ("Other or unknown",):
        out.append(f"Heating according to the register: {str(row['heating_group']).lower()}" + (f", entered {int(row['heating_year'])}." if known(row["heating_year"]) else "."))
    # Context: the PV share of the municipality and the electricity price with its change.
    share = c.extras["pv_share_municipality"].get(row["municipality"])
    if share is not None:
        out.append(f"{100 * share:.0f} % of the residential buildings in {row['municipality']} already have PV.")
    if known(row["tariff_rp_kwh"]):
        out.append(f"Electricity costs {row['tariff_rp_kwh']:.1f} Rp/kWh here (household tariff {c.meta['tariff']['category']}, {c.meta['tariff']['year']})" + price_change(row, c.meta["tariff"]["year"]) + ".")
    if row["listed"]:
        out.append("Listed building: clarify what is permitted before you offer.")
    return out[:6]


def reasons(row: pd.Series) -> tuple[list[tuple], list[tuple]]:
    """What the model weighs most at this building: up to three themes that lift it and the one that lowers it most, each as
    (theme, percentage points, strength). Empty if the data file carries no reasons."""
    m = CTX.meta
    if not m.get("has_reasons") or row["stage"] != "no_pv":
        return [], []
    # Each theme of the metadata names a column of the data file (`key`) that holds the model's percentage points for this building.
    values = [(t_["name"], float(row[t_["key"]])) for t_ in m["themes"] if t_["key"] in row.index and known(row[t_["key"]])]
    # Two limits each for lifts ("up") and drags ("down"): below the first "slight", from the first "moderate", from the second "strong".
    cut = m.get("reason_levels") or {"up": [0.0, 0.0], "down": [0.0, 0.0]}

    def word(x: float, limits: list) -> str:
        """Turns a value into "slight", "moderate" or "strong" by the two limits."""
        return "strong" if x >= limits[1] else ("moderate" if x >= limits[0] else "slight")

    # Up to three themes with the largest positive values, and the one with the most negative value.
    up = [(n, x, word(x, cut["up"])) for n, x in sorted(values, key=lambda v: -v[1])[:3] if x > 0]
    down = [(n, x, word(-x, cut["down"])) for n, x in sorted(values, key=lambda v: v[1])[:1] if x < 0]
    return up, down


def reason_fact(theme: str, row: pd.Series) -> str:
    """A fact from the data file that belongs to the theme, so that a reason reads as more than a heading. Themes about the
    neighbourhood have no single fact in the file."""
    if theme == "Roof" and known(row["roof_potential_kwp"]) and row["roof_potential_kwp"] >= 1:
        return f"{fmt_int(row['roof_area_m2'])} m² suitable, room for up to {row['roof_potential_kwp']:.0f} kWp"
    if theme == "Building age" and known(row["year_built"]):
        return f"built {'around ' if row.get('year_estimated') else ''}{int(row['year_built'])}"
    if theme == "Building type and size":
        return str(row["building_type"]) + (f", {int(row['dwellings'])} dwellings" if known(row["dwellings"]) and int(row["dwellings"]) > 2 else "")
    if theme == "Solar installations nearby" and known(row["pv_in_hectare"]):
        n = int(row["pv_in_hectare"])
        return f"{n} installation{'s' if n != 1 else ''} within the same 100 m square" if n else "none within the same 100 m square yet"
    if theme == "Solar uptake in the municipality":
        share = CTX.extras["pv_share_municipality"].get(row["municipality"])
        return f"{100 * share:.0f} % of the residential buildings in {row['municipality']} have PV" if share is not None else ""
    if theme == "Heritage protection" and row["listed"]:
        return "listed building"
    return ""


def reasons_html(row: pd.Series) -> str:
    """The model's reasons as HTML lines: ▲ for themes that lift the likelihood, ▼ for the one that lowers it, each with its fact and strength."""
    up, down = reasons(row)

    def line(sign: str, colour: str, item: tuple) -> str:
        """One reason as an HTML line: arrow, theme, fact, and e.g. "strong lift" or "slight drag"."""
        fact = reason_fact(item[0], row)
        return (f"<div class='sf-point'><b style='color:{colour}'>{sign}</b><div><strong>{esc(item[0])}</strong>{': ' + esc(fact) if fact else ''}"
                f"<span style='color:var(--sf-muted)'> · {item[2]} {'lift' if item[1] > 0 else 'drag'}</span></div></div>")

    return "".join(line("▲", "var(--sf-accent)", x) for x in up) + "".join(line("▼", "var(--sf-muted)", x) for x in down)


def price_change(row: pd.Series, year: int) -> str:
    """How the electricity price moved, as words: against last year and against three years ago. Empty if the data file has no such columns."""
    parts = []
    for column, back in (("tariff_change_1y_pct", 1), ("tariff_change_3y_pct", 3)):
        if column in row.index and known(row[column]):
            v = float(row[column])
            parts.append(f"{abs(v):.0f} % {'more' if v > 0 else 'less'} than in {year - back}" if abs(v) >= 0.5 else f"the same as in {year - back}")
    return ": " + ", ".join(parts) if parts else ""


def lead_pills(row: pd.Series) -> str:
    """Pills for the header of a building: "Has PV" or its class with its reference (territory or canton), its stage, and its signals."""
    theme, out = CTX.theme, []
    if row["stage"] == "has_pv":
        out.append(pill("Has PV", SUN))
    elif known(row.get("cls")):
        # A building outside the territory is ranked in the canton (see one()), so its pill names the canton.
        where = "territory" if CTX.scope == "territory" and not row.get("outside") else "canton"
        out.append(pill(f"{row['cls']} of the {where}" if row["cls"] != "Other" else f"Below top 20% of the {where}", CLASS_COLOURS[theme][row["cls"]]))
    stage = stage_of(row["egid"])
    out += ([pill(stage, STAGE_COLOURS[stage])] if stage else []) + [pill(s) for s in signals(row)]
    return " ".join(out)


def one(egid: int) -> pd.Series:
    """One building with its rank. A building outside the chosen territory has no rank in it: it gets its rank in the canton, and
    `outside` says so, so that the page names the right reference."""
    row = with_ranks(CTX.df.loc[[egid]]).iloc[0].copy()
    row["outside"] = False
    if CTX.scope == "territory" and not known(row["pct"]) and known(row["pct_canton"]):
        r = CTX.ranks.loc[egid]
        row["pct"], row["rank"], row["size"], row["outside"] = float(r["pct_canton"]), r["rank_can"], r["size_can"], True
        row["cls"], row["strong"] = str(class_of(pd.Series([row["pct"]]))[0]), bool(row["pct"] <= 0.05)
    return row


def stage_chosen(egid: int, box: str) -> None:
    """Callback of the stage box: writes the chosen stage into the deal (set_deal also logs the change in the timeline)."""
    set_deal(egid, stage=st.session_state[box])


def stage_control(egid: int, key: str, container=st) -> None:
    """Add to the pipeline, or change the stage. The deal decides what the box shows, because the stage also changes elsewhere
    (logging a call moves a new deal on); what the user chooses arrives through the callback."""
    d = deal(egid)
    if d is None:
        container.button("Add to pipeline", key=f"{key}_add_{egid}", on_click=set_deal, args=(egid,), width="stretch", icon=":material/add:")
        return
    box = f"{key}_stage_{egid}"
    # The box shows the deal's current stage on every run; a choice reaches the deal through the callback.
    st.session_state[box] = d["stage"]
    container.selectbox("Stage", STAGES, key=box, on_change=stage_chosen, args=(egid, box), label_visibility="collapsed")


def preview(egid: int, key: str) -> None:
    """The quick view next to a list or a map: the essentials and the next action, without leaving the page."""
    row = one(egid)
    # Header: label, place, type and year, then the pills.
    st.markdown(f"**{row['label']}**")
    st.html(f"<div class='sf-note' style='margin:-8px 0 8px'>{esc(row['municipality'])}{' · ' + esc(row['district']) if row['district'] else ''} · {esc(row['building_type'])}{' · built ' + str(int(row['year_built'])) if known(row['year_built']) else ''}</div><div class='sf-chips'>{lead_pills(row)}</div>")
    # Two facts: the roof potential, and the hit rate of buildings like it (no PV) or the installed system (PV).
    facts([("Roof potential", f"{row['roof_potential_kwp']:.0f} kWp" if known(row["roof_potential_kwp"]) else "–", "solar capacity the roof can carry"),
           ("Hit rate", f"{100 * row['rate']:.1f} in 100" if known(row["rate"]) else "–", "buildings like it, per year") if row["stage"] == "no_pv" else ("Installed", f"{row['pv_kwp']:.1f} kWp", f"since {int(row['pv_first_year'])}")])
    # The first three talking points, and the themes that lift the model's likelihood.
    st.html("".join(f"<div class='sf-point'><b>›</b><div>{p}</div></div>" for p in talking_points(row)[:3]))
    lifts = reasons(row)[0]
    if lifts:
        st.html("<div class='sf-note' style='margin:2px 0 8px'>Model: " + " · ".join(f"▲ {esc(n)}" for n, _, _ in lifts) + "</div>")
    # Actions without leaving the page: open the building page, add it to the pipeline or change its stage, log a call, schedule a meeting.
    b1, b2 = st.columns(2)
    b1.button("Open", key=f"{key}_open_{egid}", on_click=open_building, args=(int(egid),), type="primary", width="stretch", icon=":material/open_in_new:")
    stage_control(egid, key, b2)
    b3, b4 = st.columns(2)
    if b3.button("Log activity", key=f"{key}_log_{egid}", width="stretch", icon=":material/edit_note:"):
        activity_dialog(egid=egid, kind="Call", done=True)
    if b4.button("Schedule", key=f"{key}_plan_{egid}", width="stretch", icon=":material/event:"):
        activity_dialog(egid=egid, kind="Meeting")
    # What happens next, or an amber warning if an open deal has nothing planned.
    nxt = next_activity(egid)
    if nxt:
        st.html(f"<div class='sf-note'>Next: {esc(nxt['kind'].lower())} · {when(nxt)}</div>")
    elif stage_of(egid) == "New":
        st.html("<div class='sf-note'>In your pipeline, not contacted yet.</div>")
    elif stage_of(egid) in OPEN_STAGES:
        st.html("<div class='sf-note' style='color:var(--sf-warn)'>No next step planned.</div>")


# ----------------------------------------------------------------------------------------------------- Home
# Two dashboards: the sales home (page_home) and the marketing home (page_mhome). Each shows four key figures and then tiles the user
# can choose and order (Customise). A tile is a function without arguments that draws one card; TILES and MTILES map names to them.
#
# What each stage means; shown on the pipeline strip, under the board and as help in the deal form.
STAGE_NOTES = {"New": "in the pipeline, not yet contacted", "Contacted": "first contact made", "Qualified": "owner interested, roof and ownership fit", "Site visit": "visit on site planned or done", "Offer": "offer sent",
               "Negotiation": "offer discussed, decision pending", "Won": "contract signed", "Lost": "closed without a deal"}


def my_deals() -> dict[int, dict]:
    """Deals on buildings of the chosen territory."""
    return {int(e): d for e, d in ws()["deals"].items() if int(e) in CTX.territory.index}


def tile_pipeline() -> None:
    """Tile "Sales pipeline": strong leads not yet in the pipeline, the open stages with their deals and kWp, and won and lost this year.
    A click on the pool opens the lead list on untouched Top 5 % leads; a click on a stage or box opens the pipeline."""
    c, deals = CTX, my_deals()
    section("Sales pipeline", "click a stage to open it")
    # The pool: strong leads (Top 5 % of the scope) that are not in the pipeline yet.
    free = c.pool[c.pool["strong"] & ~c.pool["egid"].isin(list(deals))]
    by_stage = {s: [e for e, d in deals.items() if d["stage"] == s] for s in STAGES}
    year = today()[:4]

    def closed_box(stage: str) -> dict:
        """Won and lost stand apart from the open stages, each with one fact: where the last deal was won, why deals are lost."""
        # Deals that reached this stage in the current year, the latest first.
        mine = sorted((e for e in by_stage[stage] if str(deals[e].get("stage_since", ""))[:4] == year), key=lambda e: deals[e].get("stage_since", ""), reverse=True)
        # For lost deals: how often each reason was given.
        reasons = pd.Series([str(deals[e].get("lost_reason") or "").strip() for e in mine], dtype="object")
        reasons = reasons[reasons != ""].value_counts()
        if not mine:
            fact = "none yet this year"
        elif stage == "Lost" and len(reasons):
            fact = f"most often: {reasons.index[0][:1].lower() + reasons.index[0][1:]} ({reasons.iloc[0]} of {len(mine)})"
        else:
            fact = f"last: {fmt_date(deals[mine[0]].get('stage_since', ''))} · {c.df.at[mine[0], 'municipality']}"
        return {"id": stage, "label": f"{stage} in {year}", "value": str(len(mine)), "sub": fact, "color": STAGE_COLOURS[stage], "note": STAGE_NOTES[stage]}

    # Data for the component (see PIPE_CSS): the pool, one step per open stage with its deals and kWp, and the boxes for won and lost.
    data = {"pool": {"value": fmt_int(len(free)), "label": "strong leads, not in your pipeline yet", "go": "Open leads →",
                     "note": f"top 5 % of {'your territory' if c.scope == 'territory' else 'the canton'}, from the model · {fmt_mwp(free['roof_potential_kwp'].sum())} roof potential"},
            "steps": [{"id": s, "label": s, "note": STAGE_NOTES[s], "value": str(len(by_stage[s])), "sub": f"{sum(deal_kwp(e) for e in by_stage[s]):.0f} kWp", "color": STAGE_COLOURS[s]} for s in OPEN_STAGES],
            "closedTitle": "Closed deals", "closed": [closed_box(s) for s in CLOSED_STAGES]}
    picked = got(C_PIPE(key="h_pipe", data=data, on_pick_change=_noop), "pick")
    st.html("<div class='sf-note'>" + " · ".join(f"<b>{s}</b>: {STAGE_NOTES[s]}" for s in OPEN_STAGES) + "</div>")
    if picked == "pool":
        preset_view("Best leads", l_strength="Top 5%", l_status="Untouched")
        go("leads")
    elif picked in STAGES:
        go("pipeline")


def tile_agenda() -> None:
    """The next seven days, as a list or as a strip of seven days. The choice is kept in the workspace."""
    days = [dt.date.today() + dt.timedelta(days=i) for i in range(7)]
    t, end = days[0].isoformat(), days[-1].isoformat()
    # The view starts from the choice saved in the workspace ("List" if the saved value is unknown).
    st.session_state.setdefault("h_agenda_view", setting("agenda_view", "List") if setting("agenda_view", "List") in ("List", "Calendar") else "List")
    left, right = st.columns([3, 2], vertical_alignment="center")
    with left:
        section("Agenda", "the next seven days, from today")
    with right:
        view = st.segmented_control("Agenda as", ["List", "Calendar"], key="h_agenda_view", required=True, label_visibility="collapsed", on_change=keep, args=("agenda_view", "h_agenda_view"))
    # Open, dated activities of the next seven days, notes left out, only on buildings in the data file (or on no building).
    items = [a for a in activities() if not a["done"] and a["date"] and t <= a["date"] <= end and a["kind"] != "Note" and (a["egid"] is None or a["egid"] in CTX.df.index)]
    # List: up to eight rows.
    if view != "Calendar":
        handle_activity(rows("h_agenda", [activity_row(a) for a in items[:8]], empty="Nothing planned in the next seven days.", dense=True))
        if len(items) > 8:
            st.html(f"<div class='sf-note'>and {len(items) - 8} more in the calendar</div>")
        return
    # Calendar: a strip of seven day cells (the calendar component in mode "Strip"), up to five entries per day.
    cells = [{"date": d.isoformat(), "label": f"{d.day}.{d.month}.", "out": False, "today": i == 0,
              "items": [{"id": a["id"], "time": a["time"], "title": a["title"] or a["kind"], "color": activity_colour(a), "done": False, "late": False,
                         "tip": " · ".join(x for x in (a["time"], a["kind"], a["title"], str(CTX.df.at[a["egid"], "label"]) if a["egid"] in CTX.df.index else "", customer_name(a["customer"])) if x)} for a in items if a["date"] == d.isoformat()]}
             for i, d in enumerate(days)]
    r = C_CAL(key="h_agenda_cal", data={"days": cells, "weekdays": [f"{d:%a}" for d in days], "mode": "Strip", "max": 5}, on_day_change=_noop, on_item_change=_noop)
    # A click on an entry opens it; a click elsewhere in a day opens a new activity on that date.
    if got(r, "item") in ws()["activities"]:
        activity_dialog(aid=got(r, "item"))
    elif got(r, "day"):
        activity_dialog(date=dt.date.fromisoformat(got(r, "day")))
    st.html("<div class='sf-note'>Click an entry to open it, a day to add an appointment.</div>")


def tile_next() -> None:
    """Tile "Next best leads": the five best-ranked buildings that are not in the pipeline, not set back and not listed, each with a button
    to add it to the pipeline. A click opens the building."""
    c = CTX
    where = "your territory" if c.scope == "territory" else "the canton"
    section("Next best leads", f"untouched, best of {where}")
    free = c.pool[~c.pool["egid"].isin([int(e) for e in ws()["deals"]]) & ~c.pool["set_back"] & ~c.pool["listed"]].head(5)
    r = rows("h_next", lead_rows(free, cols=("Type and year", "Roof")), actions=(("add", "Add to pipeline"),), empty="No untouched lead left in this territory.", dense=True)
    if r.act and r.act.get("a") == "add":
        set_deal(int(r.act["id"]))
        st.rerun()
    if r.pick is not None:
        open_building(int(r.pick))
        st.rerun()


def alert_rows(items: list[dict]) -> list[dict]:
    """Alerts (from alerts()) as rows: a coloured chip for the type, building and customer, and a button: "Done" for an overdue activity,
    "Plan" for the others."""
    label = {"overdue": ("Overdue", SIG["bad"]), "no_next": ("No next step", SIG["warn"]), "first": ("To contact", SIG["warn"]), "stalled": ("Stalled", SIG["warn"])}
    out = []
    for x in items:
        place = " · ".join(([str(CTX.df.at[x["egid"], "label"]), str(CTX.df.at[x["egid"], "municipality"])] if x["egid"] in CTX.df.index else []) + ([customer_name(x["customer"])] if customer_name(x["customer"]) else []))
        out.append({"id": x["id"], "title": x["title"], "sub": place, "chips": [[label[x["type"]][0], label[x["type"]][1], ""]], "right": x["when"], "actions": [["done", "Done"]] if x["type"] == "overdue" else [["plan", "Plan"]]})
    return out


def tile_alerts() -> None:
    """Tile "Alerts" on the sales home: up to seven alerts about the territory (or about no building)."""
    items = [x for x in alerts() if x["egid"] is None or x["egid"] in CTX.territory.index]
    section("Alerts", f"{len(items)} open" if items else "")
    r = rows("h_alerts", alert_rows(items[:7]), empty="Nothing needs your attention.", dense=True)
    by_id = {x["id"]: x for x in items}
    # "Done" closes an overdue activity; "Plan" opens a new call for the building. A click on a row opens the overdue activity or the building.
    if r.act and r.act.get("id") in by_id:
        x = by_id[r.act["id"]]
        if r.act.get("a") == "done":
            ws()["activities"][x["id"]]["done"] = True
            save()
            st.rerun()
        activity_dialog(egid=x["egid"], kind="Call")
    elif r.pick in by_id:
        x = by_id[r.pick]
        if x["type"] == "overdue":
            activity_dialog(aid=x["id"])
        elif x["egid"] is not None:
            open_building(x["egid"])
            st.rerun()
    if len(items) > 7:
        st.html(f"<div class='sf-note'>and {len(items) - 7} more</div>")


def campaign_stats(k: dict) -> dict:
    """What became of the recipients of a campaign, read from the deals."""
    stages = [stage_of(e) for e in k.get("recipients", [])]
    # Contacted: in any stage after "New" (lost deals included); qualified: from "Qualified" to "Won".
    return {"recipients": len(stages), "contacted": sum(s in STAGES[1:] for s in stages), "qualified": sum(s in QUALIFIED_OR_FURTHER for s in stages), "won": sum(s == "Won" for s in stages), "expected": float(k.get("expected") or 0.0)}


def campaign_row(k: dict, compact: bool = False) -> dict:
    """A campaign as a row: name, channel, recipients and dates, a chip for its status and, once launched, how many were reached and won
    against the expected number. `compact` leaves bar and result out (the campaign list on the campaign page)."""
    s = campaign_stats(k)
    period = " – ".join(fmt_date(k[x]) for x in ("start", "end") if k.get(x))
    return {"id": k["id"], "title": k["name"], "sub": " · ".join([k["channel"]] + ([f"{fmt_int(s['recipients'])} recipients"] if s["recipients"] else ["no recipients yet"]) + ([period] if period else [])),
            "chips": [[k["status"], state_colour(k["status"]), ""]], **({"bar": [s["contacted"] / s["recipients"], f"{s['contacted']} of {fmt_int(s['recipients'])} reached"], "right": f"{s['won']} won · {fmt_count(s['expected'])} expected"} if s["recipients"] and not compact else {})}


def tile_campaigns() -> None:
    """Tile "Campaigns": up to five campaigns with their progress; a click opens the campaign."""
    section("Campaigns", "reached and won, against what the model expects")
    # Running campaigns first (index 2 of CAMPAIGN_STATES), then by start date, undated ones last.
    ks = sorted(ws()["campaigns"].values(), key=lambda k: (CAMPAIGN_STATES.index(k["status"]) not in (2,), k.get("start") or "9999"))
    r = rows("h_camp", [campaign_row(k) for k in ks[:5]], empty="No campaign yet. Plan one under Campaigns.", dense=True)
    if r.pick is not None:
        go("campaigns", k_open=r.pick)


def tile_upcoming() -> None:
    """Tile "Coming up": starts and ends of campaigns in the next 30 days."""
    t, end = today(), (dt.date.today() + dt.timedelta(days=30)).isoformat()
    section("Coming up", "campaign dates in the next 30 days")
    events = sorted([(k[x], f"{'Starts' if x == 'start' else 'Ends'}: {k['name']}", k) for k in ws()["campaigns"].values() for x in ("start", "end") if k.get(x) and t <= k[x] <= end], key=lambda e: e[0])
    r = rows("h_up", [{"id": f"{k['id']}{i}", "time": fmt_day(d), "title": text, "sub": k["channel"], "chips": [[k["status"], state_colour(k["status"]), ""]]} for i, (d, text, k) in enumerate(events[:6])], empty="No campaign starts or ends in the next 30 days.", dense=True)
    # Row ids are the campaign id plus a counter (one campaign can have two dates); the first nine characters are the campaign id.
    if r.pick is not None:
        go("campaigns", k_open=str(r.pick)[:9])


def tile_areas() -> None:
    """Tile "Where to go next": the five areas of the territory with the highest expected first installations per 100 buildings."""
    section("Where to go next", "areas with the highest expected rate")
    t = area_table(CTX.territory)
    t = t[~t["small"]].sort_values("per_100", ascending=False).head(5)   # areas under 300 buildings get no forecast (Model plan 12.11)
    r = rows("h_areas", [{"id": a, "n": i + 1, "title": a, "sub": f"{fmt_int(x.buildings)} buildings without PV · {x.share_pv:.0f} % already have PV", "bar": [x.per_100 / max(t["per_100"].max(), 0.01), f"{x.per_100:.1f} per 100"], "right": f"{fmt_count(x.expected)} expected"}
                          for i, (a, x) in enumerate(zip(t.index, t.itertuples()))], empty="No area in this territory has the 300 buildings without PV a forecast needs.", dense=True)
    if r.pick is not None:
        go("areas", a_area=r.pick)


def marketing_alerts() -> list[dict]:
    """Campaign alerts as rows: running past its end date, running and ending within 7 days, draft or planned with a start within 7 days
    (or already past), and drafts without dates."""
    t, out = dt.date.today(), []
    for k in ws()["campaigns"].values():
        start, end = (dt.date.fromisoformat(k[x]) if k.get(x) else None for x in ("start", "end"))
        if k["status"] == "Running" and end and end < t:
            out.append((k, "Ended, not closed", SIG["bad"], f"ended {fmt_date(k['end'])}"))
        elif k["status"] == "Running" and end and (end - t).days <= 7:
            out.append((k, "Ends soon", SIG["warn"], fmt_day(k["end"])))
        elif k["status"] in ("Draft", "Planned") and start and (start - t).days <= 7:
            out.append((k, "Starts soon, not launched" if start >= t else "Start date passed", SIG["warn"] if start >= t else SIG["bad"], fmt_day(k["start"])))
        elif k["status"] == "Draft" and not start:
            out.append((k, "Draft without dates", SIG["off"], ""))
    return [{"id": k["id"], "title": k["name"], "sub": k["channel"], "chips": [[text, colour, ""]], "right": right} for k, text, colour, right in out]


def tile_malerts() -> None:
    """Tile "Alerts" on the marketing home: campaign alerts; a click opens the campaign."""
    items = marketing_alerts()
    section("Alerts", f"{len(items)} open" if items else "")
    r = rows("h_malerts", items[:7], empty="Nothing needs your attention.", dense=True)
    if r.pick is not None:
        go("campaigns", k_open=r.pick)


def bars_with_labels(data: pd.DataFrame, x: str, y: str, height: int = 230, colour: str | None = None, ordinal: bool = True) -> None:
    """Vertical bars with the value on top, one series. x is an ordinal axis (years, weeks) unless `ordinal` is False."""
    base = alt.Chart(data).encode(x=alt.X(f"{x}:{'O' if ordinal else 'N'}", sort=None, title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y(f"{y}:Q", title=None, axis=alt.Axis(labels=False, ticks=False, domain=False, grid=False)), tooltip=[alt.Tooltip(f"{x}:N"), alt.Tooltip(f"{y}:Q", format=",.0f")])
    chart(base.mark_bar(color=colour or ACCENT[CTX.theme], cornerRadiusEnd=4, size=22) + base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text(f"{y}:Q", format=",.0f")), height)


def tile_market() -> None:
    """Tile "Installations per year": first installations in the territory per year, the ten years up to the reference year."""
    c = CTX
    section("Installations per year", "first installations in your territory")
    seen = c.territory[c.territory["stage"] == "has_pv"]["pv_first_year"].dropna().astype(int)
    bars_with_labels(seen[(seen >= c.ref_year - 9) & (seen <= c.ref_year)].value_counts().sort_index().rename_axis("year").reset_index(name="installations"), "year", "installations")


def tile_strength() -> None:
    """Tile "Leads by strength and type": buildings in the Top 20 % of the scope per building type, stacked by class."""
    c = CTX
    section("Leads by strength and building type", f"top 20 % of the {'territory' if c.scope == 'territory' else 'canton'}")
    data = c.pool[c.pool["cls"] != "Other"].groupby(["building_type", "cls"]).size().rename("buildings").reset_index()
    # Stacked in the order of CLASSES (Top 1% first): the calculated field "rank" is the position of the class in that list.
    cc = alt.Chart(data).mark_bar(size=18, stroke=TOKENS[c.theme]["card"], strokeWidth=2).encode(
        y=alt.Y("building_type:N", sort=TYPES, title=None), x=alt.X("buildings:Q", title="Buildings"), order=alt.Order("rank:Q"),
        color=alt.Color("cls:N", sort=CLASSES[:4], scale=alt.Scale(domain=CLASSES[:4], range=[CLASS_COLOURS[c.theme][k] for k in CLASSES[:4]]), legend=alt.Legend(orient="top", title=None)),
        tooltip=["building_type:N", "cls:N", alt.Tooltip("buildings:Q", format=",.0f")]).transform_calculate(rank=f"indexof({json.dumps(CLASSES)}, datum.cls)")
    chart(cc, 230)


def tile_activity() -> None:
    """Tile "Activities per week": contacts marked done per week (Monday to Sunday), the last eight weeks."""
    section("Activities per week", "calls, visits, meetings and letters done, last eight weeks")
    monday = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    weeks = [monday - dt.timedelta(days=7 * i) for i in range(7, -1, -1)]
    # Calls, visits, meetings and letters marked done; entries the app wrote itself are not counted.
    done = [dt.date.fromisoformat(a["date"]) for a in activities() if a["done"] and not a["auto"] and a["date"] and a["kind"] in KINDS[:4]]
    data = pd.DataFrame({"week": [f"{w:%d.%m.}" for w in weeks], "activities": [sum(w <= d < w + dt.timedelta(days=7) for d in done) for w in weeks]})
    bars_with_labels(data, "week", "activities")


def tile_value() -> None:
    """Tile "Pipeline value by stage": kWp of the open deals in each stage."""
    c, deals = CTX, my_deals()
    section("Pipeline value by stage", "kWp of the open deals in each stage")
    stage_bars(pd.DataFrame({"stage": OPEN_STAGES, "kWp": [sum(deal_kwp(e) for e, d in deals.items() if d["stage"] == s) for s in OPEN_STAGES]}), "kWp", OPEN_STAGES)


def tile_closed() -> None:
    """Tile "Won and lost by month": deals won and lost per month in the last six months, by the date they reached that stage."""
    deals = my_deals()
    section("Won and lost by month", "closed deals, last six months")
    first = dt.date.today().replace(day=1)
    # (year, month) of this month and the five before, oldest first; e.g. in February 2027: September 2026 to February 2027.
    months = [(first.year + (first.month - 1 - i) // 12, (first.month - 1 - i) % 12 + 1) for i in range(5, -1, -1)]
    rows_ = [{"month": f"{m:02d}.{y}", "result": s, "deals": sum(1 for d in deals.values() if d["stage"] == s and str(d.get("stage_since", ""))[:7] == f"{y}-{m:02d}")} for y, m in months for s in ("Won", "Lost")]
    cc = alt.Chart(pd.DataFrame(rows_)).mark_bar(cornerRadiusEnd=3).encode(x=alt.X("month:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)), xOffset=alt.XOffset("result:N", sort=["Won", "Lost"]), y=alt.Y("deals:Q", title=None, axis=alt.Axis(tickMinStep=1)),
                                                                           color=alt.Color("result:N", sort=["Won", "Lost"], scale=alt.Scale(domain=["Won", "Lost"], range=[STAGE_COLOURS["Won"], STAGE_COLOURS["Lost"]]), legend=alt.Legend(orient="top", title=None)), tooltip=["month:N", "result:N", "deals:Q"])
    chart(cc, 230)


def tile_strong_areas() -> None:
    """Tile "Strong leads by area": the eight areas with the most Top 5 % leads."""
    c = CTX
    section("Strong leads by area", f"top 5 % of the {'territory' if c.scope == 'territory' else 'canton'}")
    hbars(c.pool[c.pool["strong"]].groupby("area").size().sort_values(ascending=False).head(8).rename("leads").rename_axis("area").reset_index(), "area", "leads", c.theme, height=250)


def tile_share_areas() -> None:
    """Tile "Solar share by area": the eight areas with the highest share of residential buildings with PV."""
    section("Solar share by area", "share of residential buildings that already have PV, highest first")
    t_ = area_table()
    # Only areas with at least 300 buildings without PV if there are at least five of them; otherwise all areas (e.g. in a small territory).
    t_ = t_[t_["buildings"] >= (300 if (t_["buildings"] >= 300).sum() >= 5 else 0)].sort_values("share_pv", ascending=False).head(8)
    hbars(t_["share_pv"].round(1).rename("percent").rename_axis("area").reset_index(), "area", "percent", CTX.theme, fmt=".1f", height=250)


def tile_recent_areas() -> None:
    """Tile "Heating replaced recently by area": the eight areas with the most buildings with that signal."""
    section("Heating replaced recently by area", "buildings with a heat pump entered in the last two years")
    hbars(CTX.pool[CTX.pool["hp_recent"]].groupby("area").size().sort_values(ascending=False).head(8).rename("buildings").rename_axis("area").reset_index(), "area", "buildings", CTX.theme, height=250)


def stage_bars(data: pd.DataFrame, value: str, stages: list[str], fmt: str = ",.0f") -> None:
    """One bar per stage in the colour of the stage, the value on top."""
    base = alt.Chart(data).encode(x=alt.X("stage:N", sort=stages, title=None, axis=alt.Axis(labelAngle=0, labelOverlap=False, labelFontSize=10)), y=alt.Y(f"{value}:Q", title=None, axis=alt.Axis(labels=False, ticks=False, domain=False, grid=False)),
                                  tooltip=["stage:N"] + [alt.Tooltip(f"{k}:Q", format=fmt if k == value else ",.0f") for k in data.columns if k != "stage"])
    chart(base.mark_bar(cornerRadiusEnd=4, size=26).encode(color=alt.Color("stage:N", sort=stages, scale=alt.Scale(domain=stages, range=[STAGE_COLOURS[s] for s in stages]), legend=None))
          + base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text(f"{value}:Q", format=fmt)), 230)


def tile_days() -> None:
    """Tile "Days in stage": for each open stage, the average number of days its deals have been in it (0 for an empty stage)."""
    deals, t = my_deals(), dt.date.today()
    section("Days in stage", "open deals: average days since the stage last changed")
    waits = {s: [(t - dt.date.fromisoformat(d.get("stage_since") or t.isoformat())).days for d in deals.values() if d["stage"] == s] for s in OPEN_STAGES}
    stage_bars(pd.DataFrame({"stage": OPEN_STAGES, "days": [float(np.mean(v)) if v else 0.0 for v in waits.values()], "deals": [len(v) for v in waits.values()]}), "days", OPEN_STAGES)


def tile_heating() -> None:
    """Tile "Strong leads by heating": Top 5 % leads by the heating group of the register."""
    c = CTX
    section("Strong leads by heating", f"top 5 % of the {'territory' if c.scope == 'territory' else 'canton'}, heating according to the register")
    hbars(c.pool[c.pool["strong"]].groupby("heating_group", observed=True).size().sort_values(ascending=False).rename("leads").rename_axis("heating").reset_index(), "heating", "leads", c.theme, height=250)


def tile_expected_areas() -> None:
    """Tile "Expected installations by area": the eight areas with the highest expected number (area model A), only areas with a forecast."""
    section("Expected installations by area", "next 12 months, from the model")
    t = area_table()
    t = t[~t["small"]]   # areas under 300 buildings get no forecast (Model plan 12.11)
    if len(t) == 0:
        st.html("<div class='sf-note'>No area in this territory has the 300 buildings without PV a forecast needs.</div>")
        return
    hbars(t["expected"].sort_values(ascending=False).head(8).round(0).rename("installations").rename_axis("area").reset_index(), "area", "installations", CTX.theme, height=250)


def tile_roof_areas() -> None:
    """Tile "Untapped roof potential by area": roof potential of the buildings without PV in MWp, the eight areas with the most."""
    section("Untapped roof potential by area", "MWp on roofs without PV")
    hbars((CTX.pool.groupby("area")["roof_potential_kwp"].sum() / 1000).sort_values(ascending=False).head(8).round(1).rename("MWp").rename_axis("area").reset_index(), "area", "MWp", CTX.theme, fmt=",.1f", height=250)


def tile_periods() -> None:
    """Tile "Buildings without PV by period": buildings without PV per construction period (buildings without a year left out)."""
    section("Buildings without PV by period", "construction period according to the register")
    g = CTX.pool[CTX.pool["built_band"].isin(BUILT[1:])].groupby("built_band", observed=True).size().reindex(BUILT[1:]).fillna(0)
    bars_with_labels(g.rename("buildings").rename_axis("period").reset_index(), "period", "buildings", ordinal=False)


def tile_campaign_funnel() -> None:
    """Tile "Campaign funnel": the recipients of all running and finished campaigns, and how many were reached, qualified and won."""
    section("Campaign funnel", "all launched campaigns: recipients and what became of them")
    stats = [campaign_stats(k) for k in ws()["campaigns"].values() if k["status"] in ("Running", "Done")]
    if not stats:
        st.html("<div class='sf-note'>No campaign launched yet. Plan and launch one under Campaigns.</div>")
        return
    steps = ["Recipients", "Reached", "Qualified", "Won"]
    data = pd.DataFrame({"step": steps, "buildings": [sum(x[k] for x in stats) for k in ("recipients", "contacted", "qualified", "won")]})
    base = alt.Chart(data).encode(x=alt.X("step:N", sort=steps, title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("buildings:Q", title=None, axis=alt.Axis(labels=False, ticks=False, domain=False, grid=False)), tooltip=["step:N", alt.Tooltip("buildings:Q", format=",.0f")])
    chart(base.mark_bar(cornerRadiusEnd=4, size=34).encode(color=alt.Color("step:N", sort=steps, scale=alt.Scale(domain=steps, range=[GREY, STAGE_COLOURS["Contacted"], STAGE_COLOURS["Qualified"], STAGE_COLOURS["Won"]]), legend=None))
          + base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text("buildings:Q", format=",.0f")), 230)


# Tile name -> function that draws it, for the sales home (TILES) and the marketing home (MTILES).
TILES = {"Sales pipeline": tile_pipeline, "Agenda": tile_agenda, "Next best leads": tile_next, "Alerts": tile_alerts, "Installations per year": tile_market, "Leads by strength and type": tile_strength, "Activities per week": tile_activity,
         "Pipeline value by stage": tile_value, "Won and lost by month": tile_closed, "Strong leads by area": tile_strong_areas, "Days in stage": tile_days, "Strong leads by heating": tile_heating}
MTILES = {"Campaigns": tile_campaigns, "Coming up": tile_upcoming, "Where to go next": tile_areas, "Alerts": tile_malerts, "Installations per year": tile_market, "Solar share by area": tile_share_areas, "Leads by strength and type": tile_strength,
          "Heating replaced recently by area": tile_recent_areas, "Expected installations by area": tile_expected_areas, "Untapped roof potential by area": tile_roof_areas, "Buildings without PV by period": tile_periods,
          "Campaign funnel": tile_campaign_funnel}


def home(sales: bool) -> None:
    """One home per department: four figures, then the tiles the user has chosen, two per row."""
    c, s = CTX, ws()["settings"]
    # Defaults and options of this home, the key of the saved choice in the workspace, and the tile functions.
    default, extra, name, drawn = (SALES_TILES, SALES_EXTRA, "tiles_sales", TILES) if sales else (MARKETING_TILES, MARKETING_EXTRA, "tiles_marketing", MTILES)
    options = default + extra
    left, right = st.columns([6, 1], vertical_alignment="bottom")
    left.html(f"<div class='sf-title'>{'Sales' if sales else 'Marketing'} home</div>")
    # Customise: choose and order the tiles; the sales home also sets after how many days in one stage a deal counts as stalled.
    with right.popover("Customise", icon=":material/tune:", width="stretch"):
        st.multiselect("Tiles, in this order", options, default=[x for x in s.get(name, default) if x in options], key=f"h_{name}", on_change=keep, args=(name, f"h_{name}"),
                       help="Remove a tile to hide it, add one of the charts from the list. Tiles appear in the order in which you pick them, two per row.")
        if sales:
            st.number_input("Alert when a deal sits in one stage for more than (days)", min_value=3, max_value=120, value=int(s.get("stall_days", 14)), key="h_stall", on_change=keep, args=("stall_days", "h_stall"))
    # Only names that still exist are drawn (a saved choice may name a tile that is gone).
    tiles = [x for x in s.get(name, default) if x in options]
    if sales:
        # Sales figures: appointments today, open alerts in the territory, deals from Contacted to Negotiation, deals won this year.
        deals, t_ = my_deals(), today()
        now = [a for a in activities() if a["date"] == t_ and not a["done"] and a["kind"] != "Note"]
        open_alerts = [x for x in alerts() if x["egid"] is None or x["egid"] in c.territory.index]
        working = [e for e, d in deals.items() if d["stage"] in OPEN_STAGES[1:]]
        won = [e for e, d in deals.items() if d["stage"] == "Won" and str(d.get("stage_since", ""))[:4] == t_[:4]]
        kpis([("Appointments today", str(len(now)), f"next: {now[0]['time'] or 'all day'} · {esc(now[0]['title'] or now[0]['kind'])}" if now else "nothing planned"),
              ("Alerts", str(len(open_alerts)), "overdue, no next step, stalled", "alert" if open_alerts else ""),
              ("Deals in progress", str(len(working)), f"{sum(deal_kwp(e) for e in working):.0f} kWp · contacted to negotiation"),
              (f"Won in {t_[:4]}", str(len(won)), f"{sum(deal_kwp(e) for e in won):.0f} kWp", "good")])
    else:
        # Marketing figures: buildings without PV, expected first installations (class hit rates), running campaigns, and the share of the
        # recipients of launched campaigns that are in the pipeline beyond "New".
        e, rng = exp_text(c.pool)
        ks = [k for k in ws()["campaigns"].values() if k["status"] in ("Running", "Done")]
        stats = [campaign_stats(k) for k in ks]
        sent, reached = sum(x["recipients"] for x in stats), sum(x["contacted"] for x in stats)
        running = [k for k in ks if k["status"] == "Running"]
        kpis([("Buildings without PV", fmt_int(len(c.pool)), c.territory_name), ("Expected first installations", e, f"next 12 months · {rng}", "model"),
              ("Campaigns running", str(len(running)), f"{fmt_int(sum(len(k.get('recipients', [])) for k in running))} recipients"),
              ("Reached", f"{100 * reached / sent:.0f} %" if sent else "–", f"{fmt_int(reached)} of {fmt_int(sent)} recipients are in the pipeline, contacted or further" if sent else "no campaign launched yet")])
    for i in range(0, len(tiles), 2):   # two tiles per row, so that the rows line up
        for column, tile in zip(st.columns(2, gap="medium"), tiles[i:i + 2]):
            with column, st.container(border=True, height="stretch"):
                drawn[tile]()
    if not tiles:
        st.info("All tiles are hidden. Choose some under Customise.")


def page_home() -> None:
    """Page "Home" of sales."""
    home(sales=True)


def page_mhome() -> None:
    """Page "Home" of marketing."""
    home(sales=False)


# ----------------------------------------------------------------------------------------------------- Sales · Leads
# The lead list: residential buildings without PV, ranked by the model and filtered by the user, shown as a list, a map or both, with a
# quick view of one building. A view is a named set of filters. "Has PV, room to expand" lists buildings with PV instead: a second
# stage computed from the roof, not a forecast.
#
# Built-in views: the filters each one sets on top of LEAD_DEFAULTS. Views the user saves live in the workspace.
VIEWS = {"Best leads": {}, "Qualified leads": {"l_recent": True, "l_strength": "Top 20%"}, "Heating replaced recently": {"l_recent": True, "l_strength": "All"}, "New ground": {"l_new": True}, "Has PV, room to expand": {}}
# Default value of every lead filter, keyed by its widget key.
LEAD_DEFAULTS = {"l_strength": "Top 5%", "l_type": [], "l_status": "Any", "l_built": "Any", "l_heat": [], "l_roof": 0, "l_new": False, "l_recent": False, "l_listed": True, "l_covered": True, "l_order": ORDERS[0]}
# Status filter: any building, not in the pipeline, in the pipeline, or one stage.
LEAD_STATUS = ["Any", "Untouched", "In pipeline"] + STAGES


def apply_view() -> None:
    """A view is a named set of filters: choosing one sets them all."""
    name = st.session_state.get("l_view") or "Best leads"
    for k, v in {**LEAD_DEFAULTS, **VIEWS.get(name, ws()["views"].get(name, {}))}.items():
        st.session_state[k] = v
    st.session_state["l_page"] = 1


def lead_filters(base: pd.DataFrame, f: dict, ranked: bool = True) -> pd.DataFrame:
    """The model filters (strength, listed) are skipped when the user asks for leads by their stage: a lead in work never disappears."""
    # `f` holds the filter values by widget key (see LEAD_DEFAULTS).
    if ranked:
        base = base[base["pct"] <= STRENGTHS[f["l_strength"]]]
        if f["l_listed"]:
            base = base[~base["listed"]]
    if f["l_type"]:
        base = base[base["building_type"].isin(f["l_type"])]
    if f["l_built"] != "Any":
        base = base[base["built_band"] == f["l_built"]]
    if f["l_heat"]:
        base = base[base["heating_group"].isin(f["l_heat"])]
    if f["l_roof"]:
        base = base[base["roof_potential_kwp"] >= f["l_roof"]]
    if f["l_new"]:   # no PV in the 100 m square, and none on the same parcel or in the same building complex (as the signal "New ground")
        base = base[(base["pv_in_hectare"] == 0) & ~base["set_back"]]
    if f["l_recent"]:
        base = base[base["hp_recent"]]
    return base


def page_leads() -> None:
    """Page "Leads": the ranked buildings without PV in the territory, with filters, saved views, key figures, list, map, quick view and export."""
    c, w = CTX, ws()
    head("Leads", "Residential buildings ranked by the model. One list, several views.")
    # The built-in views, then the user's saved views; choosing one sets all its filters (apply_view).
    views = list(VIEWS) + [v for v in w["views"] if v not in VIEWS]
    view = st.pills("View", views, format_func=md_plain, key=sticky("l_view", "Best leads"), on_change=apply_view, label_visibility="collapsed") or "Best leads"
    # The view "Has PV, room to expand" lists buildings with PV, so the model's filters (strength, scope, status, order) are switched off.
    with_pv = view == "Has PV, room to expand"
    if view == "Qualified leads":   # two signals at once: the model and a fact from the register
        st.html("<div class='sf-note' style='margin:-4px 0 8px'>Two signals at once: among the best 20 % of the model, and a heat pump entered in the register recently.</div>")
    # Filter bar, in two rows of columns.
    with st.container(border=True):
        f1, f2, g2 = st.columns([3.4, 2.4, 1.8], vertical_alignment="bottom")
        f3, f4, g1, g5, g3, g6, g4 = st.columns([2.0, 1.5, 2.1, 1.1, 1.3, 1.0, 1.0], vertical_alignment="bottom")
        f1.segmented_control("Lead strength", list(STRENGTHS), key=sticky("l_strength", "Top 5%"), required=True, disabled=with_pv, help="Cumulative: Top 10% contains the Top 5% and the Top 1%. Rank among buildings of the same type (1–2 dwellings, or 3 and more).")
        # Rank within the territory or the canton: a workspace setting, which the shell reads to set CTX.scope.
        if c.has_territory:
            f2.segmented_control("Compared with", ["My territory", "Canton"], default=setting("scope", "My territory"), key="l_scope", on_change=keep, args=("scope", "l_scope"), required=True, disabled=with_pv,
                                 help="My territory: the best of the buildings you can work on. Canton: the best of all buildings in the canton; a city then has few strong leads.")
        else:
            f2.html("<div class='sf-note' style='padding-bottom:8px'>Compared with all buildings of the canton. Choose a territory to rank within it.</div>")
        f3.multiselect("Building type", TYPES, key=sticky("l_type", []), placeholder="All")
        f4.selectbox("Status", LEAD_STATUS, key=sticky("l_status", "Any"), disabled=with_pv, help="Untouched: not in your pipeline yet. A stage shows every building in that stage, whatever the other filters say.")
        with g5.popover("More", icon=":material/tune:", width="stretch"):
            st.selectbox("Built", BUILT, key=sticky("l_built", "Any"))
            st.multiselect("Heating (register)", c.meta["heating_groups"], key=sticky("l_heat", []), placeholder="All")
            st.number_input("Roof potential at least (kWp)", min_value=0, max_value=500, step=5, key=sticky("l_roof", 0))
            st.toggle("Heating replaced recently", key=sticky("l_recent", False), help="Heat pump entered in the register in the last two years on a building older than 25 years.")
            st.toggle("New ground only", key=sticky("l_new", False), help="Only buildings in a 100 m square without any PV installation yet, and without PV on the same parcel or in the same building complex.")
            st.toggle("Hide listed buildings", key=sticky("l_listed", True))
            st.toggle("PV next to it: list last", key=sticky("l_covered", True), help="Buildings whose parcel or building complex already has PV: larger buildings in that situation hardly ever add their own installation, and buildings with PV on the same parcel installed less often in the validation years (1 or 2 dwellings: about a third as often; other residential buildings: somewhat less often).")
        # Save the current filters as a named view; it becomes the chosen view on the next run (through the sticky store). A saved view can be
        # deleted again; the list then returns to "Best leads".
        with g6.popover("Save", icon=":material/bookmark:", width="stretch"):
            name = st.text_input("Save these filters as a view", placeholder="e.g. Oil-heated houses in Uster")
            if st.button("Save view", disabled=not name.strip() or name.strip() in VIEWS, width="stretch"):
                w["views"][name.strip()] = {k: st.session_state.get(k, v) for k, v in LEAD_DEFAULTS.items()}
                save()
                st.session_state["_sticky"]["l_view"] = name.strip()
                st.session_state.pop("l_view", None)
                st.rerun()
            if view in w["views"] and st.button(f"Delete the view “{md_plain(view)}”", width="stretch"):
                w["views"].pop(view)
                save()
                preset_view("Best leads")
                st.rerun()
        g1.selectbox("Order by", ORDERS, key=sticky("l_order", ORDERS[0]), disabled=with_pv, help="In building type: the top of each type first, so that large buildings are not crowded out. Likelihood × roof: where the most capacity is expected.")
        mode = g2.segmented_control("Show as", ["Split", "List", "Map"], key=sticky("l_mode", "Split"), required=True)
        with g3.popover("Columns", icon=":material/view_column:", width="stretch"):
            st.pills("Shown in each row", LEAD_COLUMNS, selection_mode="multi", default=setting("lead_cols", LEAD_COLUMNS), key="l_cols", on_change=keep, args=("lead_cols", "l_cols"))
        g4.selectbox("Per page", [10, 25, 50], index=[10, 25, 50].index(setting("per_page", 25)), key="l_per", on_change=keep, args=("per_page", "l_per"))
    # The current filter values, and the user's choice of columns and rows per page.
    f = {k: st.session_state.get(k, v) for k, v in LEAD_DEFAULTS.items()}
    cols, per_page = setting("lead_cols", LEAD_COLUMNS), int(setting("per_page", 25))
    # Buildings that are in the pipeline already (they have a deal).
    touched = [int(e) for e in w["deals"]]
    # Has PV, room to expand: buildings with PV and at least 10 kWp of unused roof whose roof data are not doubtful, the most room first.
    # The two signal filters (recent heating, new ground) do not apply to them.
    if with_pv:
        cand = with_ranks(c.territory[c.territory["stage"] == "has_pv"])
        cand = lead_filters(cand[(cand["expansion_kwp"] >= 10) & ~cand["doubtful_roof"]], {**f, "l_recent": False, "l_new": False}, ranked=False).sort_values("expansion_kwp", ascending=False)
    # Filter by stage: every building in that stage (or in the pipeline at all), whatever its rank; ranked ones first, the best first.
    elif f["l_status"] in STAGES or f["l_status"] == "In pipeline":
        wanted = [int(e) for e, d in w["deals"].items() if f["l_status"] == "In pipeline" or d["stage"] == f["l_status"]]
        cand = lead_filters(with_ranks(c.territory[c.territory["egid"].isin(wanted)]), f, ranked=False).sort_values("pct", na_position="last")
    # The normal case: the ranked pool of the territory (CTX.pool, best first within each building type), untouched buildings only if asked.
    else:
        cand = lead_filters(c.pool[~c.pool["egid"].isin(touched)] if f["l_status"] == "Untouched" else c.pool, f)
        # "Rank overall": the model's rank among all buildings of the canton, both types together. "Likelihood × roof": expected kWp first.
        if f["l_order"] == ORDERS[1]:
            cand = cand.sort_values("rank_canton")
        elif f["l_order"] == ORDERS[2]:
            cand = cand.sort_values("kwp_score", ascending=False)
        # Set-back buildings go to the end; both parts keep their order.
        if f["l_covered"] and cand["set_back"].any():
            cand = pd.concat([cand[~cand["set_back"]], cand[cand["set_back"]]])
    if len(cand) == 0:
        st.warning("No building matches these filters.")
        return
    # Key figures of the matches. For buildings with PV: room on the roof and installed capacity.
    if with_pv:
        kpis([("Buildings", fmt_int(len(cand)), "with PV and at least 10 kWp of unused roof"), ("Unused roof capacity", fmt_mwp(cand['expansion_kwp'].sum()), "roof potential minus installed, upper limit"),
              ("Installed today", fmt_mwp(cand['pv_kwp'].sum()), f"median {cand['pv_kwp'].median():.1f} kWp per building"), ("Median room", f"{cand['expansion_kwp'].median():.0f} kWp", "per building")])
    else:
        # For leads: matches, expected first installations with range (class hit rates of the ranked matches), the lift against a random pick
        # from the territory's buildings without PV, and the roof potential. e.g. 5 expected among 100 buildings at an average rate of 0.01 -> 5.0×.
        ranked = cand[cand["rate"].notna()]
        e, low, high = expected(ranked)
        base = float(c.pool["rate"].mean())
        kpis([("Matching buildings", fmt_int(len(cand)), f"of {fmt_int(len(c.pool))} without PV"), ("Expected first installations", fmt_count(e), f"in 12 months · range {fmt_count(low, e)} to {fmt_count(high, e)}", "model"),
              ("Against a random pick", f"{e / len(ranked) / base:.1f}×" if len(ranked) and base > 0 else "–", f"{100 * e / max(1, len(ranked)):.1f} per 100 · territory {100 * base:.1f}", "model"),
              ("Roof potential", fmt_mwp(cand['roof_potential_kwp'].sum()), "of the matching buildings, upper limit")])
    # Paging.
    pages = max(1, math.ceil(len(cand) / per_page))
    sticky("l_page", 1)   # the page of the list survives opening a building and coming back
    page = min(int(st.session_state["l_page"] or 1), pages)
    if page != st.session_state["l_page"]:
        st.session_state["l_page"] = page   # fewer pages than before: the control below must not start beyond the last one
    top = cand.iloc[(page - 1) * per_page: page * per_page]
    # The buildings of this page are the worklist: Previous and Next on the building page step through them.
    st.session_state["worklist"] = [int(e) for e in top["egid"]]
    first = int(top["egid"].iloc[0])
    # Part of the list's key: raising it after an action on ticked rows draws a fresh list without ticks.
    nonce = st.session_state.get("l_nonce", 0)

    def current() -> int:
        """The building in the quick view: the one clicked last, in the list or on the map, if it is among the matches; otherwise the
        first of this page. List, map and quick view all ask here, so they never show different buildings."""
        e = st.session_state.get("peek")
        return int(e) if e in cand.index else first

    def the_list() -> None:
        """The list of this page. Ticked rows get actions above the list: add to the pipeline, add to a campaign, export as CSV."""
        bar = st.container()   # the actions for ticked rows sit above the list
        # The column "Signals" is shown only in the layout "List", where the rows have room. A click on a row shows it in the quick view.
        r = rows(f"l_rows_{nonce}", lead_rows(top, (page - 1) * per_page + 1, [x for x in cols if mode == "List" or x != "Signals"]), selected=current(), checks=True)
        if r.pick is not None:
            st.session_state["peek"] = int(r.pick)
        if r.checked:
            picked = [int(x) for x in r.checked]
            b1, b2, b3, b4 = bar.columns([0.8, 1.7, 2.3, 1.1], vertical_alignment="bottom")
            b1.html(f"<div class='sf-note' style='padding-bottom:8px'>{len(picked)} selected</div>")
            if b2.button("Add to pipeline", width="stretch", icon=":material/add:"):
                for e in picked:
                    if deal(e) is None:
                        set_deal(e)
                st.session_state["l_nonce"] = nonce + 1
                st.rerun()
            # Ticked buildings join the hand-picked list ("manual") of a draft or planned campaign, which adds them on top of its budget.
            drafts = {k["id"]: k["name"] for k in w["campaigns"].values() if k["status"] in ("Draft", "Planned")}
            target = b3.selectbox("Add to campaign", [""] + list(drafts), format_func=lambda k: drafts.get(k, "Add to a campaign …"), label_visibility="collapsed", key=f"l_camp_{nonce}")
            if target:
                w["campaigns"][target]["manual"] = sorted(set(w["campaigns"][target].get("manual", [])) | set(picked))
                save()
                st.session_state["l_nonce"] = nonce + 1
                st.toast(f"{len(picked)} buildings added to “{drafts[target]}”.")
                st.rerun()
            # Export of the ticked buildings: building number, label, municipality, class and coordinates.
            sel = cand[cand["egid"].isin(picked)]
            b4.download_button("Export", pd.DataFrame({"egid": sel["egid"], "building": sel["label"], "municipality": sel["municipality"], "class": sel["cls"], "lat": sel["lat"], "lon": sel["lon"]}).pipe(csv_bytes),
                               file_name="solarfinder_selection.csv", mime="text/csv", width="stretch", icon=":material/download:")

    def the_map(height: int) -> None:
        """The map: this page's buildings in their class colour, further matches as small grey dots, and the building in the quick view marked."""
        # Further matches beyond this page, at most MAX_DOTS. A click on any dot puts that building into the quick view.
        rest = cand.drop(index=top.index).head(MAX_DOTS)
        colours = {"Has PV, room to expand": SUN, "Other match": CONTEXT_DOT[c.theme]} if with_pv else {**CLASS_COLOURS[c.theme], "Other match": CONTEXT_DOT[c.theme]}
        group = "Has PV, room to expand" if with_pv else top["cls"].fillna("Other")
        deck([borders(), dot_layer(rest.assign(group="Other match"), colours, "context", small=True), dot_layer(top.assign(group=group), colours)] + selected_layer(current()), top, "{label}\n{group}", "map_leads", height,
             {"egid": partial(remember, "peek")})
        legend(colours, set(top.assign(group=group)["group"]) | {"Other match"}, "this page in colour, further matches in grey · click a dot", selected="Selected building")

    # Layout: "Split" shows list and map side by side with the quick view under the map; "List" or "Map" shows one of them next to it.
    if mode == "Split":
        left, right = st.columns([1.25, 1], gap="medium")
        with left:
            the_list()
        with right:
            the_map(360)
            with st.container(border=True):
                preview(current(), "pv")   # any dot of the map, in colour or grey
    else:
        left, right = st.columns([2.1, 1], gap="medium")
        with left:
            if mode == "List":
                the_list()
            else:
                the_map(560)
        with right, st.container(border=True):
            preview(current(), "pv")
    # Under the list: page numbers, a note on kWp (with the canton's median yield per kWp, rounded to 10 kWh) and the export of the matches,
    # capped at the first 5'000.
    p1, p2 = st.columns([3, 1], vertical_alignment="center")
    with p1:
        if pages > 1:
            st.pagination(pages, key="l_page", max_visible_pages=7)
        st.html(f"<div class='sf-note'>Potential in kWp (kilowatt-peak): the solar capacity the roof can carry, an upper limit. One kWp yields about {fmt_int(round(c.extras['yield_per_kwp'], -1))} kWh a year here.</div>")
    export = cand.head(5000)
    p2.download_button("Export matches (CSV)", pd.DataFrame({"egid": export["egid"], "building": export["label"], "municipality": export["municipality"], "type": export["building_type"], "class": export["cls"], "roof_kwp": export["roof_potential_kwp"],
                                                             "stage": [stage_of(e) or "" for e in export["egid"]], "lat": export["lat"], "lon": export["lon"]}).pipe(csv_bytes),
                       file_name="solarfinder_leads.csv", mime="text/csv", width="stretch", icon=":material/download:", help="The first 5'000 matching buildings.")


# ----------------------------------------------------------------------------------------------------- Sales · Map
# The map page: leads, hotspots (100 m squares with many leads), the user's pipeline or buildings with PV and room to expand, for the
# whole territory or one area, with a quick view on the right.
def page_map() -> None:
    """Page "Map". A click on an area zooms into it, on a square lists its buildings, on a dot shows the building in the quick view."""
    c = CTX
    head("Map", "Click an area to zoom in, a square to list its buildings, a dot to see the building.")
    areas = sorted(c.pool["area"].unique())
    # An area chosen earlier that is not in this territory falls back to the whole territory.
    if st.session_state.get("m_focus") not in [None, "Whole territory"] + areas:
        preset(m_focus="Whole territory")
    # Controls: layer, area, lead strength (leads and hotspots) and the minimum number of leads per square (hotspots).
    f1, f2, f3, f4 = st.columns([3, 1.8, 1.5, 1.5], vertical_alignment="bottom")
    layer = f1.segmented_control("Show", ["Leads", "Hotspots", "My pipeline", "Existing PV"], key=sticky("m_layer", "Leads"), required=True)
    focus = f2.selectbox("Area", ["Whole territory"] + areas, key=sticky("m_focus", "Whole territory"))
    strength = f3.selectbox("Lead strength", list(STRENGTHS), key=sticky("m_strength", "Top 5%"), disabled=layer not in ("Leads", "Hotspots"), help="Leads: which dots are shown. Hotspots: which buildings count as strong.")
    minimum = f4.number_input("Per square, at least", min_value=2, max_value=10, key=sticky("m_min", 3), disabled=layer != "Hotspots", help="Hotspots: 100 m squares with at least this many leads of the chosen strength.")
    # part: buildings without PV of the chosen area (the ranked pool); everything: all its residential buildings, those with PV included.
    part = c.pool if focus == "Whole territory" else c.pool[c.pool["area"] == focus]
    everything = c.territory if focus == "Whole territory" else c.territory[c.territory["area"] == focus]
    # Whole territory: the class hit rates, as in lists. One area: area model A, as on the page Areas (decision E-046).
    if focus == "Whole territory":
        e, rng = exp_text(part)
    else:   # one whole area: the area model and its range, as on the Areas page; no number under 300 buildings (Model plan 12.11)
        x = area_table().loc[focus]
        e, rng = ("–", "under 300 buildings: no forecast") if x["small"] else (fmt_count(x["expected"]), f"range {fmt_count(x['low'], x['expected'])} to {fmt_count(x['high'], x['expected'])}")
    kpis([("Buildings without PV", fmt_int(len(part)), focus if focus != "Whole territory" else c.territory_name), ("Strong leads", fmt_int(part["strong"].sum()), f"top 5 % of the {'territory' if c.scope == 'territory' else 'canton'}", "model"),
          ("Expected first installations", e, f"next 12 months · {rng}", "model"), ("Already with PV", f"{100 * (everything['stage'] == 'has_pv').mean():.1f} %", "of residential buildings")])
    # Areas stay clickable underneath everything else: a click on empty ground zooms into that area.
    # Areas are drawn only for the whole territory with more than one area; otherwise just the municipality outlines.
    names = set(part["area"].unique()) if focus == "Whole territory" and len(areas) > 1 else set()
    under = [pdk.Layer("GeoJsonLayer", {"type": "FeatureCollection", "features": [x for x in c.meta["area_outlines"]["features"] if x["properties"]["name"] in names]}, id="areas", stroked=True, filled=True, get_fill_color=rgb(GREY) + [14],
                       get_line_color=rgb(GREY) + [120], line_width_min_pixels=1, pickable=True)] if names else [borders()]
    # What a click does: a dot goes into the quick view, an area becomes the focus, a square is listed on the right.
    how = {"egid": partial(remember, "peek"), "area": partial(remember, "m_focus"), "ha": partial(remember, "m_hot")}
    mark = selected_layer(st.session_state.get("peek") if st.session_state.get("peek") in everything.index else None)   # the building in the quick view on the right
    marked = "Selected building" if mark else ""
    left, right = st.columns([1.9, 1], gap="medium")
    square = None
    with left:
        # Leads: buildings of at least the chosen strength, best first, at most MAX_DOTS; drawn smaller above 4'000 dots.
        if layer == "Leads":
            pts = part[part["pct"] <= STRENGTHS[strength]]
            shown = pts.head(MAX_DOTS)
            if len(shown) == 0:
                st.info("No lead of this strength here.")
            else:
                colours = {**CLASS_COLOURS[c.theme], "Other building": CONTEXT_DOT[c.theme]}
                # Inside one area every building is on the map: the chosen strength in colour, the rest small and grey, all clickable.
                rest = part.drop(index=shown.index).head(MAX_DOTS - len(shown)) if focus != "Whole territory" else part.iloc[:0]
                deck(under + ([dot_layer(rest.assign(group="Other building"), colours, "context", small=True)] if len(rest) else []) + [dot_layer(shown.assign(group=shown["cls"]), colours, small=len(shown) > 4000)] + mark,
                     pd.concat([shown[["lon", "lat"]], rest[["lon", "lat"]]]), "{label}\n{group}", "map_main", 600, how)
                legend(colours, set(shown["cls"]) | ({"Other building"} if len(rest) else set()), f"{fmt_int(len(shown))} leads" + (f", the best of {fmt_int(len(pts))}; choose an area or a higher strength to see all" if len(pts) > len(shown) else "") + " · every dot is clickable", selected=marked)
        # Hotspots: count the leads of the chosen strength per 100 m square (ha_id); keep squares with at least `minimum`, the fullest 600.
        elif layer == "Hotspots":
            strong = part[part["pct"] <= STRENGTHS[strength]] if strength != "All" else part
            g = strong.groupby("ha_id").agg(leads=("egid", "size"), lon=("ha_lon", "first"), lat=("ha_lat", "first"), area=("area", "first"))
            hot = g[g["leads"] >= minimum].sort_values("leads", ascending=False).head(600)
            if len(hot) == 0:
                st.info("No square has that many leads of this strength.")
            else:
                # Colour steps start at minimum + 1, + 2, + 4 and + 7 leads; e.g. with minimum 3: 3, 4, 5–6, 7–9, 10 and more.
                # Each square is a polygon of 100 m by 100 m around its centre: 50 m are 50 / 111'195 degrees of latitude and 1 / cos(latitude) times
                # as many degrees of longitude. A dot at the centre keeps small squares visible when the map is zoomed out.
                ramp, cuts, dlat = RAMP[c.theme], [minimum + d for d in (1, 2, 4, 7)], 50 / 111_195
                squares = [{"ha": int(i), "name": f"{r.area}: {int(r.leads)} leads in this square", "fill": rgb(ramp[int(np.searchsorted(cuts, r.leads, side='right'))]) + [225], "centre": [r.lon, r.lat],
                            "polygon": [[r.lon - dl, r.lat - dlat], [r.lon + dl, r.lat - dlat], [r.lon + dl, r.lat + dlat], [r.lon - dl, r.lat + dlat]]}
                           for i, r in zip(hot.index, hot.itertuples()) for dl in [50 / (111_195 * math.cos(math.radians(r.lat)))]]
                # The chosen square: the one clicked last if it is still shown, else the fullest. It gets a yellow outline; its buildings are listed
                # on the right.
                square = st.session_state.get("m_hot") if st.session_state.get("m_hot") in set(hot.index) else int(hot.index[0])
                deck(under + [pdk.Layer("ScatterplotLayer", squares, id="dots", get_position="centre", get_fill_color="fill", get_radius=50, radius_min_pixels=4, radius_max_pixels=7, pickable=True),
                              pdk.Layer("PolygonLayer", squares, id="squares", get_polygon="polygon", get_fill_color="fill", get_line_color=rgb(TOKENS[c.theme]["surface"]), line_width_min_pixels=1, stroked=True, filled=True, pickable=True),
                              pdk.Layer("PolygonLayer", [s for s in squares if s["ha"] == square], id="chosen", get_polygon="polygon", stroked=True, filled=False, get_line_color=rgb(SUN), line_width_min_pixels=3, pickable=False)] + mark,
                     hot, "{name}", "map_main", 600, how)
                steps_legend(c.theme, f"{minimum}", f"{cuts[-1]}+ leads per square · {fmt_int(len(hot))} squares · click one; the chosen square has a yellow outline")
        # My pipeline: the user's deals in this area, coloured by stage.
        elif layer == "My pipeline":
            deals = {e: d for e, d in my_deals().items() if e in everything.index}
            if not deals:
                st.info("No building of this area is in your pipeline yet.")
            else:
                pts = everything.loc[list(deals)].assign(group=[deals[e]["stage"] for e in deals])
                deck(under + [dot_layer(pts, STAGE_COLOURS)] + mark, pts, "{label}\n{group}", "map_main", 600, how)
                legend(STAGE_COLOURS, set(pts["group"]), f"{len(pts)} deals · click a dot", selected=marked)
        # Existing PV: buildings with PV and at least 10 kWp of unused roof (roof data not doubtful), the most room first.
        else:
            pts = everything[(everything["stage"] == "has_pv") & (everything["expansion_kwp"] >= 10) & ~everything["doubtful_roof"]].sort_values("expansion_kwp", ascending=False).head(MAX_DOTS)
            if len(pts) == 0:
                st.info("No building with PV and room to expand here.")
            else:
                deck(under + [dot_layer(pts.assign(group="Has PV, room to expand"), {"Has PV, room to expand": SUN}, small=len(pts) > 4000)] + mark, pts, "{label}\n{group}", "map_main", 600, how)
                legend({"Has PV, room to expand": SUN}, {"Has PV, room to expand"}, f"{fmt_int(len(pts))} buildings with at least 10 kWp of unused roof · click a dot", selected=marked)
    with right:
        # The buildings of the chosen square (the first 15 shown); all of them become the worklist for Previous and Next on the building page.
        if square is not None:
            inside = part[part["ha_id"] == square]
            with st.container(border=True):
                section(f"{inside['area'].iloc[0]}: this square", f"{len(inside)} buildings without PV")
                r = rows("m_square", lead_rows(inside.head(15), cols=("Type and year", "Status")), selected=st.session_state.get("peek"), dense=True)
                st.session_state["worklist"] = [int(x) for x in inside["egid"]]
                if r.pick is not None and int(r.pick) != st.session_state.get("peek"):
                    st.session_state["peek"] = int(r.pick)
                    st.rerun()   # the map on the left is already drawn: draw it again with the mark on this building
        # Quick view of the building clicked last, if it is in the chosen area.
        peek = st.session_state.get("peek")
        with st.container(border=True):
            if peek in everything.index:
                preview(int(peek), "mp")
            else:
                st.html("<div class='sf-note'>Click a dot to see the building here. A click on empty ground inside an area zooms into that area.</div>")
        # With one area chosen: back to the whole territory, or open its profile on the page Areas.
        if focus != "Whole territory":
            z1, z2 = st.columns(2)
            z1.button("Whole territory", on_click=remember, args=("m_focus", "Whole territory"), width="stretch", icon=":material/zoom_out_map:")
            if z2.button("Area profile", width="stretch", icon=":material/travel_explore:"):
                go("areas", a_area=focus)


# ----------------------------------------------------------------------------------------------------- Sales · Building
# The building page: everything about one building in five sections (overview, activity, nearby leads, calculator, facts), with the
# deal and the customer on the right. trip() and calculation() draw two of the sections.
def trip(row: pd.Series) -> None:
    """Make the trip worth it: who else is worth a visit around this building."""
    c, egid = CTX, int(row["egid"])
    # Controls: radius (straight line), minimum lead strength, untouched only.
    f1, f2, f3 = st.columns([2.2, 2.6, 1.2], vertical_alignment="bottom")
    radius = f1.segmented_control("Within", RADII, format_func=lambda r: f"{r} km", key=sticky("t_radius", 2), required=True)
    strength = f2.segmented_control("Lead strength, at least", list(STRENGTHS), key=sticky("t_strength", "Top 5%"), required=True)
    untouched = f3.toggle("Untouched only", key=sticky("t_free", False), help="Leave out buildings that are already in your pipeline.")
    # Leads of the ranked pool within the radius and of at least the chosen strength, the nearest first.
    pool = c.pool[c.pool["egid"] != egid]
    near = pool.assign(km=distance_km(float(row["lat"]), float(row["lon"]), pool["lat"].to_numpy(dtype="float64"), pool["lon"].to_numpy(dtype="float64")))
    near = near[(near["km"] <= radius) & (near["pct"] <= STRENGTHS[strength])]
    touched = [int(e) for e in ws()["deals"]]
    if untouched:
        near = near[~near["egid"].isin(touched)]
    near = near.sort_values("km")
    e, rng = exp_text(near)
    kpis([("Leads nearby", fmt_int(len(near)), f"within {radius} km, straight line"), ("Expected first installations", e, f"among them · {rng}", "model"), ("Roof potential", fmt_mwp(near['roof_potential_kwp'].sum()), "upper limit"),
          ("In your pipeline", fmt_int(int(near["egid"].isin(touched).sum())), "of these buildings")])
    if len(near) == 0:
        st.info("No lead of this strength within this distance. Widen the radius or lower the strength.")
        return
    # The list shows the 30 nearest; the map up to MAX_DOTS. A click on a row opens that building.
    shown = near.head(30)
    left, right = st.columns([1.25, 1], gap="medium")
    with left:
        nonce, bar = st.session_state.get("t_nonce", 0), st.container()   # the actions for ticked rows sit above the list
        r = rows(f"t_rows_{egid}_{nonce}", lead_rows(shown, cols=("Type and year", "Roof", "Status"), distances=dict(zip(shown["egid"].astype(int), shown["km"]))), checks=True, dense=True)
        if len(near) > len(shown):
            st.html(f"<div class='sf-note'>The 30 nearest of {fmt_int(len(near))}. The map shows up to {fmt_int(MAX_DOTS)}.</div>")
        if r.pick is not None:
            open_building(int(r.pick))
            st.rerun()
        # Actions for ticked rows: add them to the pipeline, or plan a route through them.
        if r.checked:
            picked = [int(x) for x in r.checked]
            b1, b2, b3 = bar.columns([1, 1.4, 1.2], vertical_alignment="center")
            b1.html(f"<div class='sf-note'>{len(picked)} selected</div>")
            if b2.button("Add to pipeline", width="stretch", icon=":material/add:"):
                for x in picked:
                    if deal(x) is None:
                        set_deal(x)
                st.session_state["t_nonce"] = nonce + 1
                st.rerun()
            if b3.button("Plan route", width="stretch", icon=":material/route:"):
                # Nearest stop first, then always the nearest of those left: short, not necessarily the shortest.
                left_over, at, order = shown[shown["egid"].isin(picked)], (float(row["lat"]), float(row["lon"])), []
                while len(left_over):
                    d = distance_km(at[0], at[1], left_over["lat"].to_numpy(dtype="float64"), left_over["lon"].to_numpy(dtype="float64"))
                    i = int(np.argmin(d))
                    stop = left_over.iloc[i]
                    order.append({"egid": int(stop["egid"]), "label": str(stop["label"]), "municipality": str(stop["municipality"]), "lat": float(stop["lat"]), "lon": float(stop["lon"]), "leg_km": round(float(d[i]), 2)})
                    at, left_over = (float(stop["lat"]), float(stop["lon"])), left_over.drop(index=left_over.index[i])
                # The route is kept in the session for this building until another one is planned; each stop keeps its distance from the stop before.
                st.session_state["route"] = {"from": egid, "stops": order}
    with right:
        # Map: leads in their class colour, this building marked, and the planned route as a yellow line under the dots.
        colours = CLASS_COLOURS[c.theme]
        here = c.df.loc[[egid]]
        dots = near.head(MAX_DOTS)
        layers = [borders(), dot_layer(dots.assign(group=dots["cls"]), colours, small=len(dots) > 1500)] + selected_layer(egid, "This building")
        route = st.session_state.get("route") or {}
        if route.get("from") == egid and route.get("stops"):
            path = [[float(row["lon"]), float(row["lat"])]] + [[s["lon"], s["lat"]] for s in route["stops"]]
            layers.insert(1, pdk.Layer("PathLayer", [{"path": path}], id="route", get_path="path", get_color=rgb(SUN) + [230], width_min_pixels=3, pickable=False))
        deck(layers, pd.concat([dots[["lon", "lat"]], here[["lon", "lat"]]]), "{label}\n{group}", f"map_trip_{egid}", 380, {"egid": open_building})
        legend(colours, set(dots["cls"]), "click a dot to open it", selected="This building")
    # The planned route as a numbered list, with its total straight-line length and a CSV export.
    route = st.session_state.get("route") or {}
    if route.get("from") == egid and route.get("stops"):
        with st.container(border=True):
            total = sum(s["leg_km"] for s in route["stops"])
            section("Route", f"{len(route['stops'])} stops · {total:.1f} km straight line, starting here")
            rows(f"t_route_{egid}", [{"id": s["egid"], "n": i + 1, "title": s["label"], "sub": s["municipality"], "right": f"+ {s['leg_km']:.1f} km"} for i, s in enumerate(route["stops"])], dense=True)
            st.download_button("Export route (CSV)", pd.DataFrame(route["stops"]).assign(stop=range(1, len(route["stops"]) + 1)).pipe(csv_bytes), file_name="solarfinder_route.csv", mime="text/csv", icon=":material/download:")


def calculation(row: pd.Series) -> None:
    """Is an installation worth it for the owner? A simple payback; every default names its source."""
    c, a = CTX, ASSUMPTIONS
    # Room for a system: the unused roof for buildings with PV, the roof potential otherwise. Below 1 kWp there is nothing to calculate.
    potential = float(row["roof_potential_kwp"]) if known(row["roof_potential_kwp"]) else 0.0
    room = float(row["expansion_kwp"]) if row["stage"] == "has_pv" and known(row["expansion_kwp"]) else potential
    if room < 1:
        st.write("The roof data show no room for a system of at least 1 kWp." if known(row["roof_potential_kwp"]) else "No roof data for this building, so there is nothing to calculate with.")
        return
    # Yield per kWp: this roof's yield divided by its potential, else the median of the canton.
    per_kwp = float(row["roof_yield_kwh"]) / potential if potential > 0 and known(row["roof_yield_kwh"]) else c.extras["yield_per_kwp"]
    # Defaults: the typical size of the type, the starting size (default_size), the building's electricity tariff, and whether the building
    # is small (1–2 dwellings), which picks the default self-consumption (35 % or 47 %, see SOURCES["own"]).
    typical, start = c.meta["typical_kwp"].get(row["building_type"], {}).get("median_kwp", 12.0), default_size(row)
    tariff, egid, small = float(row["tariff_rp_kwh"]) if known(row["tariff_rp_kwh"]) else None, int(row["egid"]), (row["segment"] == c.meta["segments"][0] if known(row["segment"]) else row["building_type"] in TYPES[:2])   # buildings with PV carry no segment

    def study(size: float) -> float:
        """Cost per kWp including VAT by the price study: (1'628 × size + 5'278) × VAT / size; e.g. 10 kWp -> about CHF 2'330 per kWp."""
        return (1628 * size + 5278) * VAT / size

    def cost_default(z: float) -> float:
        return float(round(study(z), -1))

    def subsidy_default(z: float) -> float:
        """CHF 360 per kW below 30 kW, CHF 300 from 30 kW (SOURCES["subsidy"])."""
        return 360.0 if z < 30 else 300.0

    def size_changed() -> None:
        """Cost and subsidy per kWp depend on the size: when the size changes they follow it, unless the user has typed own figures."""
        old, new = st.session_state.get(f"size_last_{egid}", start), st.session_state[f"size_{egid}"]
        for key, rule in ((f"cost_{egid}", cost_default), (f"sub_{egid}", subsidy_default)):
            if st.session_state.get(key, rule(old)) == rule(old):
                st.session_state[key] = rule(new)
        st.session_state[f"size_last_{egid}"] = new

    # Inputs, each with its default and source in the help text. The keys carry the building number, so each building keeps its own values.
    c1, c2, c3 = st.columns(3)
    size = c1.number_input("System size (kWp)", min_value=1.0, max_value=float(max(1.0, round(room, 1))), step=1.0, key=sticky(f"size_{egid}", start), on_change=size_changed,
                           help=f"Default: the median first installation on buildings of this type in {c.meta['typical_kwp_year']} ({typical} kWp, register), at most what the roof carries ({room:.0f} kWp).")
    own = c1.slider("Self-consumption (%)", 0, 100, key=sticky(f"own_{egid}", 35 if small else 47), help=SOURCES["own"])
    price = c2.number_input("Electricity price (Rp/kWh)", min_value=0.0, step=0.5, key=sticky(f"price_{egid}", float(tariff if tariff is not None else 25.0)), help="Tariff of the grid operator (ElCom)." if tariff is not None else "No tariff found: assumption.")
    feed_in = c2.number_input("Feed-in remuneration (Rp/kWh)", min_value=0.0, step=0.5, key=sticky(f"feed_{egid}", float(a["feed_in_rp"])), help=SOURCES["feed_in"])
    cost = c3.number_input("Investment (CHF per kWp)", min_value=0.0, step=100.0, key=sticky(f"cost_{egid}", cost_default(size)), help=SOURCES["cost"])
    subsidy = c3.number_input("One-off subsidy (CHF per kWp)", min_value=0.0, step=20.0, key=sticky(f"sub_{egid}", subsidy_default(size)), help=SOURCES["subsidy"])
    tax = c1.number_input("Marginal tax rate (%)", min_value=0, max_value=45, key=sticky(f"tax_{egid}", 0), help=SOURCES["tax"])
    # Production per year; running cost per year as a share of the gross investment; net investment after subsidy and tax saving.
    production, running = size * per_kwp, size * cost * a["operating_share"] / 100
    invest = size * max(cost - subsidy, 0.0) * (1 - tax / 100)

    def payback(share: float) -> float:
        """Years until the yearly benefit (own use at the electricity price, the rest fed in, minus running cost) repays the net investment;
        infinite if the benefit is not positive."""
        benefit = production * (share * price + (1 - share) * feed_in) / 100 - running
        return invest / benefit if benefit > 0 else float("inf")

    # Payback with the chosen self-consumption and with 10 points less and more, shown as a range of years.
    years = sorted(payback(min(1.0, max(0.0, own / 100 + d))) for d in (-0.10, 0.0, 0.10))
    # Whole years; a range that rounds to one number is shown once, and under half a year (a tiny net investment) as "under 1 year".
    if years[0] == float("inf"):
        text = "no payback"
    elif years[-1] == float("inf"):
        text = f"{years[0]:.0f}+ years"
    elif years[-1] < 0.5:
        text = "under 1 year"
    else:
        text = f"{years[0]:.0f} years" if f"{years[0]:.0f}" == f"{years[-1]:.0f}" else f"{years[0]:.0f}–{years[-1]:.0f} years"
    facts([("Payback", text, "self-consumption ±10 points"), ("Production", f"{fmt_int(production)} kWh", f"per year · {fmt_int(per_kwp)} kWh per kWp on this roof"), ("Net investment", f"CHF {fmt_int(invest)}", "after subsidy" + (" and tax saving" if tax else "")),
           ("Saving per year", f"CHF {fmt_int(production * (own / 100 * price + (1 - own / 100) * feed_in) / 100 - running)}", f"after running cost of {a['operating_share']:.0f} % of the investment")])
    st.html(f"<div class='sf-note' style='margin-top:6px'>Price study for {size:.0f} kWp: CHF {fmt_int(study(size))} per kWp including VAT. Roof yield and tariff are facts of this building; the other defaults name their source in the help text. "
            "A conversation aid for the owner; it plays no part in the ranking.</div>")


def page_building() -> None:
    """Page "Building": one building with its rank, talking points, reasons, activity, nearby leads, owner calculation and facts, and on the
    right its deal and customer."""
    c, w = CTX, ws()
    egid = st.session_state.get("egid")
    # Without an open building the page points to the lead list.
    if egid not in c.df.index:
        head("Building", "Open a building from a list, a map or the search.")
        st.info("No building is open.")
        st.page_link(PAGES["leads"], label="Go to Leads", icon=":material/format_list_bulleted:")
        return
    # Opened from further down another page: scroll the main area to the top (a small script in the parent page).
    if st.session_state.pop("scroll_top", False):
        st.html("<script>for (const s of ['[data-testid=\"stMain\"]', 'section.main']) { const e = window.parent.document.querySelector(s); if (e) e.scrollTo(0, 0); }</script>", unsafe_allow_javascript=True)
    egid = int(egid)
    row, d = one(egid), deal(egid)
    has_pv = row["stage"] == "has_pv"
    # Navigation: back to the page the user came from, and Previous and Next through the worklist of that page.
    worklist, back = st.session_state.get("worklist", []), st.session_state.get("came_from", "leads")
    n1, n2, n3, n4 = st.columns([1.3, 1, 1, 5], vertical_alignment="center")
    n1.page_link(PAGES[back if back in PAGES and back not in ("building",) else "leads"], label=f"Back to {PAGES[back].title if back in PAGES else 'Leads'}", icon=":material/arrow_back:")
    if egid in worklist:
        i = worklist.index(egid)
        n2.button("Previous", disabled=i == 0, on_click=open_building, args=(worklist[max(i - 1, 0)],), width="stretch", icon=":material/chevron_left:")
        n3.button("Next", disabled=i == len(worklist) - 1, on_click=open_building, args=(worklist[min(i + 1, len(worklist) - 1)],), width="stretch", icon=":material/chevron_right:", icon_position="right")
        n4.html(f"<div class='sf-note'>{i + 1} of {len(worklist)} in your current list</div>")
    head(row["label"], f"{row['municipality']}{' · ' + row['district'] if row['district'] else ''} · grid operator {row['grid_area']} · building no. {row['egid']}", [lead_pills(row)])
    # Five sections. "Make the trip worth it" uses the full width; the others leave a column on the right for deal and customer.
    tab = st.segmented_control("Section", ["Overview", "Activity", "Make the trip worth it", "Calculator", "Facts"], key=sticky("b_tab", "Overview"), required=True, label_visibility="collapsed")
    if tab == "Make the trip worth it":
        with st.container(border=True):
            section("Make the trip worth it", "leads around this building")
            trip(row)
        return
    left, right = st.columns([1.7, 1], gap="medium")
    with left:
        # Overview: talking points, the model's reasons, and where the model ranks the building (for a building with PV: room to expand).
        if tab == "Overview":
            with st.container(border=True):
                section("Talking points")
                st.html("".join(f"<div class='sf-point'><b>›</b><div>{p}</div></div>" for p in talking_points(row)))
            why = reasons_html(row)
            if why:
                with st.container(border=True):
                    section("Why the model ranks it here", "from the model: what weighs most at this building")
                    st.html(why)
                    st.html(f"<div class='sf-note'>▲ lifts the likelihood, ▼ lowers it, each against {c.meta.get('reasons_compared_with') or 300} randomly drawn buildings of the canton. "
                            "The reasons describe the model, not the owner: themes overlap, so read them as hints for the conversation, not as causes.</div>")
            with st.container(border=True):
                if has_pv:
                    section("Room to expand")
                    if known(row["roof_potential_kwp"]):
                        facts([("Installed", f"{row['pv_kwp']:.1f} kWp", f"since {int(row['pv_first_year'])}"), ("Roof potential", f"{row['roof_potential_kwp']:.0f} kWp", f"{c.meta['kwp_per_m2']} kWp per m² of suitable roof"),
                               ("Unused", f"{row['expansion_kwp']:.0f} kWp", "upper limit, not a forecast")])
                    else:
                        st.write("No roof data for this building.")
                # No rank: a new build while new builds are left out, or no rank in the current selection.
                elif not known(row["pct"]):
                    section("Where the model ranks it")
                    st.html("<div class='sf-note'>" + ("A new build: left out of the ranking unless you include new builds (sidebar). Roof data are often still missing for them." if row["new_build"]
                                                       else "No rank for this building in the current selection.") + "</div>")
                else:
                    section("Where the model ranks it")
                    # The class of the building in the canton (class_segment) decides its hit rate, because hit rates are measured for those classes.
                    # seg_rate: the average hit rate of the whole building type, the class rates weighted by the share of buildings in each class
                    # (Top 1 % = 1 %, Top 5 % = the next 4 %, Top 10 % = 5 %, Top 20 % = 10 %, Other = 80 %). basis names the rates used.
                    seg, cls, year, level = row["segment"], row["class_segment"], c.meta["rates_expected_year"], c.extras["level"]
                    seg_rate = level * sum(c.extras["rates"][(seg, k, year, None)] * share for k, share in zip(CLASSES, (0.01, 0.04, 0.05, 0.10, 0.80)))
                    basis = str(year) if level == 1 else f"rates of {year} × {level:.2f}"
                    where = "your territory" if c.scope == "territory" and not row.get("outside") else "the canton"
                    # The hit rate of the building counts new builds and all other buildings of its class separately where the data file has both; the bars count the whole class.
                    split = (seg, cls, year, bool(row["new_build"])) in c.extras["rates"]
                    group = ("new builds of its class only" if row["new_build"] else "its class without new builds") if split else "all buildings of its class"
                    bar = 100 * level * c.extras["rates"][(seg, cls, year, None)]
                    facts([(f"Rank in {where}", fmt_int(row["rank"]), f"of {fmt_int(row['size'])} buildings with {seg}"), ("Hit rate of buildings like it", f"{100 * row['rate']:.1f} in 100", f"installed within a year ({basis}): {group}; all of this type: {100 * seg_rate:.1f}"),
                           ("Class for the hit rate", str(cls) if cls != "Other" else "Below top 20%", "among all buildings of its type in the canton, new builds included; hit rates are measured for this class")])
                    # Bars: the hit rate of every class of this building type; the building's class in blue.
                    data = pd.DataFrame({"class": CLASSES, "per_100": [100 * level * c.extras["rates"][(seg, k, year, None)] for k in CLASSES], "this": [k == cls for k in CLASSES]})
                    base = alt.Chart(data).encode(x=alt.X("class:N", sort=CLASSES, title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("per_100:Q", title=f"Installed per 100 buildings ({basis})"), tooltip=["class:N", alt.Tooltip("per_100:Q", format=".1f")])
                    chart(base.mark_bar(cornerRadiusEnd=4, size=34).encode(color=alt.condition("datum.this", alt.value(ACCENT[c.theme]), alt.value(GREY))) + base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text("per_100:Q", format=".1f")), 180)
                    # The note explains why the hit rate above and the bar of the class can differ (new builds counted on their own).
                    differs = split and f"{100 * row['rate']:.1f}" != f"{bar:.1f}"
                    st.html(f"<div class='sf-note'>{'This building lies outside your territory, so its rank refers to the canton. ' if row.get('outside') else ''}Bars: all buildings of a class, new builds (built in the last {c.meta.get('new_build_years', NEW_BUILD_YEARS)} years) included"
                            + (f"; the hit rate above counts {'new builds only' if row['new_build'] else 'the class without them'}, hence {100 * row['rate']:.1f} there and {bar:.1f} here. " if differs else ". ")
                            + "Blue: the class of this building. The model ranks; it does not say that a contact causes an installation.</div>")
        # Activity: the full timeline, and the open activities to edit or tick off.
        elif tab == "Activity":
            with st.container(border=True):
                section("Timeline", "planned first, then the past")
                timeline(activities(egid=egid), limit=30)
            open_items = [a for a in activities(egid=egid) if not a["done"]]
            if open_items:
                with st.container(border=True):
                    section("Open", "click to edit, or tick it off")
                    handle_activity(rows(f"b_open_{egid}", [activity_row(a) for a in open_items], dense=True))
        elif tab == "Calculator":
            with st.container(border=True):
                section("Is it worth it for the owner?" + (" (extension)" if has_pv else ""))
                calculation(row)
        # Facts from the registers and the roof data; "–" where a value is missing.
        else:
            with st.container(border=True):
                section("Facts", f"register and roof data as of {fmt_date(c.meta['facts_as_of'])}")
                dwell = f"{int(row['dwellings'])}" if known(row["dwellings"]) and int(row["dwellings"]) > 1 else "–"
                # Heating: the energy source and the year of the entry; vague sources (undetermined, none, other) are left out.
                heating = " · ".join(([str(row["heating_source"]).lower()] if known(row["heating_source"]) and str(row["heating_source"]).lower() not in ("undetermined", "none", "other") else []) + ([f"entered {int(row['heating_year'])}"] if known(row["heating_year"]) else [])) or "register, today"
                protection = ", ".join((["listed"] if row["listed"] else []) + ([f"townscape ({row['townscape']})"] if known(row["townscape"]) else []) + ([f"core zone ({row['core_zone']})"] if known(row["core_zone"]) else [])) or "none"
                # Built: "by <year>" when the year is estimated, because the data file then gives the end of the construction period.
                facts([("Type", str(row["building_type"]), " · ".join(([f"{dwell} dwellings"] if dwell != "–" else []) + ([f"{int(row['storeys'])} storeys"] if known(row["storeys"]) else []))),
                       ("Built", (f"{'by ' if row['year_estimated'] else ''}{int(row['year_built'])}" if known(row["year_built"]) else "–"), "end of the construction period" if row["year_estimated"] else (f"footprint {fmt_int(row['footprint_m2'])} m²" if known(row["footprint_m2"]) else "")),
                       ("Suitable roof", f"{fmt_int(row['roof_area_m2'])} m²" if known(row["roof_area_m2"]) else "–", (f"best face: {str(row['roof_orientation']).lower()}" if known(row["roof_orientation"]) else "no roof data")),
                       ("Possible yield", f"{fmt_int(row['roof_yield_kwh'])} kWh" if known(row["roof_yield_kwh"]) else "–", "per year, whole suitable roof"),
                       ("Heating", ("No heating" if str(row["heating_system"]) == "None" else str(row["heating_system"])) if known(row["heating_system"]) else "–", heating), ("Protection", protection, "heritage and townscape inventories")])
                # Notes on doubtful or special data: shared roof, roof data much larger than the footprint, PV in the same complex or on the same parcel.
                notes = (["Shared roof: only the part above this building's footprint is counted, so the roof figures are about a seventh lower than for a building with a roof of its own."] if row["roof_shared"] and known(row["roof_area_m2"]) else []) + \
                        ([f"Check on site: the roof data cover {float(row['roof_to_footprint']):.1f} times the footprint and probably include neighbouring roofs."] if row["doubtful_roof"] else []) + \
                        (["Another building of the same complex already has PV; larger buildings in that situation hardly ever add their own installation."] if row["covered"] else
                         ([f"Another building on the same parcel already has PV (register of electricity production plants{', in a neighbouring 100 m square' if known(row['pv_in_hectare']) and int(row['pv_in_hectare']) == 0 else ''}). Buildings like this installed {parcel_rate(row['segment'])}; the model does not know this."]
                          if row.get("pv_on_parcel", False) and row["stage"] == "no_pv" else []))
                if notes:
                    st.html("<div class='sf-note' style='margin-top:8px'>" + "<br>".join(notes) + "</div>")
    # Right column: the deal, buttons for activities, the customer, and the next and last activities.
    with right:
        with st.container(border=True):
            section("Deal")
            if d is None:
                st.html("<div class='sf-note' style='margin-bottom:8px'>Not in your pipeline yet.</div>")
                st.button("Add to pipeline", on_click=set_deal, args=(egid,), type="primary", width="stretch", icon=":material/add:")
            else:
                # Deal form: stage, owner, size, reason if lost, and note. The reason field always shows: a form only reruns on "Save", so a field
                # that appeared only for "Lost" would need a second save. Saving logs a stage change.
                with st.form(f"deal_{egid}", border=False):
                    stage = st.selectbox("Stage", STAGES, index=STAGES.index(d["stage"]), help="; ".join(f"{k}: {v}" for k, v in STAGE_NOTES.items()))
                    c1, c2 = st.columns(2)
                    owner = c1.text_input("Owner", d.get("owner", ""), placeholder="Who works this deal")
                    kwp = c2.number_input("Size (kWp)", min_value=0.0, value=float(d["kwp"]) if d.get("kwp") is not None else default_size(row), step=1.0)
                    reason = st.text_input("Reason, if lost", d.get("lost_reason", ""), placeholder="Only needed when the stage is Lost")
                    note = st.text_area("Note", d.get("note", ""), height=70)
                    if st.form_submit_button("Save", type="primary", width="stretch"):
                        set_deal(egid, stage=stage, owner=owner.strip(), kwp=float(kwp), note=note.strip(), lost_reason=reason.strip())
                        st.rerun()
                st.html(f"<div class='sf-note'>In this stage since {fmt_date(d.get('stage_since', ''))}</div>")
        b1, b2 = st.columns(2)
        if b1.button("Log activity", width="stretch", icon=":material/edit_note:"):
            activity_dialog(egid=egid, kind="Call", done=True)
        if b2.button("Schedule", width="stretch", icon=":material/event:"):
            activity_dialog(egid=egid, kind="Meeting")
        with st.container(border=True):
            section("Customer")
            # The linked customer with contact details, or a choice to link a customer or create a new one.
            cid = (d or {}).get("customer", "")
            if cid in w["customers"]:
                cu = w["customers"][cid]
                facts([(esc(cu["kind"]), esc(cu["name"]), esc(" · ".join(x for x in (cu.get("contact"), cu.get("phone"), cu.get("email")) if x)) or "no contact details")])
                k1, k2 = st.columns(2)
                k1.button("Open customer", on_click=open_customer, args=(cid,), width="stretch", icon=":material/person:")
                if k2.button("Unlink", width="stretch"):
                    set_deal(egid, customer="")
                    st.rerun()
            else:
                names = {k: v["name"] for k, v in w["customers"].items()}
                pick = st.selectbox("Link a customer", [""] + list(names), format_func=lambda k: names.get(k, "Choose a customer …"), label_visibility="collapsed", key=f"b_cust_{egid}")
                k1, k2 = st.columns(2)
                if k1.button("Link", disabled=not pick, width="stretch"):
                    set_deal(egid, customer=pick)
                    st.rerun()
                if k2.button("New customer", width="stretch", icon=":material/person_add:"):
                    customer_dialog(egid=egid)
        with st.container(border=True):
            section("Next and last")
            # Without the entries the app wrote itself; at most three done ones.
            timeline([a for a in activities(egid=egid) if not a["auto"]], limit=3)


# ----------------------------------------------------------------------------------------------------- Sales · Customers
# Customers: the people and firms who decide about buildings. A customer is linked to buildings through their deals.
def customer_summary(cid: str) -> dict:
    """Buildings, open deals, the next dated open activity and the last done activity (not one the app wrote itself) of a customer."""
    mine = buildings_of(cid)
    ahead = [a for a in activities(customer=cid) if not a["done"] and a["date"]]
    past = [a for a in activities(customer=cid) if a["done"] and not a["auto"]]
    return {"buildings": mine, "open": [e for e in mine if stage_of(e) in OPEN_STAGES], "next": ahead[0] if ahead else None, "last": past[-1] if past else None}


def page_customers() -> None:
    """Page "Customers": search, filter, key figures and the list of customers; a click opens a customer."""
    w = ws()
    head("Customers", "Who decides about the buildings you work on. One customer can hold several buildings.")
    f1, f2, f3 = st.columns([2.6, 1.3, 1], vertical_alignment="bottom")
    # Search by name or contact person, filter by type, or create a customer.
    text = f1.text_input("Search", key=sticky("c_q", ""), placeholder="Name or contact", label_visibility="collapsed", icon=":material/search:").strip().lower()
    kind = f2.selectbox("Type", ["All types"] + CUSTOMER_KINDS, key=sticky("c_kind", "All types"), label_visibility="collapsed")
    if f3.button("New customer", type="primary", width="stretch", icon=":material/person_add:"):
        customer_dialog()
    summaries = {cid: customer_summary(cid) for cid in w["customers"]}
    kpis([("Customers", str(len(w["customers"])), "in your workspace"), ("Buildings linked", str(sum(len(s["buildings"]) for s in summaries.values())), "through their deals"),
          ("With open deals", str(sum(bool(s["open"]) for s in summaries.values())), "New to Negotiation"), ("Without next step", str(sum(bool(s["open"]) and s["next"] is None for s in summaries.values())), "open deals, nothing planned", "warn" if any(s["open"] and s["next"] is None for s in summaries.values()) else "")])
    items = []
    # One row per matching customer, by name: type, contact, phone, number of buildings, open deals and the next step.
    for cid, cu in sorted(w["customers"].items(), key=lambda x: x[1]["name"].lower()):
        if (kind != "All types" and cu["kind"] != kind) or (text and text not in f"{cu['name']} {cu.get('contact', '')}".lower()):
            continue
        s = summaries[cid]
        items.append({"id": cid, "title": cu["name"], "sub": " · ".join(x for x in (cu["kind"], cu.get("contact"), cu.get("phone")) if x),
                      "chips": [[f"{len(s['buildings'])} building{'s' if len(s['buildings']) != 1 else ''}", None, "soft"]] + ([[f"{len(s['open'])} open", STAGE_COLOURS["Contacted"], ""]] if s["open"] else []),
                      "right": when(s["next"]) if s["next"] else ("no next step" if s["open"] else ""), "rwarn": bool(s["open"]) and s["next"] is None})
    r = rows("c_rows", items, empty="No customer yet. Create one here, or link one on a building." if not w["customers"] else "No customer matches.")
    if r.pick is not None:
        open_customer(str(r.pick))
        st.rerun()


def page_customer() -> None:
    """Page "Customer": contact details, actions, the linked buildings, linking another building, the note and the timeline."""
    c, w = CTX, ws()
    cid = st.session_state.get("customer")
    st.page_link(PAGES["customers"], label="Back to Customers", icon=":material/arrow_back:")
    if cid not in w["customers"]:
        st.info("No customer is open.")
        return
    cu, s = w["customers"][cid], customer_summary(cid)
    head(esc(cu["name"]), esc(" · ".join(x for x in (cu["kind"], cu.get("contact"), cu.get("phone"), cu.get("email")) if x)))
    a1, a2, a3, a4, _ = st.columns([1, 1.2, 1.1, 1, 3])
    if a1.button("Edit", width="stretch", icon=":material/edit:"):
        customer_dialog(cid=cid)
    if a2.button("Log activity", width="stretch", icon=":material/edit_note:"):
        activity_dialog(customer=cid, kind="Call", done=True)
    if a3.button("Schedule", width="stretch", icon=":material/event:"):
        activity_dialog(customer=cid, kind="Meeting")
    # Deleting a customer unlinks it from its deals; buildings, deals and activities stay.
    with a4.popover("Delete", icon=":material/delete:", width="stretch"):
        st.write("The customer is removed; buildings, deals and activities stay.")
        if st.button("Delete this customer", type="primary"):
            for d in w["deals"].values():
                if d.get("customer") == cid:
                    d["customer"] = ""
            w["customers"].pop(cid)
            save()
            go("customers")
    # The customer's buildings with their rank in the current scope.
    mine = with_ranks(c.df.loc[s["buildings"]]) if s["buildings"] else c.df.iloc[:0]
    kpis([("Buildings", str(len(mine)), "linked to this customer"), ("Roof potential", f"{mine['roof_potential_kwp'].sum():.0f} kWp" if len(mine) else "–", "all buildings together, upper limit"),
          ("Open deals", str(len(s["open"])), "New to Negotiation"), ("Next step", when(s["next"]) if s["next"] else "none", esc(s["next"]["title"] or s["next"]["kind"]) if s["next"] else "nothing planned", "" if s["next"] or not s["open"] else "warn")])
    left, right = st.columns([1.5, 1], gap="medium")
    with left:
        with st.container(border=True):
            section("Buildings", "click to open")
            r = rows(f"cu_rows_{cid}", lead_rows(mine, cols=("Type and year", "Roof", "Status", "Next step")) if len(mine) else [], empty="No building linked yet.")
            # A click opens a building; the customer's buildings become the worklist.
            if r.pick is not None:
                st.session_state["worklist"] = [int(e) for e in mine["egid"]]
                open_building(int(r.pick))
                st.rerun()
            # Link another building by search; linking creates its deal if needed.
            found = find_buildings(st.text_input("Link a building", placeholder=SEARCH_HINT, icon=":material/search:", key=f"cu_q_{cid}"))
            if found:
                l1, l2 = st.columns([3, 1], vertical_alignment="bottom")
                pick = l1.selectbox("Match", found, format_func=lambda e: f"{c.df.at[e, 'label']} · {c.df.at[e, 'municipality']}", label_visibility="collapsed", key=f"cu_m_{cid}")
                if l2.button("Link", width="stretch"):
                    set_deal(pick, customer=cid)
                    st.rerun()
        if cu.get("note"):
            with st.container(border=True):
                section("Note")
                # Plain text, not Markdown: as Markdown, a note could load an image from another server.
                st.html(f"<div style='white-space:pre-wrap'>{esc(cu['note'])}</div>")
    with right, st.container(border=True):
        section("Timeline", "this customer and its buildings")
        timeline([a for a in activities(customer=cid) if not a["auto"]], limit=20)


# ----------------------------------------------------------------------------------------------------- Sales · Pipeline
# The pipeline: every deal on a building of the territory, as a board (drag a card to change its stage) or as a list.
def page_pipeline() -> None:
    """Page "Pipeline": filter by owner, key figures, the board or the list of deals, and a CSV export."""
    c, w = CTX, ws()
    head("Pipeline", "Every open deal by stage, won and lost deals below. Drag a card to move it.")
    deals = my_deals()
    # Filter by owner; deals without an owner count as "Unassigned".
    owners = sorted({d.get("owner") or "Unassigned" for d in deals.values()})
    f1, f2, f3 = st.columns([1.4, 1.6, 4], vertical_alignment="bottom")
    mode = f1.segmented_control("Show as", ["Board", "List"], key=sticky("p_mode", "Board"), required=True, label_visibility="collapsed")
    who = f2.selectbox("Owner", ["All owners"] + owners, key="p_owner", label_visibility="collapsed")
    deals = {e: d for e, d in deals.items() if who == "All owners" or (d.get("owner") or "Unassigned") == who}
    # Key figures: open deals, offers out (offer or negotiation), won as a share of closed deals, open deals without a next step.
    stall, t = int(setting("stall_days", 14)), dt.date.today()
    by_stage = {s: [e for e, d in deals.items() if d["stage"] == s] for s in STAGES}
    closed = len(by_stage["Won"]) + len(by_stage["Lost"])
    working = [e for s in OPEN_STAGES for e in by_stage[s]]
    offers = by_stage["Offer"] + by_stage["Negotiation"]
    kpis([("Open deals", str(len(working)), f"{sum(deal_kwp(e) for e in working):.0f} kWp · New to Negotiation"), ("Offers out", str(len(offers)), f"{sum(deal_kwp(e) for e in offers):.0f} kWp · offer sent or in negotiation"),
          ("Won", str(len(by_stage["Won"])), f"{100 * len(by_stage['Won']) / closed:.0f} % of closed deals" if closed else "no closed deal yet", "good"), ("Without next step", str(sum(next_activity(e) is None for e in working)), "open deals, nothing planned", "warn" if any(next_activity(e) is None for e in working) else "")])
    if not deals:
        st.info("No deal yet. Add a building to the pipeline from Leads, the map or a building page; the demo workspace (sidebar) fills an example.")
        return

    def card(e: int) -> dict:
        """A deal as a board card: label, municipality and customer, size and days in the stage, the next step. Red if the next step is
        overdue; amber if an open deal other than a new one has nothing planned, or if any open deal sits longer than the alert
        limit in its stage."""
        d, nxt = deals[e], next_activity(e)
        days = (t - dt.date.fromisoformat(d.get("stage_since") or t.isoformat())).days
        working_ = d["stage"] in OPEN_STAGES
        return {"id": str(e), "title": str(c.df.at[e, "label"]), "sub": " · ".join(x for x in (str(c.df.at[e, "municipality"]), customer_name(d.get("customer", ""))) if x), "left": f"{deal_kwp(e):.0f} kWp · {days} d",
                "right": when(nxt) if nxt else (("not contacted yet" if d["stage"] == "New" else "no next step") if working_ else ""),
                "bad": working_ and nxt is not None and nxt["date"] < t.isoformat(), "warn": working_ and ((nxt is None and d["stage"] != "New") or days > stall)}

    # Board: open stages as columns, cards sorted by the date of their next step (none last); won and lost below, the latest first.
    if mode == "Board":
        columns = [{"id": s, "title": s, "color": STAGE_COLOURS[s], "meta": f"{len(by_stage[s])} · {sum(deal_kwp(e) for e in by_stage[s]):.0f} kWp",
                    "cards": [card(e) for e in sorted(by_stage[s], key=lambda e: ((next_activity(e) or {}).get("date") or "9999"))]} for s in OPEN_STAGES]
        shut = [{"id": s, "title": s, "color": STAGE_COLOURS[s], "meta": f"{len(by_stage[s])} · {sum(deal_kwp(e) for e in by_stage[s]):.0f} kWp", "empty": f"Drop a card here when the deal is {s.lower()}",
                 "cards": [card(e) for e in sorted(by_stage[s], key=lambda e: deals[e].get("stage_since", ""), reverse=True)]} for s in CLOSED_STAGES]
        r = C_BOARD(key=f"p_board_{st.session_state.get('p_nonce', 0)}", data={"columns": columns, "closed": shut, "closedTitle": "Closed deals"}, on_move_change=_noop, on_open_change=_noop)
        move, opened = got(r, "move"), got(r, "open")
        # A card dropped on another column changes the stage; the board then gets a new key and is drawn from the new data.
        if move and move.get("to") in STAGES and int(move["id"]) in deals and deals[int(move["id"])]["stage"] != move["to"]:
            set_deal(int(move["id"]), stage=move["to"])
            st.session_state["p_nonce"] = st.session_state.get("p_nonce", 0) + 1
            st.rerun()
        # A click on a card opens the building; all deals of the board become the worklist.
        if opened:
            st.session_state["worklist"] = [e for s in STAGES for e in by_stage[s]]
            open_building(int(opened))
            st.rerun()
        st.html(f"<div class='sf-note'>On each card: size and days in this stage; right, the next step. Red: overdue. Amber: no next step, or more than {stall} days in one stage. " + " · ".join(f"<b>{s}</b>: {STAGE_NOTES[s]}" for s in OPEN_STAGES) + "</div>")
    # List: the same deals as lead rows, in the order of the stages.
    else:
        keys = [e for s in STAGES for e in by_stage[s]]
        frame = with_ranks(c.df.loc[keys])
        r = rows("p_rows", lead_rows(frame, cols=("Type and year", "Status", "Next step")))
        if r.pick is not None:
            st.session_state["worklist"] = keys
            open_building(int(r.pick))
            st.rerun()
    # CSV export of the deals shown, with stage, owner, customer, size, dates and note.
    keys = [e for s in STAGES for e in by_stage[s]]
    table = pd.DataFrame({"egid": keys, "building": [c.df.at[e, "label"] for e in keys], "municipality": [c.df.at[e, "municipality"] for e in keys], "stage": [deals[e]["stage"] for e in keys], "owner": [deals[e].get("owner", "") for e in keys],
                          "customer": [customer_name(deals[e].get("customer", "")) for e in keys], "kwp": [round(deal_kwp(e), 1) for e in keys], "in_stage_since": [deals[e].get("stage_since", "") for e in keys],
                          "next_step": [(next_activity(e) or {}).get("date", "") for e in keys], "note": [deals[e].get("note", "") for e in keys]})
    st.download_button("Export pipeline (CSV)", table.pipe(csv_bytes), file_name="solarfinder_pipeline.csv", mime="text/csv", icon=":material/download:")


# ----------------------------------------------------------------------------------------------------- Sales · Calendar
# The calendar: activities by month or week, or as an agenda, with the dates of campaigns, and an export as .ics file.
def ics_text(text: str) -> str:
    """Text for an iCalendar field: backslash, semicolon and comma escaped, line breaks written as \\n (RFC 5545), so that a text cannot
    start a new line of the file."""
    return str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def ics(items: list[dict]) -> bytes:
    """Calendar file for Outlook, Apple or Google Calendar."""
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Solarfinder//EN"]
    # One event per dated activity: with a time a timed event (local time, no time zone), else an all-day event. Texts are escaped
    # as the iCalendar format requires (ics_text); the id keeps only letters and digits.
    for a in items:
        if not a["date"]:
            continue
        day = a["date"].replace("-", "")
        place = f"{CTX.df.at[a['egid'], 'label']}, {CTX.df.at[a['egid'], 'municipality']}" if a["egid"] in CTX.df.index else ""
        start = f"DTSTART:{day}T{a['time'].replace(':', '')}00" if a["time"] else f"DTSTART;VALUE=DATE:{day}"
        text = f"{a['kind']}: {a['title'] or customer_name(a['customer']) or place}"
        uid = re.sub(r"[^A-Za-z0-9]", "", str(a["id"]))
        out += ["BEGIN:VEVENT", f"UID:{uid}@solarfinder", f"DTSTAMP:{dt.datetime.now():%Y%m%dT%H%M%S}", start, f"SUMMARY:{ics_text(text)}", f"LOCATION:{ics_text(place)}", "END:VEVENT"]
    return ("\r\n".join(out + ["END:VCALENDAR"]) + "\r\n").encode("utf-8")


def page_calendar() -> None:
    """Page "Calendar": month, week or agenda view of activities (notes left out) and campaign dates; new activities and export."""
    head("Calendar", "Appointments and tasks. Click a day to add, an entry to open it.")
    t = dt.date.today()
    # The anchor date decides which month or week is shown; the arrows and "Today" move it.
    anchor = dt.date.fromisoformat(st.session_state.setdefault("cal_anchor", t.isoformat()))
    f1, f2, f3, f4, f5, f6 = st.columns([0.5, 0.5, 0.8, 2.2, 2.4, 1.6], vertical_alignment="bottom")
    mode = f5.segmented_control("Show as", ["Month", "Week", "Agenda"], key=sticky("cal_mode", "Month"), required=True, label_visibility="collapsed")

    def shift(direction: int) -> None:
        """Moves the anchor one week (week view) or one month (month and agenda view) forward or back."""
        a = dt.date.fromisoformat(st.session_state["cal_anchor"])
        if st.session_state.get("cal_mode") == "Week":
            a += dt.timedelta(days=7 * direction)
        else:
            # Months counted from 0; e.g. January (1) with direction -1 gives -1, which is December of the year before.
            month = a.month - 1 + direction
            a = dt.date(a.year + month // 12, month % 12 + 1, 1)
        st.session_state["cal_anchor"] = a.isoformat()

    f1.button("", icon=":material/chevron_left:", on_click=shift, args=(-1,), width="stretch", help="Earlier")
    f2.button("", icon=":material/chevron_right:", on_click=shift, args=(1,), width="stretch", help="Later")
    f3.button("Today", on_click=remember, args=("cal_anchor", t.isoformat()), width="stretch")
    # Filter by kind; notes are never shown in the calendar.
    kinds = f6.multiselect("Types", KINDS[:5], key=sticky("cal_kinds", []), placeholder="All types", label_visibility="collapsed")
    items = [a for a in activities() if a["kind"] != "Note" and (not kinds or a["kind"] in kinds)]
    # Week: Monday to Sunday of the anchor's week. Month: six weeks from the Monday on or before the 1st; the sixth week is dropped if it
    # starts in the next month.
    if mode == "Week":
        first = anchor - dt.timedelta(days=anchor.weekday())
        days, title = [first + dt.timedelta(days=i) for i in range(7)], f"Week of {first:%d.%m.%Y}"
    else:
        start = anchor.replace(day=1)
        first = start - dt.timedelta(days=start.weekday())
        days, title = [first + dt.timedelta(days=i) for i in range(42)], f"{anchor:%B %Y}"
        if days[35].month != anchor.month:
            days = days[:35]
    f4.html(f"<div class='sf-title' style='font-size:1.2rem;padding-bottom:6px'>{title}</div>")
    by_day: dict[str, list] = {}
    for a in items:
        if a["date"]:
            by_day.setdefault(a["date"], []).append(a)
    # Agenda: activities from today on, plus older ones that are still open; at most 60.
    if mode == "Agenda":
        ahead = [a for a in items if a["date"] and (a["date"] >= t.isoformat() or not a["done"])][:60]
        handle_activity(rows("cal_agenda", [activity_row(a) for a in ahead], empty="Nothing planned. Add an appointment below or from a building."))
    else:
        # One cell per day; an entry is late when it is open and dated before today.
        cells = [{"date": d.isoformat(), "label": f"{d.day}." if mode == "Month" else f"{d:%d.%m.}", "out": mode == "Month" and d.month != anchor.month, "today": d == t,
                  "items": [{"id": a["id"], "time": a["time"], "title": f"{a['kind']} · {a['title']}" if a["title"] else a["kind"], "color": activity_colour(a), "done": a["done"], "late": (not a["done"]) and a["date"] < t.isoformat(),
                             "tip": " · ".join(x for x in (a["kind"], a["title"], str(CTX.df.at[a["egid"], "label"]) if a["egid"] in CTX.df.index else "", customer_name(a["customer"])) if x)} for a in by_day.get(d.isoformat(), [])]} for d in days]
        # Campaign starts and ends as yellow entries on their day; their id is "K" + campaign id + "s" or "e".
        marks: dict[str, list] = {}
        for k_ in ws()["campaigns"].values():
            for x_, word in (("start", "starts"), ("end", "ends")):
                if k_.get(x_):
                    marks.setdefault(k_[x_], []).append({"id": f"K{k_['id']}{x_[0]}", "time": "", "title": f"Campaign {word} · {k_['name']}", "color": SUN, "done": False, "late": False, "tip": f"Campaign {word}: {k_['name']} ({k_['status']})"})
        for cell in cells:
            cell["items"] = marks.get(cell["date"], []) + cell["items"]
        r = C_CAL(key="cal_grid", data={"days": cells, "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "mode": mode, "max": 4 if mode == "Month" else 14}, on_day_change=_noop, on_item_change=_noop)
        # A click on an activity opens it, on a campaign date the campaign (characters 1 to 9 of the id), elsewhere in a day a new activity.
        if got(r, "item") in ws()["activities"]:
            activity_dialog(aid=got(r, "item"))
        elif got(r, "item") and str(got(r, "item"))[1:10] in ws()["campaigns"]:
            go("campaigns", k_open=str(got(r, "item"))[1:10])
        elif got(r, "day"):
            activity_dialog(date=dt.date.fromisoformat(got(r, "day")))
        legend({"Planned": SIG["info"], "Done": SIG["good"], "Overdue": SIG["bad"], "Campaign date": SUN}, {"Planned", "Done", "Overdue", "Campaign date"}, "the colour shows the state, the text the kind")
    # A new activity, and the open activities as an .ics file for other calendar programs.
    b1, b2, _ = st.columns([1.2, 1.4, 4])
    if b1.button("New activity", type="primary", width="stretch", icon=":material/add:"):
        activity_dialog()
    b2.download_button("Export (.ics)", ics([a for a in items if not a["done"]]), file_name="solarfinder_calendar.ics", mime="text/calendar", width="stretch", icon=":material/download:", help="Open appointments and tasks, for Outlook, Apple or Google Calendar.")
    # Open activities without a date, listed below the calendar.
    loose = [a for a in items if not a["date"] and not a["done"]]
    if loose:
        with st.container(border=True):
            section("Without a date", "tasks you have not scheduled yet")
            handle_activity(rows("cal_loose", [activity_row(a) for a in loose], dense=True))


# ----------------------------------------------------------------------------------------------------- Marketing · Areas
# Areas: municipalities, and the districts of the cities of Zurich and Winterthur. This section ranks them for campaigns. Whole areas
# use area model A (the canton's expected number shared out by the model's probabilities); chosen buildings use the class hit rates.
# Both ways are kept on purpose, each where it was tested (decision E-046).
def area_table(territory: pd.DataFrame | None = None) -> pd.DataFrame:
    """One row per area of the chosen territory. Area model A (Model plan 12.11): the canton's expected number is shared out by the
    sum of the model's building probabilities, so the areas add up to the canton. The range per area depends on its size.
    The table always covers the current territory (CTX.pool); the argument `territory` is not used."""
    c = CTX
    pool, with_pv = c.pool, c.territory[c.territory["stage"] == "has_pv"]
    # Per area: buildings without PV, the sum of their class hit rates (replaced just below), strong leads, buildings with the heat pump signal.
    t = pool.groupby("area").agg(buildings=("egid", "size"), expected=("rate", "sum"), strong=("strong", "sum"), recent=("hp_recent", "sum"))
    # Area model A: the area's share of the canton's summed model probabilities (p_expected) times the canton's expected number from the
    # class hit rates, with the same setting for new builds. e.g. an area with 2 % of the probabilities gets 2 % of the canton's number.
    canton = no_pv(c.df)
    weight = float(canton["p_expected"].astype("float64").sum())
    t["expected"] = pool.groupby("area")["p_expected"].sum().astype("float64").reindex(t.index) / weight * float(canton["rate"].sum()) if weight > 0 else t["expected"]
    # share_pv: buildings with PV as a share of all residential buildings of the area.
    t["with_pv"] = with_pv.groupby("area").size().reindex(t.index).fillna(0)
    t["per_100"], t["share_pv"] = 100 * t["expected"] / t["buildings"], 100 * t["with_pv"] / (t["with_pv"] + t["buildings"])
    # Range per area from its size (area_span); areas below the smallest size class get NaN and are marked "small" (no forecast).
    spans = [area_span(e, n) for e, n in zip(t["expected"], t["buildings"])]
    t["low"], t["high"] = [s[0] for s in spans], [s[1] for s in spans]
    t["small"] = t["low"].isna()
    return t


# Ready-made audiences compared in the area profile ("Whom to address here"); each spec uses the keys of saved audiences.
AUDIENCE_IDEAS = [("Heating replaced recently", {"recent_heating": True}), ("1 dwelling, built 1981–2000", {"types": ["1 dwelling"], "built": ["1981–2000"]}), ("1 dwelling, built since 2001", {"types": ["1 dwelling"], "built": ["Since 2001"]}),
                  ("Heat pump", {"heating": ["Heat pump"]}), ("Heating oil, 1–2 dwellings", {"types": ["1 dwelling", "2 dwellings"], "heating": ["Heating oil"]}), ("3+ dwellings, potential from 30 kWp", {"types": ["3+ dwellings"], "roof_min": 30}),
                  ("New ground", {"new_ground": True})]


def best_audiences(part: pd.DataFrame, limit: int = 4) -> list[tuple]:
    """Which of a few ready-made audiences has the highest expected rate in this selection."""
    base, out = (float(part["rate"].mean()) if len(part) else 0.0), []
    for name, spec in AUDIENCE_IDEAS:
        a = audience_filter(part, spec)
        # Only audiences with at least 15 buildings here: size, rate per 100 and the ratio to the selection's average rate.
        if len(a) >= 15:
            out.append((name, len(a), 100 * float(a["rate"].mean()), float(a["rate"].mean()) / base if base > 0 else 0.0))
    return sorted(out, key=lambda x: -x[2])[:limit]


def opportunity_matrix(t: pd.DataFrame, chosen: str) -> None:
    """Every area by how much PV it already has and how many installations the model expects: four fields, split at the medians."""
    c = CTX
    data = t.reset_index()[["area", "buildings", "share_pv", "per_100"]].assign(chosen=lambda d: d["area"] == chosen)
    x = alt.X("share_pv:Q", title="Already with PV (% of residential buildings)", scale=alt.Scale(zero=False))
    y = alt.Y("per_100:Q", title="Expected first installations per 100 buildings", scale=alt.Scale(zero=False))
    # Circles: x = PV share, y = expected per 100, size = buildings without PV; the chosen area yellow and drawn last, on top.
    points = alt.Chart(data).mark_circle(opacity=0.85, stroke=TOKENS[c.theme]["card"], strokeWidth=1).encode(
        x=x, y=y, size=alt.Size("buildings:Q", legend=None, scale=alt.Scale(range=[30, 600])), color=alt.condition("datum.chosen", alt.value(SUN), alt.value(ACCENT[c.theme])), order=alt.Order("chosen:Q"),
        tooltip=["area:N", alt.Tooltip("share_pv:Q", format=".1f", title="Already with PV (%)"), alt.Tooltip("per_100:Q", format=".1f", title="Expected per 100"), alt.Tooltip("buildings:Q", format=",.0f", title="Buildings without PV")])
    # Dashed lines at the medians split the chart into four fields, named in the corners.
    rules = alt.Chart(pd.DataFrame({"x": [float(data["share_pv"].median())]})).mark_rule(color=GREY, strokeDash=[4, 3]).encode(x="x:Q") + alt.Chart(pd.DataFrame({"y": [float(data["per_100"].median())]})).mark_rule(color=GREY, strokeDash=[4, 3]).encode(y="y:Q")
    lo, hi, bottom, top = float(data["share_pv"].min()), float(data["share_pv"].max()), float(data["per_100"].min()), float(data["per_100"].max())
    names = alt.Chart(pd.DataFrame({"x": [lo, lo], "y": [top, bottom], "label": ["Untapped: little PV, high expectation", "Slow: little PV, low expectation"]})).mark_text(align="left", fontSize=11, opacity=0.8, dy=-2).encode(x="x:Q", y="y:Q", text="label:N") + \
        alt.Chart(pd.DataFrame({"x": [hi, hi], "y": [top, bottom], "label": ["Proven: much PV, high expectation", "Saturating: much PV, low expectation"]})).mark_text(align="right", fontSize=11, opacity=0.8, dy=-2).encode(x="x:Q", y="y:Q", text="label:N")
    chart(rules + points + names, 440)
    st.html("<div class='sf-note'>One circle per area, its size the number of buildings without PV; yellow: the area shown on the right. Dashed: the medians of the areas shown.</div>")


def page_areas() -> None:
    """Page "Areas": the areas of the territory ranked for campaigns, as a map or an opportunity matrix, with the profile of one area,
    a ranked list and an export."""
    c = CTX
    head("Areas", "Where a campaign reaches the most likely installers. Unit: municipality, in Zurich and Winterthur the city district.")
    # `full`: all areas of the territory; `t`: the areas shown after the size filter, in the chosen order.
    full = area_table()
    t = full
    f1, f2, _ = st.columns([3, 1.3, 2], vertical_alignment="bottom")
    measures = {"Expected per 100 buildings": "per_100", "Expected installations": "expected", "Strong leads": "strong"}
    measure = f1.segmented_control("Rank by", list(measures), key=sticky("a_measure", "Expected per 100 buildings"), required=True)
    minimum = f2.number_input("Hide areas below (buildings)", min_value=0, step=50, key=sticky("a_min", 50))
    t = t[t["buildings"] >= minimum]
    if len(t) == 0:
        st.warning("No area in your territory is that large.")
        return
    column = measures[measure]
    forecast = column in ("per_100", "expected")   # areas under 300 buildings get no forecast (Model plan 12.11): ranked last, grey on the map
    # Areas without a forecast come last, by size: ranking them by a number they do not get would rank them after all.
    t = pd.concat([t[~t["small"]].sort_values(column, ascending=False), t[t["small"]].sort_values("buildings", ascending=False)]) if forecast else t.sort_values(column, ascending=False)
    # Areas with a forecast.
    big = t[~t["small"]]
    by_class = expected(c.pool[c.pool["area"].isin(t.index)])[0]   # the same buildings with the hit rates of their classes, as in lists and on the map
    # Expected number of the areas shown: none without a forecast; one area with its own range; several areas as a sum, with a range from
    # the level span and random scatter.
    if len(big) == 0:
        e, rng = "–", "under 300 buildings per area: no forecast"
    elif len(t) == 1:   # one area: its own range, as on the map
        x = t.iloc[0]
        e, rng = fmt_count(x["expected"]), f"range {fmt_count(x['low'], x['expected'])} to {fmt_count(x['high'], x['expected'])}"
    else:
        total = float(t["expected"].sum())
        lo_, hi_ = level_span()
        e, rng = fmt_count(total), f"range {fmt_count(min(lo_ * total, poisson_range(total)[0]), total)} to {fmt_count(max(hi_ * total, poisson_range(total)[1]), total)}"
    kpis([("Areas", fmt_int(len(t)), f"{fmt_int(t['buildings'].sum())} buildings without PV"), ("Expected first installations", e, f"next 12 months · {rng}", "model"),
          (("Highest rate", str(big["per_100"].idxmax()), f"{big['per_100'].max():.1f} per 100 buildings", "model") if len(big) else ("Highest rate", "–", "no area large enough for a forecast", "model")), ("Most strong leads", str(t["strong"].idxmax()), f"{fmt_int(t['strong'].max())} strong leads", "model")])
    # If the two ways of counting differ by more than 5 % for these buildings, the page says so (decision E-046).
    shared = float(t["expected"].sum())
    if len(big) and c.meta.get("area_ranges") and by_class > 0 and abs(shared / by_class - 1) > 0.05:
        st.html(f"<div class='sf-note'>Lists, the map of the whole territory and campaigns count {fmt_count(by_class)} for the same buildings. They add up the hit rate of each building's class; this page shares out the canton's number "
                f"by the model's probabilities, the way chosen and tested for whole areas (see How to read it on Model &amp; data). For the whole canton both give the same number.</div>")
    # The area in the profile: the one clicked last if it is still shown, else the first of the ranking.
    chosen = st.session_state.get("a_area") if st.session_state.get("a_area") in set(t.index) else t.index[0]
    # Map colours: up to five equal groups by rank (quantiles); the first colour of RAMP for the lowest group, the last for the highest,
    # and with fewer than five groups the last steps. Areas without a forecast are grey.
    ranked = big if forecast else t
    groups = min(5, len(ranked))
    step = pd.qcut(ranked[column].rank(method="first"), groups, labels=False) if groups else pd.Series(dtype=float)
    colour = {a: rgb(RAMP[c.theme][int(s) + 5 - groups]) + [225] for a, s in zip(ranked.index, step)} | {a: rgb(GREY) + [70] for a in t.index if a not in set(ranked.index)}
    # Area outlines from the data file, with their fill colour and the value for the tooltip.
    features = [{"type": "Feature", "geometry": x["geometry"], "properties": {"name": x["properties"]["name"], "fill": colour[x["properties"]["name"]],
                                                                              "value": "too small for a forecast" if forecast and t.at[x["properties"]["name"], "small"] else f"{t.at[x['properties']['name'], column]:.1f}"}}
                for x in c.meta["area_outlines"]["features"] if x["properties"]["name"] in colour]
    edge = [x for x in features if x["properties"]["name"] == chosen]
    left, right = st.columns([1.15, 1], gap="medium")
    # Left: the map or the opportunity matrix. The map is framed by the territory's buildings, taking every n-th of them so that the
    # number of points stays small.
    with left:
        show = st.segmented_control("Show", ["Map", "Opportunity matrix"], key=sticky("a_show", "Map"), required=True, label_visibility="collapsed")
        if show == "Map":
            deck([pdk.Layer("GeoJsonLayer", {"type": "FeatureCollection", "features": features}, id="areas", stroked=True, filled=True, get_fill_color="properties.fill", get_line_color=rgb(TOKENS[c.theme]["surface"]), line_width_min_pixels=1, pickable=True),
                  pdk.Layer("GeoJsonLayer", {"type": "FeatureCollection", "features": edge}, id="chosen", stroked=True, filled=False, get_line_color=rgb(SUN), line_width_min_pixels=3, pickable=False)],
                 c.territory.iloc[:: max(1, len(c.territory) // 5000)], "{name}\n{value}", "map_areas", 440, {"area": partial(remember, "a_area")})
            steps_legend(c.theme, "fewer", f"more · {measure.lower()} · click an area" + (" · grey: under 300 buildings, no forecast" if forecast and len(big) < len(t) else ""))
        elif len(big):
            opportunity_matrix(big, chosen)
            if len(big) < len(t):
                st.html(f"<div class='sf-note'>Not shown: {fmt_int(len(t) - len(big))} {'area' if len(t) - len(big) == 1 else 'areas'} under 300 buildings, which get no forecast"
                        + (f", among them {esc(chosen)}, the area shown on the right" if chosen not in set(big.index) else "") + ".</div>")
        else:
            st.html("<div class='sf-note'>No area in this territory has 300 buildings or more, so none gets a forecast.</div>")
    # Right: the profile of the chosen area: key facts, the range, composition, installations per year, electricity price and voting,
    # audiences, comparison with other areas, and links to the map and to a new campaign.
    with right, st.container(border=True):
        x, part = t.loc[chosen], c.pool[c.pool["area"] == chosen]
        base = 100 * float(full["expected"].sum()) / max(float(full["buildings"].sum()), 1.0)   # the territory, counted like the areas
        section(str(chosen), "area profile")
        # Planned residential buildings come from the building register of today; they are not part of the model.
        ar, planned = c.meta["area_ranges"], c.meta["planned_by_area"].get(str(chosen))
        small = bool(x.get("small", False))
        facts([("Buildings without PV", fmt_int(x["buildings"]), f"{x['share_pv']:.1f} % already have PV"),
               ("Expected first installations", "–" if small else fmt_count(x["expected"]), f"too small for a forecast (under {fmt_int(ar['too_small_below'])} buildings)" if small else f"range {fmt_count(x['low'], x['expected'])} to {fmt_count(x['high'], x['expected'])}"),
               ("Per 100 buildings", "–" if small else f"{x['per_100']:.1f}", f"territory: {base:.1f}"), ("Strong leads", fmt_int(x["strong"]), f"top 5 % of the {'territory' if c.scope == 'territory' else 'canton'}"),
               ("Heating replaced recently", fmt_int(x["recent"]), "heat pump entered in the last two years")]
              + ([("Heat pumps", f"{100 * c.extras['hp_share_area'][chosen]:.0f} %", "of all residential buildings, register of today")] if chosen in c.extras.get("hp_share_area", {}) else [])
              + ([("Planned residential buildings", fmt_int(sum(planned.values())), f"{fmt_int(planned['under_construction'])} under construction · {fmt_int(planned['approved'])} approved · {fmt_int(planned['projected'])} projected")] if planned else
                 [("Planned residential buildings", "0", "none under construction, approved or projected")]))
        # The range explained: 8 in 10 areas of this size lay within it in the validation years, and it spans the market level of the range years.
        if not small:
            band = next(b_ for b_ in ar["classes"] if x["buildings"] >= b_["from"] and (b_["to"] is None or x["buildings"] <= b_["to"]))
            st.html(f"<div class='sf-note'>Range: in {', '.join(str(y + 1) for y in ar['years'])}, 8 in 10 areas of this size had between {band['low']:.2f} and {band['high']:.2f} times the number the area model expected; "
                    f"the range also spans the market level of {' to '.join(str(y) for y in (c.meta['rates_range_years'][0], c.meta['rates_range_years'][-1]))}. Planned residential buildings: building register of today, not part of the model and not tested.</div>")
        with st.expander("What the area consists of"):
            compare_bars(composition(part, c.pool), (str(chosen), "Territory"), c.theme, 330)
        with st.expander("Installations per year"):
            seen = c.territory[(c.territory["area"] == chosen) & (c.territory["stage"] == "has_pv")]["pv_first_year"].dropna().astype(int)
            bars_with_labels(seen[(seen >= c.ref_year - 9) & (seen <= c.ref_year)].value_counts().sort_index().rename_axis("year").reset_index(name="installations"), "year", "installations", 180)
        # Median electricity price of the area's buildings and its change; party shares of the area's municipality (for a city district, the city).
        with st.expander("Electricity price and voting here"):
            if "tariff_change_1y_pct" in part.columns and part["tariff_rp_kwh"].notna().any():
                year_ = c.meta["tariff"]["year"]
                one, three = part["tariff_change_1y_pct"].median(), part["tariff_change_3y_pct"].median()
                facts([(f"Electricity price {year_}", f"{part['tariff_rp_kwh'].median():.1f} Rp/kWh", f"household tariff {c.meta['tariff']['category']}, median of the buildings"),
                       (f"Against {year_ - 1}", (f"{int(round(float(one))):+d} %" if int(round(float(one))) else "±0 %") if known(one) else "–", "set by the grid operator"),
                       (f"Against {year_ - 3}", (f"{int(round(float(three))):+d} %" if int(round(float(three))) else "±0 %") if known(three) else "–", "set by the grid operator")])
            election = c.meta.get("election")
            place = str(part["municipality"].iloc[0]) if len(part) else ""
            if election and place in election["by_municipality"]:
                shares = pd.DataFrame({"party": election["parties"], "percent": election["by_municipality"][place]})
                hbars(shares, "party", "percent", c.theme, fmt=".1f", height=170)
                st.html(f"<div class='sf-note'>Share of votes in {esc(place)} at the National Council election of {election['year']} (Federal Statistical Office). A fact about the municipality, useful for the tone of a campaign; "
                        "it says nothing about a single owner and is not shown at a building.</div>")
            st.html("<div class='sf-note'>Both were tested as inputs of the model and left out (see Model & data). They describe the place and the year, not the building.</div>")
        # Which ready-made audiences have the highest expected rate in this area.
        with st.expander("Whom to address here"):
            found = best_audiences(part)
            st.html("<table class='sf-table'><tr><th>Audience</th><th>Buildings</th><th>Expected per 100</th><th>Against the area</th></tr>" + "".join(f"<tr><td>{n_}</td><td>{fmt_int(k_)}</td><td>{r_:.1f}</td><td>{f_:.1f}×</td></tr>" for n_, k_, r_, f_ in found) + "</table>"
                    if found else "<div class='sf-note'>Too few buildings for a comparison.</div>")
        # Compare with up to two other areas, side by side.
        others = st.multiselect("Compare with", [a_ for a_ in t.index if a_ != chosen], max_selections=2, key="a_cmp", placeholder="Compare with up to two areas", label_visibility="collapsed")
        if others:
            cols_ = [chosen] + others
            lines = [("Buildings without PV", lambda r: fmt_int(r["buildings"])), ("Already with PV", lambda r: f"{r['share_pv']:.1f} %"), ("Expected first installations", lambda r: "too small" if r.get("small", False) else fmt_count(r["expected"])), ("Expected per 100", lambda r: "too small" if r.get("small", False) else f"{r['per_100']:.1f}"),
                     ("Strong leads", lambda r: fmt_int(r["strong"])), ("Heating replaced recently", lambda r: fmt_int(r["recent"]))]
            st.html("<table class='sf-table'><tr><th></th>" + "".join(f"<th>{esc(a_)}</th>" for a_ in cols_) + "</tr>" + "".join("<tr><td>" + name_ + "</td>" + "".join(f"<td>{f_(t.loc[a_])}</td>" for a_ in cols_) + "</tr>" for name_, f_ in lines) + "</table>")
        # Open the area on the map page, or start a new campaign aimed at it.
        b1, b2 = st.columns(2)
        if b1.button("Open on the map", width="stretch", icon=":material/map:"):
            preset(m_focus=str(chosen), m_layer="Leads")
            go("map")
        if b2.button("Plan a campaign here", width="stretch", icon=":material/campaign:"):
            go("campaigns", k_new={"target": "Areas", "areas": [str(chosen)], "name": f"Campaign {chosen}"})
    # The ranked list of areas, 12 per page; bars relative to the highest value; areas without a forecast show "no forecast".
    per, top = 12, float((big if forecast else t)[column].max()) if len(big if forecast else t) else 1.0
    pages = max(1, math.ceil(len(t) / per))
    sticky("a_page", 1)
    page = min(int(st.session_state["a_page"] or 1), pages)
    if page != st.session_state["a_page"]:
        st.session_state["a_page"] = page   # fewer pages than before: the control below must not start beyond the last one
    part = t.iloc[(page - 1) * per: page * per]
    r = rows("a_rows", [{"id": a, "n": (page - 1) * per + i + 1, "title": a, "sub": f"{fmt_int(x.buildings)} buildings without PV · {x.share_pv:.0f} % already have PV · {fmt_int(x.strong)} strong leads",
                         "bar": [0.0, "no forecast"] if forecast and x.small else [float(getattr(x, column)) / max(top, 0.01), f"{getattr(x, column):.1f} per 100" if column == "per_100" else fmt_count(float(getattr(x, column)))],
                         "right": "too small for a forecast" if x.small else f"{fmt_count(x.expected)} expected ({fmt_count(x.low, x.expected)} to {fmt_count(x.high, x.expected)})"} for i, (a, x) in enumerate(zip(part.index, part.itertuples()))], selected=chosen, dense=True)
    if r.pick is not None and r.pick != chosen:
        st.session_state["a_area"] = r.pick
        st.rerun()
    p1, p2 = st.columns([3, 1], vertical_alignment="center")
    with p1:
        if pages > 1:
            st.pagination(pages, key="a_page")
    # CSV export of the areas shown; expected numbers stay empty for areas without a forecast.
    table = pd.DataFrame({"area": t.index, "buildings_without_pv": t["buildings"].to_numpy(), "expected": t["expected"].round(1).where(~t["small"]).to_numpy(), "range_low": t["low"].round(1).to_numpy(), "range_high": t["high"].round(1).to_numpy(),
                          "per_100": t["per_100"].round(2).where(~t["small"]).to_numpy(), "already_with_pv_percent": t["share_pv"].round(1).to_numpy(), "strong_leads": t["strong"].astype(int).to_numpy()})
    p2.download_button("Export areas (CSV)", table.pipe(csv_bytes), file_name="solarfinder_areas.csv", mime="text/csv", width="stretch", icon=":material/download:")
    # How areas are ranked, with the comparison of area models from the data file (validation years and 2025). am["names"] maps the data
    # file's internal keys of the simple figures to the names shown.
    am, ar = c.meta["area_model"], c.meta["area_ranges"]
    v_, t_ = am["validation"], am["test_2025"]
    me, simple = am["names"]["MA"], [am["names"][k_] for k_ in ("Solaranteil", "Rate des Vorjahrs", "Rate der letzten drei Jahre")]
    st.html(f"<div class='sf-note'>How areas are ranked: the canton's expected number is shared out by the sum of the model's probabilities for the buildings of each area (area model A). "
            f"In the validation years it put {100 * v_[me]['misplaced']:.1f} % of the installations in other areas than expected, fewer than any simple figure ({100 * min(v_[k_]['misplaced'] for k_ in simple):.1f} % to {100 * v_[am['names']['Grösse']]['misplaced']:.1f} %) "
            f"and no worse than three area models with more inputs. In 2025 it was again the best ({100 * t_[me]['misplaced']:.1f} %), but the share of solar roofs and the rates of past years came within the uncertainty ({100 * min(t_[k_]['misplaced'] for k_ in simple):.1f} % to {100 * max(t_[k_]['misplaced'] for k_ in simple):.1f} %). "
            f"Among the top fifth of the areas the edge over the rate of the year before is small. Areas under {fmt_int(ar['too_small_below'])} buildings get no number: one in {round(1 / max(ar['under_300']['share_without_installation'], 0.01))} of them had no installation in a year. See Model &amp; data.</div>")


# ----------------------------------------------------------------------------------------------------- Marketing · Audiences
# Audiences: target groups built from building attributes, with their expected rate against the territory. Saved audiences can be
# loaded again or used as the target of a campaign.
def audience_filter(pool: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """The buildings of `pool` that match an audience spec (keys types, built, heating, strength, roof_min, new_ground, recent_heating).
    It uses the lead filters; listed buildings are always left out."""
    out = lead_filters(pool, {"l_strength": spec.get("strength", "All"), "l_listed": True, "l_type": spec.get("types", []), "l_built": "Any", "l_heat": spec.get("heating", []), "l_roof": spec.get("roof_min", 0),
                              "l_new": spec.get("new_ground", False), "l_recent": spec.get("recent_heating", False)})
    return out[out["built_band"].isin(spec["built"])] if spec.get("built") else out


def audience_row(name: str, part: pd.DataFrame, base: float, top: float) -> dict:
    """A saved audience as a row: size, expected number with range, rate per 100 as a bar, ratio to the territory, Load and Delete buttons."""
    e, low, high = expected(part)
    rate = e / max(1, len(part))
    return {"id": name, "title": name, "sub": f"{fmt_int(len(part))} buildings · {fmt_count(e)} expected ({fmt_count(low, e)} to {fmt_count(high, e)})", "bar": [100 * rate / max(top, 0.01), f"{100 * rate:.1f} per 100"],
            "right": f"{rate / base:.1f}× territory" if base > 0 else "", "actions": [["load", "Load"], ["delete", "Delete"]]}


def suggested_audiences(pool: pd.DataFrame, limit: int = 5) -> list[dict]:
    """Combinations of building type, period and heating with the highest expected rate, large enough to be worth a campaign."""
    # Only the three main types, known periods and the first six heating groups; groups of at least 50 buildings or 0.3 % of the pool,
    # whichever is more. The spec uses the widget keys, so that preset() can put it into the filters.
    ok = pool[pool["built_band"].isin(BUILT[1:]) & pool["building_type"].isin(TYPES[:3]) & pool["heating_group"].isin(CTX.meta["heating_groups"][:6])]
    g = ok.groupby(["building_type", "built_band", "heating_group"], observed=True).agg(n=("egid", "size"), rate=("rate", "mean"))
    g = g[g["n"] >= max(50, int(0.003 * len(pool)))].sort_values("rate", ascending=False).head(limit)
    return [{"name": f"{bt}, {bb.lower()}, {hg.lower()}", "spec": {"s_type": [bt], "s_built": [bb], "s_heat": [hg], "s_strength": "All", "s_roof": 0, "s_new": False, "s_recent": False}, "n": int(r.n), "rate": float(r.rate)}
            for (bt, bb, hg), r in zip(g.index, g.itertuples())]


def page_audiences() -> None:
    """Page "Audiences": filters that define an audience, its key figures and composition, saving and export, saved and suggested audiences."""
    c, w = CTX, ws()
    pool = c.pool
    head("Audiences", "Build a target group from building attributes, see what it is worth, and keep it.")
    # Spec key -> widget key. Saved audiences store spec keys; the filters below are widgets.
    keys = {"types": "s_type", "built": "s_built", "heating": "s_heat", "strength": "s_strength", "roof_min": "s_roof", "new_ground": "s_new", "recent_heating": "s_recent"}
    with st.container(border=True):
        f1, f2, f3 = st.columns(3)
        f1.multiselect("Building type", TYPES, key=sticky("s_type", []), placeholder="All")
        f2.multiselect("Built", BUILT[1:], key=sticky("s_built", []), placeholder="Any")
        f3.multiselect("Heating (register)", c.meta["heating_groups"], key=sticky("s_heat", []), placeholder="All")
        f4, f5, f6, f7 = st.columns([2.4, 1.2, 1.6, 1.2], vertical_alignment="bottom")
        f4.segmented_control("Lead strength", list(STRENGTHS), key=sticky("s_strength", "All"), required=True, help="Cumulative: Top 10% contains the Top 5% and the Top 1%.")
        f5.number_input("Roof potential at least (kWp)", min_value=0, max_value=500, step=5, key=sticky("s_roof", 0))
        f6.toggle("Heating replaced recently", key=sticky("s_recent", False), help="Heat pump entered in the register in the last two years on a building older than 25 years.")
        f7.toggle("New ground only", key=sticky("s_new", False), help="Only buildings in a 100 m square without any PV installation yet, and without PV on the same parcel or in the same building complex.")
    # The audience as the filters define it, and its buildings in the territory.
    spec = {k: st.session_state[v] for k, v in keys.items()}
    part = audience_filter(pool, spec)
    if len(part) == 0:
        st.warning("No building in your territory matches this audience.")
        return
    e, rng = exp_text(part)
    # Key figures: size, expected first installations (class hit rates), rate per 100, and the ratio to the territory's average rate.
    base, rate = float(pool["rate"].mean()), float(part["rate"].mean())
    kpis([("Buildings", fmt_int(len(part)), f"{100 * len(part) / len(pool):.1f} % of buildings without PV"), ("Expected first installations", e, rng, "model"), ("Per 100 buildings", f"{100 * rate:.1f}", f"territory: {100 * base:.1f}", "model"),
          ("Against the territory", f"{rate / base:.1f}×" if base > 0 else "–", "hit rate of the audience against the average", "model")])
    left, right = st.columns([1.2, 1], gap="medium")
    # Composition against the territory, and where the audience lives.
    with left, st.container(border=True):
        section("What the audience consists of")
        compare_bars(composition(part, pool), ("Audience", "Territory"), c.theme, 350)
        with st.expander("Where the audience lives"):
            hbars(part.groupby("area").size().sort_values(ascending=False).head(8).rename("buildings").rename_axis("area").reset_index(), "area", "buildings", c.theme, height=250)
    with right:
        # Save the audience under a name, or export its buildings.
        with st.container(border=True):
            section("Keep it")
            s1, s2 = st.columns([2, 1], vertical_alignment="bottom")
            name = s1.text_input("Name", key="s_name", placeholder="e.g. Oil-heated houses 1946–1980", label_visibility="collapsed")
            if s2.button("Save", width="stretch", disabled=not name.strip(), type="primary"):
                w["audiences"][name.strip()] = dict(spec)
                save()
                st.rerun()
            st.download_button("Export recipients (CSV)", pd.DataFrame({"egid": part["egid"].to_numpy(), "building": part["label"].to_numpy(), "municipality": part["municipality"].to_numpy(), "class": part["cls"].to_numpy()}).pipe(csv_bytes),
                               file_name="solarfinder_audience.csv", mime="text/csv", icon=":material/download:", width="stretch")
        # Saved audiences with their figures in this territory: "Load" (or a click) puts their filters back, "Delete" removes one.
        with st.container(border=True):
            section("Saved audiences", "in this territory")
            parts = {n: audience_filter(pool, s) for n, s in w["audiences"].items()}
            top = max([100 * float(p["rate"].mean()) for p in parts.values() if len(p)] + [0.01])
            r = rows("s_rows", [audience_row(n, p, base, top) for n, p in parts.items()], empty="No saved audience yet.", dense=True)
            which = r.act["id"] if r.act else r.pick
            if which in w["audiences"]:
                if r.act and r.act.get("a") == "delete":
                    w["audiences"].pop(which)
                    save()
                else:
                    preset(**{keys[k]: v for k, v in w["audiences"][which].items() if k in keys})
                st.rerun()
            # A campaign for a saved audience starts with the first saved one; the campaign page lets the user choose another.
            if w["audiences"] and st.button("Plan a campaign for a saved audience", width="stretch", icon=":material/campaign:"):
                first = next(iter(w["audiences"]))
                go("campaigns", k_new={"target": "Audience", "audience": first, "name": f"Campaign {first}"})
        # Suggested audiences: the row id is the position in the list of ideas; "Load" or a click puts its filters in place.
        with st.container(border=True):
            section("Suggested audiences", "highest expected rate in this territory")
            ideas = suggested_audiences(pool)
            best = max([100 * x["rate"] for x in ideas] + [0.01])
            r2 = rows("s_ideas", [{"id": i, "title": x["name"], "sub": f"{fmt_int(x['n'])} buildings", "bar": [100 * x["rate"] / best, f"{100 * x['rate']:.1f} per 100"], "right": f"{x['rate'] / base:.1f}× territory" if base > 0 else "",
                                   "actions": [["load", "Load"]]} for i, x in enumerate(ideas)], empty="Too few buildings for a suggestion.", dense=True)
            chosen_idea = r2.act["id"] if r2.act else r2.pick
            if chosen_idea is not None and int(chosen_idea) < len(ideas):
                preset(**ideas[int(chosen_idea)]["spec"])
                st.rerun()


# ----------------------------------------------------------------------------------------------------- Marketing · Campaigns
# Campaigns: plan what a budget buys (the best-ranked buildings first), launch to freeze the recipients and set a control group aside,
# then follow what became of the recipients in the pipeline.
def scenario(pool: pd.DataFrame, budget: float, cost: float) -> dict | None:
    """What a budget buys: the best-ranked buildings first. Counted in Rappen, so that 5 francs at 10 Rappen are 50 contacts."""
    # e.g. CHF 20'000 at CHF 8.00 per contact -> 2'500 contacts.
    reach = int(min(len(pool), int(round(budget * 100)) // max(1, int(round(cost * 100)))))
    if reach == 0:
        return None
    top = pool.head(reach)
    e, low, high = expected(top)
    # random: what a random pick of the same size would expect (contacts × the pool's average hit rate).
    return {"top": top, "reach": reach, "pool": len(pool), "expected": e, "low": low, "high": high, "random": reach * float(pool["rate"].mean()), "spent": reach * cost}


def campaign_pool(k: dict) -> tuple[pd.DataFrame | None, str]:
    """The buildings a campaign can address, best-ranked first, and what is missing if there are none. Buildings whose parcel or building
    complex already has PV come last, as in the lead list (they installed less often or hardly ever)."""
    # A stable sort keeps the rank order within both parts.
    pool = CTX.pool.sort_values("set_back", kind="stable")
    if k["target"] == "Areas":
        return (pool[pool["area"].isin(k["areas"])], "") if k.get("areas") else (None, "Choose at least one area. Without one, nothing is planned.")
    if k["target"] == "Audience":
        return (audience_filter(pool, ws()["audiences"][k["audience"]]), "") if k.get("audience") in ws()["audiences"] else (None, "Choose a saved audience (create one under Audiences).")
    return pool, ""


def status_chosen(kid: str) -> None:
    """The user changed the status in the form. The campaign decides what the box shows, because launching and reopening set the status too."""
    k = ws()["campaigns"].get(kid)
    if k:
        k["status"] = st.session_state[f"k_status_{kid}"]
        save()


def channel_changed(kid: str) -> None:
    """A new channel brings its usual cost per contact, as a starting value the user can overwrite."""
    k = ws()["campaigns"].get(kid)
    if k and not k.get("recipients"):
        st.session_state[f"k_cost_{kid}"] = CHANNEL_COST[st.session_state[f"k_channel_{kid}"]]


def page_campaigns() -> None:
    """Page "Campaigns": the list of campaigns on the left; on the right the open campaign with its settings, then either the plan
    (before launch) or what became of the recipients (after launch)."""
    c, w = CTX, ws()
    ks = w["campaigns"]
    head("Campaigns", "Plan what a budget buys, launch it, and follow what became of the recipients.")
    # A campaign started from another page (Areas, Audiences) arrives in `k_new` with its target already set.
    fresh = st.session_state.pop("k_new", None)
    left, right = st.columns([1, 2.3], gap="medium")
    with left:
        # A new campaign starts as a draft with a default budget and cost, and opens.
        if st.button("New campaign", type="primary", width="stretch", icon=":material/add:") or fresh is not None:
            kid = new_id("k")
            ks[kid] = {"id": kid, "name": "New campaign", "status": "Draft", "channel": "Letter", "budget": 20000, "cost": 8.0, "start": "", "end": "", "target": "Whole territory", "areas": [], "audience": "", "manual": [], "recipients": [],
                       "control": 10, "control_group": [], "expected": 0.0, "launched": "", **(fresh or {})}
            save()
            st.session_state["k_open"] = kid
            st.rerun()
        # The list: drafts first, then planned, running and done (the order of CAMPAIGN_STATES), each by start date.
        order = sorted(ks.values(), key=lambda k: (CAMPAIGN_STATES.index(k["status"]), k.get("start") or "9999"))
        # The open campaign: the one chosen last if it still exists, else the first of the list.
        kid = st.session_state.get("k_open") if st.session_state.get("k_open") in ks else (order[0]["id"] if order else None)
        r = rows("k_rows", [campaign_row(k, compact=True) for k in order], selected=kid, empty="No campaign yet.")
        if r.pick is not None and r.pick != kid:
            st.session_state["k_open"] = r.pick
            st.rerun()
    with right:
        if kid is None:
            st.info("No campaign yet. Create one to see what a budget buys.")
            return
        k = ks[kid]
        # Launched means the recipients are frozen; budget, cost, control group and target are then locked.
        launched = bool(k.get("recipients"))
        with st.container(border=True):
            e1, e2, e3 = st.columns([2.4, 1.2, 1.2])
            # The status box shows the campaign's status on every run; a choice arrives through status_chosen.
            st.session_state[f"k_status_{kid}"] = k["status"]
            fields = {"name": e1.text_input("Name", k["name"], key=f"k_name_{kid}"), "status": e2.selectbox("Status", CAMPAIGN_STATES, key=f"k_status_{kid}", on_change=status_chosen, args=(kid,)),
                      "channel": e3.selectbox("Channel", CHANNELS, index=CHANNELS.index(k["channel"]), key=f"k_channel_{kid}", on_change=channel_changed, args=(kid,),
                                              help="Changing the channel sets a usual cost per contact as a starting value (assumptions): " + ", ".join(f"{n_.lower()} CHF {v_:.2f}" for n_, v_ in CHANNEL_COST.items()) + ".")}
            e4, e5, e6, e7 = st.columns([1.2, 1.2, 1.2, 1.2])
            fields["budget"] = e4.number_input("Budget (CHF)", min_value=0, value=int(k["budget"]), step=1000, key=f"k_budget_{kid}", disabled=launched)
            fields["cost"] = e5.number_input("Cost per contact (CHF)", min_value=0.1, value=float(k["cost"]), step=0.5, key=f"k_cost_{kid}", disabled=launched, help="Your figure: a letter, a call, a visit.")
            start = e6.date_input("Start", value=dt.date.fromisoformat(k["start"]) if k.get("start") else None, format="DD.MM.YYYY", key=f"k_start_{kid}")
            end = e7.date_input("End", value=dt.date.fromisoformat(k["end"]) if k.get("end") else None, format="DD.MM.YYYY", key=f"k_end_{kid}")
            fields["start"], fields["end"] = start.isoformat() if start else "", end.isoformat() if end else ""
            e8, e9, e10 = st.columns([1.2, 2.5, 1.1])
            fields["control"] = e10.number_input("Control group (%)", min_value=0, max_value=50, value=int(k.get("control", 10)), step=5, key=f"k_ctrl_{kid}", disabled=launched,
                                                 help="A random part of the chosen buildings that is held back and not contacted. Afterwards it shows what the campaign added: the model alone cannot tell.")
            targets = ["Whole territory", "Areas", "Audience"]
            fields["target"] = e8.selectbox("Target", targets, index=targets.index(k["target"]), key=f"k_target_{kid}", disabled=launched)
            if fields["target"] == "Areas":
                options = sorted(set(c.pool["area"].unique()) | set(k.get("areas", [])))
                fields["areas"] = e9.multiselect("Areas", options, default=k.get("areas", []), placeholder="Choose areas", key=f"k_areas_{kid}", disabled=launched)
            elif fields["target"] == "Audience":
                names = list(w["audiences"])
                fields["audience"] = e9.selectbox("Audience", names, index=names.index(k["audience"]) if k.get("audience") in names else None, placeholder="Choose a saved audience", key=f"k_aud_{kid}", disabled=launched) or ""
            # Any change is written to the campaign at once, and the page is drawn again with it.
            if any(k.get(a) != b for a, b in fields.items()):
                k.update(fields)
                save()
                st.rerun()
        # The buildings the campaign can address (best-ranked first), or what is missing to plan it.
        pool, missing = campaign_pool(k)
        # After launch: what became of the recipients, read from the stages of their deals.
        if launched:
            got_ = c.df.loc[[e for e in k["recipients"] if e in c.df.index]]
            s = campaign_stats(k)
            kpis([("Recipients", fmt_int(s["recipients"]), f"launched {fmt_date(k.get('launched', ''))}"), ("Reached", fmt_int(s["contacted"]), f"{100 * s['contacted'] / max(1, s['recipients']):.0f} % have moved on in the pipeline"),
                  ("Won", str(s["won"]), f"{s['qualified']} qualified or further"), ("Expected first installations", fmt_count(s["expected"]), "among the recipients in 12 months, with or without the campaign", "model")])
            with st.container(border=True):
                section("What became of the recipients", "read from your pipeline")
                top = max(s["recipients"], 1)
                C_FUNNEL(key=f"k_funnel_{kid}", data={"stages": [{"id": n, "label": n, "note": note, "value": fmt_int(v), "sub": f"{100 * v / top:.0f} %", "w": v / top, "color": colour} for n, note, v, colour in (
                    ("Recipients", k["channel"].lower(), s["recipients"], GREY), ("Reached", "contacted or further", s["contacted"], STAGE_COLOURS["Contacted"]), ("Qualified", "qualified or further", s["qualified"], STAGE_COLOURS["Qualified"]),
                    ("Won", "contract signed", s["won"], STAGE_COLOURS["Won"]))]}, on_pick_change=_noop)
            # The contacted recipients against the control group: the difference is what the campaign added.
            if k.get("control_group"):
                with st.container(border=True):
                    section("Did the campaign add anything?", "contacted group against the control group")

                    def group(egids: list) -> dict:
                        """Size of a group of buildings, how many of them are in the pipeline beyond "New", and how many were won."""
                        g_ = c.df.loc[[e_ for e_ in egids if e_ in c.df.index]]
                        stages_ = [stage_of(e_) for e_ in g_["egid"]]
                        return {"n": len(g_), "pipeline": sum(s_ in STAGES[1:] for s_ in stages_), "won": sum(s_ == "Won" for s_ in stages_)}

                    def share(x_: int, n_: int) -> str:
                        """A count with its share of n, e.g. "12 (4.0 %)"."""
                        return f"{x_} ({100 * x_ / max(1, n_):.1f} %)"

                    one, two = group(k["recipients"]), group(k["control_group"])
                    st.html("<table class='sf-table'><tr><th></th><th>Buildings</th><th>In the pipeline</th><th>Won</th></tr>" +
                            "".join(f"<tr><td>{name_}</td><td>{fmt_int(g_['n'])}</td><td>{share(g_['pipeline'], g_['n'])}</td><td>{share(g_['won'], g_['n'])}</td></tr>"
                                    for name_, g_ in (("Contacted", one), ("Control group, not contacted", two))) + "</table>")
                    st.html("<div class='sf-note'>The difference between the two rows is what the campaign added. Small groups differ by chance; read it with care.</div>")
            # Export the recipients with their stage, or reopen the planning (drops the frozen recipients and the control group).
            b1, b2, b3 = st.columns(3)
            b1.download_button("Export recipients (CSV)", pd.DataFrame({"egid": got_["egid"].to_numpy(), "building": got_["label"].to_numpy(), "municipality": got_["municipality"].to_numpy(), "area": got_["area"].to_numpy(), "stage": [stage_of(e) or "" for e in got_["egid"]]}).pipe(csv_bytes),
                               file_name="solarfinder_campaign.csv", mime="text/csv", width="stretch", icon=":material/download:")
            if b2.button("Reopen planning", width="stretch", help="Drops the frozen recipients, so that budget and target can be changed."):
                k.update(recipients=[], control_group=[], expected=0.0, launched="", status="Draft")
                save()
                st.rerun()
        elif pool is None:
            st.warning(missing)
        # Before launch: what the budget buys.
        else:
            s = scenario(pool, k["budget"], k["cost"])
            if s is None:
                st.warning("With this budget and this cost per contact you reach no building.")
            else:
                # Buildings added by hand (from the lead list) that are not already among the budget's buildings.
                e, extra = s["expected"], [x for x in k.get("manual", []) if x in c.df.index and x not in set(s["top"]["egid"])]
                # Contacts, expected first installations, cost per likely installer (cost ÷ expected) and the lift against a random pick.
                kpis([("Contacts", fmt_int(s["reach"]), f"of {fmt_int(s['pool'])} buildings" + (" · covers all" if s["reach"] == s["pool"] else "") + (f" · plus {len(extra)} added by hand" if extra else "")),
                      ("Expected first installations", fmt_count(e), f"range {fmt_count(s['low'], e)} to {fmt_count(s['high'], e)}", "model"),
                      ("Cost per likely installer", f"CHF {fmt_int(s['spent'] / e)}" if e > 0 else "–", "reached, not won: they are likely to install anyway" + (f" · random pick: CHF {fmt_int(s['spent'] / s['random'])}" if s["random"] > 0 else ""), "model"),
                      ("Against a random pick", f"{e / s['random']:.1f}×" if s["random"] > 0 else "–", f"random pick: {fmt_count(s['random'])} installations", "model")])
                g1, g2 = st.columns([1.3, 1], gap="medium")
                with g1, st.container(border=True):
                    section("Expected installations by number of contacts")
                    upto = int(min(len(pool), max(4 * s["reach"], 1000)))   # the part of the curve around the budget, not the whole territory
                    # Cumulative expected installations down the ranked pool against a straight line for a random pick; the yellow point marks the budget.
                    idx = np.unique(np.linspace(1, upto, 100).astype(int))
                    cum = pool["rate"].cumsum().to_numpy()
                    curve = pd.concat([pd.DataFrame({"contacts": idx, "installations": cum[idx - 1], "pick": "Best-ranked first"}), pd.DataFrame({"contacts": idx, "installations": idx * cum[-1] / len(pool), "pick": "Random pick"})])
                    lines = alt.Chart(curve).mark_line(strokeWidth=2).encode(x=alt.X("contacts:Q", title="Contacts"), y=alt.Y("installations:Q", title="Expected first installations"), strokeDash=alt.StrokeDash("pick:N", legend=None, scale=alt.Scale(domain=["Best-ranked first", "Random pick"], range=[[1, 0], [4, 3]])),
                                                                            color=alt.Color("pick:N", scale=alt.Scale(domain=["Best-ranked first", "Random pick"], range=[ACCENT[c.theme], GREY]), legend=alt.Legend(orient="top", title=None)),
                                                                            tooltip=["pick:N", alt.Tooltip("contacts:Q", format=",.0f"), alt.Tooltip("installations:Q", format=".1f")])
                    mark = alt.Chart(pd.DataFrame({"contacts": [s["reach"]], "installations": [e], "label": ["your budget"]})).mark_point(size=120, filled=True, color=SUN, stroke=TOKENS[c.theme]["card"], strokeWidth=2).encode(x="contacts:Q", y="installations:Q", tooltip=["label:N"])
                    chart(lines + mark, 280)
                with g2, st.container(border=True):
                    section("Where the contacts go")
                    hbars(s["top"].groupby("area").size().sort_values(ascending=False).head(8).rename("contacts").rename_axis("area").reset_index(), "area", "contacts", c.theme, height=250)
                # Half, this and twice the budget side by side.
                with st.expander("Compare budgets"):
                    options_ = [(name_, scenario(pool, k["budget"] * f_, k["cost"])) for name_, f_ in (("Half the budget", 0.5), ("This budget", 1.0), ("Twice the budget", 2.0))]
                    st.html("<table class='sf-table'><tr><th></th><th>Budget (CHF)</th><th>Contacts</th><th>Expected first installations</th><th>CHF per likely installer</th><th>Against a random pick</th></tr>" +
                            "".join(f"<tr><td>{name_}</td><td>{fmt_int(o_['spent'])}</td><td>{fmt_int(o_['reach'])}</td><td>{fmt_count(o_['expected'])}</td><td>{fmt_int(o_['spent'] / o_['expected']) if o_['expected'] > 0 else '–'}</td>"
                                    f"<td>{o_['expected'] / o_['random']:.1f}×</td></tr>" for name_, o_ in options_ if o_ is not None and o_["random"] > 0) + "</table>")
                    st.html("<div class='sf-note'>The best-ranked buildings come first, so every further franc buys a little less. Buildings with PV on the same parcel or in the same building complex come last.</div>")
                # Break-even: deals needed = campaign cost ÷ value of one won deal (kept with the campaign), compared with the contacts, the likely
                # installers and a random pick.
                with st.expander("Does it pay off?"):
                    def value_changed(kid_: str = kid) -> None:
                        """Stores the value with the campaign in a callback, i.e. before the next run, so that the export in the sidebar holds it."""
                        ws()["campaigns"][kid_]["deal_value"] = int(st.session_state[f"k_value_{kid_}"])
                        save()

                    worth = st.number_input("Value of one won deal (CHF)", min_value=0, value=int(k.get("deal_value") or 0), step=500, key=f"k_value_{kid}", on_change=value_changed,
                                            help="Your figure: what one signed contract is worth to you after your own costs. It is kept with the campaign; the data file knows nothing about it.")
                    if worth > 0 and s["reach"] > 0:
                        need = s["spent"] / worth
                        of_likely = f"{100 * need / e:.0f} %" if e > 0 and need <= e else ("more than all" if e > 0 else "–")
                        facts([("Deals to break even", f"{need:.1f}" if need < 10 else fmt_int(math.ceil(need)), f"CHF {fmt_int(s['spent'])} for the campaign ÷ CHF {fmt_int(worth)} per deal"),
                               ("Close rate needed", f"{100 * need / s['reach']:.2f} %", f"of the {fmt_int(s['reach'])} contacts"),
                               ("Share of the likely installers", of_likely, f"the model expects about {fmt_count(e)} first installations among the contacts"),
                               ("With a random pick", f"{100 * need / s['random']:.0f} %" if 0 < need <= s["random"] else "more than all", f"about {fmt_count(s['random'])} likely installers among as many random contacts")])
                        st.html("<div class='sf-note'>The campaign pays for itself once you win this many deals. A likely installer is not a won deal: they may buy from a competitor, "
                                "and the model does not say whether your contact changes their mind. The fewer of them you need, the safer the campaign.</div>")
                    else:
                        st.html("<div class='sf-note'>Enter what one won deal is worth to you. The app then shows how many deals pay for the campaign and what share of the likely installers that is.</div>")
                # Launch: the recipients are the budget's buildings plus those added by hand. A share is drawn at random as control group and held
                # back; the draw is seeded with the hex part of the campaign id, so the same campaign gives the same draw. The status becomes Running
                # if the start date has come (or none is set), else Planned.
                b1, b2, b3 = st.columns(3)
                if b1.button("Launch", type="primary", width="stretch", icon=":material/rocket_launch:", help="Freezes the recipients and sets the control group aside. From then on the campaign shows what became of them."):
                    final = [int(x) for x in s["top"]["egid"]] + [int(x) for x in extra]
                    held = int(round(len(final) * int(k.get("control", 0)) / 100))
                    control = {int(x) for x in np.random.default_rng(int(kid[1:], 16)).choice(final, size=held, replace=False)} if held else set()
                    sent = [x for x in final if x not in control]
                    k.update(recipients=sent, control_group=sorted(control), expected=float(c.df.loc[sent, "rate"].sum()), launched=today(), status="Running" if not k.get("start") or k["start"] <= today() else "Planned")
                    save()
                    st.rerun()
                top = s["top"]
                b2.download_button("Export recipients (CSV)", pd.DataFrame({"egid": top["egid"].to_numpy(), "building": top["label"].to_numpy(), "municipality": top["municipality"].to_numpy(), "area": top["area"].to_numpy(), "class": top["cls"].to_numpy()}).pipe(csv_bytes),
                                   file_name="solarfinder_campaign.csv", mime="text/csv", width="stretch", icon=":material/download:")
        # Delete the campaign (confirmed in a popover).
        with st.popover("Delete campaign", icon=":material/delete:"):
            if st.button("Delete this campaign", type="primary"):
                ks.pop(kid)
                save()
                st.session_state.pop("k_open", None)
                st.rerun()


# ----------------------------------------------------------------------------------------------------- Model & data
# The page "Model & data": how good the ranking is, how to read it, and the data and its limits. The figures about the model's quality
# come from the metadata of the data file; the app does not measure anything again. The helpers below draw the larger blocks of the
# section "How good is it".
def with_range(d: dict, digits: int = 2, unit: str = "×") -> str:
    """A value with its 95 % range: '2.89× (2.62 to 3.17)'."""
    return f"{d['value']:.{digits}f}{unit} <small>({d['low']:.{digits}f} to {d['high']:.{digits}f})</small>"


def ahead_by(x: list | None) -> str:
    """Model of the app minus another one, with the 95 % range of the paired difference."""
    if not x:
        return "–"
    return f"{x[0]:+.2f} <small>({x[1]:+.2f} to {x[2]:+.2f})</small>" + ("" if x[1] > 0 or x[2] < 0 else "<br><small>cannot be told apart</small>")


def top_part() -> str:
    """The lists at the top of the ranking are counted with and without new builds; the app shows the one that matches the sidebar."""
    return "with_new_builds" if CTX.include_new else "without_new_builds"


def top_sentence(tl: dict, period: str) -> str:
    """One sentence on the very top of the list: from which list length the model is provably ahead of the logistic regression and of the rule of thumb."""
    part, app_, contacts = top_part(), "Model of the app", tl["contacts"]
    # The table of the period and the random pick, with or without new builds.
    rows, rnd = tl[period][part], tl["random_2025" if period == "test_2025" else "random_validation"][part]
    me = rows[app_][str(contacts[0])]

    def clause(name: str, label: str) -> str:
        """Half a sentence on one other model: at which list lengths the model of the app is provably ahead of it."""
        # List lengths at which the lower end of the 95 % range of the difference is above 0 (v22_minus: [difference, low, high], model of the
        # app minus this one).
        won = [n for n in contacts if (rows.get(name, {}).get(str(n), {}).get("v22_minus") or [0, 0, 0])[1] > 0]
        if not won:
            return f"against {label} no difference can be proven at any list length from {fmt_int(contacts[0])} to {fmt_int(contacts[-1])}"
        # Ahead at every length from the first one on, or only at some lengths.
        if won == contacts[contacts.index(won[0]):]:
            return f"against {label} the model is provably ahead from {fmt_int(won[0])} contacts on"
        return f"against {label} the model is provably ahead only at {', '.join(fmt_int(n) for n in won)} contacts"
    first = clause("Logistic regression", "the logistic regression")
    return (f"At the very top, among the first {fmt_int(contacts[0])} buildings of the canton, the model found {fmt_count(me['value'])} installers ({fmt_count(me['low'], me['value'])} to {fmt_count(me['high'], me['value'])}), "
            f"a random pick about {fmt_count(rnd[str(contacts[0])])}. {first[0].upper() + first[1:]}; {clause('Rule of thumb', 'the rule of thumb')}.")


def model_final_test(ft: dict) -> None:
    """The final test on the year that stayed locked until the model was fixed, with 95 % ranges from drawing whole areas."""
    c, m = CTX, CTX.meta
    seg_a, seg_b = m["segments"]
    years = sorted(m["lift_by_segment"])
    # Mean of a dict {year: value} over its years.
    mean = lambda d: float(np.mean(list(d.values())))  # noqa: E731
    y, delay = ft["outcome_year"], m.get("reporting_delay") or {}
    ev, tl, lc, looks = m.get("evaluation"), m.get("top_of_list"), m.get("level_check_2025") or {}, m.get("looks") or {}
    # The row of the top 5 % of one list of all residential buildings.
    top5 = next(x for x in ft["cuts"] if x["group"] == "All residential buildings" and x["top_percent"] == 5)
    with st.container(border=True):
        section(f"The final test: the ranking of 31 Dec {ft['reference_date'][:4]} against the installations of {y}",
                f"first run on {fmt_date(ft['run_on'])}" + (f" · ranges: 95 % of {fmt_int(ev['draws'])} draws of whole areas" if ev else ""))
        left, right = st.columns([1.2, 1], gap="medium")
        est, lv = m.get("lift_by_segment_established"), m.get("level_actual_to_expected") or {}
        with left:
            # Left: the validation years against the final test, from the evaluation block of the data file.
            if ev:
                app_ = ev["order"][0]
                v_, t_ = ev["validation"]["models"][app_], ev["test_2025"]["models"][app_]
                table = [("Lift in the top 5 % of one list of all buildings (the course measure)", with_range(v_["lift_top5_all"]), f"<b>{with_range(t_['lift_top5_all'])}</b>"),
                         ("The same, model one year old", "not measured", with_range(t_["lift_top5_all_one_year_old"])),
                         ("Mean of the lifts within both building types", with_range(v_["h"]), with_range(t_["h"])),
                         ("The same, model one year old", with_range(v_["h_one_year_old"]), with_range(t_["h_one_year_old"])),
                         (f"Lift by type: {seg_a} · {seg_b}", f"{mean({k: m['lift_by_segment'][k][seg_a] for k in years}):.2f}× · {mean({k: m['lift_by_segment'][k][seg_b] for k in years}):.2f}×", f"{ft['lift_by_segment'][seg_a]:.2f}× · {ft['lift_by_segment'][seg_b]:.2f}×"),
                         ("Mean of both types, new builds left out", f"{m['main_measure_established_validation']:.2f}×" if m.get("main_measure_established_validation") else (f"{mean({k: mean(est[k]) for k in years}):.2f}×" if est else "–"), f"{ft['main_measure_established']:.2f}×"),
                         ("Lift in the top 1 % · 10 % · 20 % of all buildings", "–", f"{t_['lift_1']:.2f}× · {t_['lift_10']:.2f}× · {t_['lift_20']:.2f}×"),
                         ("AUC", " · ".join(f"{v_['auc_by_year'][k]:.2f}" for k in sorted(v_["auc_by_year"])), f"{t_['auc']:.2f}"),
                         ("Installed per 100 in the top 5 % of all buildings", "–", f"{top5['per_100']:.1f} (all buildings: {ft['base_rate_per_100']:.1f})"),
                         ("Share of the newly installed kWp in the top 5 %", "–", f"{100 * ft['share_of_new_kwp_in_top5']:.1f} %"),
                         ("Installed ÷ expected: model probabilities scaled to the level of the year before", " · ".join(f"{lv[k]:.2f}" for k in sorted(lv)) if lv else "–", f"{ft['actual_to_expected']['all']:.2f}"),
                         ("Installed ÷ expected: hit rate of each class in the year before (the app's method)", "–", f"{lc['ratio']:.2f}" if lc else "–")]
                vy = ev["validation"]["years"]
                st.html(f"<table class='sf-table'><tr><th></th><th>Validation {vy[0]} to {vy[-1]}</th><th>Final test {y}</th></tr>" + "".join(f"<tr><td>{a_}</td><td>{b_}</td><td>{c_}</td></tr>" for a_, b_, c_ in table) + "</table>")
        with right:
            # How much the market fell: installations of the final-test year (without demolished buildings) against the year before.
            fell = 100 * (1 - ft["installed_without_demolished"] / m["test_years"][str(y - 1)]["installed"])
            # Right: the main points of the final test in sentences.
            points = []
            if ev:
                t_ = ev["test_2025"]["models"]
                me, rule = t_[ev["order"][0]]["lift_top5_all"]["value"], t_["Rule of thumb"]["lift_top5_all"]["value"]
                old = t_[ev["order"][0]]["lift_top5_all_one_year_old"]
                points.append(f"In one list of all {fmt_int(ft['buildings'])} residential buildings without PV, the best-ranked 5 % ({fmt_int(top5['contacted'])}) installed <b>{me:.1f} times as often as the average</b> "
                              f"({top5['per_100']:.1f} against {ft['base_rate_per_100']:.1f} in 100) and <b>{me / rule:.1f} times as often as the top 5 % of the rule of thumb</b> of the proposal.")
                if tl:
                    points.append(top_sentence(tl, "test_2025"))
                points.append(f"In use the list is up to a year old. A model one year old reached {old['value']:.2f}× ({old['low']:.2f} to {old['high']:.2f}): that is the figure to expect, not the fresh one.")
                uses = looks.get("uses_of_2025") or []
                points.append(f"The installations of {y} stayed locked until the model was fixed. They were opened " + (" and ".join(f"on {fmt_date(u['date'])} ({u['what']})" for u in uses) if uses else "once") + "; the model was not changed after either.")
            points.append(f"The ranking in this app comes from the same recipe, fitted once more on {m.get('learned_on', 'one more year')}. Its quality is taken from this test and is not measured again.")
            if lc:
                points.append(f"The level was off. The app's own method (the hit rate of each class in {lc['rates_year']}) expected {fmt_int(lc['expected'])} first installations; {fmt_int(lc['installed'])} came, {lc['ratio']:.2f} for each one expected. "
                              f"The market fell by {fell:.0f} %; the order of the classes held.")
            else:
                points.append(f"The level was off: {ft['actual_to_expected']['all']:.2f} installed for each one expected. The market fell by {fell:.0f} %, which explains most of the gap. The order held.")
            if delay.get("share_registered_2025"):
                points.append(f"The register of {y} is still filling up (about {100 * delay['share_registered_2025']:.0f} % complete, an estimate), so the true hit rates are a little higher than counted here.")
            st.html("".join(f"<div class='sf-point'><b>›</b><div>{x}</div></div>" for x in points))
        # Below: installed per 100 buildings in the top 1, 5, 10 and 20 % of all buildings and of each building type, dashed the average of all
        # buildings; next to it the top of the list (model_top_of_list).
        left, right = st.columns([1.2, 1], gap="medium")
        with left:
            groups = ["All residential buildings", seg_a, seg_b]
            data = pd.DataFrame([{"list": f"Top {x['top_percent']} %", "buildings": x["group"], "per 100": x["per_100"], "installed": x["hits"], "contacted": x["contacted"]} for x in ft["cuts"]])
            base = alt.Chart(data).encode(x=alt.X("list:N", sort=[f"Top {k} %" for k in (1, 5, 10, 20)], title=None, axis=alt.Axis(labelAngle=0)), xOffset=alt.XOffset("buildings:N", sort=groups), y=alt.Y("per 100:Q", title=f"Installed in {y} per 100 buildings"),
                                          tooltip=["buildings:N", "list:N", alt.Tooltip("per 100:Q", format=".1f"), alt.Tooltip("installed:Q", format=",.0f"), alt.Tooltip("contacted:Q", format=",.0f", title="buildings in the list")])
            bars = base.mark_bar(cornerRadiusEnd=3).encode(color=alt.Color("buildings:N", sort=groups, scale=alt.Scale(domain=groups, range=YEAR_COLOURS[c.theme]), legend=alt.Legend(orient="top", title=None)))
            rule_ = alt.Chart(pd.DataFrame({"at": [ft["base_rate_per_100"]]})).mark_rule(color=GREY, strokeDash=[4, 3], strokeWidth=1.5).encode(y="at:Q")
            chart(bars + base.mark_text(dy=-7, fontSize=10).encode(text=alt.Text("per 100:Q", format=".1f")) + rule_, 260)
            st.html(f"<div class='sf-note'>Dashed: all buildings ({ft['base_rate_per_100']:.1f} in 100). The top 5 % of a building type are taken within that type.</div>")
        with right:
            if tl:
                model_top_of_list(tl, y)


def model_top_of_list(tl: dict, y: int) -> None:
    """Installers among the first 100 to 2'000 buildings of one list of the canton: model, logistic regression, rule of thumb and a random pick."""
    part = top_part()
    period = st.segmented_control("Period", [f"Final test {y}", "Validation, mean per year"], key=sticky("mo_top_period", f"Final test {y}"), label_visibility="collapsed") or f"Final test {y}"
    key_ = "test_2025" if period.startswith("Final") else "validation"
    # The chosen period, with or without new builds as set in the sidebar.
    rows, rnd = tl[key_][part], tl["random_2025" if key_ == "test_2025" else "random_validation"][part]
    names = [n for n in ("Model of the app", "Logistic regression", "Rule of thumb") if n in rows]
    # A cell: the number of installers and, in small type, its 95 % range.
    cell = lambda d: f"{fmt_count(d['value'])}<br><small>{fmt_count(d['low'], d['value'])}–{fmt_count(d['high'], d['value'])}</small>"  # noqa: E731
    st.html("<table class='sf-table'><tr><th>Installers among the first …</th>" + "".join(f"<th>{fmt_int(n)}</th>" for n in tl["contacts"]) + "</tr>" +
            "".join(f"<tr><td>{n}</td>" + "".join(f"<td>{cell(rows[n][str(k)])}</td>" for k in tl["contacts"]) + "</tr>" for n in names) +
            "<tr><td>Random pick</td>" + "".join(f"<td>{fmt_count(rnd[str(k)])}</td>" for k in tl["contacts"]) + "</tr></table>")
    st.html(f"<div class='sf-note' style='margin-top:6px'>One list of the whole canton with both building types together, {'new builds included' if CTX.include_new else 'new builds left out'} as set in the sidebar. The lead list ranks within each building type, so its first 100 are not the same buildings. Small: 95 % range. "
            + top_sentence(tl, key_) + "</div>")


def model_benchmarks(ev: dict) -> None:
    """The model of the app against simpler rules and models, with paired 95 % ranges."""
    order, desc = ev["order"], ev["descriptions"]
    v_, t_, y, vy = ev["validation"]["models"], ev["test_2025"]["models"], ev["test_2025"]["outcome_year"], ev["validation"]["years"]
    with st.container(border=True):
        section("Against simpler rules and models", f"lift in the top 5 % against a random pick · 95 % ranges from {fmt_int(ev['draws'])} draws of the {ev['areas_drawn']} areas")
        st.html(f"<table class='sf-table'><tr><th></th><th>One list of all buildings, validation {vy[0]} to {vy[-1]}</th><th>The same, final test {y}</th><th>Model of the app ahead by</th>"
                f"<th>Mean within both building types, {y}</th><th>Model of the app ahead by</th><th>AUC {y}</th></tr>" +
                "".join(f"<tr><td><b>{n}</b><br><small>{desc[n]}</small></td><td>{with_range(v_[n]['lift_top5_all'])}</td><td>{with_range(t_[n]['lift_top5_all'])}</td><td>{ahead_by(t_[n]['lift_top5_all'].get('v22_minus'))}</td>"
                        f"<td>{with_range(t_[n]['h'])}</td><td>{ahead_by(t_[n]['h'].get('v22_minus'))}</td><td>{t_[n]['auc']:.2f}</td></tr>" for n in order) + "</table>")
        # The figures the note below talks about.
        app_, lr, two, tree, rule = (t_[n] for n in (order[0], "Logistic regression", "Two-feature rule", "Decision tree", "Rule of thumb"))
        d_all, d_h = lr["lift_top5_all"]["v22_minus"], lr["h"]["v22_minus"]
        # single_feature_validation: per validation year, the name of the strongest single feature; the note groups the years by part of the name.
        single = ev.get("single_feature_validation") or {}
        st.html("<div class='sf-note' style='margin-top:8px'>"
                f"The logistic regression comes closest. In one list of all buildings the model of the app is ahead by {d_all[0]:.2f} ({d_all[1]:.2f} to {d_all[2]:.2f}); within the building types the difference is {d_h[0]:+.2f} ({d_h[1]:+.2f} to {d_h[2]:+.2f})"
                + (", which cannot be told apart" if d_h[1] <= 0 <= d_h[2] else "") + ". The advantage lies in the one list of all buildings, not within the types. "
                f"Two facts already go a long way: the two-feature rule reaches {two['lift_top5_all']['value']:.2f}×, the decision tree of the course {tree['lift_top5_all']['value']:.2f}×. The rule of thumb of the proposal is the weakest ({rule['lift_top5_all']['value']:.2f}×). "
                + (f"The strongest single feature was the share of buildings with PV in the hectare in {' and '.join(k for k, v in sorted(single.items()) if 'anteil' in v)}, the zone of the building in {' and '.join([k for k, v in sorted(single.items()) if 'zone' in v] + [str(y)])}. " if single else "")
                + "Ranges: whole areas are drawn with replacement, because installations cluster in space; drawing single buildings would make them too narrow. "
                f"The two-feature rule was picked after looking at the data, which flatters it; the strength of the logistic regression (C = {ev.get('logistic_c', 1):g}) was chosen by grid search over the validation years.</div>")


def model_areas(am: dict, ar: dict | None) -> None:
    """How the number per area is made: eight ways compared, and the range per area by size."""
    # Validation years from the evaluation block, else 2022 to 2024.
    vy = (CTX.meta.get("evaluation") or {}).get("validation", {}).get("years", [2022, 2023, 2024])
    order = list(am["validation"])
    with st.container(border=True):
        section("Areas: how the number per area is made", "share of the first installations that fell in other areas than forecast · lower is better")
        left, right = st.columns([1.4, 1], gap="medium")
        with left:
            pct = lambda d: f"{100 * d['misplaced']:.1f} % <small>({100 * d['low']:.1f} to {100 * d['high']:.1f})</small>"  # noqa: E731
            st.html(f"<table class='sf-table'><tr><th>Way to forecast</th><th>Misplaced, validation {vy[0]} to {vy[-1]}</th><th>Misplaced, {CTX.meta['evaluation']['test_2025']['outcome_year'] if CTX.meta.get('evaluation') else 2025}</th><th>Top fifth of the areas, lift {CTX.meta['evaluation']['test_2025']['outcome_year'] if CTX.meta.get('evaluation') else 2025}</th></tr>" +
                    "".join(f"<tr><td>{'<b>' + n + '</b> · used in the app' if i == 0 else n}</td><td>{pct(am['validation'][n])}</td><td>{pct(am['test_2025'][n])}</td><td>{am['test_2025'][n]['lift_top_fifth']:.2f}×</td></tr>" for i, n in enumerate(order)) + "</table>")
        with right:
            if ar:
                # The data file names the size classes in German; this maps them to English for the check of 2025.
                label = {"unter 300": "under 300", "300 bis 999": "300 to 999", "1'000 bis 2'999": "1'000 to 2'999", "ab 3'000": "3'000 and more"}
                rows_ = "".join(f"<tr><td>{(fmt_int(b['from']) + ' to ' + fmt_int(b['to'])) if b['to'] else fmt_int(b['from']) + ' and more'}</td><td>{b['low']:.2f} to {b['high']:.2f} times</td><td>{100 * b['inside']:.0f} %</td></tr>" for b in ar["classes"])
                st.html(f"<table class='sf-table'><tr><th>Buildings in the area</th><th>Range around the expected number</th><th>Inside, {ar['years'][0] + 1} to {ar['years'][-1] + 1}</th></tr>{rows_}"
                        f"<tr><td>under {fmt_int(ar['too_small_below'])}</td><td colspan='2'>no number: {100 * ar['under_300']['share_without_installation']:.0f} % of them had no installation at all in a year</td></tr></table>")
                chk = " · ".join(f"{label.get(x['class'], x['class'])}: {x['ratio']:.2f}" for x in ar.get("check_2025", []))
                st.html(f"<div class='sf-note' style='margin-top:6px'>The range is the 10th to 90th percentile of installed ÷ expected in areas of this size, measured in {ar['years'][0] + 1} to {ar['years'][-1] + 1}; "
                        f"the app widens it by the spread of the market level. In 2025, installed ÷ expected by size: {chk}.</div>")
        # The note: whether the app's way was clearly ahead of the simple figures in the validation years (lower end of the difference above
        # 0 for each), and how many other ways came within the uncertainty in 2025.
        m_ = am["test_2025"][order[0]]
        simple = [n for n in ("Share of buildings with PV", "Rate of the year before", "Rate of the last three years") if n in am["validation"]]
        clearly = bool(simple) and all((am["validation"][n].get("minus_model") or [0, 0, 0])[1] > 0 for n in simple)
        close = [n for n in order[1:] if (am["test_2025"][n].get("minus_model") or [0, 0, 1])[1] <= 0]
        st.html(f"<div class='sf-note' style='margin-top:8px'>The app shares the expected number of the canton out to the areas by the sum of the model's probabilities (first row). In the validation years it misplaced the fewest installations"
                + (", clearly fewer than simple figures such as the share of buildings with PV or last year's rate" if clearly else "") + ". "
                f"In 2025 it was again lowest ({100 * m_['misplaced']:.1f} %), but {len(close)} of the {len(order) - 1} other ways came within the uncertainty. "
                "For ranking whole areas, simple figures do almost as well; the model is built to order buildings.</div>")


def model_payoff() -> None:
    """The course's 'expected value of models': profit by length of the list, with example figures the user replaces with their own (not measured; open point OP-97 of the project)."""
    c = CTX
    # The ranked buildings of the territory, best first (the order of CTX.pool).
    pool = c.pool[c.pool["pct"].notna()] if "pct" in c.pool.columns else c.pool
    with st.container(border=True):
        section("Does a contact pay?", f"expected value of the list, as in the course · {c.territory_name}, best-ranked first")
        if len(pool) < 10:
            st.html("<div class='sf-note'>Too few ranked buildings in this territory.</div>")
            return
        a, b, d_ = st.columns(3)
        value = a.number_input("Contribution per installation won (CHF)", min_value=0, step=250, key=sticky("mo_ev_value", 3000), help="Example value, not measured: what one installation earns you after its own costs. Set your own.")
        won = b.number_input("Share of likely installers you win (%)", min_value=0, max_value=100, step=5, key=sticky("mo_ev_won", 20), help="Example value, not measured: of the owners who install, how many buy from you.")
        cost = d_.number_input("Cost per contact (CHF)", min_value=0.0, step=1.0, key=sticky("mo_ev_cost", 15.0), help="Example value, not measured: letter, call or visit.")
        # Expected profit of each contact = hit rate × share won × contribution − cost, summed down the list.
        # e.g. rate 0.05, 20 % won, CHF 3'000 -> CHF 30 expected contribution, minus CHF 15 -> CHF 15.
        gain = np.nan_to_num(pool["rate"].to_numpy(dtype="float64")) * float(value) * float(won) / 100 - float(cost)
        profit = np.cumsum(gain)
        n = len(pool)
        # A random pick: every contact has the average hit rate.
        flat = float(np.nanmean(pool["rate"].to_numpy(dtype="float64"))) * float(value) * float(won) / 100 - float(cost)
        # The list length with the highest cumulative profit (0 if no length makes a profit); the chart shows the curve around it.
        best = int(np.argmax(profit)) + 1 if profit.max() > 0 else 0
        upto = int(min(n, max(int(2.5 * best), 2000)))   # the part of the curve around the best length, not the whole territory
        idx = np.unique(np.linspace(1, upto, 200).astype(int))
        data = pd.concat([pd.DataFrame({"contacts": idx, "profit": profit[idx - 1], "pick": "Best-ranked first"}), pd.DataFrame({"contacts": idx, "profit": idx * flat, "pick": "Random pick"})])
        lines = alt.Chart(data).mark_line(strokeWidth=2).encode(x=alt.X("contacts:Q", title="Contacts"), y=alt.Y("profit:Q", title="Expected profit (CHF)"),
                                                                 strokeDash=alt.StrokeDash("pick:N", legend=None, scale=alt.Scale(domain=["Best-ranked first", "Random pick"], range=[[1, 0], [4, 3]])),
                                                                 color=alt.Color("pick:N", scale=alt.Scale(domain=["Best-ranked first", "Random pick"], range=[ACCENT[c.theme], GREY]), legend=alt.Legend(orient="top", title=None)),
                                                                 tooltip=["pick:N", alt.Tooltip("contacts:Q", format=",.0f"), alt.Tooltip("profit:Q", format=",.0f")])
        zero = alt.Chart(pd.DataFrame({"at": [0.0]})).mark_rule(color=GREY, strokeWidth=1).encode(y="at:Q")
        layers = lines + zero
        if best:
            layers += alt.Chart(pd.DataFrame({"contacts": [best], "profit": [float(profit[best - 1])], "label": ["most profit"]})).mark_point(size=120, filled=True, color=SUN, stroke=TOKENS[c.theme]["card"], strokeWidth=2).encode(x="contacts:Q", y="profit:Q", tooltip=["label:N"])
        chart(layers, 260)
        # A contact pays when its hit rate exceeds cost ÷ (share won × contribution); e.g. 15 ÷ (0.2 × 3'000) = 2.5 in 100.
        threshold = 100 * float(cost) / max(1e-9, float(value) * float(won) / 100)
        if best:
            text = (f"With these figures a contact pays when its hit rate is above {threshold:.1f} in 100. The expected profit is highest after the best-ranked {fmt_int(best)} buildings: "
                    f"CHF {fmt_int(profit[best - 1])}; a random pick of the same size would " + (f"make CHF {fmt_int(best * flat)}." if best * flat >= 0 else f"lose CHF {fmt_int(-best * flat)}."))
        else:
            text = "With these figures no contact pays: the expected contribution of even the best-ranked building does not exceed the cost of a contact."
        st.html(f"<div class='sf-note' style='margin-top:6px'>{text} Expected profit = hit rate × share won × contribution − cost, summed down the list. "
                "The three figures are examples to replace with your own, not measured; the hit rates are those of the expected numbers, which assume the next year is like the last. "
                "The model does not say whether a contact changes an owner's mind.</div>")


def model_looks(looks: dict) -> None:
    """How often configurations were compared on the same years, and how often the locked year was opened."""
    with st.container(border=True):
        section("How often we looked", "the more configurations are compared on the same years, the more the best one is flattered by chance")
        uses = looks.get("uses_of_2025") or []
        facts([("Compared in versions 1 to 3", fmt_int(looks["versions_1_to_3_configurations"]), "configurations on the same three validation years"),
               ("Compared in version 4", fmt_int(looks["version_4_configurations"]), f"configurations in {fmt_int(looks['version_4_runs'])} runs, plan frozen before the first"),
               ("The locked year opened", str(len(uses)), " · ".join(fmt_date(u["date"]) for u in uses))])
        by = looks.get("version_4_by_round") or {}
        st.html("<div class='sf-note' style='margin-top:6px'>Version 4 by round: " + ", ".join(f"{'areas' if k == 'M' else 'round ' + k}: {v}" for k, v in by.items()) + ". "
                "That is why the figure to quote is the final test on a year that stayed locked, not the best validation result. "
                + " ".join(f"On {fmt_date(u['date'])}: {u['what']}." for u in uses) + " The model of the app was not changed after either.</div>")


def page_model() -> None:
    """Page "Model & data" in three sections: "How good is it", "How to read it" and "Data and limits"."""
    c, m = CTX, CTX.meta
    head("Model & data", "How well the ranking finds future installers, how to read it, and where the data come from.")
    tab = st.segmented_control("Section", ["How good is it", "How to read it", "Data and limits"], key=sticky("mo_tab", "How good is it"), required=True, label_visibility="collapsed")
    seg_a, seg_b = m["segments"]
    years = sorted(m["lift_by_segment"])
    mean = lambda d: float(np.mean(list(d.values())))  # noqa: E731
    # Section "How good is it": key figures, final test, benchmarks, gain curves, lift by type, hit rates over three years, hits and misses,
    # expected value, the level of the expected numbers, areas, and how often configurations were compared.
    if tab == "How good is it":
        # Lifts and gain curves with or without new builds, as set in the sidebar.
        part = "" if c.include_new else "_established"
        lifts, curves = m["lift_by_segment" + part], m["gain_curves" + part]
        scope = "all buildings" if c.include_new else "new builds left out"
        ft, ev = m["final_test"], m["evaluation"]
        t_, v_ = ev["test_2025"]["models"], ev["validation"]["models"]
        me, old, val, rule = t_[ev["order"][0]]["lift_top5_all"], t_[ev["order"][0]]["lift_top5_all_one_year_old"], v_[ev["order"][0]]["lift_top5_all"], t_["Rule of thumb"]["lift_top5_all"]["value"]
        vy = ev["validation"]["years"]
        # Four key figures: the final test, against the rule of thumb of the proposal, the model one year old, and the validation years.
        kpis([(f"Final test {ft['outcome_year']}", f"{me['value']:.1f}×", f"top 5 % of one list of all buildings against a random pick · range {me['low']:.1f} to {me['high']:.1f} · data locked until the model was fixed", "model"),
              ("Against the rule of thumb", f"{me['value'] / rule:.1f}×", f"the rule of the proposal reaches {rule:.2f}× a random pick in its top 5 %", "model"),
              ("The same, model one year old", f"{old['value']:.1f}×", f"range {old['low']:.1f} to {old['high']:.1f} · the age the list has in use", "model"),
              (f"Validation {vy[0]} to {vy[-1]}", f"{val['value']:.1f}×", f"range {val['low']:.1f} to {val['high']:.1f} · used to choose the model", "model")])
        model_final_test(ft)
        model_benchmarks(ev)
        # Gain curve: the share of future installers among the best-ranked x %, one line per validation year; the diagonal is a random pick.
        # Next to it: the lift in the top 5 % per building type and year.
        left, right = st.columns(2, gap="medium")
        with left, st.container(border=True):
            section("Share of future installers found", "validation years" if ft else "")
            which = st.segmented_control("Buildings", list(curves), default=list(curves)[0], key="p_seg", label_visibility="collapsed") or list(curves)[0]
            data = pd.concat([pd.DataFrame({"contacted": np.arange(1, 101), "found": 100 * np.array(v), "year": y}) for y, v in curves[which].items()])
            lines = alt.Chart(data).mark_line(strokeWidth=2).encode(x=alt.X("contacted:Q", title="Best-ranked buildings contacted (%)"), y=alt.Y("found:Q", title="Future installers among them (%)"),
                                                                   color=alt.Color("year:N", scale=alt.Scale(domain=years, range=YEAR_COLOURS[c.theme]), legend=alt.Legend(orient="top", title="Outcome year")), tooltip=["year:N", "contacted:Q", alt.Tooltip("found:Q", format=".1f")])
            diagonal = alt.Chart(pd.DataFrame({"contacted": [0, 100], "found": [0, 100]})).mark_line(color=GREY, strokeDash=[4, 3], strokeWidth=1.5).encode(x="contacted:Q", y="found:Q")
            chart(diagonal + lines, 300)
            st.html(f"<div class='sf-note'>Dashed: a random pick. Shown: {scope}.</div>")
        with right, st.container(border=True):
            section("Lift by building type and year", "top 5 % against a random pick" + (" · validation years" if ft else ""))
            counts = m.get("test_years_by_segment", {})
            data = pd.DataFrame([{"year": y, "type": s, "lift": lifts[y][s], "installations": counts.get(y, {}).get(s, {}).get("installed")} for y in years for s in (seg_a, seg_b)])
            base = alt.Chart(data).encode(x=alt.X("year:N", title="Outcome year", axis=alt.Axis(labelAngle=0)), xOffset=alt.XOffset("type:N", sort=[seg_a, seg_b]), y=alt.Y("lift:Q", title="Lift"),
                                          tooltip=["type:N", "year:N", alt.Tooltip("lift:Q", format=".2f"), alt.Tooltip("installations:Q", format=",.0f", title="First installations")])
            bars = base.mark_bar(cornerRadiusEnd=3).encode(color=alt.Color("type:N", sort=[seg_a, seg_b], scale=alt.Scale(domain=[seg_a, seg_b], range=[ACCENT[c.theme], GREY]), legend=alt.Legend(orient="top", title=None)))
            chart(bars + base.mark_text(dy=-7, fontSize=11).encode(text=alt.Text("lift:Q", format=".1f")), 300)
            if counts:
                st.html("<div class='sf-note'>First installations behind each bar: " + "; ".join(f"{y}: {fmt_int(counts[y][seg_a]['installed'])} and {fmt_int(counts[y][seg_b]['installed'])}" for y in years) +
                        f" ({seg_a}, {seg_b}). The lift of larger buildings rests on few installations in the early years.</div>")
        # Hit rates of the classes within one, two and three years of a ranking, and hits and misses of the top 5 % per year.
        perf, level = m.get("performance"), m.get("level_actual_to_expected")
        if perf:
            left, right = st.columns(2, gap="medium")
            with left, st.container(border=True):
                section("How often a top lead installs", "first installations per 100 buildings")
                ref = min(x["reference_year"] for x in perf["over_years"])   # the only ranking with three known years
                horizons = {"1": "within 1 year", "2": "within 2 years", "3": "within 3 years"}
                names = {"Top 1%": "Top 1 %", "Top 5%": "Top 5 %", "Top 10%": "Top 10 %", "Top 20%": "Top 20 %", "All": "All buildings"}
                data = pd.DataFrame([{"lead strength": names[x["class"]], "horizon": horizons[n_], "per 100": v_} for x in perf["over_years"] if x["reference_year"] == ref for n_, v_ in x["per_100"].items()])
                base = alt.Chart(data).encode(x=alt.X("lead strength:N", sort=list(names.values()), title=None, axis=alt.Axis(labelAngle=0)), xOffset=alt.XOffset("horizon:N", sort=list(horizons.values())), y=alt.Y("per 100:Q", title="Per 100 buildings"),
                                              tooltip=["lead strength:N", "horizon:N", alt.Tooltip("per 100:Q", format=".1f")])
                bars = base.mark_bar(cornerRadiusEnd=3).encode(color=alt.Color("horizon:N", sort=list(horizons.values()), scale=alt.Scale(domain=list(horizons.values()), range=YEAR_COLOURS[c.theme]), legend=alt.Legend(orient="top", title=None)))
                chart(bars + base.mark_text(dy=-7, fontSize=10).encode(text=alt.Text("per 100:Q", format=".1f")), 300)
                st.html(f"<div class='sf-note'>Ranking of 31 Dec {ref}, the only one with three known years. A top lead rarely installs in the first year, but about twice as often as any building, year after year: the list is early, not wrong.</div>")
            with right, st.container(border=True):
                section("Hits and misses in the top 5 %", "the year after each ranking, whole canton")
                st.html("<table class='sf-table'><tr><th>Outcome year</th><th>Hits</th><th>False alarms</th><th>Missed</th><th>Precision</th><th>Recall</th></tr>" +
                        "".join(f"<tr><td>{x['outcome_year']}</td><td>{fmt_int(x['hits'])}</td><td>{fmt_int(x['false_alarms'])}</td><td>{fmt_int(x['missed'])}</td><td>{100 * x['precision']:.1f} %</td><td>{100 * x['recall']:.1f} %</td></tr>" for x in perf["top5"] + ([{**ft["top5"], "outcome_year": f"{ft['outcome_year']} · final test"}] if ft else [])) + "</table>")
                # The accuracy of the forecast "nobody installs" against that of the top-5-% cut shows why accuracy is not used as a measure.
                last = perf["top5"][-1]
                st.html("<div class='sf-note' style='margin-top:8px'>Here the top 5 % are taken within each building type, as the app ranks, without buildings demolished since. Hits: top-5-% buildings that installed. False alarms: top-5-% buildings that did not. Missed: installers outside the top 5 %. "
                        "Precision is the share of the top 5 % that installed; recall the share of all installers that were in it.<br><br>"
                        f"Accuracy is of no use here: only about {100 - 100 * last['accuracy_nobody']:.1f} in 100 buildings install in a year, so the forecast “nobody installs” is right for {100 * last['accuracy_nobody']:.1f} % of buildings, "
                        f"more than the top-5-% cut ({100 * last['accuracy']:.1f} %), and finds no lead at all.</div>")
        model_payoff()
        # Installed ÷ expected per year: the validation years, the final test, and (marked *) the app's own method in the final-test year.
        if level:
            with st.container(border=True):
                section("Where the expected numbers are off", "installed ÷ expected: 1.0 would be exact")
                l_, r_ = st.columns([1, 1.7], gap="medium")
                rule = alt.Chart(pd.DataFrame({"at": [1.0]})).mark_rule(color=GREY, strokeDash=[4, 3], strokeWidth=1.5)
                lc = m.get("level_check_2025") or {}
                if ft:
                    level = {**level, str(ft["outcome_year"]): ft["actual_to_expected"]["all"]}
                    if lc:
                        level[f"{lc['outcome_year']}*"] = lc["ratio"]
                with l_:
                    data = pd.DataFrame({"outcome year": list(level), "ratio": list(level.values())})
                    base = alt.Chart(data).encode(x=alt.X("outcome year:N", sort=None, title="Outcome year, whole canton", axis=alt.Axis(labelAngle=0)), y=alt.Y("ratio:Q", title=None, scale=alt.Scale(domain=[0, max(2.0, max(level.values()) * 1.15)])), tooltip=["outcome year:N", alt.Tooltip("ratio:Q", format=".2f")])
                    chart(base.mark_bar(color=ACCENT[c.theme], cornerRadiusEnd=4, size=30) + base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text("ratio:Q", format=".2f")) + rule.encode(y="at:Q"), 250)
                    if ft:
                        st.html(f"<div class='sf-note'>Model probabilities scaled to the level of the year before, the method of the validation and of the final test {ft['outcome_year']}."
                                + (f" {lc['outcome_year']}*: the app's own method, the hit rate of each class in {lc['rates_year']}." if lc else "") + "</div>")
                with r_:
                    # How the level of the expected numbers was set: the plain rates of one year (factor 1, decision E-042) or a factor from a recent
                    # window; how the method worked last time; and what the reporting delay says about the coming months.
                    if m.get("level"):
                        lv, ec, delay = m["level"], m.get("expected_canton") or {}, m.get("reporting_delay") or {}
                        year_ = m["rates_expected_year"]
                        points = [f"Today's expected numbers use the hit rate each lead-strength class showed in {year_}" +
                                  (f", multiplied by {lv['factor']:.2f}. That is the level of {fmt_date(lv['window'][0])} to {fmt_date(lv['window'][1])}: the last twelve months to which the register added less than {100 * (1 - lv['threshold']):.0f} % within eight weeks. "
                                   "Taking the last twelve fully reported months was fixed before the final test; where to draw that line was not, and the factor depends on it"
                                   + (f" ({min(x['factor'] for x in lv['alternatives']):.2f} to {max(x['factor'] for x in lv['alternatives']):.2f})." if lv.get("alternatives") else ".") if lv["factor"] != 1 else f", by building type; {year_} is the latest complete calendar year.")]
                        if lc:
                            spread = {s_: [x["ratio"] for x in lc["by_class"] if x["segment"] == s_] for s_ in (seg_a, seg_b)}
                            points.append(f"How well this worked last time: in {lc['outcome_year']} the same method, with the rates of {lc['rates_year']}, expected {fmt_int(lc['expected'])} first installations, and {fmt_int(lc['installed'])} came: "
                                          f"{lc['ratio']:.2f} for each one expected. The ratio was similar in almost every class (" + ", ".join(f"{s_} {min(v_):.2f} to {max(v_):.2f}" for s_, v_ in spread.items() if v_) +
                                          "): the classes stayed apart, the whole market fell.")
                        # With factor 1: say that this departs from the plan fixed before the final test, and which thresholds would have given which factor.
                        if lv["factor"] == 1 and lv.get("decision") and lv.get("alternatives"):
                            readings = sorted(lv["alternatives"], key=lambda x: x["threshold"])
                            strict, rest, same = readings[-1], readings[:-1], next((x for x in readings if x["factor"] == 1), None)
                            start, decided = dt.date.fromisoformat(strict["window"][0]), dt.date.fromisoformat(lv["decided"])
                            points.append("This departs from the plan. Before the final test we had fixed the level as the last twelve fully reported months. Which months count as fully reported was to follow from comparing two snapshots of the register, "
                                          f"but no threshold was set. We first set {100 * strict['threshold']:.0f} %, before the delay was measured; it gives {strict['factor']:.2f} times the level of {year_}, because that window starts in {start:%B %Y} "
                                          f"and reaches back into {year_ - 1}, a stronger year. "
                                          + (f"Thresholds of {100 * rest[0]['threshold']:.0f} to {100 * rest[-1]['threshold']:.0f} % give {min(x['factor'] for x in rest):.2f} to {max(x['factor'] for x in rest):.2f}. " if rest else "")
                                          + f"On {decided.day} {decided:%B %Y}, knowing these figures, we chose the plain year {year_}" + (f"; it equals the {100 * same['threshold']:.0f} % reading and is the lowest of these." if same else "."))
                        # The canton's expected number, and what it would be with the rates of the other years of the range.
                        if ec and lv["factor"] == 1:
                            other_ = [(y_, ec[f"at_rates_{y_}"]) for y_ in sorted(ec.get("range_years") or [year_ - 1], reverse=True) if y_ != year_ and f"at_rates_{y_}" in ec]
                            points.append(f"For the whole canton this gives {fmt_int(ec['central'])} first installations in twelve months ({fmt_int(ec['without_new_builds'])} without new builds, which the app leaves out by default). "
                                          + (f"With the rates of {other_[0][0]} it would be {fmt_int(other_[0][1])}" + "".join(f", with those of {y_} {fmt_int(v_)}" for y_, v_ in other_[1:]) + ". " if other_ else "")
                                          + f"The range the app shows spans the rates of these {({2: 'two', 3: 'three', 4: 'four'}).get(len(other_) + 1, len(other_) + 1)} years plus random scatter, so it extends almost only upwards.")
                        elif ec:
                            points.append(f"For the whole canton this gives about {fmt_int(ec['central'])} first installations in twelve months ({fmt_int(ec['without_new_builds'])} without new builds, which the app leaves out by default). With the plain rates of {year_} it would be {fmt_int(ec['at_rates_2025'])}, with those of {year_ - 1} {fmt_int(ec['at_rates_2024'])}; the range the app shows spans these.")
                        # The reporting delay: recent months, corrected for late entries, against a year earlier; net_level estimates where the next twelve
                        # months may land.
                        trend = delay.get("trend")
                        if trend:
                            net = delay.get("net_level") or {}
                            text = (f"Later months are still being reported. Corrected for that delay, {dt.date.fromisoformat(trend['months'][0] + '-01'):%B} to {dt.date.fromisoformat(trend['months'][1] + '-01'):%B %Y} lie about "
                                    f"{abs(100 * trend['change']):.0f} % {'below' if trend['change'] < 0 else 'above'} the same months a year earlier (a rough estimate). ")
                            if lv["factor"] != 1 or not delay.get("share_registered_2025"):
                                text += "Read the expected numbers as an upper estimate."
                            else:
                                text += f"The year {year_} itself is about {100 * delay['share_registered_2025']:.0f} % reported, which works the other way; this, too, is an estimate from the two snapshots of the register. "
                                if net and ec and net["factor"] < 1:
                                    below = net["canton"] < ec["central"] - 1.645 * ec["central"] ** 0.5   # under the lower end of the range of the canton (random scatter only)
                                    text += (f"Taken together, and if these {({2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six'}).get(net['months'], net['months'])} months are a guide, the coming twelve months come out about {100 * (1 - net['factor']):.0f} % below the expected numbers: "
                                             f"{fmt_int(net['canton'])} instead of {fmt_int(ec['central'])} for the canton" + (", which is below the range the app shows." if below else "."))
                                else:
                                    text += "Taken together the expected numbers are still more likely too high than too low."
                            points.append(text)
                        st.html("".join(f"<div class='sf-point'><b>›</b><div>{x}</div></div>" for x in points))
                st.html("<div class='sf-note'>The market nearly doubled from 2022 to 2023, stood still in 2024 and fell in 2025: last year's level says little about the next, which is why expected numbers carry a range. "
                        "The order of the list comes from the model, the expected number from the hit rate of each lead-strength class; for groups picked by heating or building period it can be off by a third or more.</div>")
        # How the number per area is made, and how often configurations were compared.
        if m.get("area_model"):
            model_areas(m["area_model"], m.get("area_ranges"))
        if m.get("looks"):
            model_looks(m["looks"])
    # Section "How to read it": what the model predicts, lead strength, expected numbers and ranges, signals next to the ranking, what it
    # cannot tell, and what is left out on purpose.
    elif tab == "How to read it":
        left, right = st.columns(2, gap="medium")
        with left:
            with st.container(border=True):
                section("What it predicts")
                st.write(f"For each residential building without solar panels: how likely is a first installation within the next 12 months? The model ({m['model_text']}, {m['model_features']} features) learns from earlier years only and is tested on the following year."
                         + (f" The ranking shown here uses the same recipe, fitted once more on {m['learned_on']} after the final test; its quality is taken from that test." if m.get("final_test") else ""))
                section("Lead strength")
                st.write("Buildings are ranked among buildings of the same type (1–2 dwellings; 3 and more), because the two groups behave differently. Top 5 % means the best twentieth, and includes the Top 1 %. "
                         "You choose what it refers to: your territory, so that a city has strong leads too, or the canton. Expected numbers always use the class in the canton, because hit rates are measured for it.")
                section("Expected numbers and ranges")
                ar_ = m["area_ranges"]   # ranges per area, measured on the validation years (written by notebook 03)
                level_ = float((m.get("level") or {}).get("factor", 1.0))
                st.write(f"The hit rate each class showed in {m['rates_expected_year']}" + (f", multiplied by {level_:.2f} (the market level of {fmt_date(m['level']['window'][0])} to {fmt_date(m['level']['window'][1])})" if level_ != 1 else "") + f", summed over the selection. The range spans the selection's totals with the rates of {', '.join(str(y_) for y_ in m['rates_range_years'][:-1])} and {m['rates_range_years'][-1]} plus random scatter. "
                         + f"For a single area it comes from how far areas of the same size were off in {ar_['years'][0] + 1} to {ar_['years'][-1] + 1}: about {round(10 * min(b_['inside'] for b_ in ar_['classes']))} in 10 lay within it. "
                         f"Areas under {fmt_int(ar_['too_small_below'])} buildings get no number: {100 * ar_['under_300']['share_without_installation']:.0f} % of them had no installation at all in a year, and their scatter says nothing about the next.")
                st.write("Whole areas are counted a second way: the canton's number is shared out by the sum of the model's probabilities for the buildings of each area (area model A). "
                         "It was chosen and tested for whole areas (see How good is it), so the Areas page and the map, when one area is chosen, use it. Lists, the map of a whole territory, audiences and campaigns "
                         "add up the class rates, because they count chosen buildings. For the canton both give the same number; for one area or a city they can differ, and the Areas page then shows both. "
                         "We keep both on purpose: each is used where it was tested. The sum of the class rates per area was not part of the comparison of area models, and the spans per area are measured for area model A.")
            # Signals next to the ranking (not inputs of the model), each with its count in the territory and what was observed.
            with st.container(border=True):
                section("Signals next to the ranking", "facts from the register, not part of the model")
                pool = c.pool
                lines = []
                ql, rule_ = (m.get("final_test") or {}).get("qualified_leads"), m.get("hp_recent_rule") or {}
                if pool["hp_recent"].any():
                    lines.append(f"<b>Heating replaced recently</b> ({fmt_int(pool['hp_recent'].sum())} buildings): heat pump entered in the register since {rule_.get('entry_years', [c.ref_year - 1])[0]}, building older than {rule_.get('older_than_years', 25)} years."
                                 + (f" In the final test the signal meant an entry in the two years before the ranking ({fmt_int(ql['signal_buildings'])} buildings in the canton): {ql['signal_per_100']:.1f} in 100 of them installed PV, against {m['final_test']['base_rate_per_100']:.1f} in 100 of all; "
                                    f"among those also in the top 20 % of the model, {ql['per_100']:.1f} in 100 ({fmt_int(ql['buildings'])} buildings, so a small group). "
                                    f"Today the canton counts {fmt_int(int((c.df['hp_recent'] & (c.df['stage'] == 'no_pv')).sum()))} buildings with the signal, more than then; whether that is the market or the upkeep of the register is not checked, and the entry date is sometimes set after the fact." if ql else ""))
                if pool["covered"].any():
                    lines.append(f"<b>Probably covered</b> ({fmt_int(pool['covered'].sum())} buildings): larger buildings whose building complex already has PV. In the years 2022 to 2024 they hardly ever added their own. They are listed last.")
                # The text for PV on the parcel uses an immediately called lambda: q_ maps (segment, PV on parcel) to the row that pools the
                # validation years, and the figures appear only if all four rows exist.
                if pool["pv_on_parcel"].any():
                    lines.append(f"<b>PV on the parcel</b> ({fmt_int(pool['pv_on_parcel'].sum())} buildings): another building on the same parcel already has PV, perhaps a barn or a garage of the same owner. "
                                 + (lambda q_: f"In the validation years 2022 to 2024 such buildings installed {q_[(seg_a, True)]['per_100']:.1f} in 100 a year among {seg_a.lower()} (other buildings of this type: {q_[(seg_a, False)]['per_100']:.1f}) "
                                    f"and {q_[(seg_b, True)]['per_100']:.1f} in 100 among {seg_b.lower()} (others: {q_[(seg_b, False)]['per_100']:.1f}). " if len(q_) == 4 else "")(
                                     {(x["segment"], x["pv_on_parcel"]): x for x in (m.get("parcel") or {}).get("validation", []) if x["reference_year"] == "zusammen"})
                                 +
                                 "Parcels come from the official survey. Like the buildings probably covered, they are listed last while “PV next to it: list last” is on.")
                lines.append(f"<b>New builds</b> ({fmt_int(c.extras['new_builds'])} in the canton): built in the last {m.get('new_build_years', NEW_BUILD_YEARS)} years. The model ranks them very high, but roof data are often still missing; they are left out unless you include them in the sidebar.")
                st.html("".join(f"<div class='sf-point'><b>›</b><div>{x}</div></div>" for x in lines))
        # What the model cannot tell, and what was left out on purpose.
        with right, st.container(border=True):
            section("What it cannot tell you")
            st.html("".join(f"<div class='sf-point'><b>›</b><div>{p}</div></div>" for p in [
                "It finds owners who are likely to install. It does not measure whether contacting them changes anything.",
                *(["The reasons at a building say what the model weighs, compared with randomly drawn buildings. They are not causes, and themes that go together share their weight."] if m.get("has_reasons") else []),
                ("It is built to rank buildings. For whole areas the sum of its probabilities misplaced the fewest installations of eight ways tested, but in "
                 f"{m['evaluation']['test_2025']['outcome_year']} simple figures such as the share of solar roofs came within the uncertainty." if m.get("area_model") and m.get("evaluation") else
                 "It ranks buildings, not areas: for whole areas the plain share of solar roofs ranks about as well."),
                "The order is reliable, the level is not: the market grew by 80 % in 2023 and by 5 % in 2024" + (f", and fell by {100 * (1 - m['final_test']['installed_without_demolished'] / m['test_years'][str(m['final_test']['outcome_year'] - 1)]['installed']):.0f} % in {m['final_test']['outcome_year']}" if m.get("final_test") else "") + ". Expected numbers therefore carry a range.",
                "A model loses accuracy as it ages. In use it is up to a year old; this page shows that figure next to the one of a fresh model.",
                *([f"The hit rates behind the expected numbers were measured for the calendar year right after a ranking. This ranking dates from 31 Dec {c.ref_year}; used later, and without the buildings that have registered PV since, "
                   "its hit rates per class are not measured."]),
                "It favours neighbourhoods where solar panels already exist. Use 'New ground only' to look elsewhere.",
                "Two of its inputs, the age mix of the neighbourhood, also reflect how densely it is populated; the source rounds small counts.",
                "Expected numbers are right for lists by lead strength. For groups chosen by heating or building period they can be off by a third or more: the model does not use the heating, and old buildings install less often than their class says.",
                "Lead strength within a small territory rests on a few dozen buildings. Across the larger municipalities the top 5 % installed about twice as often as the rest in the test year, but in single municipalities one year decides little.",
                "Facts on building, roof and heating show today's state. Roof potential is an upper limit; under a shared roof it counts only the part above the building.",
                "Owners are not in open data. Customers are what you enter yourself."]))
            section("What is left out on purpose")
            st.write("The heating fields of the building register as a model input (the app shows them as facts and as a signal), the share of foreign nationals in the neighbourhood, and information that is only known in hindsight, such as later demolition.")
    # Section "Data and limits": sources, versions, the market, where the user's entries live, and what the model assumes about timing.
    else:
        left, right = st.columns(2, gap="medium")
        with left, st.container(border=True):
            section("Data: open data only, Canton of Zurich")
            sources = [("Register of buildings and dwellings", "Federal Statistical Office", "Buildings, dwellings, heating, coordinates"), ("Population and building statistics per hectare", "Federal Statistical Office", "Neighbourhood"),
                       ("Register of electricity production plants", "Swiss Federal Office of Energy", "Existing PV, target"), ("Sonnendach", "Swiss Federal Office of Energy", "Roof area, suitability, yield"),
                       ("Zoning, heritage and townscape inventories", "Canton of Zurich", "Location, protection"), ("Official survey, grid areas", "Canton of Zurich", "Footprints, parcels, grid operator"),
                       ("Electricity tariffs", "ElCom", "Price per kWh"), ("Boundaries", "swisstopo", "Maps")]
            st.html("<table class='sf-table'><tr><th>Source</th><th>Publisher</th><th>Used for</th></tr>" + "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c_}</td></tr>" for a, b, c_ in sources) + "</table>")
            st.html("<div class='sf-note'>Tested and left out of the model: the Energiestadt label (Swiss Federal Office of Energy) and municipal indicators of the Statistical Office of the Canton of Zurich "
                    "(income, wealth, electric cars, vote on the Energy Act 2017). Without them the ranking was as good within the uncertainty of the three validation years, and the model is simpler. "
                    "Also tested and left out: party shares of the last National Council election by municipality (Federal Statistical Office), median income by city quarter (City of Zurich) and the change of the "
                    "electricity tariff by grid area. Four configurations with them ranked no better than the model of the app, one clearly worse. The app shows the tariff and the party shares as facts instead.</div>")
            # Versions: date of the ranking, date of the building facts, data file and app.
            facts([("Ranking as of", f"31 Dec {c.ref_year}", m.get("learned_on", "").replace("reference dates", "learned on")), ("Building facts as of", fmt_date(m["facts_as_of"]), f"{fmt_int(m.get('removed_demolished', 0))} demolished buildings removed"),
                   ("Data file", fmt_date(m["generated"][:10]), f"model {m['model']} · schema {m['schema']}"), ("App", APP_VERSION, "reads finished values; runs no model")])
        with right:
            with st.container(border=True):
                section("The market", "first installations per year in your territory")
                # First installations per year in the territory, the ten years up to the reference year; later ones are counted in a note, not drawn.
                with_pv = c.territory[c.territory["stage"] == "has_pv"]
                seen = with_pv["pv_first_year"].dropna().astype(int)
                data = seen[(seen >= c.ref_year - 9) & (seen <= c.ref_year)].value_counts().sort_index().rename_axis("year").reset_index(name="installations")
                base = alt.Chart(data).encode(x=alt.X("year:O", title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("installations:Q", title=None, axis=alt.Axis(labels=False, ticks=False, domain=False, grid=False)), tooltip=["year:O", "installations:Q"])
                chart(base.mark_bar(color=ACCENT[c.theme], cornerRadiusEnd=4, size=22) + base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text("installations:Q", format=",.0f")), 220)
                if int((seen > c.ref_year).sum()):
                    st.html(f"<div class='sf-note'>Not shown: {fmt_int(int((seen > c.ref_year).sum()))} first installations of {c.ref_year + 1} registered so far (register of {fmt_date(m['pv_register_as_of'])}); that year is incomplete. "
                            f"These buildings are listed as having PV.</div>")
            with st.container(border=True):
                section("Your entries")
                # Where the entries live: in the workspace file if one is named, else in the browser session only.
                where = workspace_path()
                st.write("Customers, deals, activities, campaigns, audiences and views are yours. " + (f"They are saved in the file “{where.name}” and never become part of the data file." if where else "They live in this browser session only and never reach the data file or other visitors; export the workspace in the sidebar to keep it."))
                st.write("Distances are straight lines. No map service and nothing else is loaded from the internet.")
            # Timing: when an installation counts, the delay from contract to operation, and the delay from operation to the register.
            with st.container(border=True):
                section("Timing: what the model assumes")
                points = ["A first installation counts in the year in which it went into operation, as the register of electricity production plants records it. The model predicts the 12 months after the reference date.",
                          "From contract to operation: this delay is in no open data set and is not measured here. An owner who has already signed still counts as a future installer, so some top leads are already taken."]
                delay = m.get("reporting_delay")
                # The measured reporting delay: shares registered after 4, 10 and 16 months, and the curve below.
                if delay:
                    share = {x["months"]: x["share"] for x in delay["curve"]}
                    points.append(f"From operation to the register: measured from two files of the register (dated {fmt_date(delay['snapshots'][0])} and {fmt_date(delay['snapshots'][1])}; months are counted up to the date of the file). About {100 * share[4]:.0f} % of a month's installations are registered after 4 months, "
                                  f"{100 * share[10]:.0f} % after 10 and {100 * share[16]:.0f} % after 16 (an estimate that assumes the pattern is stable). The year {c.ref_year} is about {100 * delay['share_registered_2025']:.0f} % complete; its true number of installations is somewhat higher than counted here.")
                    if m.get("installed_since_reference_date"):
                        points.append(f"Since the ranking of 31 Dec {c.ref_year}, {fmt_int(m['installed_since_reference_date'])} buildings on it have registered PV; they are listed as having PV. Others will have installed without being in the register yet.")
                points.append("Facts about the surroundings lag as they would in use: population and buildings per hectare by one year, tax data by four years.")
                st.html("".join(f"<div class='sf-point'><b>›</b><div>{x}</div></div>" for x in points))
                if delay:
                    data = pd.DataFrame([{"months": x["months"], "registered": 100 * x["share"]} for x in delay["curve"]])
                    base = alt.Chart(data).encode(x=alt.X("months:Q", title="Months from the month of commissioning to the date of the register file", scale=alt.Scale(domain=[1, 24])), y=alt.Y("registered:Q", title="In the register (%)", scale=alt.Scale(domain=[0, 100])),
                                                  tooltip=[alt.Tooltip("months:Q", title="months"), alt.Tooltip("registered:Q", format=".0f", title="in the register (%)")])
                    chart(base.mark_line(color=ACCENT[c.theme], strokeWidth=2) + base.mark_point(color=ACCENT[c.theme], filled=True, size=40), 200)


# ----------------------------------------------------------------------------------------------------- shell
# The shell runs from top to bottom on every interaction: page setup, data, theme, page registry, sidebar (territory, new builds,
# search, menu, workspace), the ranks for the chosen territory, and then the chosen page.
st.set_page_config(page_title="Solarfinder", page_icon=":material/solar_power:", layout="wide", initial_sidebar_state="expanded")
# The data file: stop with a clear message if it is missing or breaks the data contract.
path = data_path()
if not path.exists():
    # Only the file name is shown, not the server's folders.
    hint = "Check the path given with --data." if argument("--data") else "Put it into the folder 'data' next to app.py (notebook 03 writes it there)."
    st.error(f"Data file not found: {path.name}. {hint}")
    st.stop()
try:
    df, meta, extras = load(str(path), path.stat().st_mtime)
except ValueError as problem:   # a data file that breaks the data contract: say what is missing (error details are hidden in config.toml)
    st.error(f"The data file cannot be used. {problem}")
    st.stop()
# The search finds addresses only where a local data file has them; the public file is searched by building number.
SEARCH_HINT = "Address or building no." if "address" in df.columns else "Building no."
# The viewer's theme; the colours of maps and charts follow it.
theme = "dark" if getattr(getattr(st.context, "theme", None), "type", None) == "dark" else "light"
style(theme)
# CTX holds what every page needs in this run. The sidebar and the lines after it fill in territory, territory_name, include_new,
# has_territory, scope, ranks and pool.
CTX = SimpleNamespace(df=df, meta=meta, extras=extras, theme=theme, ref_year=int(meta["reference_date"][:4]), outcome_year=int(meta["outcome_year"]), territory=df, territory_name="Whole canton", include_new=False, has_territory=False,
                      scope="canton", ranks=None, pool=None)

STAGE_COLOURS, SIG = STAGE_PALETTE[theme], SIGNAL_PALETTE[theme]   # one colour concept, in the palette of the theme

# Every page of the app. Building and customer are reached from lists and searches, not from the menu.
PAGES = {"home": st.Page(page_home, title="Home", icon=":material/dashboard:", url_path="home", default=True),
         "mhome": st.Page(page_mhome, title="Home", icon=":material/space_dashboard:", url_path="marketing-home"),
         "leads": st.Page(page_leads, title="Leads", icon=":material/format_list_bulleted:", url_path="leads"),
         "map": st.Page(page_map, title="Map", icon=":material/map:", url_path="map"),
         "customers": st.Page(page_customers, title="Customers", icon=":material/group:", url_path="customers"),
         "pipeline": st.Page(page_pipeline, title="Pipeline", icon=":material/view_kanban:", url_path="pipeline"),
         "calendar": st.Page(page_calendar, title="Calendar", icon=":material/calendar_month:", url_path="calendar"),
         "areas": st.Page(page_areas, title="Areas", icon=":material/travel_explore:", url_path="areas"),
         "audiences": st.Page(page_audiences, title="Audiences", icon=":material/groups:", url_path="audiences"),
         "campaigns": st.Page(page_campaigns, title="Campaigns", icon=":material/campaign:", url_path="campaigns"),
         "model": st.Page(page_model, title="Model & data", icon=":material/monitoring:", url_path="model"),
         "building": st.Page(page_building, title="Building", icon=":material/home_work:", url_path="building"),
         "customer": st.Page(page_customer, title="Customer", icon=":material/person:", url_path="customer")}
# The menu in the sidebar: page keys under their headings.
NAV = [("Sales", ["home", "leads", "map", "customers", "pipeline", "calendar"]), ("Marketing", ["mhome", "areas", "audiences", "campaigns"]), ("Insights", ["model"])]
# Streamlit's own menu is hidden; the sidebar draws the menu of NAV instead.
current = st.navigation(list(PAGES.values()), position="hidden")
# A page asked to switch (go, open_building, open_customer): switch before anything is drawn.
goto = st.session_state.pop("goto", None)
if goto:
    st.switch_page(PAGES[goto])
# The key of the current page (two pages share the title "Home", so the page object is compared first). Building and customer are not
# stored as "here", so "Back to …" on the building page leads to the page the user came from.
here = next((k for k, p_ in PAGES.items() if p_ is current), next((k for k, p_ in PAGES.items() if p_.title == current.title), "home"))
if here not in ("building", "customer"):
    st.session_state["here"] = here

with st.sidebar:
    st.html("<div class='sf-brand'><span class='sf-logo'></span>Solarfinder</div>")
    # Territory: whole canton, municipalities or grid operator areas. Municipalities can also come from the link (?m=…, repeated).
    given = [x for x in st.query_params.get_all("m") if x in set(df["municipality"])]
    kind = st.selectbox("Territory", ["Whole canton", "Municipalities", "Grid operator area"], key=sticky("t_kind", "Municipalities" if given else "Whole canton"))
    column, chosen = "", []
    if kind == "Municipalities":
        chosen = st.multiselect("Municipalities", sorted(df["municipality"].unique()), placeholder="Choose one or more", label_visibility="collapsed", key=sticky("t_mun", given))
        column = "municipality" if chosen else ""
    elif kind == "Grid operator area":
        chosen = st.multiselect("Grid operator area", sorted(g for g in df["grid_area"].unique() if g != "Unknown"), placeholder="Choose one or more", label_visibility="collapsed", key=sticky("t_grid", []))
        column = "grid_area" if chosen else ""
    # With a territory chosen, pages work on its buildings; its name is the single municipality or grid area, or a count (e.g. "3 municipalities").
    if column:
        CTX.territory, CTX.has_territory = df[df[column].isin(chosen)], True
        CTX.territory_name = chosen[0] if len(chosen) == 1 else f"{len(chosen)} {'municipalities' if column == 'municipality' else 'grid areas'}"
    CTX.include_new = st.toggle("Include new builds", key=sticky("t_new", False), help=f"Buildings built in the last {meta.get('new_build_years', NEW_BUILD_YEARS)} years ({fmt_int(extras['new_builds'])} in the canton). The model ranks them very high, "
                                "but roof data are often still missing for them, so they are left out of leads, areas and campaigns unless you switch this on.")
    # Search: up to five buildings and up to four customers; a click opens them.
    query = st.text_input("Search", key=sticky("q", ""), placeholder="Building, address or customer" if "address" in df.columns else "Building number or customer", label_visibility="collapsed", icon=":material/search:").strip()
    if query:
        for found in find_buildings(query, 5):
            st.button(f"{df.at[found, 'label']} · {df.at[found, 'municipality']}", key=f"hit_{found}", on_click=open_found, args=("building", found), type="tertiary", width="stretch", icon=":material/home_work:")
        people = [cid for cid, cu in ws()["customers"].items() if query.lower() in cu["name"].lower()][:4]
        for cid in people:
            st.button(md_plain(ws()["customers"][cid]["name"]), key=f"hitc_{cid}", on_click=open_found, args=("customer", cid), type="tertiary", width="stretch", icon=":material/person:")
        if not people and not find_buildings(query, 1):
            st.html("<div class='sf-note'>Nothing found.</div>")
    # The menu.
    for name, keys_ in NAV:
        if name:
            st.html(f"<div class='sf-nav'>{name}</div>")
        for key_ in keys_:
            st.page_link(PAGES[key_], label=PAGES[key_].title, icon=PAGES[key_].icon)
    # Workspace: what it holds, where it is kept, the user's name, demo data, export and import.
    with st.popover("Workspace", icon=":material/database:", width="stretch"):
        w_ = ws()
        st.html(f"<div class='sf-note'>{len(w_['customers'])} customers · {len(w_['deals'])} deals · {len(w_['activities'])} activities · {len(w_['campaigns'])} campaigns<br>" +
                (f"Saved in the file {esc(workspace_path().name)}." if workspace_path() else "Kept in this browser session only. Export it to keep it; import it to go on.") + "</div>")
        if st.session_state.get("ws_error"):
            st.warning(st.session_state["ws_error"])
        st.text_input("Your name", setting("me", ""), key="w_me", on_change=keep, args=("me", "w_me"), placeholder="Owner of new deals")
        if setting("demo", False):
            st.button("Remove demo data", on_click=remove_demo, width="stretch", icon=":material/delete_sweep:")
        else:
            st.button("Load demo data", on_click=remember, args=("do_demo", True), width="stretch", icon=":material/science:", help="Invented customers, deals, appointments and campaigns on buildings of your territory. Marked as demo; removable.")
        st.download_button("Export workspace (JSON)", json.dumps(w_, ensure_ascii=False, indent=1).encode("utf-8"), file_name="solarfinder_workspace.json", mime="application/json", width="stretch", icon=":material/download:")
        # Import: accepted only if it passes the checks of clean_workspace(); otherwise the current workspace stays as it is. The same upload
        # is not imported twice (file_id). RecursionError: a JSON file nested thousands of levels deep.
        upload = st.file_uploader("Import a workspace", type="json")
        if upload is not None and st.session_state.get("imported") != upload.file_id:
            try:
                incoming = clean_workspace(json.loads(upload.getvalue().decode("utf-8")), CTX.meta["heating_groups"])
                st.session_state["ws"], st.session_state["imported"] = incoming, upload.file_id
                save()
                st.rerun()
            except (ValueError, RecursionError) as problem:
                # Errors of JSON or text encoding (both are ValueErrors) say little to a user; a problem found by clean_workspace() names what is wrong.
                readable = isinstance(problem, ValueError) and not isinstance(problem, (UnicodeDecodeError, json.JSONDecodeError))
                st.error(f"This file cannot be imported: {problem if readable else 'it is not a readable JSON file'}.")
    # Footer: date of the ranking, date of the PV register, version.
    mode_note = f"Ranking as of 31 Dec {CTX.ref_year}" + (f" · PV register as of {fmt_date(meta['pv_register_as_of'])}" if meta.get("pv_register_as_of") else "")
    st.html(f"<div class='sf-note' style='margin-top:10px'>{mode_note}<br>Version {APP_VERSION} · open data only" + ("" if "address" in df.columns else " · no addresses in this data file") + "</div>")
    # Shown on every page (decision E-048): the app is public, and it must not read as knowledge about a person.
    st.html("<div class='sf-note' style='margin-top:6px'>Estimates from open data on buildings. The app knows nothing about the plans or wishes of individual owners.</div>")

# Scope of the ranks: the territory if one is chosen and the user compares with it (setting "scope"), else the canton.
CTX.scope = "territory" if CTX.has_territory and setting("scope", "My territory") == "My territory" else "canton"
# Ranks for this territory and setting of new builds (cached); then the pool: buildings without PV in the territory, best rank first.
# pct is a percentile within the building type, so sorting by it interleaves both types.
CTX.ranks = ranks(str(path), path.stat().st_mtime, bool(CTX.include_new), column, tuple(chosen))
CTX.pool = ranked_pool(str(path), path.stat().st_mtime, bool(CTX.include_new), column, tuple(chosen), CTX.scope)
# Demo data are placed on the best buildings of the pool, so they are loaded once the pool exists; the sidebar button only sets a flag.
if st.session_state.pop("do_demo", False):
    load_demo()
    st.rerun()
# Finally the chosen page draws itself.
current.run()
