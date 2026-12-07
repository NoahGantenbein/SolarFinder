"""Solarfinder: a work platform for the sales and marketing teams of solar installers and utilities in the canton of Zurich.

What it does
    Sales sees which residential buildings without solar panels are most likely to install a first PV system within the next
    12 months: leads as a list, a map or both (the map is part of the page Leads), building page, customers, pipeline and calendar.
    Marketing sees where a campaign is worth it: areas, audiences and campaigns. How good the ranking is, and its limits, is shown
    in notebook 04 and the project documentation, not in the app: since decision E-050 the app has no page on the model, and the
    evaluation is kept in one place, the notebook.

How it works
    The app runs no model. Notebook 03 fits the model, ranks every residential building and writes the results into one data
    file, data/solarfinder.parquet: one row per building (no address text) plus metadata (adoption rates per lead-strength class,
    results of the final test, ranges per area, outlines of areas and municipalities). The app reads that file once, keeps it in
    memory for all visitors (st.cache_resource), and from then on only filters, sums and draws. That keeps it fast for users.
    `load()` checks the file against the data contract below (REQUIRED_COLUMNS, REQUIRED_META) and stops with a clear message if
    something is missing. tests/check_data.py runs the same check, and notebook 03 calls it when it writes the file.

    A new year changes the data file, not this code: run the notebooks in the order the README gives (01, 02, 04, then 03, with
    the facts per building prepared again; "Update for a new year"), commit the new data/solarfinder.parquet to the main branch,
    and Streamlit Community Cloud redeploys the app with it.

What users enter
    Customers, deals, activities, campaigns, audiences and saved views form the "workspace". By default it lives in the browser
    session only, because on a public server all visitors share one file system. The sidebar exports it as a JSON file and imports
    it again; locally `--workspace <file>` keeps it in a file instead. Every file from outside passes clean_workspace() first.
    A new session starts with an invented demo workspace (load_demo()), so that the dashboards show at once how the app is used;
    every demo entry is marked "demo" and the sidebar removes them again (remove_demo()).

Run
    streamlit run app.py
    streamlit run app.py -- --data path/to/other.parquet              (another data file, e.g. a local one that has addresses)
    streamlit run app.py -- --workspace data/workspace_local.json     (keep the workspace in a local file; it is git-ignored)

Use of AI
    Claude by Anthropic, in Claude Code with the models Claude Fable 5.2 and Claude Opus 5.5, wrote most of this code from our
    decisions, and Claude Fable, Claude Opus and GPT-6.2 Codex by OpenAI checked it throughout. We used them above all to test edge
    cases, to find bugs, to make the calculations faster and to make the code and its comments clearer. What the app does, and every
    choice behind it, is ours; we checked its numbers and tested it ourselves ("Use of AI" in docs/project_documentation.md). Where
    we relied on AI in particular, or took its code over unchanged, a comment starting with "AI:" marks the place, above all where
    we can follow that the code works but cannot explain every step of why it does.

Pages
    Sales: Home (page_home), Leads (page_leads), Customers (page_customers), Pipeline (page_pipeline) and Calendar
    (page_calendar). Marketing: Home (page_mhome), Areas (page_areas), Audiences (page_audiences) and Campaigns (page_campaigns).
    Two more pages are not in the menu; lists, maps, the search and the calendar open them: Building (page_building) and Customer
    (page_customer). The map of the territory is part of Leads ("Show as": Split, List or Map; on the map dots or hotspots); since
    version 5.0.0 there is no separate page Map, and since 4.1.0 no page on the model. The shell at the end of the file registers
    the pages (PAGES) and draws its own menu (NAV).

How one run works
    Streamlit runs this file from top to bottom on every click. Everything above the section "shell" only defines constants,
    functions and components. The shell then reads the data file (cached, so only the first run pays for it), fills the run
    context CTX (data, metadata, theme, territory, scope, the two switches of the whole app, ranks and pool), draws the sidebar and
    finally the chosen page. A page does not switch to another page while it draws: go(), open_building() and open_customer() put
    the target into st.session_state["goto"], and on the next run the shell switches before anything is drawn.

Session state
    st.session_state keeps values per browser session across runs. The keys of the app, by group:
    ws, ws_error            the workspace of this session (ws()), and a problem with the workspace file, shown in the sidebar
    _sticky                 copies of widget values that survive a page switch (sticky(), preset(), app_flag()); Streamlit itself
                            forgets the state of every widget when it switches pages
    goto, here, came_from   the page a page asked for; the key of the page drawn last (Building and Customer excepted); the page
                            that "Back to …" on the building page returns to
    egid, customer          the building that page_building() shows, the customer that page_customer() shows
    worklist                the building numbers that Previous and Next on the building page step through (the list just seen)
    scroll_top, b_overview  one-off requests to the building page: scroll to the top, start on the section Overview
    demo_checked, do_demo   this session's first run has looked at the demo workspace; the sidebar asked to load the demo
    imported                the id of the last imported file, so that one upload is not imported twice
    q, w_me                 the search field and the field "Your name" in the sidebar
    t_kind, t_mun, t_grid   the territory chosen in the sidebar (kind, municipalities, grid operator areas)
    t_new, t_protected      the two switches that hold for the whole app: include new builds, include heritage-protected buildings
    l_…, peek               Leads: view, filters, layout, page, chosen hotspot square (l_hot); peek is the building in the quick view
    b_tab, t_radius, t_strength, t_free, t_nonce, route
                            the building page: its section, and the controls and the planned route of "Make the trip worth it"
    size_<egid>, cost_<egid>, …  the inputs of the owner's calculation, one set per building
    c_…, cu_…, p_…, cal_…, h_…  Customers, one customer, Pipeline, Calendar, the two home pages
    a_…                     Areas: order, map or matrix, chosen area, comparison, page of the list
    s_…                     Audiences: filters and name, the open audience (s_open), one waiting to be opened (s_pending)
    k_…                     Campaigns: the open campaign (k_open), a new one handed over by Areas or Audiences (k_new), and the
                            fields of each campaign, keyed by its id
    l_nonce, t_nonce, p_nonce  raised after an action, so that a list or the board is drawn again from scratch (no old ticks)
    <map key>_n             the click counter of a clickable map (deck(), on_map_pick())

How the numbers are made, in plain words
    Rank and class      Notebook 03 gives every residential building without PV the model's probability of a first PV system
                        in the next 12 months and its percentile within its building type (1–2 dwellings, or larger buildings).
                        The app ranks again within the territory chosen in the sidebar, or the whole canton if none is chosen
                        (ranks(), CTX.scope), and cuts the classes Top 1%, Top 5%, Top 10%, Top 20% and Other (class_of()). A
                        class is a rank, not a chance. A "strong lead" is in the Top 5% of that territory or of the canton.
    Adoption rate       For each class in the canton and building type, notebook 04 counted how many of 100 buildings got a first
                        PV system in one year; new builds have their own rate where the data file has one. These are the
                        canton's classes, whatever territory is chosen, so a lead's rate class can differ from the class its list
                        shows. Each building carries its class's rate weighted by its probability within the class (column
                        "rate", made in load(); decision E-060): the class keeps its total, and a building with twice the class's
                        mean probability counts twice.
    Expected number     "Expected first installations" adds up the adoption rates of a selection (expected()): 1'000 buildings
                        at 2 in 100 expect 20 first systems in the next 12 months, from any installer. A campaign plan calls the
                        same sum over its contacts "Potential customers reached" (decision E-065): the likely buyers it reaches,
                        not the ones it wins over. No page shows a range around it, and since App 5.5.0 none is computed
                        (decisions E-064 and E-065).
    Against a random pick  The expected number of a selection divided by what as many buildings drawn at random from the
                        territory's buildings without PV expect (kpi_random(), random_rate()): 2.0× means twice as many.
    Area forecast       Only for whole areas (page Areas, home tiles on areas): the canton's expected number shared out by each
                        area's share of the model's probabilities (area_table()). Areas under the minimum size of the data
                        file (metadata "area_ranges", now 300 buildings without PV) get none.
    Potential contacts  The buildings without PV a campaign's target holds, without those already in the pipeline: the most
                        contacts its budget can buy. Until App 5.2 a campaign held back a control group (removed, decision E-063).

Look
    One style sheet (style()) and five custom components (section components) draw the app; Streamlit draws the widgets. Colours
    are defined once in section design, each in a light and a dark variant, and follow the viewer's theme. Explanations sit behind
    a small (i) or in a widget's help, all in one form (short paragraphs, each opened by a bold keyword).

Structure of this file. A section starts with a long line "# ------…------ name", a part of a long section with a short line
"# ---- section: part". The sections in file order:
    constants                  data file and data contract, lead strength classes with their help texts, choices and defaults
    design                     colours, style sheet, number and date formats, HTML pieces and (i) boxes, escaping, sticky widgets
    data                       expected numbers and ranges, reading and checking the data file, ranks in the territory, lookups
    workspace                  checks for workspaces from outside, storage and settings, deals and activities, demo workspace
    components                 five custom components (HTML, CSS, JavaScript), rows for lists, opening pages, dialogs, timeline
    maps and charts            clickable maps (pydeck), shared chart helpers (Altair), page switches and filter presets
    building: shared pieces    talking points, the model's reasons, pills, rank and stage of one building, quick view
    Home                       tiles of the sales home and of the marketing home, chart tiles, the two home pages
    Sales · Leads              views and lead filters; the ranked lead list, its map (dots or hotspots), quick view and export
    Sales · Building           one building: overview, activity, nearby leads and route, owner calculation, facts, deal, customer
    Sales · Customers          the list of customers; one customer with its buildings and timeline
    Sales · Pipeline           the deals as a board or a list, with key figures and CSV export
    Sales · Calendar           activities and campaign dates by month, week or as an agenda; .ics export
    Marketing · Areas          area table with the area estimate; area map or opportunity matrix; profile of one area
    Marketing · Audiences      audience filters, key figures and composition; saved and suggested audiences
    Marketing · Campaigns      what a budget buys from the potential contacts, launch, results read from the pipeline
    shell                      page setup and data, run context (CTX), pages, sidebar, ranks and pool, demo workspace, the page

Version
    4.0.0  2026-12-03  First version in the repository. Slimmed from version 3.8.1 of the project folder: the preview mode for
                       test-year files and the branches for older data files are gone; the data contract is checked on load;
                       the workspace stays in the browser session unless a file is named; a notice on every page says what
                       the app cannot know (decision E-048). Versions 0.1.0 to 3.8.1 (21 Nov to 3 Dec 2026) were built in the
                       project folder; docs/project_documentation.md summarises them.
    4.1.0  2026-12-03  No page on the model (decision E-050): how good the ranking is stands in notebook 04. A new session
                       starts with the demo workspace. Reads data files of schema 8 from notebook 03: no metadata key names
                       the year of the final test, and the internal names of the area models are English.
    4.2.0  2026-12-03  Ranks today's buildings (decision E-053): the footer names the date of the building register that was
                       ranked instead of a 31 December, and the installations per year end with the latest complete year of
                       the PV register.
    4.2.1  2026-12-03  After the independent test: the installations per year show years without installations as zero
                       and say that the current year is still being reported; "Roof" and "Heritage" no longer read as a
                       reason where the building has no roof data or no protection; no "0 % less" from rounding; the data
                       contract also checks dates, years and hit rates (meta_problems).
    4.2.2  2026-12-03  After the follow-up test: the quick view next to lists and maps says when "Roof" rests on missing
                       roof data; a roof under 1 kWp has its own fact and shows as "under 1 kWp", not rounded up to
                       1 kWp; the installations per year end with the latest
                       complete year of the PV register itself (the year before its date); the data contract also checks
                       the two building types, the new-build window and that hit rates lie between 0 and 100.
    4.3.0  2026-12-03  Decision E-054. Reads data files of schema 9 from notebook 03. Expected installations use the hit
                       rates notebook 04 measured in the app's own situation ("one year old": classes formed by a model that
                       learned up to two years before the ranking). Buildings finished
                       this year are leads too: their grid operator, tariff and area come from the nearest building, and they
                       have no roof data yet. A new signal, filter and saved view, "New PV nearby", show leads whose 100 m square
                       has a first PV system registered this year; the model itself does not use it.
    4.3.1  2026-12-03  After the test of 4.3.0: in the lead view "Has PV, room to expand" the three signal filters (heating
                       replaced recently, new ground only, new PV nearby) and "PV next to it: list last" are greyed out and say
                       that they apply only to buildings without PV; "Hide listed buildings" now applies in that view too.
    4.3.2  2026-12-04  In the lead view "Has PV, room to expand" the button "Save" is greyed out too: a saved view reopens the
                       list of buildings without PV with its filters, not this view.
    4.3.3  2026-12-04  The help of every "Lead strength" control says what a class is compared with (territory or canton, new
                       builds only if included) and that a building's hit rate comes from its class among all buildings of its
                       type in the canton, for which the hit rates are measured (decision E-055). On the map, the expected number
                       of one area says that it is the area estimate. In the lead list, "Lead strength" and "Hide listed
                       buildings" are greyed out while Status is "In pipeline" or a stage, because they do not apply there.
    4.3.4  2026-12-04  The help of "Lead strength" in short paragraphs: what "Top 5%" means (a rank, not a chance), what a
                       building is ranked against, what the hit rate counts (first PV systems from any installer, in the year
                       of the data file; new builds with their own rate), that class and hit rate can differ in both
                       directions, which of the two gives the order, and where the building page shows both. The first line
                       says what the filter includes, or why the control is greyed out (also in "Has PV, room to expand").
                       It fits the tooltip box without scrolling. Corrects 4.3.3, which read as if a building's hit rate were
                       that of its whole class, new builds included; the rates are split by new builds where the data file
                       has both.
    4.4.0  2026-12-04  "Hit rate" is now "adoption rate" everywhere in the app (decision E-056). The quick view names the class
                       of its adoption rate (canton-wide). Less visible text: self-evident subtitles and notes are gone, and
                       explanations moved behind a small (i) next to key figures, facts and headings (an HTML popover; owner's
                       wish of 4.12.2026). Fixes: the hotspot legend says how many squares meet the condition when only the
                       fullest 600 are shown; "Installations per year" names the real scope instead of always "your
                       territory"; the note "Compared with …" no longer shows in "Has PV, room to expand"; a new build
                       without rank no longer sits under "Why the model ranks it here". The footer names the publishers of
                       the data (attribution required by their licences). The data contract no longer asks for two metadata
                       keys the app does not read (area_model, kwp_per_m2).
                       After the independent test (tester 8): powers under 1'000 kWp show in kWp, counts of one take the singular, the
                       area notes no longer call large gaps slight and "Per 100 buildings" explains its base, the demo campaigns aim
                       at their town's areas and at the demo audience, an unranked new build shows "not ranked" in the quick view, the
                       footer gives the full data attribution, and labels are no longer cut at 1440 px or hidden under the top bar on
                       phones.
    4.4.1  2026-12-04  Listed buildings (heritage protection) are left out of every campaign target, not only of audiences:
                       "Whole territory" and "Areas" counted them (eighth app test, T8-16; owner's decision of 4.12.2026).
                       Audiences and Campaigns say so in their (i).
                       After the ninth app test: suggested audiences leave listed buildings out too; "Contacts" says how many
                       listed buildings the target lost and "Expected first installations" what the buildings added by hand
                       add; a target with only listed buildings says so; the demo letter campaign's budget buys its 300.
    5.0.0  2026-12-04  Decision E-058, after the owner's review of 4.4.1 (D-1 to D-10). Heritage-protected buildings and new builds
                       are left out of every number, list, map and campaign by default; one switch each, under "More" on Leads and
                       on the marketing pages, brings them back for the whole app. One expected number everywhere, the sum of
                       adoption rates; the area estimate shows only on Areas, named "Area forecast". "Against a random pick" is
                       the same figure on every page. Leads has five built-in views; the page Map is gone, and the map of Leads
                       shows dots or hotspots of the buildings the filters match. Areas has two orders, explained in its help,
                       and no size filter; Audiences is built like Campaigns. A building always opens on Overview. Texts in short
                       sentences with explanations in (i) boxes, checked by a text test (kept outside the repository since 5.5.0).
                       After the tests of step 7: buildings added to a campaign by hand are always contacted, never held back in
                       its control group (N-1 of the ninth app test); the page of the lead list no longer sets its control twice
                       (N-4). Tenth app test: a campaign counts only deals that moved since it started, and only a campaign not
                       yet launched takes buildings from the lead list; a launched one cannot go back to Draft. The area forecast
                       of several areas still counts the areas too small for a forecast of their own, and its (i) says how many.
                       A customer without roof data shows "no roof data".
                       One word, "forecast", for the area estimate; the audiences of an area compare "against a random pick". A
                       building held back in a control group says so. Texts on missing roof data, protected buildings, the same
                       complex and the heat pump signal match the data. Phones: the sidebar starts closed, (i) boxes sit under
                       the top bar, lists, tables and controls wrap or scroll. A campaign on areas names how many it holds.
    5.0.1  2026-12-04  Owner's review of 5.0.0. Every tooltip, Streamlit's help and the app's (i) boxes, has the same look and the
                       same form: short paragraphs, each opened by a bold keyword; what every page repeated is gone, and the smoke
                       test checks the form on every page it opens. A richer demo: more sales activity, five audiences from strong
                       to as good as chance, and four campaigns, one in each state, among them one that ran two months ago with its
                       results against its control group.
    5.0.2  2026-12-04  Independent review and app test before the merge into main. Campaigns: results count only deals opened since
                       the start, buildings already in the pipeline are not drawn, the control group comes on top of the contacts
                       the budget buys and is never larger than them, and the box after launch says the control group shows the
                       effect. The texts on expected numbers say that heating, a recent heat pump and solar panels on the same plot
                       are outside the model, and the range no longer claims a coverage that was never measured. The federal
                       subsidy is counted per power share. Text and number fields take the limits of the workspace import, a new
                       campaign starts at the cost of its channel, a campaign runs only after launch, the agenda has no arrows,
                       counts have thousands separators, and the demo fits small territories and keeps its dates in order. An
                       end before the start is named, a saved view or audience is not replaced or deleted without notice, and
                       the budget comparison repeats no row.
    5.1.0  2026-12-04  Each building's adoption rate is its class rate weighted by its probability within the class (decision
                       E-060). The classes keep their totals; within a class the model's order now counts, so audiences, lists
                       and campaigns name what their buildings are likely to bring, and the sum for an area comes within a few
                       percent of its area forecast. The building page names its own rate next to its class rate. A campaign
                       says how many of the buildings added by hand already have solar panels.
    5.1.1  2026-12-04  The footer of the sidebar is one (i) "About the data" (decision E-061): the note that the app shows
                       estimates and knows nothing about owners, the date of the data, the version and the sources with their
                       licences, one click away instead of four lines of small print.
    5.1.2  2026-12-04  Each key figure of the sales home reads the same list as its tile: "Alerts" the alerts the tile lists,
                       "Appointments today" the agenda's entries of today. On Pipeline a new deal without a planned first contact
                       is amber, like every other deal the figure "Without next step" counts. The smoke test compares each figure
                       with the entries of its list, also after alerts are marked done.
    5.1.3  2026-12-04  A next step is an activity planned for today or later; an overdue activity no longer counts as one. Its deal
                       shows as without a next step from the start, so the alerts list both, and marking the overdue activity
                       done lowers their number instead of bringing up a new alert. Pipeline, lists, customers and the building
                       page use the same rule and show an overdue activity in red. The tile Alerts lists eight entries, like the
                       Agenda.
    5.2.0  2026-12-04  Deals have a value in CHF (decision E-062): the system price at the deal's size by the price study, VAT
                       included, until the user types an own figure in the deal form. Pipeline, board, customers, the key figures
                       and the CSV export show it, and "Pipeline value by stage" is in CHF. The sales home gets "Revenue by month"
                       and "Sales velocity" as default tiles, the marketing home "Marketing spend by month" and "Cost and deal
                       value by campaign"; its campaign alerts are an option, and the demo now has two of them.
    5.2.1  2026-12-04  A deal's suggested value is the system price without VAT, what the installer takes in, no longer the price
                       the owner pays (decision E-062). 12 kWp are worth CHF 24'800 instead of CHF 26'800. The calculator still shows
                       the owner's price with VAT, the subsidy and the tax saving.
    5.3.0  2026-12-05  Campaigns (decision E-063): no control group any more. "Potential contacts" shows how many buildings the chosen
                       target holds and cannot be edited; the key figure below is "Contacts in budget". Eight channels: letter,
                       flyer, door to door, event, social media ads, search ads, newspaper ad and bill insert, each with a starting
                       cost per contact (five from public prices, three our own assumptions); phone is gone. Key figure tiles lose
                       their blue top edge. Every tooltip opens with a keyword and a colon and says only what a figure means or where
                       it comes from; notes that repeated the title or the (i) are gone. After the independent test: costs count in
                       whole Rappen for contacts and spending alike, small amounts show Rappen, the channel is locked after launch,
                       an empty target says when its buildings are all in the pipeline, and a launched campaign that starts later no
                       longer reads "not launched" among the alerts.
    5.3.1  2026-12-05  Flyers, ads and bill inserts cannot be aimed at single buildings: for these channels the expected first
                       installations of a campaign plan read "upper limit for this channel", and the (i) says why.
    5.4.0  2026-12-05  Owner's review (decision E-064): expected numbers show no range any more, on every page and in the (i) boxes.
                       The agenda opens as a calendar. The sales home loses (i) paragraphs and notes that said little; the strong
                       leads not yet in the pipeline sit in a light blue box. The lead list always shows 25 rows per page. A
                       campaign plan shows three larger tiles without notes: contacts in budget, expected first installations in
                       the next 12 months and cost per potential customer; a running campaign drops its expected number. The (i)
                       of roof potential says exactly which buildings lack roof data.
    5.5.0  2026-12-05  Owner's review (decision E-065): lead strength always compares with the territory chosen in the sidebar, or
                       with the canton if none is chosen, so the control "Compared with" is gone and the lead filters fit in two
                       rows. A campaign plan calls its expected number "Potential customers reached", and the (i) names the
                       classes behind the adoption rates. The page test and the text check moved out of the repository into the
                       project's working files; tests/check_data.py stays, because notebook 03 runs it. The app no longer
                       computes the ranges it stopped showing in 5.4.0 (no metadata "rates_range_years" needed).
                       After the independent test: the Lead strength help says that adoption rates follow the canton's class, the
                       minimum size of an area comes from the data file everywhere, the campaign curve and "Does it pay off?" name
                       potential customers, the break-even counts whole deals and shows shares under 1 % with a decimal, the (i) of
                       the contacts tells what Launch does with buildings added by hand, and the first filter row of Leads no longer
                       clips.
    5.6.0  2026-12-06  Second review round. Fixes: "Sales velocity" counts the deals from Contacted to Negotiation, as its tooltip
                       says. A campaign leaves out the recipients of other running or planned campaigns, and flyers, ads and bill
                       inserts expect what a random pick of the target brings instead of reading "upper limit". Marking a call, visit,
                       meeting or letter done moves a new deal to Contacted; notes no longer count as next steps or as overdue. The
                       calculator uses the price study's second line for large systems, lowers the default self-consumption for larger
                       systems, counts the federal payment at CHF 250 per kW above 100 kW and marks a payback beyond a system's life.
                       Searching a number lists the shortest match first; editing an activity keeps its building; "+ more" in the
                       calendar shows the rest; the pool box of the sales home opens the strong untouched leads; "next" under
                       "Appointments today" counts from now; a lost reason goes when the stage changes; deleting a customer clears its
                       links; "Back to customer" works; importing a workspace resets the controls and reads files with a byte order
                       mark. "Today" is Zurich time on any server. Texts: the heat-pump signal says that the model does not count it,
                       "Revenue by month" is "Won value by month", the value tooltips say turnover without VAT, and demo deals say they
                       are invented. After a counter-check: flyers, ads and bill inserts take a random pick of the target as their
                       contacts in every figure, in the export and at launch. The calculator adds VAT to the electricity price, explains
                       the feed-in default for 2027 with its sources, and notes a payback that may exceed a system's life. The letter's
                       default says that it is a full cost.
"""
# Type hints such as `str | None` stay text and are not evaluated when the file runs.
from __future__ import annotations

# Standard library.
import datetime as dt
import html
import json
import math
import os
import re
import string
import sys
import time
import uuid
import zlib
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

# Packages from requirements.txt: charts (Altair), arrays, tables, reading parquet, maps (pydeck), the app framework.
import altair as alt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pydeck as pdk
import streamlit as st

# "Today" and "now" are Zurich time, also on a server that runs in UTC (Streamlit Community Cloud), so that the agenda, the alerts and
# the calendar change day at midnight in Zurich. time.tzset exists on Linux and macOS; on Windows the computer's
# own time zone stays, because there the TZ variable would need another format.
if hasattr(time, "tzset"):
    os.environ["TZ"] = "Europe/Zurich"
    time.tzset()

# ----------------------------------------------------------------------------------------------------- constants
# Fixed settings of the app: version, data file and data contract, the lead strength classes with their help texts, and the
# choices, defaults and assumptions that pages and the workspace checks use. Nothing here depends on the user.
#
# Version shown in the sidebar footer; the version history is in the docstring above.
APP_VERSION = "5.6.0"
# The folder of this file; paths to the data file and the workspace file are built from it.
HERE = Path(__file__).resolve().parent
# The data file the app reads unless `--data` names another one. Streamlit Community Cloud always starts the app from the root
# of the repository, so the path is built from the location of this file, not from the working directory.
DATA_FILE = HERE / "data" / "solarfinder.parquet"
MIN_SCHEMA = 9   # the data file states its schema version in its metadata; version 9 (notebook 03) adds the first PV systems of the current year per hectare
# The data contract: every column and every metadata key the app reads. `load()` refuses a data file that lacks one of them, and the
# data check (tests/check_data.py, which notebook 03 runs) reads these two lists from this file, so app and check can never disagree.
REQUIRED_COLUMNS = (
    "egid", "stage", "lat", "lon", "municipality", "district", "area", "grid_area", "p_expected", "rank_canton",
    "building_type", "dwellings", "year_built", "storeys", "footprint_m2", "roof_area_m2", "roof_yield_kwh", "roof_orientation",
    "roof_potential_kwp", "roof_to_footprint", "pv_in_hectare",
    "heating_system", "heating_source", "heating_group", "heating_year", "protected",
    "townscape", "core_zone", "tariff_rp_kwh", "pv_first_year", "pv_kwp", "expansion_kwp", "segment", "pct_segment", "class_segment",
    "r01", "r02", "r03", "r04", "r05", "r06", "r07", "r08", "r09", "ha_id", "ha_lon", "ha_lat", "year_estimated", "hp_recent", "pv_in_complex",
    "roof_shared", "protected_location", "tariff_change_1y_pct", "tariff_change_3y_pct", "pv_on_parcel", "pv_new_in_hectare")
REQUIRED_META = (
    "area_outlines", "area_ranges", "election", "facts_as_of", "final_test", "has_reasons", "heating_groups",
    "level", "model", "municipality_outlines", "new_build_facts", "new_build_years", "outcome_year", "parcel", "planned_by_area", "pv_new_year", "pv_register_as_of", "rates",
    "rates_expected_year", "reason_levels", "reasons_compared_with", "reference_date", "schema", "segments", "tariff",
    "themes", "typical_kwp", "typical_kwp_year",
)

# ---- constants: lead strength classes and help texts
# The five lead strength classes, strongest first. class_of() turns a building's percentile within its building type into one of them.
CLASSES = ["Top 1%", "Top 5%", "Top 10%", "Top 20%", "Other"]
# STRENGTHS: the percentile limit of each choice of a "Lead strength" control. A filter keeps the buildings at or below its limit
# (lead_filters(), which audiences use as well, and the nearby leads of the building page), so each choice includes the stronger
# classes; "All" (1.0) keeps every ranked building.
STRENGTHS = {"Top 1%": 0.01, "Top 5%": 0.05, "Top 10%": 0.10, "Top 20%": 0.20, "All": 1.0}   # cumulative: Top 10% contains Top 5% and Top 1%
# Help of every "Lead strength" control (decision E-055). The class a list shows ranks the buildings compared with (ranks(): the territory
# or the canton, new builds only if included); a building's adoption rate uses class_segment, the class among all buildings of its type in the
# canton, new builds included, because notebook 04 measures the adoption rates for those classes, and within it the rate of the new builds or
# of the other buildings where the data file has both (load()). Expected numbers sum these adoption rates on every page; only whole
# areas (page Areas and the home tiles that rank areas) take the area estimate instead, named "Area forecast" (decisions E-046 and
# E-058), because that estimate was tested for whole areas. Checked on data version 10 (sixth app test, 4.12.2026,
# all leads): with the default (canton, no new builds) 2'404 of 188'601 leads show one class higher than class_segment; with one
# municipality as the territory the two differ in both directions by up to three classes (88 leads show "Top 1%" with the class
# "Top 20%" for the adoption rate, 20 show "Top 10%" with "Top 1%"). The list order is the model's; the adoption rate gives the level.
# Since each building has its own rate (decision E-060), a lead listed lower can carry a slightly higher rate where two classes meet,
# because the measured class rates do not join exactly at the class edges. Counted on the data file of this repository, within each
# of the 320 groups of one municipality and one building type: without new builds a lead's rate is at most 8.9 % higher than that of
# a lead listed above it (such a case occurs in 290 of the groups); with new builds up to about three times as high, because new
# builds have their own rates.
# Markdown: one short paragraph per question, so that the tooltip reads in steps; class_help() puts the control's own first line in
# front and fills in the year. Kept short enough that at desktop width the tooltip box (at most 300 px high in Streamlit 1.67) shows
# it without scrolling, the first line included. On a phone the box is narrower, the same text runs to more lines and the tooltip
# scrolls (eighth app test, 4.12.2026: about 500 px of text in the 300 px box at 375 px).
# The writing rules of version 5 (decision E-058), so that a tooltip reads quickly and fits its box: at most four paragraphs with the
# control's own first line and the last one, each opened by a bold keyword, short whole sentences, no semicolons.
#
# Tooltips (owner's review of 4.12.2026, App 5.0.1, tightened in App 5.3.0, decision E-063): every tooltip of the app, Streamlit's
# `help=` and the app's own (i) boxes, has the same form and look. One to three short paragraphs, each opened by a bold keyword with a
# colon ("**Which:** …" in Markdown, "<p><b>Which:</b> …</p>" in HTML), drawn in the same box (style(): .sf-infobox and
# [data-testid="stTooltipContent"]). A tooltip exists only where a field or figure is not self-evident: what it means, from which
# figures or data it is derived, or what an estimate rests on. It names no pages and repeats nothing the label or the note already
# says. Before each release, the project's page test checked this form on every page it opens.
CLASS_HELP = ("**Top 5%:** the 5 % of buildings of its type in your territory, or in the canton if none is chosen, that the model "
              "rates most likely to get solar panels. A rank, not a 5 % chance.\n\n"
              "**Adoption rate:** of 100 buildings of the same type and the same lead strength in the whole canton, how many got a "
              "first solar system in {year}. In a chosen territory this canton class can differ from the one shown.")


def class_help(first: str = "") -> str:
    """The help of a "Lead strength" control: its own first line (Markdown, ending in a blank line) and CLASS_HELP with the year of the
    adoption rates from the data file."""
    # {year} in CLASS_HELP becomes the year of the adoption rates in the data file (metadata 'rates_expected_year').
    return first + CLASS_HELP.format(year=CTX.meta["rates_expected_year"])


def about_expected(who: str = "building") -> str:
    """The (i) box of every expected number ("Expected first installations", on a campaign plan "Potential customers reached";
    decisions E-058, D-3 and E-065): how the number is summed and what the class behind a rate is, in plain words. `who` names what is
    counted, "building" or "contact"."""
    m = CTX.meta
    # Two paragraphs, so that a campaign's box with its "Untargeted" paragraph keeps to three (decision E-065). First the sum
    # (function expected()) and the weighting within a class (column rate_share, decision E-060): the weights of leads run from about
    # 0.06 to 2 times the class rate, so "twice as likely, twice the rate" says it better than "a little more" (independent test of
    # App 5.5.0, U3). Then what the class is (load()): lead strength in the whole canton (column class_segment) within the model's two
    # building groups (column segment), with a rate of its own for new builds where the data file has one. The class shown in a
    # territory and the audience's own criteria (area, heating, roof …) choose which buildings count, not their rates.
    return (f"<p><b>Basis:</b> each {who} counts with the adoption rate of its class: of 100 buildings of that class, how many got a first "
            f"solar system in {m['rates_expected_year']}, from any installer. Within the class each building counts by its probability: "
            "twice as likely as the class average, twice the rate. The number adds them up.</p>"
            "<p><b>Class:</b> the building's lead strength in the whole canton within its type (1–2 dwellings, or larger), not its class "
            "in your territory or audience. New builds have their own rate where one was measured.</p>")


def about_roof() -> str:
    """The (i) box of a roof potential figure, in two paragraphs: what the figure is (the solar capacity the roof can carry, from the
    solar roof cadastre, an upper limit) and which recent buildings have no roof data yet."""
    # The last paragraph: the solar roof cadastre has no roof data for any building built from 2021 on and for 794 of the 1'257 built in
    # 2020 (63 %); of the buildings built before 2020, 659 of 213'065 lack it (data file of 3.12.2026, counted on 5.12.2026 after the
    # owner asked whether the text held). A total leaves them out; with "Include new builds" on, a total can therefore fall while the
    # number of buildings rises (eighth app test).
    return ("<p><b>Roof potential:</b> solar capacity the roof can carry, from the solar roof cadastre. An upper limit.</p>"
            "<p><b>Missing:</b> no roof data yet for buildings built since 2021, nor for most built in 2020.</p>")


def about_area(small: int = 0) -> str:
    """The (i) box of the "Area forecast" (page Areas and the home tiles that rank areas), one paragraph: how the area estimate shares
    out the canton's expected number and the minimum size of an area. Whole areas use this estimate, every other page the sum of
    adoption rates (decisions E-046 and E-058, D-2). `small`: the number of areas too small for a forecast of their own that a total
    over several areas still counts (tenth app test). Until App 5.5.0 it also took an area's row and the sum of
    adoption rates of the same buildings, which the box had stopped showing (code audit of 5.12.2026)."""
    ar = CTX.meta["area_ranges"]
    # The box no longer names the sum of adoption rates for the same buildings. For comparison: since each building's rate
    # is weighted by its probability (decision E-060), that sum for an area of 300 buildings or more lies between 0.98 and 1.04 times its
    # area forecast, with all four settings of the two switches (skripte/117 and its check of 4.12.2026 in the project folder); with one
    # rate per class it lay between 0.87 and 4.26 times.
    # A total over several areas counts the small ones too, e.g. " The total still counts the 26 smaller areas." Their buildings belong
    # to the territory, so the canton's total stays the canton's expected number (decision E-058, D-2; T10-04 of the tenth app test).
    here = f" The total still counts the {fmt_n(small, 'smaller area')}." if small else ""
    # What the number counts, how the area estimate shares out the canton's number (the method notebook 04, section 9, tests for whole
    # areas), and the minimum size of an area.
    out = (f"<p><b>Basis:</b> the canton's expected first installations, shared out by the model's probabilities of each area's "
           f"buildings. Areas under {fmt_int(ar['too_small_below'])} buildings get none.{here}</p>")
    # The range of an area forecast is neither shown nor computed any more (decisions E-064 and E-065).
    return out


def protected_help() -> str:
    """Help of the switch "Include heritage-protected buildings": what the buildings are and why the app leaves them out. The switch
    holds for the whole app (decision E-058, D-1); the tooltip no longer says so (owner's review of 4.12.2026), because it is drawn
    with the same value on every page."""
    # The number of heritage-protected buildings without PV in the canton (load() marks them as "listed": protected as a building, or
    # only through their location), new builds left out because they have a switch of their own: the number the switch brings back
    # while new builds are left out (tenth app test: 3'560 in the text, 3'559 brought back).
    # A boolean mask: each condition gives True or False per building, & means "and", ~ means "not"; sum() counts the rows where
    # all three hold (True counts as 1).
    n = int((CTX.df["listed"] & (CTX.df["stage"] == "no_pv") & ~CTX.df["new_build"]).sum())
    return (f"**Which:** buildings in the canton's heritage inventories, {fmt_int(n)} of them without solar panels.\n\n"
            "**Left out:** solar panels on them come with conditions.")


def new_build_help() -> str:
    """Help of the switch "Include new builds" (decision E-058, D-7 B): which buildings and why the app leaves them out. Like the
    switch for heritage-protected buildings it holds for the whole app, which the tooltip does not repeat."""
    m = CTX.meta
    # The number counts the new builds without PV in the canton (load(): extras['new_builds']), whatever the territory.
    return (f"**Which:** residential buildings built in the last {m.get('new_build_years', NEW_BUILD_YEARS)} years, "
            f"{fmt_int(CTX.extras['new_builds'])} of them without solar panels in the canton.\n\n"
            "**Left out:** the solar roof cadastre has no roof data for them yet.")


def recent_text() -> list[tuple[str, str]]:
    """What the signal "Heat pump added recently" means (hp_recent), as three paragraphs: the rule, how often such buildings got a first
    solar system in the project run's check on the final test year (metadata final_test; notebook 04 does not compute this figure again),
    and that the model does not know the signal. Used by the filter help, the tiles and the area profile.

    The third paragraph explains why the expected numbers next to the help stay near the random pick (e.g. 1.1×) while the help says
    5.4 against 2.0 in 100."""
    # hp_recent: a heat pump entered in the register in the reference year or the year before, on a building older than 25 years.
    y = CTX.ref_year
    # Older than 25 years: in newer buildings the heat pump usually came with the building. Bulk updates of the register (A-030) are
    # corrections of old entries, not new heat pumps.
    rule = f"a heat pump entered in {y - 1} or {y}, in a building older than 25 years."
    test = CTX.meta.get("final_test") or {}
    q = test.get("qualified_leads") or {}
    # The final test (notebook 04): of 100 buildings with the signal at the start of the outcome year, how many got a first system.
    # The sentence needs both keys in `test` (for sets, <= means "is part of") and signal_per_100 in `q`; else it is empty.
    result = (f"{q['signal_per_100']:.1f} in 100 such buildings got a first solar system, against "
              f"{test['base_rate_per_100']:.1f} on average.") if {"outcome_year", "base_rate_per_100"} <= set(test) and "signal_per_100" in q else ""
    # The keyword names the year and that the figure comes from the project run, not from a notebook of this repository.
    checked = f"Check on {test.get('outcome_year', '')} (project run)"
    # Each paragraph with its bold keyword, the form of every tooltip (see CLASS_HELP); the result only if the data file has the final test.
    not_counted = "the model does not know this signal, so the expected numbers and the comparison with a random pick leave it out."
    # `if p` keeps only paragraphs with text: without the final test `result` is "" and its paragraph is left out.
    return [(k, p) for k, p in (("Signal", rule), (checked, result), ("Not counted", not_counted)) if p]


def recent_help() -> str:
    """recent_text() as the help of a filter (Markdown, one paragraph each)."""
    return "\n\n".join(f"**{k}:** {p}" for k, p in recent_text())


def about_recent() -> str:
    """recent_text() as an (i) box (HTML)."""
    return "".join(f"<p><b>{k}:</b> {p}</p>" for k, p in recent_text())


def newpv_help() -> str:
    """Help of the filter "Neighbour got PV in …": this year's first systems in the same 100 m square, which the model does not know."""
    m = CTX.meta
    return (f"**Filter:** a neighbour in the same 100 m square put up a first solar system in {m['pv_new_year']}, by the PV register "
            f"of {fmt_date(m['pv_register_as_of'])}. The model does not know these yet.")


# Help of the filter "No PV nearby yet" (Leads and Audiences) and of the switch "PV on the same plot: list last".
NEW_GROUND_HELP = "**Filter:** no building in the same 100 m square has solar panels yet."
COVERED_HELP = ("**Which:** another building on the same plot already has solar panels, or, for buildings with 3 or more dwellings, "
                "one in the same complex. They rarely add their own, so they go to the end.")
# Help of "Order by" on Leads: one paragraph per order (ORDERS), in their order.
ORDER_HELP = ("**Rank in building type:** houses and larger buildings ranked separately, then merged.\n\n"
              "**Rank overall:** one ranking, so houses fill almost the whole top.\n\n"
              "**Likelihood × roof:** where the most solar capacity is likely to go up. Buildings without roof data come last.")
# Help of "Rank by" on Areas (decision E-058, D-8): what each order shows and which decision it supports, in full sentences.
RANK_HELP = ("**Per 100 buildings:** likely first installations per 100 buildings without solar panels. Suits letters and flyers.\n\n"
             "**Expected installations:** likely first installations in total. Suits events and door to door.\n\n"
             "**Grey:** areas under {small} buildings without solar panels get no forecast.")   # {small}: area_ranges["too_small_below"] of the data file


def app_switches() -> None:
    """The two switches that hold for the whole app (decision E-058, D-1 and D-7 B): new builds and heritage-protected buildings. Drawn in
    the popover "More" of Leads, Areas, Audiences and Campaigns, always with the same keys, so that each has one value for the whole app;
    the shell reads both before a page draws them (app_flag())."""
    st.toggle("Include new builds", key=sticky("t_new", False), help=new_build_help())
    st.toggle("Include heritage-protected buildings", key=sticky("t_protected", False), help=protected_help())


def switches_popover(where) -> None:
    """A popover "More" that holds only the two switches of the whole app, in the column or container `where` (Areas, Audiences,
    Campaigns). Its label counts the switches that are on; the key keeps the popover open while its label changes."""
    with where.popover(more_label({"t_new": False, "t_protected": False}), icon=":material/tune:", width="stretch", key="more_app"):
        app_switches()


# What a next step is (App 5.1.3, next_activity()): the (i) of every figure that counts deals or customers without one, and of "Alerts".
ABOUT_NEXT = "<p><b>Next step:</b> an activity planned for today or later. An overdue one does not count.</p>"
# What the value of a deal is (decision E-062, deal_value()): the (i) of every figure and tile that adds up deal values.
ABOUT_VALUE = ("<p><b>Deal value:</b> the figure on the deal, else the system price for its size by the price study, without VAT. "
               "Turnover, not margin; open deals count at full value.</p>")
# The owner's definition of "reached" word for word, since the tenth app test with "since the campaign started" (campaign_since): a deal
# that moved before the campaign is not its result.
ABOUT_REACHED = "<p><b>Reached:</b> recipients whose deal moved beyond New since the campaign started.</p>"

# ---- constants: choices, defaults and assumptions
# Building types used in filters and charts. The model ranks two segments, "1–2 dwellings" and "3+ dwellings and other", each on its own.
TYPES = ["1 dwelling", "2 dwellings", "3+ dwellings", "Other"]
# Construction periods for filters; load() gives every building one of them ("Any" is the filter value for no restriction).
BUILT = ["Any", "Before 1946", "1946–1980", "1981–2000", "Since 2001"]
# Six open stages, from the first entry to the decision; won and lost are the two ways a deal closes and stand apart from them.
STAGES = ["New", "Contacted", "Qualified", "Site visit", "Offer", "Negotiation", "Won", "Lost"]
# STAGES[:6]: the open stages, New to Negotiation; STAGES[6:]: the closed ones, Won and Lost.
OPEN_STAGES = STAGES[:6]
CLOSED_STAGES = STAGES[6:]
# Qualified, Site visit, Offer, Negotiation and Won: a campaign recipient counts as "qualified" once its deal is in one of these stages.
QUALIFIED_OR_FURTHER = STAGES[2:7]
# Kinds of activities. The first four are contacts with the owner: logging one as done moves a new deal to "Contacted", and the tile
# "Activities per week" counts only them. Tasks and notes are not contacts; notes never appear in the agenda or the calendar.
KINDS = ["Call", "Visit", "Meeting", "Letter", "Task", "Note"]
# Choices for customers and campaigns. The order of CAMPAIGN_STATES also sorts the campaign list (drafts first).
CUSTOMER_KINDS = ["Owner", "Property manager", "Cooperative", "Company"]
# Campaign channels (owner's wish of 4.12.2026, decision E-063): Phone is gone, because calling owners who did not ask for it is a
# cold call. OLD_CHANNELS are still read from older workspaces and shown for those campaigns, but not offered for new ones.
CHANNELS = ["Letter", "Flyer", "Door to door", "Event", "Social media ads", "Search ads", "Newspaper ad", "Bill insert"]
OLD_CHANNELS = ["Phone"]
CAMPAIGN_STATES = ["Draft", "Planned", "Running", "Done"]
# Sort orders of the lead list; the first one is the default.
ORDERS = ["Rank in building type", "Rank overall", "Likelihood × roof"]
RADII = [1, 2, 5, 10, 20]                 # km, straight line
LEAD_PAGE = 25                            # rows per page of the lead list; older workspaces may hold a "per_page" setting, no longer read
# Optional parts of each row in the lead list; the user picks them under "Columns", and the choice is kept in the workspace.
LEAD_COLUMNS = ["Type and year", "Roof", "Signals", "Status", "Next step"]
# On the sales home unless the user changes it: two per row, so the agenda sits above the alerts and the pipeline above the leads, and
# below them the won value by month and sales velocity (owner's wish of 4.12.2026, decision E-062).
SALES_TILES = ["Agenda", "Sales pipeline", "Alerts", "Next best leads", "Won value by month", "Sales velocity"]
# Further tiles the user can add to the sales home.
SALES_EXTRA = ["Installations per year", "Leads by strength and type", "Activities per week", "Pipeline value by stage", "Won and lost by month", "Strong leads by area", "Days in stage", "Strong leads by heating"]
# The same for the marketing home: the default tiles, then the optional ones. TILES and MTILES (section Home) map each name to the
# function that draws the tile. Marketing (owner's wish of 4.12.2026, decision E-062): campaigns above their funnel, "Coming up" above
# "Where to go next", and the two money tiles below; the campaign alerts are an option.
MARKETING_TILES = ["Campaigns", "Coming up", "Campaign funnel", "Where to go next", "Marketing spend by month", "Cost and deal value by campaign"]
MARKETING_EXTRA = ["Alerts", "Installations per year", "Solar share by area", "Leads by strength and type", "Heat pump added recently by area", "Expected installations by area",
                   "Untapped roof potential by area", "Buildings without PV by period"]
# Tiles renamed since App 4: old name -> new name. home() reads a saved choice through this map, so an older workspace keeps the tile.
TILE_NAMES = {"Heating replaced recently by area": "Heat pump added recently by area", "Revenue by month": "Won value by month"}
# Longest text the workspace accepts in one field (workspace_rules, _is_text). Every text field that is saved in the workspace takes
# this limit, so that a workspace the app exported can always be imported again (independent app test of 4.12.2026, A-01: a note of
# 20'000 characters made the whole export unreadable).
MAX_TEXT = 10_000
# CHF per contact: the starting value of "Cost per contact" when a channel is chosen; the user overwrites it with their own figure.
# Letter, door to door and event are assumptions of the project. The five channels added in App 5.3.0 come from public prices
# (researched on 5.12.2026, decision E-063), without VAT: flyer, Swiss Post PromoPost CHF 152.50 to 172.50 per 1'000 plus printing an A5
# flyer at about 3.5 Rappen (onlineprinters.ch); social media ads, about CHF 15 to 20 per 1'000 views in Switzerland (frenz.ch, 22 May
# 2026); search ads, CHF 3.07 per click for energy keywords in Switzerland (studio351.ch, March 2026); newspaper ad, a quarter page in
# a regional paper of Tamedia divided by its readers, about 4 to 7 Rappen (Tamedia media data 2026); bill insert, printing only, since
# the utility's bill is sent anyway (onlineprinters.ch). A contact is one owner reached once; for ads one view or one click.
CHANNEL_COST = {"Letter": 2.5, "Flyer": 0.2, "Door to door": 12.0, "Event": 20.0, "Social media ads": 0.02, "Search ads": 3.0, "Newspaper ad": 0.05,
                "Bill insert": 0.04, "Phone": 6.0}
# What one contact is on each channel, and where its default cost comes from, for the help of the cost field: the help said "one
# owner" and "public price lists" for every channel (independent test of App 5.3.0, K2 and U6).
CHANNEL_UNIT = {"Letter": "per letter", "Flyer": "per flyer", "Door to door": "per visit", "Event": "per guest", "Social media ads": "per ad view",
                "Search ads": "per click", "Newspaper ad": "per reader", "Bill insert": "per insert", "Phone": "per call"}
CHANNEL_PRICED = {"Flyer", "Social media ads", "Search ads", "Newspaper ad", "Bill insert"}
# What a default covers, where the channel name alone does not say it, for the help of the cost field. The letter is a full cost: postage alone
# is less (Swiss Post, B mail in bulk from 350 letters: CHF 0.63 for a standard letter up to 100 g).
CHANNEL_NOTE = {"Letter": "It is the full cost of one letter: printing, envelope, addressing and postage (Swiss Post B mail in bulk alone from CHF 0.63)."}
# Channels that cannot be aimed at single buildings: PromoPost flyers go to every letterbox of an area, ads to whoever sees or clicks
# them, bill inserts to every customer of the utility. For these channels a campaign plan takes a random pick of the target as its contacts
# (page_campaigns). Taking the best-ranked buildings would credit these channels with an aim they do not have.
CHANNEL_UNTARGETED = {"Flyer", "Social media ads", "Search ads", "Newspaper ad", "Bill insert"}
NEW_BUILD_YEARS = 3    # a building counts as a new build if it was built in the last three years before the reference date
ROOF_FACTOR = 2.0      # roof data above this multiple of the footprint probably include neighbouring roofs (assumption)
MAX_DOTS = 20_000      # clickable dots on one map: a limit of our own, so that the browser keeps the map responsive
ROOM_MIN = 10          # kWp of unused roof from which a building with PV counts as a lead for expansion (view "Best leads for PV expansion")
# Swiss VAT of 8.1 %, as a factor on prices without VAT (used for the cost of a system in calculation()).
VAT = 1.081
# Defaults of the calculation for the owner, each with its source (read on 1 Dec 2026).
SOURCES = {"subsidy": "**Default:** the federal one-off payment in force today, by power share: CHF 360 per kW up to 30 kW, CHF 300 from 30 to 100 kW and CHF 250 above. "
                       "For systems that start operating from 1 April 2027 the first two shares get CHF 400 and 340, the share above 100 kW stays at 250: "
                       "enter the higher figure if the system starts later, e.g. CHF 400 for a system up to 30 kW.\n\n"
                       "**Source:** Energy Promotion Ordinance, Annex 2.1; Federal Council decision of 25 Nov 2026 with the SFOE's explanatory report; Pronovo.",
           "own": "**Default:** 35 % for a 15 kW system on a house, 47 % for 60 kW in a multi-family building, which assumes that the tenants buy the solar power (a self-consumption community, ZEV or LEG). "
                  "A larger system than suggested lowers the default, because the building uses about the same electricity. Higher with a heat pump, a battery or an electric car.\n\n"
                  "**Source:** Swiss Federal Office of Energy, report on the Energy Ordinance, 19 Feb 2025.",
           "cost": "**Default:** CHF 1'628 per kW plus CHF 5'278, for large systems at most CHF 681 per kW plus CHF 76'265, plus 8.1 % VAT.\n\n**Source:** price monitoring study 2025, EnergieSchweiz, 3 Aug 2026.",
           "feed_in": "**Default:** 8 Rp/kWh, an assumption for 2027 that lies between what the two largest grid operators pay. EKZ, which supplies more "
                      "than half of the canton's residential buildings, pays the market price, at least the legal minimum of 6 Rp/kWh for systems under "
                      "30 kW (from 30 kW with self-consumption 180 ÷ kW, e.g. 3 Rp at 60 kW), plus up to 3 Rp in winter and 0.5 Rp in summer for the "
                      "guarantees of origin. ewz in the city of Zurich pays 12.91 Rp on average. All without VAT. Enter your grid operator's rate if you know it.\n\n"
                      "**Source:** Energy Ordinance, Art. 12a; EKZ feed-in tariffs 2027; ewz feed-in remuneration 2027 (pv magazine, 19 Nov 2026).",
           "tax": "**Tax rate:** the owner's marginal rate. In the canton of Zurich the investment after the subsidy is deductible. Enter 0 to leave it out.\n\n**Source:** Zurich tax manual 30.4 and 30.8."}
# Two more defaults of the calculation: the feed-in remuneration in Rp/kWh (its source is SOURCES["feed_in"]) and the yearly running
# cost as a percentage of the investment.
ASSUMPTIONS = {"feed_in_rp": 8.0, "operating_share": 1.0}
# No background map: an empty map style, handed over as text, so that nothing is loaded from the internet
# "data:application/json," starts a data URL: the style is written into the address itself instead of being fetched from a server;
# quote() encodes the characters (braces, quote marks, spaces) that may not stand in an address as they are.
EMPTY_MAP_STYLE = "data:application/json," + quote(json.dumps({"version": 8, "sources": {}, "layers": []}))

# ----------------------------------------------------------------------------------------------------- design
# Colours, the style sheet, number and date formats, and small helpers that write pieces of HTML. Every page uses them.
# Each palette has a light and a dark variant; the shell picks the variant of the viewer's theme.

# ---- design: colours
# One blue, dark to light, for everything the model says; grey for context. Checked for both themes.
CLASS_COLOURS = {"light": {"Top 1%": "#0d366b", "Top 5%": "#1c5cab", "Top 10%": "#3987e5", "Top 20%": "#86b6ef", "Other": "#898781"},
                 "dark": {"Top 1%": "#cde2fb", "Top 5%": "#86b6ef", "Top 10%": "#3987e5", "Top 20%": "#1c5cab", "Other": "#898781"}}
# Five steps of blue for maps that show "fewer" to "more" (hotspot squares, areas); steps_legend() draws the matching legend.
RAMP = {"light": ["#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#0d366b"], "dark": ["#1c5cab", "#3987e5", "#6da7ec", "#9ec5f4", "#cde2fb"]}
# ACCENT: the blue of single-series charts, links and highlights. SUN: yellow for PV and for the chosen building. GREY: context.
ACCENT = {"light": "#2a78d6", "dark": "#3987e5"}
# Blue for small text on a blue tint, where ACCENT falls below 4.5:1 (WCAG AA): on the 10 % tint of the strong leads box 5.3:1 in light
# and 6.5:1 in dark, against 3.9:1 and 4.5:1 for ACCENT (independent test of App 5.4.0, N2; computed on 5.12.2026).
ACCENT_INK = {"light": "#1f63b8", "dark": "#6aa6f2"}
SUN = "#f2b632"
GREY = "#898781"
# Small grey dots on maps: buildings shown for orientation, not as leads.
CONTEXT_DOT = {"light": "#c3c2b7", "dark": "#52514e"}
# One meaning per colour, everywhere. Blue: what the model says, and what is planned. Grey: not started, context. Violet, light
# to dark: a deal moving on (contacted to negotiation). Green: won, done, running. Red: lost, overdue. Amber: needs attention.
# Yellow: has PV, this building; the building chosen on a map is yellow with a ring in the text colour. Checked for both themes, with and without colour-vision deficiency; a label always goes with it.
STAGE_PALETTE = {"light": {"New": "#b4b2aa", "Contacted": "#c2b4f0", "Qualified": "#a08ae6", "Site visit": "#7f60d6", "Offer": "#5f3dba", "Negotiation": "#3f2284", "Won": "#2fa866", "Lost": "#c9372f"},
                 "dark": {"New": "#a8a69f", "Contacted": "#5a3aa8", "Qualified": "#7654ca", "Site visit": "#9474de", "Offer": "#b49fee", "Negotiation": "#d9cdfb", "Won": "#2fa866", "Lost": "#f0756b"}}
# Signal colours by meaning: bad (red), warn (amber), good (green), info (blue), off (grey).
SIGNAL_PALETTE = {"light": {"bad": "#c9372f", "warn": "#c98a0b", "good": "#2fa866", "info": "#2a78d6", "off": "#b4b2aa"}, "dark": {"bad": "#f0756b", "warn": "#e0a62a", "good": "#2fa866", "info": "#3987e5", "off": "#a8a69f"}}
STAGE_COLOURS, SIG = STAGE_PALETTE["light"], SIGNAL_PALETTE["light"]   # replaced by the palette of the theme in the shell
# Campaign status -> key of SIGNAL_PALETTE: drafts and finished campaigns grey, planned ones blue, running ones green.
STATE_KEYS = {"Draft": "off", "Planned": "info", "Running": "good", "Done": "off"}
# Fixed card, surface and text colours per theme, for what the style sheet cannot reach: outlines of map dots, chart strokes and chart text.
TOKENS = {"light": {"card": "#ffffff", "surface": "#fcfcfb", "ink": "#31302c"}, "dark": {"card": "#171614", "surface": "#171614", "ink": "#e8e6e1"}}
# Number format of Altair charts in Swiss style: apostrophe as thousands separator (9'387), point as decimal mark, CHF as currency.
SWISS = alt.Locale(number=alt.NumberLocale(decimal=".", thousands="'", grouping=[3], currency=["CHF ", ""]))


# ---- design: style sheet
def style(theme: str) -> None:
    """Writes the app's style sheet into the page. The shell calls it once per run with the viewer's theme ("light" or "dark")."""
    # Surfaces, lines and muted text are mixed from the current text colour, so they are right in the light and in the dark theme.
    # The classes of the style sheet: sf-brand and sf-logo (sidebar title), sf-nav (menu headings), sf-head, sf-title and sf-sub
    # (page title), sf-pill and sf-dot (labels), sf-kpis and sf-kpi (key figure tiles; .alert, .warn
    # and .good colour the value; all tiles share one frame since App 5.3.0), sf-h (card heading), sf-facts and sf-fact (fact boxes), sf-point (talking points and reasons),
    # sf-note and sf-legend (grey notes), sf-table, sf-tl (timeline), lh, sf-i and sf-infobox (the (i) button and its box).
    # Doubled braces {{ }} are the literal braces of CSS inside the f-string. Where the browser supports CSS anchor positioning
    # (@supports at the end), the box opens under its (i) button and flips when there is no room; elsewhere it opens centred.
    # Eighth app test (4.12.2026), at 1440 px with the sidebar open and at 375 px:
    #   - A key figure's label (.sf-kpi .l) wraps onto a second line instead of ending in "…": labels such as "Cost per likely
    #     installer" were cut to "COST PER LIKELY …". The (i) button stays next to the label, because .lh keeps both in one flex
    #     row and the label shrinks first (min-width 0). Values and notes keep the "…": their title attribute shows the full text.
    #   - The (i) box is at least 260 px wide (never more than the window minus 32 px): next to the right edge of the window it
    #     shrank to 163–202 px. Its margin keeps 16 px from the window edge on the side it grows towards (the flip mirrors the
    #     margin), and --sf-screen, the last fallback, places it 16 px from the left edge where neither side has room (phones).
    #   - At 640 px and less the page starts below Streamlit's top bar (60 px high and opaque there), which otherwise covered the
    #     page title and its (i) button.
    #   - Tenth app test (375 px): a tall box of a key figure in the middle of the screen found no room above or below its button and
    #     opened mostly outside the window. At 640 px and less every box sits fixed under the top bar, as wide as the screen less
    #     16 px each side, and scrolls if it is taller than the screen. Tables scroll sideways ("Compare budgets" was 363 px wide in
    #     342 px), and segmented controls wrap (Lead strength hid "All" or "Top 1%").
    #   - The one box in the sidebar (data sources, in the footer) always opens above its button. The footer is the end of the
    #     sidebar, so its button sits low in the window and the room is above. The flip does not help there: once the sidebar is
    #     scrolled, Chrome tests the fallbacks as if it were not, finds no room on either side and keeps the box below the button,
    #     where it ran 318 px past the bottom of a phone screen (measured 4.12.2026, 375 px).
    st.html(f"""<style>
    :root {{ --sf-card:color-mix(in srgb, currentColor 2.5%, transparent); --sf-line:color-mix(in srgb, currentColor 15%, transparent); --sf-muted:color-mix(in srgb, currentColor 62%, transparent);
             --sf-soft:color-mix(in srgb, currentColor 6%, transparent); --sf-accent:{ACCENT[theme]}; --sf-accent-ink:{ACCENT_INK[theme]}; --sf-bad:{SIGNAL_PALETTE[theme]['bad']}; --sf-warn:{SIGNAL_PALETTE[theme]['warn']}; --sf-good:{SIGNAL_PALETTE[theme]['good']}; }}
    .block-container {{ padding-top: 4rem; padding-bottom: 3rem; max-width: 1500px; }}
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
    /* Key figures: each tile spans three rows of the row's grid (label, value, note) and shares them through a subgrid, so the
       values of one row stay on one line even when a label or a note wraps onto a second line in a narrow tile. */
    .sf-kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); column-gap:12px; row-gap:0; margin:2px 0 2px; }}   /* 2px + the tiles' 12px = the old 14px */
    .sf-kpi {{ border:1px solid var(--sf-line); border-radius:12px; padding:12px 16px 11px; background:var(--sf-card); min-width:0;
               display:grid; grid-row:span 3; grid-template-rows:subgrid; row-gap:0; align-content:start; margin-bottom:12px; }}
    .sf-kpi .l {{ font-size:.7rem; letter-spacing:.06em; text-transform:uppercase; color:var(--sf-muted); overflow-wrap:break-word; }}
    .sf-kpi .v {{ font-size:1.5rem; font-weight:680; line-height:1.25; margin-top:3px; letter-spacing:-.01em; font-variant-numeric:tabular-nums; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
    .sf-kpi .s {{ font-size:.8rem; color:var(--sf-muted); margin-top:1px; overflow-wrap:break-word; }}
    .sf-kpi.alert .v {{ color:var(--sf-bad); }}
    .sf-kpi.warn .v {{ color:var(--sf-warn); }}
    .sf-kpi.good .v {{ color:var(--sf-good); }}
    .sf-h {{ font-size:.98rem; font-weight:650; margin:2px 0 6px; display:flex; justify-content:space-between; align-items:baseline; gap:10px; }}
    .sf-h span {{ font-size:.78rem; font-weight:400; color:var(--sf-muted); }}
    .sf-facts {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); grid-auto-rows:1fr; gap:10px; }}   /* 1fr: every row as high as the highest, so all boxes match (D-8) */
    .sf-fact {{ background:var(--sf-soft); border-radius:10px; padding:9px 12px; min-width:0; }}
    .sf-fact .l {{ font-size:.68rem; letter-spacing:.06em; text-transform:uppercase; color:var(--sf-muted); }}
    .sf-fact .v {{ font-size:.98rem; font-weight:600; margin-top:1px; overflow:hidden; text-overflow:ellipsis; }}
    .sf-fact .s {{ font-size:.78rem; color:var(--sf-muted); }}
    /* Tile "Sales velocity" (decision E-062): the result in green, then its four figures in one row with the operators between them. */
    .sf-velo .v {{ font-size:1.7rem; font-weight:680; color:var(--sf-good); font-variant-numeric:tabular-nums; letter-spacing:-.01em; line-height:1.2; }}
    .sf-velo .s {{ font-size:.8rem; color:var(--sf-muted); margin:1px 0 12px; }}
    .sf-formula {{ display:flex; flex-wrap:wrap; align-items:stretch; gap:6px; }}
    .sf-formula .sf-fact {{ flex:1 1 92px; }}
    .sf-formula .op {{ align-self:center; color:var(--sf-muted); font-size:1.05rem; }}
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
    .lh {{ display:flex; align-items:center; gap:5px; min-width:0; }}
    .lh .l {{ min-width:0; }}
    .sf-i {{ flex:0 0 auto; width:18px; height:18px; padding:0; border:1px solid var(--sf-muted); border-radius:50%; background:transparent; color:var(--sf-muted);
             font-family:inherit; font-size:.68rem; font-weight:700; font-style:normal; line-height:1; cursor:pointer; display:inline-flex; align-items:center; justify-content:center; }}
    .sf-i:hover {{ color:var(--sf-accent); border-color:var(--sf-accent); }}
    .sf-i:focus-visible {{ outline:2px solid var(--sf-accent); outline-offset:2px; }}
    .sf-infobox {{ min-width:min(260px, calc(100vw - 32px)); max-width:min(400px, calc(100vw - 32px)); padding:10px 12px; border:1px solid var(--sf-line); border-radius:10px; background:{TOKENS[theme]['card']};
                   color:{TOKENS[theme]['ink']}; font-size:.875rem; font-weight:400; line-height:1.5; text-align:left; text-transform:none; letter-spacing:normal;
                   white-space:normal; box-shadow:0 8px 28px rgba(0,0,0,.22); }}
    .sf-infobox p {{ margin:0 0 8px; }}
    .sf-infobox p:last-child {{ margin:0; }}
    .sf-infobox b {{ font-weight:600; }}
    /* Streamlit's own tooltips (help= of a widget) look exactly like the (i) boxes (owner's review of 4.12.2026): the same width, type
       size, line height, space between paragraphs, colours, border and shadow. Measured in Streamlit 1.67 before: 672 px wide, 14 px
       type, 16 px between paragraphs, at most 300 px high. Its text keeps Streamlit's 14 px (.875rem, set inline), so the (i) boxes
       take that size too. The box may grow to 70 % of the window, because a narrower box needs more height for the same text. The
       selector names the element (div) as well, so that it outranks Streamlit's own class. */
    div[data-testid="stTooltipContent"] {{ max-width:min(400px, calc(100vw - 32px)); max-height:min(70vh, 560px); padding:10px 12px; border:1px solid var(--sf-line);
                                          border-radius:10px; background:{TOKENS[theme]['card']}; color:{TOKENS[theme]['ink']}; box-shadow:0 8px 28px rgba(0,0,0,.22); }}
    div[data-testid="stTooltipContent"] [data-testid="stMarkdownContainer"] {{ margin-bottom:0; }}   /* Streamlit sets -16px against its own 16px under the last paragraph; with 0 there it cut the last line */
    div[data-testid="stTooltipContent"] p {{ font-size:inherit; line-height:1.5; margin:0 0 8px; }}
    div[data-testid="stTooltipContent"] p:last-child {{ margin:0; }}
    div[data-testid="stTooltipContent"] strong {{ font-weight:600; }}
    @position-try --sf-screen {{ top:anchor(bottom); bottom:auto; left:16px; right:auto; margin:6px 0 0; }}
    @supports (position-anchor: --a) {{
      .sf-infobox {{ inset:auto; margin:6px 16px 0 0; top:anchor(bottom); left:anchor(left); position-try-fallbacks:flip-block, flip-inline, flip-block flip-inline, --sf-screen; }}
      [data-testid="stSidebar"] .sf-infobox {{ top:auto; bottom:anchor(top); margin:0 16px 6px 0; position-try-fallbacks:none; }}
    }}
    @media (max-width: 640px) {{
      .block-container {{ padding-top: 4.5rem; }}
      .sf-infobox {{ position-try-fallbacks:none; inset:auto; top:72px; bottom:auto; left:16px; right:16px; margin:0; min-width:0; max-width:none;
                     max-height:calc(100dvh - 96px); overflow-y:auto; }}
      .sf-table {{ display:block; overflow-x:auto; }}
      [data-testid="stButtonGroup"] > div {{ flex-wrap:wrap; }}
    }}
    </style>""")


# ---- design: number and date formats
def fmt_int(x) -> str:
    """Whole number with the Swiss thousands separator, e.g. 9387.4 -> "9'387"; "–" for a missing or infinite value."""
    # A missing (NaN) or infinite value has no whole number; the independent app test of 4.12.2026 (A-12) crashed the calculator
    # with an investment of 1.7e308 CHF per kWp, whose net cost overflowed to infinity.
    v = float(x)
    if not math.isfinite(v):
        return "–"
    # Round first (9387.6 -> 9388), then group with "," and turn the commas into apostrophes.
    return f"{int(round(v)):,}".replace(",", "'")


def fmt_roof_kwp(x) -> str:
    """Roof potential of one building in whole kWp; below 1 kWp as "under 1 kWp", because 0.8 would round to "1 kWp" while the
    reasons call it less than 1 kWp; "–" if the roof has no data."""
    # e.g. 12.4 -> "12 kWp", 0.8 -> "under 1 kWp", missing -> "–".
    return "–" if not known(x) else (f"{fmt_int(float(x))} kWp" if float(x) >= 1 else "under 1 kWp")


def fmt_count(x: float, like: float | None = None) -> str:
    """Expected counts: whole numbers from 10 upwards, one decimal below. `like` sets the style by another number: the centre of a
    range, or in kpi_random() the larger of the two numbers set side by side."""
    # e.g. 12.6 -> "13", 3.44 -> "3.4"; with like=12.0 the low end 8.2 of a range shows as "8", in the style of its centre. Under 1 two
    # decimals, e.g. 0.049 -> "0.05", so that a tiny area does not show "0.0 vs 0.0 at random · 2.7×".
    ref = x if like is None else like
    return fmt_int(x) if ref >= 10 else (f"{x:.1f}" if ref >= 1 else f"{x:.2f}")


def fmt_mwp(kwp: float) -> str:
    """A total capacity from kWp: whole kWp below 1'000 kWp, MWp from there, GWp for whole territories."""
    # e.g. 46.2 kWp -> "46 kWp", 1'260 kWp -> "1.3 MWp", 2'400'000 kWp -> "2.40 GWp". Below 1'000 kWp in kWp, because one decimal of
    # MWp wrote the 46 kWp of four leads as "0.0 MWp" (eighth app test). The limit is checked on the rounded value, so 999.6 kWp
    # becomes "1.0 MWp" and never "1'000 kWp".
    # The GWp limit on the rounded MWp as well, so that 999'960 kWp shows as "1.00 GWp" and not as "1000.0 MWp".
    # 1e6 is 1'000'000 kWp, that is 1 GWp.
    if kwp >= 1e6 or round(kwp / 1000, 1) >= 1000:
        return f"{kwp / 1e6:.2f} GWp"
    return f"{kwp / 1000:.1f} MWp" if round(kwp) >= 1000 else f"{fmt_int(kwp)} kWp"


def fmt_chf(x: float, short: bool = False) -> str:
    """An amount in francs, e.g. 84'350 -> "CHF 84'350". `short` for narrow places (pipeline strip, board columns): thousands as "k"
    from CHF 10'000 and millions as "M" from CHF 1'000'000, e.g. "CHF 84k", "CHF 1.2M"."""
    v = float(x)
    # The limits are tested on the rounded value, so 999'700 becomes "CHF 1.0M" and never "CHF 1'000k" (independent test of 4.12.2026).
    if short and math.isfinite(v) and abs(round(v / 1000)) >= 1000:
        return f"CHF {v / 1e6:.1f}M"
    if short and math.isfinite(v) and abs(v) >= 1e4:
        return f"CHF {fmt_int(v / 1000)}k"
    return f"CHF {fmt_int(v)}"


def fmt_amount(x: float) -> str:
    """A franc amount without "CHF": with Rappen below CHF 100 where it has them, else whole francs, e.g. 0.4 -> "0.40", 2.5 -> "2.50",
    75 -> "75", 3'701.2 -> "3'701"."""
    # In whole francs the cheap channels read "Cost 0" and "CHF 0 per likely installer" (independent test of App 5.3.0, U3).
    v = float(x)
    # round(v, 2) != round(v): rounded to Rappen, the amount is not a whole franc. Both sides are rounded, so an amount less than
    # half a Rappen from a whole franc counts as whole.
    if math.isfinite(v) and abs(v) < 100 and round(v, 2) != round(v):
        return f"{v:.2f}"
    return fmt_int(v)


def rappen(chf: float) -> int:
    """A cost per contact in whole Rappen, as the cost field shows it (two decimals), at least 1, e.g. 2.5 -> 250, 0.011 -> 1."""
    # The field shows two decimals, but a typed 0.011 or an imported 0.025 kept its third decimal: scenario() counted the contacts
    # with the rounded cost and added up the exact one, so CHF 100 at 0.011 bought 10'000 contacts for CHF 110 (independent test of
    # App 5.3.0, U2). Counting and spending now use the same Rappen.
    # f"{…:.2f}" writes the amount with two decimals, as the field shows it; float() reads that text back and
    # × 100 turns francs into Rappen; max(1, …) keeps at least one Rappen.
    return max(1, round(float(f"{float(chf):.2f}") * 100))


def fmt_n(n: int, noun: str, nouns: str | None = None) -> str:
    """A count with its noun, in the singular for exactly one: (1, "square") -> "1 square", (1008, "square") -> "1'008 squares".
    `nouns`: the plural where it is not the noun plus "s", e.g. "activities"."""
    # Legends and notes read "1 squares" or "1 buildings" without this (eighth app test).
    return f"{fmt_int(n)} {noun if n == 1 else (nouns or noun + 's')}"


def fmt_date(iso: str, weekday: bool = False) -> str:
    """One date format everywhere: 03.12.2026, or 'Thu 03.12.' in agendas."""
    # Undated activities carry an empty string.
    if not iso:
        return ""
    d = dt.date.fromisoformat(iso)
    # %a: the short weekday name (English under Python's default locale).
    return f"{d:%a %d.%m.}" if weekday else f"{d:%d.%m.%Y}"


def fmt_day(iso: str) -> str:
    """Today, Tomorrow or Yesterday, else the weekday with the date ("Thu 03.12."), counted from today's date."""
    # Days from today to the date: 0 today, 1 tomorrow, -1 yesterday.
    delta = (dt.date.fromisoformat(iso) - dt.date.today()).days
    return "Today" if delta == 0 else ("Tomorrow" if delta == 1 else ("Yesterday" if delta == -1 else fmt_date(iso, weekday=True)))


def known(x) -> bool:
    """True if `x` holds a value: not None, not pd.NA and not NaN. Used before a fact is formatted, because many register fields can be empty."""
    # None and pd.NA are tested by identity; pd.isna catches NaN and NaT.
    return x is not None and x is not pd.NA and not pd.isna(x)


def rgb(hex_colour: str) -> list[int]:
    """Hex colour to the list pydeck expects, e.g. "#2a78d6" -> [42, 120, 214]."""
    # Characters 1–2, 3–4 and 5–6 after the "#" are red, green and blue in base 16.
    return [int(hex_colour[i:i + 2], 16) for i in (1, 3, 5)]


# ---- design: HTML pieces and (i) boxes
def pill(text: str, colour: str | None = None) -> str:
    """A small rounded label as HTML, with a coloured dot in front if `colour` is given."""
    # The dot is an empty span with the colour as background (class sf-dot).
    dot = f"<span class='sf-dot' style='background:{colour}'></span>" if colour else ""
    return f"<span class='sf-pill'>{dot}{text}</span>"


# Info boxes (owner's wish of 4.12.2026: explanations go behind an (i), not into grey text under every figure). Native widgets have
# `help=`; the app's own HTML blocks (kpis, facts, section, head) get this small button instead. It opens an HTML popover: no
# JavaScript, opened by click, Enter or Space, closed by Esc or a click elsewhere, and drawn in the browser's top layer, so no card or
# column cuts it off. Streamlit's sanitizer (DOMPurify) keeps the attributes popover and popovertarget.
INFO_IDS = iter(range(10**9))   # ids of the boxes on one page; app.py runs from the top on every rerun, so they start at 0 again


def info(label: str, text: str) -> str:
    """HTML of an (i) button and its box with `text` (HTML written by the app; data inside it must go through esc()). Empty
    `text` gives an empty string, so callers can pass it unconditionally."""
    if not text:
        return ""
    # A fresh number links the button to its box (popovertarget = id of the box); the label names the box for screen readers.
    # next(INFO_IDS) takes the next number from the counter: 0 for the first box of a run, then 1, 2, …
    n, name = next(INFO_IDS), tip(label)
    # The button opens the box as a popover; anchor-name and position-anchor place the box at its button (style sheet, @supports).
    return (f"<button type='button' class='sf-i' popovertarget='sf-info-{n}' aria-label='About {name}' style='anchor-name:--sf-info-{n}'>i</button>"
            f"<div id='sf-info-{n}' popover class='sf-infobox' style='position-anchor:--sf-info-{n}'>{text}</div>")


def head(title: str, subtitle: str = "", chips: list[str] | None = None, about: str = "") -> None:
    """Page title with an optional grey subtitle and (i) box (`about`) on the left and pills (`chips`, HTML strings) on the right."""
    # The subtitle line only if there is a subtitle.
    sub = f"<div class='sf-sub'>{subtitle}</div>" if subtitle else ""
    # Left: title with its (i) button, subtitle below; right: the pills.
    st.html(f"<div class='sf-head'><div><div class='lh'><div class='sf-title'>{title}</div>{info(title, about)}</div>{sub}</div><div class='sf-chips'>{''.join(chips or [])}</div></div>")


def kpis(items: list[tuple]) -> None:
    """Tiles: (label, value, note[, kind[, about]]). kind: 'alert', 'warn', 'good' or '' colour the value; 'model'
    names figures from the model and looks like every other tile (App 5.3.0). about: text of the (i) box next to the label. An empty note leaves its line out."""
    # One tile per item: label with an optional (i) box, value, note. i[3] (kind) becomes a CSS class of the tile. The title
    # attributes repeat value and note as a tooltip, because a long text is cut off with "…"; tip() makes them safe there.
    # An item has three, four or five parts: len(i) > 3 and len(i) > 4 test whether `kind` and `about` are there before they are
    # read.
    st.html("<div class='sf-kpis'>" + "".join(
        f"<div class='sf-kpi {i[3] if len(i) > 3 else ''}'><div class='lh'><div class='l'>{i[0]}</div>{info(i[0], i[4]) if len(i) > 4 else ''}</div>"
        f"<div class='v' title='{tip(i[1])}'>{i[1]}</div>" + (f"<div class='s' title='{tip(i[2])}'>{i[2]}</div>" if i[2] else "") + "</div>"
        for i in items) + "</div>")


def facts(items: list[tuple]) -> None:
    """A grid of small fact boxes; each item is (label, value, note[, about]). about: text of the (i) box; an empty note leaves its
    line out."""
    # The same build as kpis(), smaller: label with an optional (i) box, value, and the note only if it is not empty.
    st.html("<div class='sf-facts'>" + "".join(
        f"<div class='sf-fact'><div class='lh'><div class='l'>{i[0]}</div>{info(i[0], i[3]) if len(i) > 3 else ''}</div><div class='v'>{i[1]}</div>"
        + (f"<div class='s'>{i[2]}</div>" if i[2] else "") + "</div>" for i in items) + "</div>")


def section(title: str, aside: str = "", about: str = "") -> None:
    """Heading of a card, with a short grey note on the right and an optional (i) box (`about`)."""
    # Title and (i) button on the left, the grey note in a span on the right (class sf-h).
    st.html(f"<div class='sf-h'><div class='lh'>{title}{info(title, about)}</div><span>{aside}</span></div>")


# ---- design: escaping and safe output
def esc(text) -> str:
    """Escapes &, < and > so that text from the data file or from the workspace is shown as text, not read as HTML."""
    # & first, so that the entities written afterwards are not escaped twice. Quote marks stay: this text goes into elements;
    # attributes use tip().
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def tip(text) -> str:
    """Text for a title attribute in single quotes: an apostrophe (9'387) would end it. Tags are dropped and text that is already
    escaped is read back first, so that the tooltip shows the text once, as the user typed it."""
    # Drop tags (<…>), turn entities back into characters, escape & < >, then write the apostrophe as &#39;.
    # e.g. "<b>9'387</b>" -> "9&#39;387".
    # The regular expression <[^>]*> matches one tag: a "<", then any characters except ">", then the closing ">".
    return esc(html.unescape(re.sub(r"<[^>]*>", "", str(text)))).replace("'", "&#39;")


def md_plain(text) -> str:
    """Text for a widget label or option. Streamlit reads these as Markdown (links and images included), so every punctuation mark is
    escaped with a backslash: a saved name such as "![x](http://…)" is then shown as typed and loads nothing."""
    # e.g. "Top 5% (new)" -> "Top 5\% \(new\)"; letters, digits and spaces stay as they are.
    return "".join("\\" + ch if ch in string.punctuation else ch for ch in str(text))


def csv_bytes(frame: pd.DataFrame) -> bytes:
    """A table as CSV for a download button (use as frame.pipe(csv_bytes)). A text cell that starts with =, +, -, @, a tab or a carriage
    return could run as a formula when the file is opened in a spreadsheet, so such cells get a leading apostrophe (CSV injection)."""
    # A copy, so that the caller's frame stays as it is.
    out = frame.copy()
    # Only text columns can hold such cells; numbers are written as they are.
    for col in out.columns:
        if not pd.api.types.is_numeric_dtype(out[col]):
            # map() runs the rule on every cell. v[:1] is the first character, "" for empty text (no error, unlike v[0]); a text
            # starting with a risky character gets the apostrophe, every other value stays as it is.
            out[col] = out[col].map(lambda v: "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v)
    # No index column (building numbers are a column where an export needs them); UTF-8 keeps umlauts.
    return out.to_csv(index=False).encode("utf-8")


# ---- design: widget state
def sticky(key: str, default):
    """Keeps a widget's value when the user leaves the page and comes back, and when the app itself changes the page
    (st.switch_page clears the state of every widget, those of the sidebar included). Use as key=sticky('name', default), without value=.

    Why without value=: the widget then takes its value from st.session_state[key] alone. A widget that got a default through
    value= and a value through the session state as well makes Streamlit log a warning (the project's page test fails on it). To set a
    widget from another page, use preset(), which writes into the same store."""
    # The steps over a page switch: while the page is shown, Streamlit has already put the user's latest value into
    # st.session_state[key] when the run starts, and the copy below (store[key] = …) keeps it. On another page the widget is
    # not drawn, and Streamlit forgets its key. When the page draws the widget again, the key is missing and is filled from the
    # store, so the widget shows the last value. sticky() runs before the widget is drawn, while its key may still be set.
    # _sticky: a plain dict in the session state. Streamlit clears widget keys when it switches pages, but not this dict.
    store = st.session_state.setdefault("_sticky", {})
    # The widget's key is gone (first run, or cleared by a page switch): restore the last value from the store, else the default.
    if key not in st.session_state:
        st.session_state[key] = store.get(key, default)
    # Copy the current value into the store, so that it survives the next page switch.
    store[key] = st.session_state[key]
    # Return the key, so that the call can stand in key=….
    return key


def app_flag(key: str) -> bool:
    """The value of a switch that holds for the whole app (key of a sticky() widget), read before the page draws it: the widget's own
    state if this run has it (the user just switched it), else the value kept by sticky(), else off."""
    # Needed because the shell builds the pool, which depends on both switches, before the page draws them; on a page without the
    # switches their keys are missing, and the value kept by sticky() still holds.
    # Two lookups, each with a fallback: .get(key, other) returns `other` when the key is missing.
    return bool(st.session_state.get(key, st.session_state.get("_sticky", {}).get(key, False)))


# ----------------------------------------------------------------------------------------------------- data
# Reading the data file, and the arithmetic behind expected numbers and ranks. The data file holds the model's results; the app only adds
# what depends on the user's choices: the rank within the chosen territory and sums of adoption rates over a selection. Every page uses this
# section. load(), ranks() and ranked_pool() are cached, so the heavy work runs once per data file and once per territory.
#
# ---- data: expected numbers
def expected(frame: pd.DataFrame) -> float:
    """Expected first installations in a selection over the next 12 months: each building's adoption rate (its class's observed
    rate, weighted by its probability within the class, see load()), summed.

    In plain words: a building with an adoption rate of 2 in 100 counts as 0.02 of an installation; 1'000 such buildings expect 20.
    This is the one expected number of the app on every page except whole areas, which use the area forecast (area_table). Until
    App 5.4.0 it also returned a range; since App 5.5.0 there is none (decisions E-064 and E-065)."""
    # e.g. three buildings with rates 0.02, 0.05 and 0.01 -> 0.08 expected installations.
    # sum() skips missing values: a building without a rate adds nothing instead of making the whole sum missing.
    return float(frame["rate"].sum())


def exp_text(frame: pd.DataFrame) -> tuple[str, str]:
    """The expected number of a selection and its note for a tile: the number, and "next 12 months". What the number means is in the
    tile's (i) box (about_expected). There is no range (decisions E-064 and E-065)."""
    # e.g. 12.4 -> ("12", "next 12 months").
    return fmt_count(expected(frame)), EXP_NOTE


# The note of every expected number outside the campaign plan, which names the 12 months in its label instead.
EXP_NOTE = "next 12 months"


def random_rate() -> float:
    """Average adoption rate of the territory's buildings without PV that the app counts (CTX.pool): what one building of a random pick
    is expected to bring. Every comparison with a random pick uses it (decision E-058, D-4), so that "Against a random pick" means
    the same on Leads, Audiences and Campaigns, whatever the selection or the campaign's target. Because it averages the same pool
    the pages count, all buildings of the territory together read exactly 1.0× (the project's page test checks that)."""
    # n buildings drawn at random from the pool expect n times this mean, so kpi_random() and the campaign plan set a selection
    # of n buildings against n × random_rate(). An empty pool gives 0, and kpi_random() then shows "–" instead of dividing by 0.
    return float(CTX.pool["rate"].mean()) if len(CTX.pool) else 0.0


def about_random() -> str:
    """The (i) box of "Against a random pick" on Leads, Audiences and Campaigns (decision E-058, D-4)."""
    where = "your territory" if CTX.has_territory else "the canton"
    return (f"<p><b>Basis:</b> as many buildings without solar panels picked at random in {where}, of which "
            f"{100 * random_rate():.1f} in 100 get a first system in 12 months.</p>")


def kpi_random(e: float, n: int) -> tuple:
    """Key figure "Against a random pick" for a selection of `n` buildings that expects `e` first installations: the ratio, and both
    numbers in the note. The same figure on every page (decision E-058, D-4).

    In plain words, the lift of the ranking: how many times as many first installations this selection is likely to bring as the
    same number of buildings drawn at random from the territory. 1.0× means the selection is no better than chance. In the canton,
    the demo audience "oil-heated houses 1946–1980" reads 1.2× and "best-ranked houses" 2.8× (counted for DEMO_AUDIENCES)."""
    # e.g. 50 expected among 1'000 buildings at an average rate of 0.02 -> random 20, "2.5×", note "50 vs 20 at random". Both numbers
    # take the style of the larger one, so that 26 is not set against 9.9 but against 10.
    r = n * random_rate()
    # A tile in the form kpis() reads: (label, value, note, kind, about); "–" and no note if there is nothing to compare with.
    return ("Against a random pick", f"{e / r:.1f}×" if r > 0 else "–", f"{fmt_count(e, max(e, r))} vs {fmt_count(r, max(e, r))} at random" if r > 0 else "", "model", about_random())


# ---- data: reading the data file and checking the data contract
def argument(name: str) -> str | None:
    """The value after a command-line option, or None. Options come after "--": streamlit run app.py -- --data other.parquet."""
    args = sys.argv[1:]
    # e.g. ["app.py", "--data", "x.parquet"] -> "x.parquet"; None if the option is missing or nothing follows it.
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None


def data_path() -> Path:
    """The data file: `--data <path>` if given (relative paths start at this file's folder), else data/solarfinder.parquet."""
    given = argument("--data")
    # A relative path is read from the folder of app.py, not from the working directory (see DATA_FILE).
    if given:
        return Path(given) if Path(given).is_absolute() else HERE / given
    return DATA_FILE


def meta_problems(meta: dict) -> list[str]:
    """Checks the metadata values the app computes with: dates, years and adoption rates. Returns one line per problem, none if all is well.
    tests/check_data.py runs this same function (it reads it from this file), so the app and the data check cannot disagree.
    Why: a year written as text, or an expected year without adoption rates, would otherwise give zeros on every page or fail on some page later."""
    def whole(v) -> bool:
        """True for a whole number; True and False are refused, although Python counts them as int."""
        return isinstance(v, int) and not isinstance(v, bool)

    def iso_date(v) -> bool:
        """True for a date written as YYYY-MM-DD: the text must read back unchanged, so "2026-1-5" fails."""
        try:
            return isinstance(v, str) and dt.date.fromisoformat(v).isoformat() == v
        except ValueError:
            return False

    # The three dates of the data file: building register (reference_date), PV register, and the facts per building.
    problems = [f"'{k}' is not a date such as 2026-11-18" for k in ("reference_date", "pv_register_as_of", "facts_as_of") if not iso_date(meta.get(k))]
    if not whole(meta.get("outcome_year")):
        problems.append("'outcome_year' is not a whole number")
    # The model ranks two building types (in the current data file "1–2 dwellings" and "3+ dwellings and other"); the app reads the first and the second by position.
    segments = meta.get("segments")
    if not (isinstance(segments, list) and len(segments) == 2 and all(isinstance(s, str) for s in segments) and segments[0] != segments[1]):
        problems.append("'segments' is not a list of the two building types the model ranks")
        segments = []
    # The new-build window in years, and the year of the signal "Neighbour got PV".
    if not (whole(meta.get("new_build_years")) and meta.get("new_build_years") >= 1):
        problems.append("'new_build_years' is not a whole number of 1 or more")
    if not whole(meta.get("pv_new_year")):
        problems.append("'pv_new_year' is not a whole number")
    # The newest buildings: their construction year, and which facts they take from the nearest building (building page).
    facts_new = meta.get("new_build_facts")
    if not (isinstance(facts_new, dict) and whole(facts_new.get("year_built")) and isinstance(facts_new.get("from_nearest_building"), list)):
        problems.append("'new_build_facts' does not name the construction year and the facts taken from the nearest building")
    rows = meta.get("rates")
    # An adoption rate is a count per 100 buildings: a number from 0 to 100 (the comparison also refuses NaN and infinity).
    good = isinstance(rows, list) and len(rows) > 0 and all(
        isinstance(r, dict) and isinstance(r.get("segment"), str) and isinstance(r.get("class"), str) and whole(r.get("outcome_year"))
        and isinstance(r.get("per_100"), (int, float)) and not isinstance(r.get("per_100"), bool) and 0 <= r["per_100"] <= 100 for r in rows)
    if not good:
        return problems + ["'rates' is not a list of adoption rates, each with segment, class, outcome_year and per_100 from 0 to 100"]
    # The year of the expected numbers needs the rate of the whole class (new builds included) for every building type and class;
    # a missing one would count as zero expected installations.
    # Keys of the whole-class rates; rows for new builds only (new_build True) or without them (False) are left out here.
    have = {(r["segment"], r["class"], r["outcome_year"]) for r in rows if r.get("new_build") is None}
    # The year of the expected numbers. The data file also lists earlier years (metadata "rates_range_years", for notebook 04); the app
    # no longer uses them since App 5.5.0 (decision E-065).
    y = meta.get("rates_expected_year")
    if not whole(y):
        return problems + [f"'rates_expected_year' ({y!r}) is not a whole number"]
    # Without valid building types there is nothing to check the rates against; that problem is already listed.
    # e.g. a missing 2024 rate for "Top 1%" of the second type adds "the adoption rates of 2024 lack 3+ dwellings and other Top 1%".
    gaps = [f"{s} {c}" for s in segments for c in CLASSES if (s, c, y) not in have] if segments else []
    if gaps:
        problems.append(f"the adoption rates of {y} lack " + ", ".join(gaps[:3]) + (" …" if len(gaps) > 3 else ""))
    return problems


# load() prepares what every page reads; the shell keeps its three results as CTX.df, CTX.meta and CTX.extras. The steps:
#   1. Check the file before using it: a readable parquet file, Solarfinder metadata, the schema version, the data contract
#      (REQUIRED_COLUMNS, REQUIRED_META) and the metadata values the app computes with (meta_problems()). The first check that
#      fails raises ValueError; the shell shows its message and stops, so no page runs on a broken file.
#   2. One row per building, with its unique building number as the index, a label and a lower-case text for the search.
#   3. Columns derived once for the whole canton: new build, the adoption rate of each building (class rate × own share × level,
#      see below), construction period, likelihood × roof, doubtful roof, listed, covered and set back.
#   4. extras: figures of the whole canton that several pages read (the PV share per municipality, the median yield per kWp and
#      others).
# None of this depends on the territory or the two switches, so one cached result serves every visitor and every setting; ranks()
# and the pool add what does depend on them.
# cache_resource: read once per data file and kept for all visitors; the spinner text shows while it runs.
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
    # pyarrow keeps metadata as bytes; b"solarfinder" is the key notebook 03 writes.
    raw = (table.schema.metadata or {}).get(b"solarfinder")
    if raw is None:
        raise ValueError("This parquet file carries no Solarfinder metadata. It was not written by notebook 03.")
    # The metadata are JSON text and must decode to a JSON object (a dict).
    try:
        meta = json.loads(raw.decode("utf-8"))
    except ValueError as problem:
        raise ValueError("Its Solarfinder metadata are not valid JSON.") from problem
    if not isinstance(meta, dict):
        raise ValueError("Its Solarfinder metadata are not a JSON object.")
    # The schema version must be a whole number of at least MIN_SCHEMA (_is_int is defined in section workspace).
    if not _is_int(meta.get("schema", 0)) or meta.get("schema", 0) < MIN_SCHEMA:
        raise ValueError(f"This data file has schema {meta.get('schema', 0)!r}. The app needs schema {MIN_SCHEMA} or later.")
    # The data contract: every column of REQUIRED_COLUMNS and every key of REQUIRED_META; the message names at most twelve.
    missing = [c for c in REQUIRED_COLUMNS if c not in table.schema.names] + [f"metadata '{k}'" for k in REQUIRED_META if k not in meta]
    if missing:
        raise ValueError("This data file lacks what the app reads: " + ", ".join(missing[:12]) + (" …" if len(missing) > 12 else ""))
    # Values the app computes with (dates, years, adoption rates): meta_problems().
    wrong = meta_problems(meta)
    if wrong:
        raise ValueError("This data file has metadata the app cannot compute with: " + " · ".join(wrong[:6]) + (" …" if len(wrong) > 6 else ""))
    # The file passed every check: convert it to a pandas table.
    frame = table.to_pandas()
    # Pages look a building up by its number and expect one row back, so the numbers must be filled in and unique.
    if frame.empty or frame["egid"].isna().any() or frame["egid"].duplicated().any():
        raise ValueError("It needs one row per building, each with its own building number (egid). This file has no rows, rows without a number or numbers that repeat.")
    # The label of a building: its address where a local data file has one, otherwise "Building <number>". The public data file has no
    # address column (decision E-048). `search` is the lower-case label for the search in the sidebar.
    building = "Building " + frame["egid"].astype(str)
    # astype(object): plain Python strings, whatever string type the file used.
    # fillna(building) gives a row without an address the text "Building <number>" of the same row.
    frame["label"] = (frame["address"].fillna(building) if "address" in frame.columns else building).astype(object)
    frame["search"] = frame["label"].str.lower()
    # Pages look buildings up by their building number (egid), so it becomes the index; the column stays as well.
    frame = frame.set_index("egid", drop=False)
    # No index name: the column "egid" and an index of the same name would clash in groupby and reset_index.
    frame.index.name = None
    # e.g. reference date "2026-11-18" -> 2026.
    ref_year = int(meta["reference_date"][:4])
    # Adoption rates per class and building type; where the data file has them, separately for new builds and all other buildings.
    # Key: (segment, class, outcome year, new build). new_build None stands for the whole class, new builds included. Value: share per year.
    rates = {(r["segment"], r["class"], int(r["outcome_year"]), r.get("new_build")): r["per_100"] / 100 for r in meta["rates"]}
    # The construction year as a float, so that a missing year is NaN and every comparison with it is False.
    year = frame["year_built"].astype("float64")
    # New build: built in the last NEW_BUILD_YEARS years before the reference date (the data file may state its own number of years).
    frame["new_build"] = (year > ref_year - meta.get("new_build_years", NEW_BUILD_YEARS)).fillna(False).to_numpy()
    # Each building's class rate in the year of the expected numbers: the rate of its segment and class, separately for new builds where
    # the file has that, else the rate of the whole class. Buildings with PV have no segment and get NaN.
    # keys: one (segment, class, new build) triple per building, in row order.
    keys = list(zip(frame["segment"], frame["class_segment"], frame["new_build"]))
    # The rate of (segment, class, year, new build) first, then the rate of the whole class (None); NaN if neither exists (buildings
    # with PV). e.g. a new build of class "Top 5%" takes the new-build rate of that class where the file has one.
    year_e = meta["rates_expected_year"]
    class_rate = np.array([rates.get((s, c, year_e, bool(n)), rates.get((s, c, year_e, None), np.nan)) for s, c, n in keys])
    level = float((meta.get("level") or {}).get("factor", 1.0))   # market level the expected numbers are set to; 1 = the adoption rates as observed
    # Each building's own share of its class rate (decision E-060, N-2 of the triage of 4.12.2026): its model probability divided by
    # the mean probability of all buildings in the canton that take the same rate (segment, class and, where the file has a separate
    # rate for them, new build or not). The class keeps its observed total, because the shares of a class average exactly 1, but
    # within the class a building counts by its probability. E.g. a class rate of 1.9 in 100 and a probability twice the class mean
    # give 3.8 in 100. Why: in the final test the fifths of the largest class ("Other", houses with 1–2 dwellings) got 0.5 to 3.0
    # first systems in 100, which one rate per class set to 1.9 for all; and sums per area now come within a few percent of the
    # area forecast on Areas (notebook 04, section 12).
    # own_rate: True where the data file has a separate rate for the building's class and its new-build status.
    own_rate = np.array([(s, c, year_e, bool(n)) in rates for s, c, n in keys])
    # same_rate: a text label per building that names the group sharing one rate: segment and class, then "all", or "True" or
    # "False" where new builds and the other buildings have rates of their own.
    same_rate = frame["segment"].astype(str) + "|" + frame["class_segment"].astype(str) + "|" + np.where(own_rate, frame["new_build"].astype(str), "all")
    p_ = frame["p_expected"].astype("float64")
    # groupby(same_rate).transform("mean"): the mean probability of each building's group, written into every row of the group
    # (one value per building, not one per group), so that p_ / mean_p below divides row by row.
    mean_p = p_.groupby(same_rate).transform("mean")
    # A building without a probability, or a group whose probabilities are all zero, keeps the plain class rate (share 1).
    frame["rate_share"] = (p_ / mean_p).where(mean_p > 0).fillna(1.0)
    # The shares are formed once over the whole canton, so a building's rate does not change with the territory or the switches.
    # Within each group they add up to the group's number of buildings (a building without a probability counts 1), so the group's
    # total stays what its measured class rate gives for that many buildings.
    # The adoption rate behind every expected number of lists, maps, audiences and campaigns: the class rate of the chosen year, times
    # the building's share of it, times the level.
    frame["rate"] = class_rate * frame["rate_share"] * level
    # The plain rate of the building's class, which the building page and the quick view name next to the building's own rate.
    frame["class_rate"] = class_rate * level
    # Construction period; buildings without a year of construction get "Unknown".
    # np.select takes the first condition that holds, so 1975 -> "1946–1980"; NaN meets none and becomes "Unknown".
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
    # Set back: moved to the end of the lead list (while "PV on the same plot: list last" is on) and of every campaign, and left out of the tile
    # "Next best leads".
    frame["set_back"] = (frame["covered"] | frame["pv_on_parcel"]).to_numpy()
    # Share of residential buildings with PV in each municipality, for talking points and reasons.
    # For each municipality, (s == "has_pv") marks its buildings True or False; the mean of such values is the share of True.
    by_municipality = frame.groupby("municipality")["stage"].agg(lambda s: float((s == "has_pv").mean()))
    # Figures derived once from the whole canton: PV share per municipality, median yield per kWp of roof potential (kWh), the rates and
    # the level, the number of new builds without PV, the 95th percentile of roof potential (a full roof bar in lists) and the share of
    # heat pumps per area.
    # yield_per_kwp: a roof potential of 0 makes the division infinite; replace() turns that into NaN, which median() skips.
    extras = {"pv_share_municipality": by_municipality.to_dict(), "yield_per_kwp": float((frame["roof_yield_kwh"] / frame["roof_potential_kwp"]).replace([np.inf, -np.inf], np.nan).median()),
              "rates": rates, "level": level, "new_builds": int((frame["new_build"] & (frame["stage"] == "no_pv")).sum()), "roof_p95": float(frame["roof_potential_kwp"].astype("float64").quantile(0.95)),
              "hp_share_area": frame.groupby("area")["heating_group"].agg(lambda s: float((s == "Heat pump").mean())).to_dict()}
    return frame, meta, extras


# ranks() gives the lead strength its reference. Notebook 03 ranked every building without PV of the canton within its building
# type (pct_segment: the smaller, the more likely). The app ranks again, because the buildings it compares differ: new builds
# count only while the user includes them, and a chosen territory is ranked on its own. Per building type: order the buildings
# by pct_segment, number them 1, 2, 3 … (ties in file order, so every rank occurs once and no class gets more than its share),
# and divide each rank by the number of buildings of the type, which gives the percentile that class_of() cuts into classes.
# Heritage-protected buildings are ranked whatever their switch says (counted() drops them later), so the switch does not change
# any building's class. with_ranks() then takes the territory or the canton columns, whichever CTX.scope names.
# cache_resource, not cache_data: the result is shared by all visitors and only read, so no run gets its own copy. Copies per run let
# the server's memory grow with every visit (measured 3.12.2026: about 150 MB more per new browser session).
@st.cache_resource(show_spinner=False, max_entries=12)
def ranks(path: str, modified: float, include_new: bool, column: str, chosen: tuple) -> pd.DataFrame:
    """Where a building stands among buildings of its type: in the canton and in the chosen territory. New builds only count
    if the user includes them, so the rank matches the lists. Read only: the frame is shared."""
    frame = load(path, modified)[0]
    # Only buildings without PV are ranked; new builds only if the user includes them.
    # `new_build.eq(False) | include_new`: with include_new True the second part holds for every row, so new builds stay in.
    base = frame[(frame["stage"] == "no_pv") & (frame["new_build"].eq(False) | include_new)]
    # One row per ranked building; the rank columns follow.
    out = pd.DataFrame(index=base.index)
    # Rank in the canton: the buildings of one segment ordered by the percentile the model gave them in the canton (pct_segment); "first"
    # gives ties different ranks. pct_canton = rank / size, e.g. rank 50 of 10'000 -> 0.005, which is in the Top 1 %.
    g = base.groupby("segment")["pct_segment"]
    # rank() counts upwards within each segment: the lowest percentile, the building the model rates best, gets rank 1.
    # transform("size") writes the number of buildings of its segment into every row.
    out["rank_can"], out["size_can"] = g.rank(method="first"), g.transform("size")
    out["pct_canton"] = (out["rank_can"] / out["size_can"]).astype("float64")
    # Rank in the territory: the same within the chosen municipalities or grid areas. Without a territory it equals the rank in the canton.
    # Buildings outside the territory get NaN (no rank in it).
    part = base if not column else base[base[column].isin(chosen)]
    gp = part.groupby("segment")["pct_segment"]
    # reindex(out.index) lines the territory's results up with the rows of `out` (every ranked building of the canton); rows that
    # `part` does not hold get NaN.
    out["rank_terr"], out["size_terr"] = gp.rank(method="first").reindex(out.index), gp.transform("size").reindex(out.index)
    out["pct_terr"] = out["rank_terr"] / out["size_terr"]
    return out


def class_of(pct: pd.Series) -> np.ndarray:
    """Lead strength class from a percentile within the building type: up to 1 % "Top 1%", up to 5 % "Top 5%", up to 10 % "Top 10%",
    up to 20 % "Top 20%", else "Other". Notebooks 03 and 04 cut the classes by rank, rounded half up (5 % of 1'010 buildings is 50.5, so
    ranks 1 to 51); comparing the percentile with the share puts at most one building per cut in the next lower class. With new builds
    included that is 5 of 190'490 leads (data version 10, project script 116); the filters use the same rule, so lists and classes agree."""
    # np.select takes the first condition that holds, so 0.03 -> "Top 5%"; NaN meets none and gets "Other" (with_ranks() then
    # removes that class again).
    return np.select([pct <= 0.01, pct <= 0.05, pct <= 0.10, pct <= 0.20], CLASSES[:4], default="Other")


def with_ranks(frame: pd.DataFrame) -> pd.DataFrame:
    """Adds the rank the user works with: `pct`, `rank`, `size` and `cls` refer to the territory or to the canton (CTX.scope), next
    to pct_canton, pct_terr and `strong`. Returns a new frame; buildings without a rank (PV, new builds left out) get NaN and no class."""
    # Used for the pool (ranked_pool()), for one building (one()) and for any other buildings a page ranks. A building outside
    # the ranking of this run (with PV, or a new build while they are left out) gets NaN in every rank column. In a territory a
    # building outside it gets NaN in pct, rank and size too, because it has no territory rank. NaN gets no class and is no strong
    # lead (NaN <= 0.05 is False).
    # The ranks of this run (shell: ranks() for the chosen territory), aligned to the frame's buildings; missing ones become NaN.
    r = CTX.ranks.reindex(frame.index)
    # local: a territory is chosen in the sidebar, so ranks and classes compare within it (decision E-065).
    local = CTX.scope == "territory"
    # pct, rank and size follow the chosen scope; pct_canton and pct_terr are kept for pages that need both.
    # assign() returns a copy with the new columns; .to_numpy() hands over the values in row order, which fits because `r` was
    # lined up with the frame's rows just above.
    out = frame.assign(pct_canton=r["pct_canton"].to_numpy(), pct_terr=r["pct_terr"].to_numpy(), pct=r["pct_terr" if local else "pct_canton"].to_numpy(), rank=r["rank_terr" if local else "rank_can"].to_numpy(),
                       size=r["size_terr" if local else "size_can"].to_numpy())
    out["cls"] = pd.Series(class_of(out["pct"]), index=out.index, dtype=object).where(out["pct"].notna(), None)   # no class for buildings outside the ranking (new builds left out, buildings with PV)
    # Strong lead: in the Top 5 % of the chosen scope (Top 1 % included).
    out["strong"] = (out["pct"] <= 0.05).to_numpy()
    return out


# Cached and shared like ranks().
@st.cache_resource(show_spinner=False, max_entries=12)
def room_ranks(path: str, modified: float, column: str, chosen: tuple) -> pd.DataFrame:
    """Where a building with PV stands by the room left on its roof (decision E-058, D-5): among buildings of its type with at least
    ROOM_MIN kWp of unused roof and roof data that are not doubtful, in the canton and in the chosen territory, the most room first. The
    two types are those the model ranks separately (1–2 dwellings, the rest), so that houses are not crowded out by large roofs.
    Heritage-protected buildings are ranked too, as in ranks(); the pages leave them out afterwards unless the user includes them."""
    frame = load(path, modified)[0]
    # The model scores only buildings without PV, so these buildings are ranked by their unused roof instead, in the same steps as
    # ranks() but the largest first. Less than ROOM_MIN kWp unused, or doubtful roof data, keep a building out.
    base = frame[(frame["stage"] == "has_pv") & (frame["expansion_kwp"] >= ROOM_MIN) & ~frame["doubtful_roof"]]
    # The model's segment from the building type (buildings with PV have no segment in the data file): 1 or 2 dwellings, or the rest.
    seg = pd.Series(np.where(base["building_type"].isin(TYPES[:2]), 0, 1), index=base.index)
    out = pd.DataFrame(index=base.index)
    # Rank in the canton: the most unused kWp first; "first" gives ties different ranks in file order. pct = rank / size, as for leads,
    # e.g. rank 30 of 6'961 houses -> 0.004, in the Top 1 %.
    room = base["expansion_kwp"].astype("float64")
    g = room.groupby(seg)
    out["rank_can"], out["size_can"] = g.rank(method="first", ascending=False), g.transform("size")
    out["pct_canton"] = out["rank_can"] / out["size_can"]
    # Rank in the territory: the same within the chosen municipalities or grid areas (NaN outside it); without a territory as in the canton.
    part = room if not column else room[base[column].isin(chosen)]
    # seg.loc[part.index]: the segment of each building in `part`, so that the groups line up with its rows.
    gp = part.groupby(seg.loc[part.index])
    out["rank_terr"], out["size_terr"] = gp.rank(method="first", ascending=False).reindex(out.index), gp.transform("size").reindex(out.index)
    out["pct_terr"] = out["rank_terr"] / out["size_terr"]
    return out


def room_pool() -> pd.DataFrame:
    """The buildings of the view "Best leads for PV expansion": buildings with PV and room to expand in the territory (room_ranks()), with
    `pct`, `rank` and `size` of the chosen scope (CTX.scope, as for leads), sorted by that percentile and then by unused kWp, so that both
    building types interleave. Heritage-protected buildings only if the user includes them (counted()). No class: the badge reads "Has PV"."""
    r, local = CTX.room, CTX.scope == "territory"
    # The territory's buildings that room_ranks() ranked (with PV and room to expand); counted() leaves out the protected ones
    # unless the user includes them.
    t = counted(CTX.territory[CTX.territory.index.isin(r.index)])
    rr = r.reindex(t.index)
    out = t.assign(pct=rr["pct_terr" if local else "pct_canton"].to_numpy(), rank=rr["rank_terr" if local else "rank_can"].to_numpy(),
                   size=rr["size_terr" if local else "size_can"].to_numpy(), cls=None)
    # Lowest percentile first; between equal percentiles the most unused kWp first (ascending=False for the second column).
    return out.sort_values(["pct", "expansion_kwp"], ascending=[True, False], kind="stable")


# Cached like ranks(); max_entries limits how many territories and settings stay in memory.
@st.cache_resource(show_spinner=False, max_entries=12)
def ranked_pool(path: str, modified: float, include_new: bool, include_protected: bool, column: str, chosen: tuple, scope: str) -> pd.DataFrame:
    """The pool of the pages (buildings without PV in the territory, with their ranks, best first), built once per data file, territory,
    setting of new builds and of heritage-protected buildings and scope, and shared by all visitors. Read only. The arguments are the
    cache key; the work itself reads CTX, which this run has set to exactly these values (territory from column and chosen, ranks,
    include_new, include_protected, scope)."""
    # no_pv() keeps the territory's buildings without PV, with_ranks() adds the ranks; the stable sort keeps ties in file order.
    return with_ranks(no_pv(CTX.territory)).sort_values("pct", kind="stable")


def counted(frame: pd.DataFrame) -> pd.DataFrame:
    """The buildings the app counts: heritage-protected buildings only if the user includes them (decision E-058, D-1). One value for
    the whole app, so that every page shows the same numbers for the same buildings."""
    # "listed" is set in load(): protected as a building, or through its location. Ranks are computed before this rule (ranks()), so a
    # building keeps its lead strength whether the switch is on or off.
    return frame if CTX.include_protected else frame[~frame["listed"]]


def no_pv(frame: pd.DataFrame) -> pd.DataFrame:
    """Buildings without PV that the app counts. New builds are left out unless the user includes them (the solar roof cadastre has no
    roof data for them yet), heritage-protected buildings too (counted())."""
    # The switch "Include new builds" keeps new builds; otherwise ~new_build removes them.
    return counted(frame[(frame["stage"] == "no_pv") & (CTX.include_new | ~frame["new_build"])])


# ---- data: distances, search and typical system size
def distance_km(lat: float, lon: float, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
    """Straight-line distance in km (haversine) from one point to many: `lats` and `lons` are arrays, so all buildings are measured
    at once."""
    # Haversine formula on a sphere with the Earth's mean radius of 6'371 km.
    p1, p2 = np.radians(lat), np.radians(lats)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lons - lon) / 2) ** 2
    # Central angle 2·arcsin(√a) times the radius; e.g. two points 0.01° of latitude apart are about 1.1 km apart.
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def find_buildings(text: str, limit: int = 8) -> list[int]:
    """Building numbers that match a search text, at most `limit`. Digits match the start of the building number; other text matches any
    part of the label (the address, where the data file has one)."""
    # Case does not matter: the search column is lower-case (load()).
    text = text.strip().lower()
    if not text:
        return []
    df = CTX.df
    # Digits: building numbers that start with them; other text: a plain part of the label (regex=False: "(" or "." match as typed).
    if text.isdigit():
        hits = df[df["egid"].astype(str).str.startswith(text)]
        # The building with exactly this number first, then the shorter numbers: in file order "201" would show eight longer numbers
        # and never building 201.
        hits = hits.assign(_n=hits["egid"].astype(str).str.len()).sort_values("_n", kind="stable")
    else:
        hits = df[df["search"].str.contains(text, regex=False)]
    # The first `limit` hits, as plain ints.
    return [int(e) for e in hits["egid"].head(limit)]


def pv_power(row: pd.Series) -> tuple[str, str]:
    """The registered power of a building with PV as (value, note) for the facts, e.g. ("12.0 kWp", ""). The register shows 0 kWp for two
    buildings ("not reported"), and for 422 more than 0.4 kWp per m² of footprint, which one roof cannot carry: such a plant probably
    covers several buildings (e.g. 558 kWp on a house of 162 m²)."""
    kwp = float(row["pv_kwp"]) if known(row["pv_kwp"]) else 0.0
    if kwp < 0.1:
        return "not reported", ""
    several = known(row["footprint_m2"]) and kwp > 0.4 * float(row["footprint_m2"])
    return f"{kwp:.1f} kWp", "registered plant, may cover several buildings" if several else ""


def default_size(row: pd.Series) -> float:
    """A typical system for this building: the median first installation of its type, at most what the roof carries."""
    # The suggested size of a deal (deal_kwp(), and through it the suggested deal value), the size in the deal form until the user
    # types one, and the starting size of the owner's calculation. The median first system of the type is the typical choice of
    # owners of such buildings; the room on the roof caps it.
    # The median first installation of this building type from the data file; 12 kWp if the file has none for the type.
    typical = CTX.meta["typical_kwp"].get(row["building_type"], {}).get("median_kwp", 12.0)
    # Room on the roof: the unused part for buildings with PV, the roof potential otherwise, the typical size if roof data are missing.
    room = float(row["expansion_kwp"]) if row["stage"] == "has_pv" and known(row["expansion_kwp"]) else (float(row["roof_potential_kwp"]) if known(row["roof_potential_kwp"]) else typical)
    # At least 1 kWp, rounded to 0.1 kWp.
    return float(max(1.0, min(round(room, 1), typical)))


def study_total(size: float) -> float:
    """The price study's total for a system of `size` kWp without VAT (SOURCES["cost"]): the smaller of 1'628 × size + 5'278 and
    681 × size + 76'265, as in the study's formula MIN(...; ...). The second line is lower from about 75 kWp on, e.g. 100 kWp cost
    CHF 144'400 and not 168'100."""
    return min(1628 * size + 5278, 681 * size + 76265)


def price_study(size: float) -> float:
    """Price per kWp including VAT by the price study (SOURCES["cost"]): study_total(size) × VAT / size; e.g. 10 kWp -> about
    CHF 2'330 per kWp. The calculator starts from it, since the owner pays the VAT."""
    return study_total(size) * VAT / size


def system_price(size: float) -> float:
    """What the installer takes in for a system of `size` kWp: the price study's total without VAT (study_total), rounded to
    CHF 100; e.g. 12 kWp -> CHF 24'800. 0 for no size. Computed from the total, not from a rounded price per kWp as in the calculator's
    field, because that made a larger system cost less at 19 sizes up to 200 kWp (independent test of 4.12.2026): the total grows with
    the size.

    The suggested value of a deal (decision E-062, owner's decision of 4.12.2026). Without VAT, since the installer passes the VAT on
    to the tax office. The owner's net investment is lower still by the federal one-off payment and the tax saving, but both go to the
    owner, so they are no part of the installer's revenue. The calculator keeps the owner's view, VAT included (price_study)."""
    # round(…, -2) rounds to the nearest hundred.
    return float(round(study_total(size), -2)) if size > 0 else 0.0


# ----------------------------------------------------------------------------------------------------- workspace
# Everything the user enters (the "workspace"). Customers: who decides about a building; one customer can hold several buildings. Deals:
# the sales case of one building (stage, owner, customer). Activities: calls, visits, meetings, letters, tasks and notes, with date, time
# and a done mark. Campaigns, audiences, saved views and settings. One dictionary in the browser session (st.session_state); save() also
# writes it to a JSON file after every change, but only if `--workspace` names one (see workspace_path).
# The empty workspace. ws() and an import start from a deep copy of it, so every part exists even if a file lacks it.
EMPTY = {"version": 1, "customers": {}, "deals": {}, "activities": {}, "campaigns": {}, "audiences": {}, "views": {}, "settings": {}}


# ---- workspace: checks for a workspace from outside
# Checks for a workspace that comes from outside the app: an imported file, or the workspace file named with --workspace. Such a file may
# be hand-edited, from an older version or broken; without these checks one wrong value would make a page fail later, again on every run.
# Each check returns True if the value is acceptable.
def _is_text(v) -> bool:
    """Text of at most 10'000 characters; the cap keeps a huge field from slowing every page."""
    return isinstance(v, str) and len(v) <= MAX_TEXT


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
    # e.g. "09:30" passes; "9:30", "24:00" and "09:60" fail.
    # isascii() and isdecimal() together allow only the digits 0 to 9: isdecimal() alone also accepts digits of other scripts.
    return v == "" or (isinstance(v, str) and len(v) == 5 and v[2] == ":" and v[:2].isascii() and v[:2].isdecimal() and v[3:].isascii() and v[3:].isdecimal() and int(v[:2]) < 24 and int(v[3:]) < 60)


def _is_int(v) -> bool:
    """A whole number; True and False are refused, although Python counts them as int."""
    return isinstance(v, int) and not isinstance(v, bool)


def _number(low: float, high: float):
    """A check for a finite number between `low` and `high` (True and False do not count as numbers)."""
    # Returns the check itself; math.isfinite refuses NaN and infinity.
    return lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and low <= v <= high


def _whole(low: int, high: int):
    """A check for a whole number between `low` and `high`: number inputs with whole-number limits refuse decimals."""
    return lambda v: _is_int(v) and low <= v <= high


def _among(options):
    """A check for one value from `options` (a text or a whole number, e.g. a stage or the rows per page)."""
    return lambda v: isinstance(v, (str, int)) and not isinstance(v, bool) and v in options


def _some_of(options):
    """A check for a list whose items all come from `options` (a multiselect refuses anything else)."""
    return lambda v: isinstance(v, list) and all(isinstance(x, str) and x in options for x in v)


def workspace_rules(heating: list[str]) -> dict:
    """For each part of the workspace: the fields the app reads, each with its default (used if the field is missing) and its check.
    `heating` lists the heating groups of the data file, which saved audiences and views may name."""
    # One table for every check: clean_workspace() walks it record by record. The defaults let a file of an older version, which
    # lacks newer fields, load complete; the choices come from the same lists the widgets offer (STAGES, KINDS, CHANNELS …), so a
    # choice made in the app always passes.
    # Shorthands: (default, check) pairs that many fields share.
    text, date, flag = ("", _is_text), ("", _is_date), (False, lambda v: isinstance(v, bool))
    # A list of building numbers (hand-picked buildings and recipients of a campaign).
    buildings = ([], lambda v: isinstance(v, list) and all(_is_int(x) for x in v))
    # Part -> field -> (default, check). Saved views use the widget keys of the lead filters (LEAD_DEFAULTS); LEAD_STATUS is defined
    # in section Sales · Leads.
    # _some_of_text is defined below this function; that works, because Python looks up a name only when the function runs.
    return {
        "customers": {"name": text, "kind": ("Owner", _among(CUSTOMER_KINDS)), "contact": text, "phone": text, "email": text, "note": text, "created": date, "demo": flag},
        # kwp and value may be None: nothing typed, so the app suggests a figure (deal_kwp(), deal_value()).
        # _number(0, 100_000)(v) first builds the check and then applies it to v.
        "deals": {"stage": ("New", _among(STAGES)), "owner": text, "customer": text, "kwp": (None, lambda v: v is None or _number(0, 100_000)(v)),
                  "value": (None, lambda v: v is None or _number(0, 1e9)(v)), "note": text, "lost_reason": text,
                  "created": date, "stage_since": date, "updated": date, "demo": flag},
        "activities": {"kind": ("Note", _among(KINDS)), "title": text, "date": date, "time": ("", _is_time), "egid": (None, lambda v: v is None or _is_int(v)), "customer": text,
                       "done": flag, "note": text, "auto": flag, "created": date, "demo": flag},
        "campaigns": {"name": text, "status": ("Draft", _among(CAMPAIGN_STATES)), "channel": ("Letter", _among(CHANNELS + OLD_CHANNELS)), "budget": (0, _number(0, 1e9)), "cost": (8.0, _number(0.01, 1e6)),
                      "start": date, "end": date, "target": ("Whole territory", _among(["Whole territory", "Areas", "Audience"])), "areas": ([], _some_of_text),
                      "audience": text, "manual": buildings, "recipients": buildings, "expected": (0.0, _number(0, 1e9)),
                      "launched": date, "deal_value": (0, _number(0, 1e9)), "demo": flag},
        "audiences": {"types": ([], _some_of(TYPES)), "built": ([], _some_of(BUILT[1:])), "heating": ([], _some_of(heating)), "strength": ("All", _among(STRENGTHS)),
                      "roof_min": (0, _whole(0, 500)), "new_ground": flag, "recent_heating": flag, "demo": flag},
        # (True, flag[1]): a yes/no field with the check of `flag` (its second part) but True as its default.
        "views": {"l_strength": ("Top 5%", _among(STRENGTHS)), "l_type": ([], _some_of(TYPES)), "l_status": ("Any", _among(LEAD_STATUS)), "l_built": ("Any", _among(BUILT)),
                  "l_heat": ([], _some_of(heating)), "l_roof": (0, _whole(0, 500)), "l_new": flag, "l_recent": flag, "l_newpv": flag, "l_covered": (True, flag[1]),
                  "l_order": (ORDERS[0], _among(ORDERS))},
    }


def _some_of_text(v) -> bool:
    """A list of names (the areas of a campaign may name areas outside the current territory)."""
    return isinstance(v, list) and all(_is_text(x) for x in v)


# Fields the app reads with .get(), so a record may lack them: they are checked if present but not added.
OPTIONAL_FIELDS = {"demo", "deal_value"}

# Settings the app reads, each with its check; other settings are kept as they are, since the app never reads them.
# "scope" (until App 5.4) and "per_page" (until App 5.3) are still checked so that older workspaces load, but no longer read.
SETTING_RULES = {"me": _is_text, "scope": _among(["My territory", "Canton"]), "per_page": _among([10, 25, 50]), "stall_days": _whole(3, 120),
                 "lead_cols": lambda v: _some_of(LEAD_COLUMNS)(v), "tiles_sales": _some_of_text, "tiles_marketing": _some_of_text, "agenda_view": _is_text,
                 "demo": lambda v: isinstance(v, bool)}


# clean_workspace() is the gate for every workspace from outside: the import in the sidebar and the file named with --workspace
# (ws()) both pass it before anything is used. Pages read most fields directly (a deal's stage, an activity's date), without
# checks of their own, so the checks happen once, here. The steps:
#   1. The data must be a dict with customers, deals and activities, else it is not a workspace.
#   2. Every record of every part: its key must be valid (a deal under its building number in digits, an id equal to its key, a
#      campaign id of the app's form); every known field it has must pass its check (workspace_rules()); a missing field gets
#      its default, except the optional ones; fields the app does not know stay as they are.
#   3. Saved views named like a built-in view get a new name; the settings the app reads are checked, the others kept.
# The first failed check raises ValueError and nothing is taken over: an import keeps the current workspace, and a workspace file
# that fails is renamed if possible (ws()) and the session starts empty. The incoming data are not changed; the result is built
# anew.
def clean_workspace(data, heating: list[str]) -> dict:
    """Checks a workspace from outside and returns it complete: every part present, every record with the fields the app reads (missing ones
    take their default). Raises ValueError, naming the first problem, if anything has a wrong type or value; nothing is then changed."""
    # The three parts every exported workspace has; without them the file is not a workspace.
    # For sets, `a <= b` means "every item of a is also in b"; set(data) is the set of the top-level keys of the file.
    if not isinstance(data, dict) or not {"customers", "deals", "activities"} <= set(data):
        raise ValueError("it is not a Solarfinder workspace (customers, deals and activities are missing)")
    # Start from a fresh copy of EMPTY (a JSON round trip is a deep copy), so that every part exists.
    out = json.loads(json.dumps(EMPTY))
    # Part by part, record by record, field by field.
    for part, fields in workspace_rules(heating).items():
        records = data.get(part, {})
        if not isinstance(records, dict):
            raise ValueError(f"'{part}' is not a set of entries")
        for key, record in records.items():
            # Keys: a deal is filed under its building number, written as digits; customers, activities and campaigns also carry their key as "id".
            # A deal key must be digits only and without a leading zero: str(int(key)) drops leading zeros, so such a key fails.
            if not isinstance(record, dict) or not _is_text(key) or (part == "deals" and not (key.isascii() and key.isdecimal() and str(int(key)) == key)):
                raise ValueError(f"an entry in '{part}' is not valid")
            if part in ("customers", "activities", "campaigns") and record.get("id", key) != key:
                raise ValueError(f"an entry in '{part}' carries another id than its key")
            # Campaign ids must have the form new_id("k") gives them, "k" and eight hex digits (e.g. "k3f9a01bc"): the calendar
            # and the marketing home find a clicked campaign by its nine characters. Another id would open the wrong campaign.
            if part == "campaigns" and not re.fullmatch(r"k[0-9a-f]{8}", key):
                raise ValueError("a campaign id is not one the app gives")
            # Unknown fields stay as they are; known fields that are missing get their default below.
            # {**record} copies the record, so the defaults go into the copy and the imported data stay as they came.
            clean = {**record}
            for name, (default, check) in fields.items():
                if name in record:
                    if not check(record[name]):
                        raise ValueError(f"the field '{name}' of an entry in '{part}' has a value the app cannot use")
                elif name not in OPTIONAL_FIELDS:
                    clean[name] = default   # a file exported by the app has every field, so its import is unchanged
            # The id always equals the key.
            if part in ("customers", "activities", "campaigns"):
                clean["id"] = key
            out[part][key] = clean
    # A saved view named like one of today's built-in views would be hidden behind it (tenth app test: a view "Heat pump added recently"
    # saved in App 4.4.1). It keeps its filters under the name with " (saved)", or " (saved 2)" and so on if that is taken too.
    # The names are collected into a list first, because Python does not allow a dict's keys to change while a loop runs over it.
    for name in [v for v in out["views"] if v in VIEWS]:
        new, i = f"{name} (saved)", 2
        while new in out["views"] or new in VIEWS:
            new, i = f"{name} (saved {i})", i + 1
        out["views"][new] = out["views"].pop(name)
    # Settings: check those the app reads; keep the others as they are.
    settings = data.get("settings", {})
    if not isinstance(settings, dict):
        raise ValueError("'settings' is not a set of entries")
    for name, check in SETTING_RULES.items():
        if name in settings and not check(settings[name]):
            raise ValueError(f"the setting '{name}' has a value the app cannot use")
    out["settings"] = dict(settings)
    return out



# ---- workspace: storage and settings
def workspace_path() -> Path | None:
    """Where entries are saved. Default: nowhere, they live in the browser session only. On Streamlit Community Cloud all visitors
    share one file system, so a file would mix the customers of different visitors; export and import move a workspace instead.
    Locally, `--workspace data/workspace_local.json` keeps entries in a file (the .gitignore keeps that file out of the repository)."""
    given = argument("--workspace")
    # "--workspace none" also means no file (the project's page test starts the app that way).
    if not given or given == "none":
        return None
    return Path(given) if Path(given).is_absolute() else HERE / given


def ws() -> dict:
    """The workspace of this browser session, created on first use: from the workspace file if one is named and readable, else empty."""
    # Every function that reads or changes entries gets the workspace through ws(), so it exists before its first use. All changes
    # go into this one dict in the session state; save() only copies it into the file, where one is named.
    # st.session_state lives as long as the browser session; the workspace is created once per session.
    if "ws" not in st.session_state:
        path, stored = workspace_path(), None
        # A file that cannot be read or fails the checks is renamed (".unreadable" before the suffix), so that the next save does not
        # overwrite it; the sidebar shows a message, and the workspace starts empty.
        if path is not None and path.exists():
            try:
                # utf-8-sig also reads a file saved with a byte order mark (BOM), which some editors on Windows add.
                stored = clean_workspace(json.loads(path.read_text(encoding="utf-8-sig")), CTX.meta["heating_groups"])
            except (OSError, ValueError, RecursionError, OverflowError) as problem:
                # Keep the unusable file under a new name with the time, e.g. x.json -> x.unreadable-20261204-093000.json; if even the rename
                # fails, only the message remains.
                aside = path.with_name(f"{path.stem}.unreadable-{dt.datetime.now():%Y%m%d-%H%M%S}{path.suffix}")
                try:
                    os.replace(path, aside)
                    st.session_state["ws_error"] = f"The workspace file could not be used ({problem}). It was kept as {aside.name}. Starting with an empty workspace."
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
        # ensure_ascii=False writes umlauts as they are instead of as codes; indent=1 puts each entry on a line of its own.
        tmp.write_text(json.dumps(ws(), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
        # A write that worked clears an earlier error message.
        st.session_state.pop("ws_error", None)
    except OSError:
        st.session_state["ws_error"] = "Entries could not be written to the workspace file. They live in this window only."


def setting(name: str, default):
    """A user setting from the workspace (e.g. "me", "stall_days", "lead_cols"), or `default` if it was never set."""
    return ws()["settings"].get(name, default)


def keep(name: str, key: str) -> None:
    """Widget callback: copies the widget's value (st.session_state[key]) into the workspace setting `name` and saves it, so that the
    choice survives page switches and goes along with an export."""
    ws()["settings"][name] = st.session_state[key]
    save()


def today() -> str:
    """Today's date as ISO text (YYYY-MM-DD). The workspace stores dates as such text, so they sort and compare as strings."""
    return dt.date.today().isoformat()


def new_id(prefix: str) -> str:
    """A short random id with a prefix: "c" customer, "k" campaign, "a" activity; e.g. "k3f9a01bc" (prefix and eight characters)."""
    # uuid4 is random; its first eight hex characters are enough to tell one user's entries apart.
    return f"{prefix}{uuid.uuid4().hex[:8]}"


# ---- workspace: deals, activities and alerts
def deal(egid) -> dict | None:
    """The deal of a building, or None. Deals are keyed by the building number as text, because JSON keys are text."""
    # int() first, so that a building number read as a float gives the same text key.
    return ws()["deals"].get(str(int(egid)))


def stage_of(egid) -> str | None:
    """The pipeline stage of a building ("New" to "Lost"), or None if it is not in the pipeline."""
    d = deal(egid)
    return d["stage"] if d else None


def stage_from(egid, since: str) -> str | None:
    """The stage of a building's deal if the deal was opened on the day `since` (ISO text) or later, else None. A campaign counts only
    such deals as its results: a deal that sales opened before the campaign started is not something the campaign brought in, even if
    it moves on afterwards (independent review of 4.12.2026, R-05; tenth app test: a campaign launched to start in 20 days showed 3
    deals won before it as "Won 3")."""
    d = deal(egid)
    if not d:
        return None
    # ISO dates compare as text. A deal written by an older version without "created" falls back to the day it entered its stage.
    opened = str(d.get("created") or d.get("stage_since") or "")
    return d["stage"] if opened >= since else None


def add_activity(kind: str, title: str, date: str = "", time: str = "", egid=None, customer: str = "", done: bool = False, note: str = "", auto: bool = False, demo: bool = False, store: bool = True) -> str:
    """Adds an activity and returns its id. Without a customer it takes the customer of the building's deal; a done activity without a date
    gets today. `auto` marks entries the app writes itself (stage changes); `store=False` leaves saving to the caller."""
    # The new activity's id, e.g. "a3f9a01bc".
    aid = new_id("a")
    # Without a customer: take the one of the building's deal, if there is one.
    if egid is not None and not customer:
        customer = (deal(egid) or {}).get("customer", "")
    # Every field the workspace checks expect (workspace_rules); "demo" only when set.
    ws()["activities"][aid] = {"id": aid, "kind": kind, "title": title, "date": date or (today() if done else ""), "time": time, "egid": int(egid) if egid is not None else None, "customer": customer, "done": bool(done),
                               "note": note, "auto": auto, "created": today(), **({"demo": True} if demo else {})}
    # store=False: the caller saves once after several changes.
    if store:
        save()
    return aid


def set_deal(egid, **fields) -> dict:
    """Creates the deal if the building has none, updates it with `fields` and returns it. A change of stage restarts the days in the
    stage and is written to the timeline as an automatic note."""
    # A new deal: the owner is the user's name from the settings; its stage is set just below.
    # setdefault returns the deal stored under this key if there is one; otherwise it stores the new dict given here and returns
    # that.
    d = ws()["deals"].setdefault(str(int(egid)), {"stage": None, "owner": setting("me", ""), "customer": "", "kwp": None, "value": None, "note": "", "lost_reason": "", "created": today(), "stage_since": today()})
    # The stage before the update; None for a new deal.
    old = d["stage"]
    d.update(fields)
    # Without a stage in `fields` a new deal starts as "New".
    d["stage"] = d["stage"] or "New"
    # A new stage: restart the clock of "days in stage" and log the change.
    if d["stage"] != old:
        d["stage_since"] = today()
        add_activity("Note", "Added to the pipeline" if old is None else f"Stage: {old} → {d['stage']}", egid=egid, done=True, auto=True, store=False)
    # The date of the last change; then save.
    d["updated"] = today()
    save()
    return d


# The kinds of activity that are a contact with the owner: once one is done, a new deal moves on to "Contacted".
CONTACT_KINDS = ("Call", "Visit", "Meeting", "Letter")


def complete_activity(aid: str) -> None:
    """Marks an activity as done, as "Done" in a list or among the alerts does, with the rule of the activity dialog: a done contact moves
    the building's deal from New to Contacted, so that it does not stay in New with the alert "first contact not planned". A done
    activity without a date gets today, as in add_activity(). Saves."""
    a = ws()["activities"][aid]
    a["done"] = True
    a["date"] = a.get("date") or today()
    d = deal(a["egid"]) if a.get("egid") is not None else None
    if d and a["kind"] in CONTACT_KINDS and d["stage"] == "New":
        set_deal(a["egid"], stage="Contacted")
    save()


def activities(egid=None, customer: str | None = None) -> list[dict]:
    """The activities of a building (`egid`), of a customer (with those on the customer's buildings), or all of them; sorted by date
    and time."""
    def mine(a: dict) -> bool:
        """True if the activity matches the building (if one is asked for) and the customer (if one is asked for), directly or through one of
        the customer's buildings."""
        # A building was asked for, and this activity is on another one.
        if egid is not None and a["egid"] != int(egid):
            return False
        # On the customer directly, or on a building whose deal belongs to the customer.
        return customer is None or a["customer"] == customer or (a["egid"] is not None and (deal(a["egid"]) or {}).get("customer") == customer)
    # Undated entries sort last ("9999"), entries without a time last within their day ("99").
    return sorted((a for a in ws()["activities"].values() if mine(a)), key=lambda a: (a["date"] or "9999", a["time"] or "99"))


def next_activity(egid) -> dict | None:
    """The next step of a building: its earliest open activity dated today or later, or None. An overdue activity is not a next step
    (owner's report of 4.12.2026, App 5.1.3): until something new is planned, its deal counts as without a next step, so the alerts
    show both from the start, and marking the overdue activity done lowers their number instead of bringing up a new alert."""
    # activities() is sorted, so the first open entry dated today or later is the earliest; None if there is none. A note is no step:
    # the calendar does not show notes, and a dated note would hide the alert "first contact not planned".
    # next(generator, None) returns the first activity the generator yields, or None if it yields none.
    t = today()
    return next((a for a in activities(egid=egid) if not a["done"] and a["kind"] != "Note" and a["date"] and a["date"] >= t), None)


def overdue_activity(egid) -> dict | None:
    """The earliest open activity of a building dated before today, or None. Lists and cards colour a deal red while it has one."""
    t = today()
    return next((a for a in activities(egid=egid) if not a["done"] and a["kind"] != "Note" and a["date"] and a["date"] < t), None)


def when(a: dict) -> str:
    """Date and time of an activity as text, e.g. "Today · 09:30", "Thu 03.12." or "No date"."""
    return (fmt_day(a["date"]) if a["date"] else "No date") + (f" · {a['time']}" if a["time"] else "")


def customer_name(cid: str) -> str:
    """The name of a customer, or "" if the id is empty or unknown."""
    c = ws()["customers"].get(cid)
    return c["name"] if c else ""


def buildings_of(cid: str) -> list[int]:
    """The buildings linked to a customer through their deals, as far as they are in the data file."""
    # Deal keys are text; buildings that are no longer in the data file are left out.
    return [int(e) for e, d in ws()["deals"].items() if d.get("customer") == cid and int(e) in CTX.df.index]


def deal_kwp(egid: int) -> float:
    """The size of a deal in kWp: the size entered on the deal, else the typical size for the building (default_size)."""
    d = deal(egid) or {}
    return float(d["kwp"]) if d.get("kwp") is not None else default_size(CTX.df.loc[egid])


def deal_value(egid: int) -> float:
    """The value of a deal in CHF (decision E-062): the figure entered on the deal, else the suggestion, the system price at the deal's
    size (system_price of deal_kwp). A deal without its own figure follows its size: a larger system raises the suggestion."""
    d = deal(egid) or {}
    return float(d["value"]) if d.get("value") is not None else system_price(deal_kwp(egid))


def money(egids: list[int]) -> str:
    """Value and size of some deals as the note of a key figure, e.g. "CHF 412'300 · 168 kWp"; "" for none."""
    return f"{fmt_chf(sum(deal_value(e) for e in egids))} · {fmt_int(sum(deal_kwp(e) for e in egids))} kWp" if egids else ""


def alerts() -> list[dict]:
    """What needs attention: overdue activities, open deals without a next step, deals that sit too long in one stage."""
    # t: today as ISO text; stall: the days after which an open deal counts as stalled.
    t, out, stall = today(), [], int(setting("stall_days", 14))
    # Overdue: open and dated before today, notes left out (a note is no task, so an old note is not overdue).
    # Activities on buildings that are no longer in the data file are skipped.
    for a in activities():
        if not a["done"] and a["kind"] != "Note" and a["date"] and a["date"] < t and (a["egid"] is None or a["egid"] in CTX.df.index):
            out.append({"id": a["id"], "type": "overdue", "egid": a["egid"], "customer": a["customer"], "title": f"Overdue: {a['kind'].lower()} · {a['title'] or 'no subject'}", "when": fmt_day(a["date"]), "sort": a["date"]})
    # Open deals on buildings in the data file: no next step planned (for a new deal: no first contact planned), or longer than
    # `stall_days` in one stage (a setting: 14 days unless the user changes it on the sales home).
    for e, d in ws()["deals"].items():
        egid = int(e)
        if d["stage"] not in OPEN_STAGES or egid not in CTX.df.index:
            continue
        # Days in the current stage; a deal without stage_since counts from today.
        # One date minus another gives a time span (timedelta); .days is its length in whole days.
        days = (dt.date.today() - dt.date.fromisoformat(d.get("stage_since") or t)).days
        if next_activity(egid) is None:
            first = d["stage"] == "New"   # in the pipeline, but nobody has been in touch yet
            out.append({"id": f"n{e}", "type": "first" if first else "no_next", "egid": egid, "customer": d.get("customer", ""), "title": "First contact not planned" if first else "No next step planned", "when": d["stage"], "sort": "9998"})
        if days > stall:
            out.append({"id": f"s{e}", "type": "stalled", "egid": egid, "customer": d.get("customer", ""), "title": f"{days} days in {d['stage']}", "when": d["stage"], "sort": "9999"})
    # Overdue activities first, by date; then deals without a next step ("9998"), then stalled deals ("9999").
    # The sort compares text: an ISO date starts with its year, so every dated alert sorts before "9998" and "9999".
    return sorted(out, key=lambda x: x["sort"])


def open_alerts() -> list[dict]:
    """The alerts of the chosen territory, and those about no building. The key figure "Alerts" counts them and the tile "Alerts"
    lists them; both read this one function, so that the figure and the list always show the same number (owner's report of
    4.12.2026, App 5.1.2)."""
    return [x for x in alerts() if x["egid"] is None or x["egid"] in CTX.territory.index]


def planned(start: str, end: str) -> list[dict]:
    """Open appointments from `start` to `end` (ISO dates, both included): dated, not done, no notes, on a building of the data file or
    on no building, sorted by date and time. The key figure "Appointments today" and the tile "Agenda" read this one function, so that
    the figure counts exactly the agenda's entries of today (App 5.1.2)."""
    # start <= a["date"] <= end is one chained comparison (both must hold); ISO dates compare correctly as text.
    return [a for a in activities() if not a["done"] and a["date"] and start <= a["date"] <= end and a["kind"] != "Note" and (a["egid"] is None or a["egid"] in CTX.df.index)]


# ---- workspace: demo workspace
def remove_demo(store: bool = True) -> None:
    """Removes everything marked as demo, any activity logged on a demo deal, and the demo flag in the settings."""
    w = ws()
    gone = {int(e) for e, d in w["deals"].items() if d.get("demo")}   # what was logged on demo deals goes with them
    # Activities on demo deals go, also those the user logged on them; then every record marked as demo, in every part.
    w["activities"] = {k: a for k, a in w["activities"].items() if a["egid"] not in gone}
    for part in ("customers", "deals", "activities", "campaigns", "audiences"):
        w[part] = {k: v for k, v in w[part].items() if not v.get("demo")}
    # Without the flag the sidebar offers "Load demo data" again.
    w["settings"].pop("demo", None)
    if store:
        save()


# Invented names. Any likeness to real people or firms is a coincidence; every entry carries "(demo customer)". The first twelve hold
# the sales deals, the last four the deals that the demo campaigns brought in.
DEMO_CUSTOMERS = [("Cooperative", "Wohnbaugenossenschaft Sonnenhang", "Petra Vontobel"), ("Property manager", "Lindenblatt Verwaltungen AG", "Marco Stauffacher"), ("Owner", "Selina Aebersold", ""), ("Owner", "Reto Zollinger", ""),
                  ("Owner", "Daniela Hürlimann", ""), ("Company", "Schreinerei Tannegg GmbH", "Urs Tannegg"), ("Owner", "Nora Wyssmann", ""), ("Owner", "Beat Rüegsegger", ""), ("Cooperative", "Baugenossenschaft Morgenwies", "Lea Brandenberger"),
                  ("Property manager", "Seerose Immobilien AG", "Jonas Kellenberger"), ("Owner", "Claudia Ineichen", ""), ("Company", "Gärtnerei Blumenau AG", "Stefan Oberholzer"),
                  ("Owner", "Livia Hasenfratz", ""), ("Owner", "Remo Bachofner", ""), ("Property manager", "Talgrund Immobilien GmbH", "Fabienne Spörri"), ("Owner", "Ursina Kälin", "")]
# The demo audiences: a mix of strong, middling and weak ones, so that the demo shows what the figure "Against a random pick" tells a
# marketing team (owner's review of 4.12.2026: the one audience of App 5.0.0, "Heat pump added recently", read hardly better than
# chance). The figure counts only what the model knows: heating, a recent heat pump and solar panels on the same plot are not in the
# model, so a filter on them changes which buildings are in, not their adoption rates (independent review of 4.12.2026, R-01). Each is (name, spec); the spec keys are those of a saved audience (AUDIENCE_KEYS), the rest of the spec is empty. Measured on
# data version 10 for the whole canton with both switches of "More" off (counted on the page Audiences, 4.12.2026, App 5.1.0 with
# each building's own adoption rate), as buildings, expected first installations and "Against a random pick":
#   - best-ranked houses: 5'931 buildings, 335 expected, 2.8×; the model's ranking alone, the strongest kind of audience;
#   - oil heating, Top 10%: 2'370, 98, 2.1×; the ranking picks the best of the buildings with an old heating system;
#   - heat pump added recently, Top 20%: 944, 34, 1.8×; the figure shows the ranking only, because the signal is outside the model;
#     in the final test such buildings installed about 2.7 times as often as the average (5.4 against 1.99 in 100, the filter's help);
#   - large roofs on apartment buildings: 5'924, 193, 1.6×; few owners, many kWp each, worth an information evening;
#   - oil-heated houses 1946–1980: 19'185, 453, 1.2×; the classic guess of a marketing team, which the model ranks hardly better than
#     a random pick. The heating itself it does not know, and in the final test buildings of 1946–1980 with oil heating got fewer
#     first systems than their rates said (1.16 against 1.87 in 100, skripte/117 in the project folder).
# In another territory the figures differ, and an audience can be empty; load_demo() then leaves out what it cannot fill.
DEMO_AUDIENCES = [("Demo · Best-ranked houses", {"types": ["1 dwelling", "2 dwellings"], "strength": "Top 5%"}),
                  ("Demo · Oil heating, Top 10%", {"heating": ["Heating oil"], "strength": "Top 10%"}),
                  ("Demo · Heat pump added recently, Top 20%", {"recent_heating": True, "strength": "Top 20%"}),
                  ("Demo · Large roofs on apartment buildings", {"types": ["3+ dwellings"], "strength": "Top 10%", "roof_min": 30}),
                  ("Demo · Oil-heated houses, 1946–1980", {"types": ["1 dwelling", "2 dwellings"], "built": ["1946–1980"], "heating": ["Heating oil"]})]


def load_demo() -> bool:
    """Invented customers, deals, appointments, audiences and campaigns on buildings of the current territory, so that the app can be
    shown with a filled dashboard. Everything is marked as demo and can be removed again.

    Sales: 18 deals over every stage on strong leads of the three towns with the most of them, with their history and next steps.
    Marketing: five audiences from strong to weak (DEMO_AUDIENCES) and four campaigns, one in each state: a letter campaign that ran two
    months ago with its results, a running one, a planned one door to door, and a draft for an information
    evening. The deals the campaigns brought in are in the pipeline too, so that funnel, comparison and pipeline tell the same story.
    The running campaign ends and the planned one starts within the next seven days, so that the campaign alerts show both kinds
    (owner's question of 4.12.2026: the marketing alerts of the demo were always empty). In a small territory it leaves out the audiences that hold no building and the campaigns aimed at them. Returns False, and loads
    nothing, in a territory with fewer than 6 buildings without PV."""
    # The steps: remove old demo entries; make up to 18 sales deals on leads of the pool that have no deal yet, with their
    # customers, history and planned activities; save the audiences that hold buildings here; draw the recipients of the
    # running campaign first, then make the finished campaign from other buildings with the deals it brought in, then the
    # running one with its first replies; add the planned and the draft campaign. The finished, the running and the draft
    # campaign are left out where the territory lacks the buildings for them. At the end, set the demo flag and save once.
    # Why it fits the data: every building comes from CTX.pool (this territory, both switches as set), the campaigns draw through
    # campaign_pool() as "Launch" does, their expected numbers are sums of `rate`, and every date counts from today, so the demo
    # reads as current on any day.
    # Start without demo entries, so that loading twice does not double them.
    remove_demo(store=False)
    # w: the workspace; t: today, from which every demo date is counted.
    w, t = ws(), dt.date.today()

    def day(n: int) -> str:
        """The ISO date `n` days from today (negative: in the past)."""
        return (t + dt.timedelta(days=n)).isoformat()

    def customer(i: int) -> str:
        """Adds the invented customer DEMO_CUSTOMERS[i] and returns its id."""
        kind_, name_, contact_ = DEMO_CUSTOMERS[i]
        cid = new_id("c")
        # Fake phone numbers (+41 00 …) and example.com addresses, so that nothing reaches a real person.
        w["customers"][cid] = {"id": cid, "name": f"{name_} (demo customer)", "kind": kind_, "contact": contact_, "phone": f"+41 00 000 00 {i + 1:02d}", "email": f"contact{i + 1:02d}@example.com",
                               "note": "Invented for the demo.", "created": day(-90 if i >= 12 else -40), "demo": True}
        return cid

    def add_deal(egid: int, stage: str, since: int, created: int, cid: str = "", lost: str = "", note: str = "") -> None:
        """A demo deal in `stage` since `since` days from today, created `created` days from today, with the note that it was added."""
        w["deals"][str(egid)] = {"stage": stage, "owner": "Demo", "customer": cid, "kwp": None, "value": None, "note": note, "lost_reason": lost, "created": day(created), "stage_since": day(since),
                                 "updated": day(since), "demo": True}
        add_activity("Note", "Added to the pipeline", date=day(created), egid=egid, done=True, auto=True, demo=True, store=False)

    # ---- sales: 18 deals on strong leads
    # Buildings of the ranked pool that are not in the pipeline yet: up to six from each of the three municipalities with the most strong
    # leads, so that the demo deals lie close together. If that gives fewer than 18, simply the 18 best-ranked; with fewer than 6, no demo.
    # Deal keys are text, so the building numbers are compared as text; ~ keeps the buildings that have no deal.
    free = CTX.pool[~CTX.pool["egid"].astype(str).isin(w["deals"])]
    # The municipalities with the most strong leads among the free buildings, at most three.
    # size() counts the strong leads per municipality; sorting by that count, largest first, and head(3) keep the top three names.
    towns = free[free["strong"]].groupby("municipality").size().sort_values(ascending=False).head(3).index.tolist()
    # Up to six buildings per town, in pool order, that is best-ranked first.
    picks = [int(e) for town in towns for e in free[free["municipality"] == town]["egid"].head(6)]
    picks = picks if len(picks) >= 18 else [int(e) for e in free["egid"].head(18)]
    if len(picks) < 6:
        return False
    # Spread the deals over all stages (3 New, 3 Contacted, 2 Qualified, 2 Site visit, 2 Offer, 1 Negotiation, 3 Won, 2 Lost).
    # [:len(picks)] cuts the list of 18 stages to the number of picks.
    stages = (["New"] * 3 + ["Contacted"] * 3 + ["Qualified"] * 2 + ["Site visit"] * 2 + ["Offer"] * 2 + ["Negotiation"] + ["Won"] * 3 + ["Lost"] * 2)[:len(picks)]
    # Up to twelve customers for the sales deals; with more deals than customers the customers are used again from the start, so that
    # some customers hold two buildings (as a property manager or a cooperative does).
    cids = [customer(i) for i in range(min(12, len(picks)))]
    # Why a deal was lost (the tile "Won and lost by month" and the deal form show it), and a note on some deals.
    # Reasons and notes say nothing about a real building or its owner (roof, money): the demo hangs invented cases on real building
    # numbers, and the repository is public.
    lost_reasons = iter(["Demo: chose another offer", "Demo: not now"])
    notes = {"Negotiation": "Demo: discuss battery storage.", "Offer": "Demo: explain the federal one-off payment.", "Site visit": "Demo: check roof and meter cabinet."}
    # One deal per building. Each deal gets the history its stage implies: added; a first call unless it is still new; for offer,
    # negotiation and won also a site visit and an offer letter. Every step lies before the day the deal moved into its stage, so the
    # history reads in order (independent review of 4.12.2026, R-08): the call that made a deal "Contacted" is on that day, the offer
    # letter that made it "Offer" too, and a deal in negotiation or won got its offer two days before. New deals were opened the day
    # they entered New, the others a month ago. The sixth deal (i == 5) has sat 20 days in its stage, longer than the default alert
    # limit of 14 days. The three won deals were won about one week, two months and four months ago (each opened a month before), so
    # that "Won value by month" and "Won and lost by month" show more than the last few weeks (decision E-062).
    won_days = iter([-6, -68, -130])
    for i, (egid, stage) in enumerate(zip(picks, stages)):
        # since: the day the deal entered its stage, in days from today: -20 for the sixth deal, the next value of won_days for a
        # won deal, else 1 to 9 days ago (i % 9 runs from 0 to 8).
        since = -20 if i == 5 else (next(won_days, -1 - i % 9) if stage == "Won" else -1 - i % 9)
        # The day the deal was opened: `since` for a new deal; else 30 days ago, or 30 days before `since` if `since` itself lies
        # 30 or more days back.
        # Every second deal (i even) gets the note of its stage, where `notes` has one.
        add_deal(egid, stage, since, since if stage == "New" else (-30 if since > -30 else since - 30), cids[i % len(cids)], next(lost_reasons, "Demo: no reply") if stage == "Lost" else "",
                 notes.get(stage, "") if i % 2 == 0 else "")
        # Day of the first call, counted back from the day the deal entered its stage.
        call = {"Contacted": since, "Qualified": since - 6, "Site visit": since - 6, "Offer": since - 8, "Negotiation": since - 10, "Won": since - 10, "Lost": since - 4}.get(stage)
        if call is not None:
            add_activity("Call", "First call", date=day(call), time="10:00", egid=egid, done=True, note="Demo: first estimate discussed.", demo=True, store=False)
        if stage in ("Offer", "Negotiation", "Won"):
            letter = since if stage == "Offer" else since - 2
            add_activity("Visit", "Site visit", date=day(letter - 3), time="14:00", egid=egid, done=True, note="Demo: roof and meter cabinet checked.", demo=True, store=False)
            add_activity("Letter", "Offer sent", date=day(letter), egid=egid, done=True, demo=True, store=False)
    # Next steps: (deal, kind, title, days from today, time); the deals are in the order of the stages above. Negative offsets are open
    # tasks in the past, so that the alerts show overdue examples too; their deals have nothing planned after them, so they also show
    # as without a next step until something new is planned.
    plan = [(6, "Visit", "Site visit", 0, "09:30"), (10, "Meeting", "Offer review", 0, "11:00"), (3, "Call", "Call back", 0, "15:15"), (4, "Visit", "First visit", 1, "10:00"), (12, "Meeting", "Contract signing", 1, "16:00"),
            (7, "Call", "Follow-up call", 2, "09:00"), (8, "Visit", "Roof and meter check", 3, "13:30"), (11, "Meeting", "Offer review", 5, "10:30"), (0, "Call", "First call", 1, "08:30"), (1, "Call", "First call", 2, "08:45"),
            (9, "Task", "Send offer", -3, ""), (5, "Call", "Call back", -1, ""), (8, "Task", "Prepare the offer", 4, ""), (13, "Call", "Ask for a reference visit", 9, "11:00")]
    for i, kind, title, offset, time in plan:
        # Only entries whose deal exists (with fewer than 14 picks some are left out).
        if i < len(picks):
            add_activity(kind, title, date=day(offset), time=time, egid=picks[i], demo=True, store=False)
    # Two activities with a customer and no building: a meeting with the cooperative about all its buildings, and a note.
    add_activity("Meeting", "Board meeting: solar on all buildings", date=day(8), time="18:30", customer=cids[0], demo=True, store=False)
    if len(cids) > 1:
        add_activity("Note", "Demo: offers by email", date=day(-15), customer=cids[1], done=True, demo=True, store=False)

    # ---- marketing: five audiences from strong to weak
    # Only audiences that hold at least one building of the territory: in a small municipality some are empty, and an empty demo
    # audience or a campaign aimed at one shows nothing (independent app test of 4.12.2026, A-05).
    for name, spec in DEMO_AUDIENCES:
        # The empty defaults first; **spec then adds the audience's own keys, which replace the defaults of the same name.
        full = {"types": [], "built": [], "heating": [], "strength": "All", "roof_min": 0, "new_ground": False, "recent_heating": False, **spec, "demo": True}
        if len(audience_filter(CTX.pool, full)):
            w["audiences"][name] = full
    # The names of three demo audiences (best-ranked houses, oil heating, large roofs), each None if it was left out just above.
    best, oil, roofs = (n if n in w["audiences"] else None for n in (DEMO_AUDIENCES[0][0], DEMO_AUDIENCES[1][0], DEMO_AUDIENCES[3][0]))
    # Customers for the deals the campaigns bring in, made only when a deal needs one, so that no demo customer is left without a
    # building (A-05): extra(j) gives the (j mod 4)-th of the last four customers.
    made: dict[int, str] = {}

    def extra(j: int) -> str:
        """The customer for the j-th campaign deal, one of the last four of DEMO_CUSTOMERS in turn, created on first use."""
        i = 12 + j % (len(DEMO_CUSTOMERS) - 12)
        if i not in made:
            made[i] = customer(i)
        return made[i]

    # taken: the buildings the demo already uses (the sales deals here, the finished campaign's recipients below); the replies
    # to the running campaign skip them, so no reply overwrites a deal made before.
    taken = {int(e) for e in w["deals"]}
    # The draw of the running campaign (described below) comes first, so that the campaign that ran earlier can leave its buildings out:
    # a deal on a building in both would count for both campaigns. Both campaigns are drawn the way "Launch" draws: campaign_pool()
    # leaves out the buildings with a sales deal, and the budget buys the best-ranked buildings first.
    kr, kd = new_id("k"), new_id("k")
    # hand: up to three buildings of the sales deals (the 5th to 7th pick), which the running campaign adds by hand.
    hand = [int(e) for e in picks[4:7]]
    # campaign_pool() returns (buildings, message); [0] takes the buildings. Without the audience, CTX.pool.iloc[:0] is an empty
    # table with the pool's columns, so that the next line works in both cases.
    best_pool = campaign_pool({"target": "Audience", "audience": best})[0] if best else CTX.pool.iloc[:0]
    drawn = [int(e) for e in best_pool["egid"].head(300)]
    # The drawn buildings (up to 300), then the hand-picked buildings that are not among them already.
    recipients = drawn + [e for e in hand if e not in set(drawn)]

    # ---- marketing: the campaign that ran two months ago, with its results
    # 400 letters at CHF 2.50 to the best-ranked buildings with oil heating. It leaves out the buildings the demo already uses: the
    # sales deals and the running campaign's draw. Its results, invented but in a plausible size: 12 of the 400 recipients reached
    # (3 %), 6 of them qualified or further, 3 won. One owner of the audience who got no letter came forward himself and is qualified.
    # With fewer than 50 such buildings in the territory there is no such campaign.
    oil_pool = [int(e) for e in campaign_pool({"target": "Audience", "audience": oil})[0]["egid"] if int(e) not in set(drawn)] if oil else []
    done_pool = oil_pool[:400]
    if len(done_pool) >= 50:
        sent_done = done_pool
        # (stage, days in it, lost reason); spread over the recipients' ranks, best first.
        results = [("Won", -38, ""), ("Won", -24, ""), ("Won", -9, ""), ("Negotiation", -6, ""), ("Offer", -11, ""), ("Site visit", -4, ""),
                   ("Contacted", -8, ""), ("Lost", -50, "Demo: not now"), ("Lost", -44, "Demo: chose another offer"), ("Lost", -31, "Demo: not now"),
                   ("Lost", -27, "Demo: no reply"), ("Contacted", -17, "")]
        step = max(1, len(sent_done) // len(results))
        # sent_done[::step] takes every step-th recipient, so the results spread over the list; zip stops after the 12 results.
        for j, (egid, (stage, since, lost)) in enumerate(zip(sent_done[::step], results)):
            # Customers only for deals that went beyond the first contact; a lost or merely contacted owner stays without one.
            cid = extra(j) if stage in ("Won", "Negotiation", "Offer", "Site visit") else ""
            add_deal(egid, stage, since, -70 + j, cid, lost)
            add_activity("Call", "Replied to the campaign letter", date=day(-70 + j), time="09:00", egid=egid, done=True, demo=True, store=False)
            if stage in ("Offer", "Negotiation", "Site visit", "Contacted"):
                # An open deal gets its next step, so that it does not show as an alert without one.
                add_activity("Call" if stage == "Contacted" else "Visit", "Follow-up", date=day(2 + j % 9), time="10:30", egid=egid, demo=True, store=False)
        # The owner who came forward himself: a building of the audience beyond the 400 letters (or the last recipient, in a small
        # audience), so that the demo keeps a qualified deal with a visit coming up.
        own = oil_pool[len(done_pool) + 3] if len(oil_pool) > len(done_pool) + 3 else sent_done[-1]
        add_deal(own, "Qualified", -25, -40, "", "", "Demo: came forward without a letter.")
        add_activity("Visit", "First visit", date=day(6), time="15:00", egid=own, demo=True, store=False)
        w["campaigns"][kd] = {"id": kd, "name": "Demo · Letters on oil heating", "status": "Done", "channel": "Letter", "budget": 1000, "cost": 2.5, "start": day(-75), "end": day(-45), "target": "Audience",
                              "areas": [], "audience": oil, "manual": [], "recipients": sent_done, "expected": float(CTX.df.loc[sent_done, "rate"].sum()), "launched": day(-75), "demo": True}
        taken |= set(done_pool) | {own}

    # ---- marketing: the running campaign
    # The budget, CHF 750 at CHF 2.50 per letter, buys exactly 300 letters, so that "Reopen planning" plans 300 contacts again (ninth
    # app test: CHF 1'000 planned 400). Recipients are drawn the way its target says (eighth app test: the target read "Whole
    # territory"): the first 300 buildings of the audience "best-ranked houses" in the order campaign_pool() gives them (best-ranked
    # first, set-back buildings last; tenth app test: without that order "Reopen planning" planned 6 other buildings), plus three
    # sales leads added by hand ("manual"). Their deals were opened before the start,
    # so they count as recipients but not as results (stage_from). The draw (hand, drawn, recipients) is made above. Four drawn
    # recipients replied in the ten days since the start. It ends in six days, so it shows as the alert "Ends soon".
    # Only with at least 30 drawn buildings; in a smaller territory the campaign would be mostly the leads added by hand (A-05).
    if len(drawn) >= 30:
        # recipients[:-len(hand) or None] drops the last len(hand) entries, where the hand-picked buildings were added (with
        # none, -0 is 0, and "or None" keeps the whole list). Of the rest, those not yet taken; [2::9] takes every ninth from the
        # third on, [:4] at most four of them.
        replies = [e for e in recipients[:-len(hand) or None] if e not in taken][2::9][:4]
        for j, (egid, stage) in enumerate(zip(replies, ["Contacted", "Contacted", "Qualified", "Site visit"])):
            add_deal(egid, stage, -2 - j, -8 + j, extra(j + 1) if stage != "Contacted" else "")
            add_activity("Call", "Replied to the campaign letter", date=day(-8 + j), time="11:00", egid=egid, done=True, demo=True, store=False)
            add_activity("Visit" if stage != "Contacted" else "Call", "Next step from the campaign", date=day(3 + 2 * j), time="14:00", egid=egid, demo=True, store=False)
        w["campaigns"][kr] = {"id": kr, "name": "Demo · Letters to the best-ranked houses", "status": "Running", "channel": "Letter", "budget": 750, "cost": 2.5, "start": day(-10), "end": day(6), "target": "Audience",
                              "areas": [], "audience": best, "manual": hand, "recipients": recipients, "expected": float(CTX.df.loc[recipients, "rate"].sum()), "launched": day(-10), "demo": True}

    # ---- marketing: two campaigns still to launch
    # The door to door campaign starts in five days without being launched, so that it shows as an alert ("Starts soon, not launched").
    # Door to door in the town with the most strong leads among the sales deals, aimed at the areas of that town (one municipality, or
    # the city districts of Zurich or Winterthur); without such a town, the whole territory. And a draft information evening for the
    # owners of large roofs on apartment buildings, to compare budgets before it is planned.
    town = towns[0] if towns else None
    # The town's areas: unique() lists each area name once, sorted() puts them in alphabetical order.
    town_areas = sorted(str(a) for a in CTX.pool.loc[CTX.pool["municipality"] == town, "area"].unique()) if town else []
    kp, ke = new_id("k"), new_id("k")   # kr and kd, the launched campaigns, were made above for their draws
    w["campaigns"][kp] = {"id": kp, "name": f"Demo · Door to door in {town or 'the territory'}", "status": "Planned", "channel": "Door to door", "budget": 6000, "cost": 12.0, "start": day(5), "end": day(19),
                          "target": "Areas" if town_areas else "Whole territory", "areas": town_areas, "audience": "", "manual": [], "recipients": [], "expected": 0.0, "launched": "", "demo": True}
    if roofs:
        w["campaigns"][ke] = {"id": ke, "name": "Demo · Information evening on large roofs", "status": "Draft", "channel": "Event", "budget": 3000, "cost": 20.0, "start": day(30), "end": day(30),
                              "target": "Audience", "areas": [], "audience": roofs, "manual": [], "recipients": [], "expected": 0.0, "launched": "", "demo": True}
    # The flag that turns the sidebar button into "Remove demo data".
    w["settings"]["demo"] = True
    save()
    return True


# ----------------------------------------------------------------------------------------------------- components
# Five small custom components (Streamlit components v2: HTML, CSS and JavaScript in this file). They draw lists, the pipeline board,
# the calendar, the funnel of a campaign and the pipeline strip of the sales home, and report clicks and drags back. Colours come from
# the style sheet above, so both themes work. Each component receives one dict (`data`) and answers with setTriggerValue (an event, such
# as a click, for the run it causes) or setStateValue (a value that stays, such as the ticked rows); Python reads both with got().
#
# ---- components: CSS and JavaScript of the five components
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
# ROWS_CSS: each row is a flex line with a border. @container rules hide the roof bar below 560 px and the soft chips below 430 px
# of component width (.keepbar keeps the bar, narrower, and lets the title wrap instead of cutting it); .sel adds a blue edge, .dense makes rows lower. Colours come from the --sf-* variables of the style sheet.
ROWS_CSS = _BASE_CSS + """
.row{display:flex;align-items:center;gap:12px;padding:8px 12px;border:1px solid var(--sf-line);border-radius:10px;background:var(--sf-card);margin-bottom:6px;cursor:pointer;min-width:0;overflow:hidden}
@container (max-width: 560px){.bar{display:none} .time{flex-basis:96px} .keepbar .bar{display:block;flex-basis:72px} .keepbar .t{white-space:normal}}
@container (max-width: 430px){.chip.soft{display:none} .right{min-width:0} .row{gap:8px;flex-wrap:wrap;row-gap:4px} .time{order:-1;flex:1 0 100%} .acts{flex:1 0 100%;justify-content:flex-end}}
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
# ROWS_JS, step by step: read `data`; with no rows, show the `empty` text and stop. Keep the ticks of rows that are still listed
# (stored on the root element between redraws). Write one HTML row per item (tick box, number, time, title and sub line, chips,
# roof bar, right text, buttons), every text through E(). Then one click handler per row: a tick box reports all ticked ids as
# state "checked", a button the event "act" ({id, a}), any other click marks the row and reports the event "pick".
ROWS_JS = """export default function(component) {
  const { data, setTriggerValue, setStateValue, parentElement } = component;
  """ + _ESC + """
  const root = parentElement.querySelector('.root'); const d = data || {}; const rows = d.rows || [];
  root.className = 'root' + (d.dense ? ' dense' : '') + (d.keepbar ? ' keepbar' : '');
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
# FUNNEL_CSS: a three-column grid per step (label, bar, value), narrower below 430 px; the pool step is striped and set apart by a
# dashed line.
FUNNEL_CSS = _BASE_CSS + """
@container (max-width: 430px){.st{grid-template-columns:120px 1fr 84px!important} .l span{display:none!important}}
.st{display:grid;grid-template-columns:190px 1fr 104px;align-items:center;gap:10px;padding:5px 6px;border-radius:8px;cursor:pointer}
.st:hover{background:var(--sf-soft)} .l{font-weight:600} .l span,.v span{display:block;font-weight:400;font-size:.74rem;color:var(--sf-muted)}
.track{display:flex;justify-content:center} .fill{height:26px;border-radius:6px;min-width:10px}
.pool .fill{background:repeating-linear-gradient(135deg,var(--sf-accent) 0 6px,transparent 6px 10px)!important;opacity:.55}
.pool{border-bottom:1px dashed var(--sf-line);border-radius:8px 8px 0 0;margin-bottom:4px;padding-bottom:9px}
.v{text-align:right;font-weight:650;font-variant-numeric:tabular-nums}
"""
# FUNNEL_JS: one grid line per step (label with note, a bar of width w centred in its track, value with share); a click on a step
# reports "pick" with its id.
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
# BOARD_CSS: the open stages in a grid of --n columns that scrolls sideways; the closed stages in two wider columns with a coloured
# left edge; a column under a dragged card gets a blue border (.over).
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
.f{display:flex;flex-wrap:wrap;justify-content:space-between;gap:0 6px;font-size:.74rem;color:var(--sf-muted);margin-top:5px;white-space:nowrap} .f .w{color:var(--sf-warn)} .f .b{color:var(--sf-bad)}
.none,.more{color:var(--sf-muted);font-size:.76rem;padding:4px}
"""
# BOARD_JS: `card` and `column` write the HTML of one card and one column (a closed column shows at most 8 cards, then "and n
# more"). Drag and drop uses the browser's own API: dragstart puts the card's id into the drag data, dragover allows the drop and
# highlights the column, drop reports "move" with the card id and the column's stage. A click on a card reports "open".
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
# CAL_CSS: seven columns with lines between the days; .week and .strip make the cells taller (strip: two lines per entry); today's
# number sits in a blue circle; done entries are struck through, late ones get a red border.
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
# CAL_JS: the weekday names as a header row, then one cell per day with its number and at most `max` entries ("+ n more" for the
# rest); the mode adds the class week or strip. A click on an entry reports "item" (its id), a click on "+ n more" shows the day's other
# entries in place, a click elsewhere in a day "day" (its date).
CAL_JS = """export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  """ + _ESC + """
  const root = parentElement.querySelector('.root'); const d = data || {}; const max = d.max || 4;
  const head = (d.weekdays || []).map(w => `<div class="wd">${E(w)}</div>`).join('');
  const item = i => `<div class="it${i.done ? ' done' : ''}${i.late ? ' late' : ''}" data-id="${E(i.id)}" title="${E(i.tip)}"><i style="background:${E(i.color)}"></i><b>${E(i.time)}</b> <span>${E(i.title)}</span></div>`;
  const cells = (d.days || []).map(x => `<div class="day${x.out ? ' out' : ''}${x.today ? ' today' : ''}" data-date="${E(x.date)}"><div class="dn">${E(x.label)}</div>` +
    x.items.slice(0, max).map(item).join('') +
    (x.items.length > max ? `<div class="more">+ ${x.items.length - max} more</div>` : '') + `</div>`).join('');
  root.innerHTML = `<div class="grid${d.mode === 'Week' ? ' week' : (d.mode === 'Strip' ? ' strip' : '')}">${head}${cells}</div>`;
  root.querySelectorAll('.day').forEach(el => el.onclick = ev => {
    const more = ev.target.closest('.more');
    if (more) { const x = (d.days || []).find(y => y.date === el.getAttribute('data-date')); if (x) more.outerHTML = x.items.slice(max).map(item).join(''); return; }
    const it = ev.target.closest('.it');
    if (it) setTriggerValue('item', it.getAttribute('data-id')); else setTriggerValue('day', el.getAttribute('data-date'));
  });
}"""

# Component "sf_pipeline" (C_PIPE, tile "Sales pipeline" on the sales home): the pool of strong leads not yet in the pipeline on top,
# a chain of arrow-shaped steps for the open stages, and boxes for won and lost below. Steps and boxes carry a value, a label, a sub
# line, a colour and a note shown as tooltip. It sends back "pick": "pool", or the id of a clicked step or box.
# PIPE_CSS: the pool as a light blue box with a dotted edge, number and label in the same blue (owner's wish of 5.12.2026); the steps as arrows cut with clip-path (the first without a notch on the left); won and lost
# as boxes with a coloured left edge. Below 470 px the sub lines go and the two boxes stack.
PIPE_CSS = _BASE_CSS + """
.pool{display:flex;align-items:center;gap:14px;padding:10px 14px;border:1.5px dotted var(--sf-accent);border-radius:12px;cursor:pointer;margin-bottom:12px;
  background:color-mix(in srgb,var(--sf-accent) 10%,transparent)}
.pool:hover,.step:hover{filter:brightness(1.08)}
.pv{font-size:1.5rem;font-weight:680;font-variant-numeric:tabular-nums;color:var(--sf-accent);letter-spacing:-.01em}
.pl{flex:1;font-weight:650;font-size:1.05rem;color:var(--sf-accent-ink);text-wrap:balance}
.go{font-size:.78rem;color:var(--sf-accent-ink);white-space:nowrap}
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
# PIPE_JS: the pool box (if given), the chain of steps (one grid column each), and the boxes for won and lost under a caption;
# every element with a data-id reports "pick" with that id when clicked.
PIPE_JS = """export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  """ + _ESC + """
  const root = parentElement.querySelector('.root'); const d = data || {}; const steps = d.steps || [];
  root.innerHTML = (d.pool ? `<div class="pool" data-id="pool"><div class="pv">${E(d.pool.value)}</div><div class="pl">${E(d.pool.label)}</div><div class="go">${E(d.pool.go)}</div></div>` : '') +
    `<div class="chain" style="--n:${steps.length}">` + steps.map(s => `<div class="step" data-id="${E(s.id)}" style="--c:${E(s.color)}" title="${E(s.note)}"><div class="n">${E(s.value)}</div><div class="l">${E(s.label)}</div><div class="s">${E(s.sub)}</div></div>`).join('') + `</div>` +
    ((d.closed || []).length ? `<div class="cap">${E(d.closedTitle)}</div><div class="closed">` + d.closed.map(b => `<div class="box" data-id="${E(b.id)}" style="--c:${E(b.color)}" title="${E(b.note)}"><div class="bn">${E(b.value)}</div>` +
      `<div class="bt"><div class="bl">${E(b.label)}</div><div class="bs" title="${E(b.sub)}">${E(b.sub)}</div></div></div>`).join('') + `</div>` : '');
  root.querySelectorAll('[data-id]').forEach(el => el.onclick = () => setTriggerValue('pick', el.getAttribute('data-id')));
}"""

# ---- components: registration and the Python side
# Every component starts from the same empty root element, which its JavaScript fills. The five components are registered here, at
# module level, so that every page can use them.
_ROOT = "<div class='root'></div>"
# st.components.v2.component(name, html, css, js) returns a function; calling it with a key and `data` draws one instance and
# returns what its JavaScript reported in this run.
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
    # First as an attribute (result.pick), then as a key (result["pick"]).
    try:
        return getattr(result, name)
    except Exception:  # noqa: BLE001  (the result object differs between Streamlit versions)
        try:
            return result[name]
        except Exception:  # noqa: BLE001
            return None


# How a list reports back (the other four components report in the same way): rows() hands the rows to the browser as `data`,
# and ROWS_JS draws them. A click there calls setTriggerValue or setStateValue, Streamlit runs the script again, and in that run
# C_ROWS returns what was reported; rows() passes it on as pick, act and checked, and the page acts on it (opens a building,
# marks an activity done). A click (pick, act) comes back in that one run only; the ticks (checked) stay until they change. The
# key ties the list to its state: the same key keeps the ticks across runs, a new key (a page's nonce) starts without ticks.
def rows(key: str, items: list[dict], selected=None, checks: bool = False, actions: tuple = (), empty: str = "Nothing here yet.", dense: bool = False, keep_bar: bool = False) -> SimpleNamespace:
    """A designed list. Returns what the user did in this run: `pick` (id of a clicked row), `act` ({id, a} of a clicked action),
    `checked` (ids with a tick). `keep_bar`: the bar stays in a narrow column too, where it is the row's main figure (Audiences)."""
    # One empty callback (_noop) for each value the list reports (pick, act, checked); the values are read from the result below.
    r = C_ROWS(key=key, data={"rows": items, "sel": selected, "checks": checks, "actions": [list(a) for a in actions], "empty": empty, "dense": dense, "keepbar": keep_bar}, on_pick_change=_noop, on_act_change=_noop, on_checked_change=_noop)
    # The component keeps ticks across runs; only ids that are still in the list count.
    ids = {i["id"] for i in items}
    return SimpleNamespace(pick=got(r, "pick"), act=got(r, "act"), checked=[x for x in (got(r, "checked") or []) if x in ids])


# ---- components: rows for lists (leads, activities)
def signals(row: pd.Series) -> list[str]:
    """Short facts that make a lead worth a call now, as chip texts: recent heat pump, the PV situation around it, new PV nearby,
    new build, heritage-protected."""
    out = []
    # Signals about heating, neighbours and new builds only for buildings without PV; "Heritage-protected" for every building.
    if row["stage"] == "no_pv":
        # Heat pump added recently (hp_recent, see recent_text()), with its year if known.
        if row["hp_recent"]:
            out.append(f"Heat pump {int(row['heating_year'])}" if known(row["heating_year"]) else "Heat pump, recent")
        # The PV situation around the building, only the closest that applies: same building complex, same parcel, same 100 m square.
        # First PV systems of this year in the same 100 m square, as far as the PV register shows them (not known to the model); such a
        # square is no longer new ground.
        new_pv = known(row["pv_new_in_hectare"]) and int(row["pv_new_in_hectare"]) > 0
        # e.g. two older PV systems in the square -> "PV next door"; none there and no new one this year -> "No PV nearby yet".
        if row["covered"]:
            out.append("Probably covered")
        elif row.get("pv_on_parcel", False):
            out.append("PV on the same plot")
        # This test leaves out a square whose only PV is this year's: it is no longer new ground, and "Neighbour got PV" below
        # names it.
        elif known(row["pv_in_hectare"]) and (int(row["pv_in_hectare"]) > 0 or not new_pv):
            out.append("PV next door" if int(row["pv_in_hectare"]) > 0 else "No PV nearby yet")
        if new_pv:
            out.append(f"Neighbour got PV {CTX.meta['pv_new_year']}")
        if row["new_build"]:
            out.append("New build")
    if row["listed"]:
        out.append("Heritage-protected")
    return out


def lead_row(row: pd.Series, n: int | None = None, cols: tuple | list = tuple(LEAD_COLUMNS), distance: float | None = None) -> dict:
    """One building as a row for rows(): label, municipality, class or "Has PV", signals, stage, roof bar and, on the right, the distance or
    the next step. `cols` are the parts the user chose (LEAD_COLUMNS); `n` is the position in the list."""
    c, egid, has_pv = CTX, int(row["egid"]), row["stage"] == "has_pv"
    # First chip: "Has PV" in yellow, or the lead strength class in its colour ("Other" reads "Below top 20%"); none without a class.
    # Each chip is [text, colour, style]; the style "soft" (the signals) draws it on a grey tint without a border, and narrow
    # lists hide it (ROWS_CSS).
    chips = [["Has PV", SUN, ""]] if has_pv else ([[row["cls"] if row["cls"] != "Other" else "Below top 20%", CLASS_COLOURS[c.theme][row["cls"]], ""]] if known(row.get("cls")) else [])
    if "Signals" in cols:
        chips += [[s, None, "soft"] for s in signals(row)]
    # Status chip: the pipeline stage in its stage colour.
    stage = stage_of(egid)
    if "Status" in cols and stage:
        chips.append([stage, STAGE_COLOURS[stage], ""])
    # Grey second line: the municipality, and type with year if that part is chosen.
    sub = [str(row["municipality"])] + ([str(row["building_type"]) + (f" · {int(row['year_built'])}" if known(row["year_built"]) else "")] if "Type and year" in cols else [])
    # The row in the format of the sf_rows component (see ROWS_JS).
    out = {"id": egid, "n": n, "title": str(row["label"]), "sub": " · ".join(sub), "chips": chips}
    # Roof bar: unused roof for buildings with PV, roof potential otherwise, measured against the 95th percentile of the canton (larger
    # roofs fill the bar).
    if "Roof" in cols and known(row["roof_potential_kwp"]):
        value = float(row["expansion_kwp"]) if has_pv and known(row["expansion_kwp"]) else float(row["roof_potential_kwp"])
        # bar = [share of the 95th percentile, label]; the JavaScript caps the share at 1.
        out["bar"] = [value / c.extras["roof_p95"], f"{'Unused' if has_pv else 'Potential'} {fmt_int(value)} kWp"]
    # Right side: the distance where the list is about a place (nearby leads), else the next step of an open deal: its date, or
    # "not contacted yet" for a new deal and "no next step" for the others (both count as "Without next step" on Pipeline and as
    # alerts), in amber; red instead while an activity of the deal is overdue.
    if distance is not None:
        # e.g. 0.42 km -> "420 m", 3.27 km -> "3.3 km".
        out["right"] = f"{distance * 1000:.0f} m" if distance < 1 else f"{distance:.1f} km"
    elif "Next step" in cols and stage in OPEN_STAGES:
        # The next step (today or later); without one "not contacted yet" for New, else "no next step", in amber. Red wins while an
        # activity is overdue (rows draws rbad before rwarn).
        nxt = next_activity(egid)
        out["right"] = when(nxt) if nxt else ("not contacted yet" if stage == "New" else "no next step")
        out["rbad"], out["rwarn"] = overdue_activity(egid) is not None, nxt is None
    return out


def lead_rows(frame: pd.DataFrame, start: int = 1, cols: tuple | list = tuple(LEAD_COLUMNS), distances: dict | None = None) -> list[dict]:
    """Rows for a whole frame, numbered from `start`; `distances` maps building number to km where the list is about a place."""
    # enumerate counts from 0, so the numbers continue from `start` on later pages.
    # iterrows() yields (index, row) pairs; `_` takes the index, which is not needed here.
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
    # Second line: label and municipality of the building (if it is in the data file) and the customer's name.
    place = " · ".join(([str(CTX.df.at[a["egid"], "label"]), str(CTX.df.at[a["egid"], "municipality"])] if a["egid"] in CTX.df.index else []) + ([customer_name(a["customer"])] if customer_name(a["customer"]) else []))
    # Late: open and dated before today.
    late = bool(a["date"]) and a["date"] < today() and not a["done"]
    # The chip names the kind, red if late; an open activity gets a "Done" button (handled by handle_activity).
    return {"id": a["id"], "time": when(a) if show_day else (a["time"] or "all day"), "title": a["title"] or a["kind"], "sub": place, "chips": [[a["kind"] + (" · overdue" if late else ""), activity_colour(a), ""]],
            "actions": [] if a["done"] else [["done", "Done"]]}


# ---- components: opening a building or a customer
def open_building(egid: int) -> None:
    """Opens the building page on the next run: remembers the building, the page the user came from (for "Back to …") and asks the page to
    scroll to the top. The shell does the switch (goto)."""
    # goto makes the shell switch pages before anything is drawn; scroll_top asks the building page to scroll up; b_overview asks it to
    # start on the section Overview (also with Previous and Next), not on the section chosen for the last building (decision E-058);
    # came_from is the page the user is on ("here", set by the shell), for "Back to …".
    st.session_state.update(egid=int(egid), goto="building", scroll_top=True, b_overview=True, came_from=st.session_state.get("here", "leads"))


def open_customer(cid: str) -> None:
    """Opens the customer page for a customer on the next run (the shell does the switch)."""
    st.session_state.update(customer=cid, goto="customer", scroll_top=True)


def open_found(kind: str, ident) -> None:
    """A hit of the search in the sidebar: open it and empty the search field, here and in the store that restores it after the page change."""
    # Clear the search field and its sticky store, so that the field is empty after the page change.
    st.session_state["q"] = ""
    st.session_state.setdefault("_sticky", {})["q"] = ""
    if kind == "building":
        open_building(int(ident))
    else:
        open_customer(str(ident))


# ---- components: activity and customer dialogs, timeline
def handle_activity(result: SimpleNamespace) -> None:
    """What a list of activities does on a click: 'Done' closes it, a click on the row opens it."""
    # "Done": mark the activity as done and draw the page again.
    if result.act and result.act.get("a") == "done" and result.act.get("id") in ws()["activities"]:
        complete_activity(result.act["id"])
        st.rerun()
    # A click on the row: open the activity in the dialog.
    if result.pick in ws()["activities"]:
        activity_dialog(aid=result.pick)


# st.dialog: calling the function opens it as a modal dialog; st.rerun() inside it closes the dialog.
@st.dialog("Activity")
def activity_dialog(aid: str | None = None, egid: int | None = None, customer: str = "", date: dt.date | None = None, kind: str = "Meeting", done: bool = False) -> None:
    """Dialog to add or edit an activity. With `aid` it edits that activity; otherwise it creates one, pre-filled with the building,
    customer, date, kind and done mark passed in. Saving puts the building into the pipeline and moves a new deal to "Contacted" once
    a contact (call, visit, meeting or letter) is marked done."""
    w = ws()
    # The activity being edited, or {} for a new one.
    a = w["activities"].get(aid, {}) if aid else {}
    # An existing activity keeps its building; a new one without a building lets the user search for one (optional).
    egid = a.get("egid", egid)
    if egid is None:
        found = find_buildings(st.text_input("Building", placeholder=f"{SEARCH_HINT} (optional)", icon=":material/search:"))
        if found:
            egid = st.selectbox("Match", found, format_func=lambda e: f"{CTX.df.at[e, 'label']} · {CTX.df.at[e, 'municipality']}")
    elif egid in CTX.df.index:
        # A building passed in or saved: its label and municipality as a grey line.
        st.html(f"<div class='sf-note'>{esc(CTX.df.at[egid, 'label'])} · {esc(CTX.df.at[egid, 'municipality'])}</div>")
    # The kind; `or` keeps the old kind if the user clicks the chosen one off.
    kind = st.segmented_control("Type", KINDS, default=a.get("kind", kind), width="stretch") or a.get("kind", kind)
    # Subject, date (the activity's date, the date passed in, or today) and time (steps of 15 minutes).
    title = st.text_input("Subject", a.get("title", ""), max_chars=MAX_TEXT, placeholder="Site visit, call back, send offer")
    c1, c2 = st.columns(2)
    day = c1.date_input("Date", value=dt.date.fromisoformat(a["date"]) if a.get("date") else (date or dt.date.today()), format="DD.MM.YYYY")
    time = c2.time_input("Time", value=dt.time.fromisoformat(a["time"]) if a.get("time") else None, step=900)
    # Customer: the one of the activity, the one passed in, or the customer of the building's deal.
    # "" stands for no customer, then every customer of the workspace.
    names = {"": "No customer", **{k: v["name"] for k, v in w["customers"].items()}}
    preset = a.get("customer") or customer or ((deal(egid) or {}).get("customer", "") if egid is not None else "")
    # The preset customer is chosen if it is in the list, else "No customer".
    who = st.selectbox("Customer", list(names), index=list(names).index(preset) if preset in names else 0, format_func=names.get)
    note = st.text_area("Note", a.get("note", ""), height=80, max_chars=MAX_TEXT, placeholder="What was said, what was agreed")
    is_done = st.checkbox("Done", value=a.get("done", done))
    b1, b2 = st.columns(2)
    # Save: collect the fields; update the activity, or add a new one.
    if b1.button("Save", type="primary", width="stretch"):
        # isoformat() and strftime("%H:%M") turn the chosen date and time into the text the workspace stores (YYYY-MM-DD and
        # HH:MM); empty text if none was chosen.
        fields = {"kind": kind, "title": title.strip(), "date": day.isoformat() if day else "", "time": time.strftime("%H:%M") if time else "", "customer": who, "note": note.strip(), "done": is_done}
        if aid:
            # An activity saved without a building takes the one chosen now, the building whose deal the dialog creates.
            w["activities"][aid].update({**fields, **({"egid": int(egid)} if egid is not None else {})})
        else:
            add_activity(egid=egid, store=False, **fields)
        if egid is not None:  # an activity puts the building into the pipeline; a first contact moves it on
            # The building's deal, created if missing.
            d = deal(egid) or set_deal(egid)
            # Link the chosen customer to the deal if the deal has none yet.
            if who and not d.get("customer"):
                d["customer"] = who
            # A done contact moves a new deal on to "Contacted".
            if is_done and kind in CONTACT_KINDS and d["stage"] == "New":
                set_deal(egid, stage="Contacted")
        save()
        st.rerun()
    # Delete exists only for an activity that was saved before.
    if aid and b2.button("Delete", width="stretch", icon=":material/delete:"):
        w["activities"].pop(aid, None)
        save()
        st.rerun()
    # Editing: a link to the activity's building.
    if aid and a.get("egid") in CTX.df.index:
        st.button("Open building", on_click=open_building, args=(a["egid"],), type="tertiary", icon=":material/open_in_new:")


@st.dialog("Customer")
def customer_dialog(cid: str | None = None, egid: int | None = None) -> None:
    """Dialog to create or edit a customer. With `egid`, a new customer is linked to that building's deal (created if needed)."""
    w = ws()
    # The customer being edited, or {} for a new one.
    c = w["customers"].get(cid, {}) if cid else {}
    # The form, filled with the customer's values (empty for a new customer).
    name = st.text_input("Name", c.get("name", ""), max_chars=MAX_TEXT, placeholder="Owner, property manager, cooperative or company")
    kind = st.selectbox("Type", CUSTOMER_KINDS, index=CUSTOMER_KINDS.index(c.get("kind", "Owner")))
    contact = st.text_input("Contact person", c.get("contact", ""), max_chars=MAX_TEXT)
    c1, c2 = st.columns(2)
    phone, email = c1.text_input("Phone", c.get("phone", ""), max_chars=MAX_TEXT), c2.text_input("E-mail", c.get("email", ""), max_chars=MAX_TEXT)
    note = st.text_area("Note", c.get("note", ""), height=80, max_chars=MAX_TEXT)
    # Save only with a name; a new customer gets a new id.
    if st.button("Save", type="primary", width="stretch", disabled=not name.strip()):
        cid = cid or new_id("c")
        # `**c` keeps fields the dialog does not show (e.g. the demo mark) and the date the customer was created.
        w["customers"][cid] = {**c, "id": cid, "name": name.strip(), "kind": kind, "contact": contact.strip(), "phone": phone.strip(), "email": email.strip(), "note": note.strip(), "created": c.get("created", today())}
        # Opened from a building: link the customer to its deal (set_deal creates the deal if needed).
        if egid is not None:
            set_deal(egid, customer=cid)
        save()
        st.rerun()


def timeline(items: list[dict], limit: int = 12) -> None:
    """Draws activities as a vertical timeline: open ones first (overdue ones lead, since activities() sorts by date), then done ones,
    newest first, at most `limit` of them. Each entry shows kind and subject, when, its state, the customer and the note."""
    t = today()
    # Open entries in the order they come (activities() sorts by date, so overdue ones lead), then done ones, newest first, at most `limit`.
    ahead = [a for a in items if not a["done"]]
    past = sorted((a for a in items if a["done"]), key=lambda a: (a["date"], a["time"]), reverse=True)
    if not ahead and not past:
        st.html("<div class='sf-note'>No activity yet.</div>")
        return
    # One HTML block per entry: class "open" makes the subject bold, "late" the date red; --c is the colour of the dot (.sf-tl).
    html = ""
    for a in ahead + past[:limit]:
        late = (not a["done"]) and bool(a["date"]) and a["date"] < t
        html += (f"<div class='sf-tl {'open' if not a['done'] else ''} {'late' if late else ''}' style='--c:{activity_colour(a)}'><div class='t'>{esc(a['kind'])}{' · ' + esc(a['title']) if a['title'] else ''}</div>"
                 f"<div class='m'>{when(a)}{' · overdue' if late else ''}{' · planned' if not a['done'] and not late else ''}{' · ' + esc(customer_name(a['customer'])) if customer_name(a['customer']) else ''}</div>"
                 f"{'<div>' + esc(a['note']) + '</div>' if a['note'] else ''}</div>")
    st.html(html)
    # The done entries that did not fit.
    if len(past) > limit:
        st.html(f"<div class='sf-note'>and {len(past) - limit} earlier entries</div>")


# ----------------------------------------------------------------------------------------------------- maps and charts
# Maps (pydeck) and charts (Altair) shared by the pages, and helpers that switch pages. Maps have no background map: they show the
# outlines of municipalities or areas from the data file, and every dot, square or area can be clicked. Without background tiles
# nothing is loaded from the internet (EMPTY_MAP_STYLE). Three pages draw maps: Leads (dots or hotspots), the section "Make the
# trip worth it" of the building page, and Areas.
#
# ---- maps and charts: maps (pydeck)
# How a click on a map reaches the page: deck() draws the map with on_select=on_map_pick. On a click Streamlit stores the clicked
# object under the map's key and calls on_map_pick() at the start of the next run, before the page is drawn. It hands the object
# to the page's handler (a building to remember("peek", …) for the quick view, or to open_building()) and counts the click. When
# the page then draws the map, deck() gives the layers new ids with that count, so the browser drops its own highlight, and the
# page marks the chosen building itself (selected_layer()).
def on_map_pick(key: str, how: dict) -> None:
    """A click on a map: `how` says what to do with a building ('egid'), a 100 m square ('ha') or an area ('area'). The counter
    makes the map forget its own selection afterwards (see deck)."""
    # pydeck reports the clicked object per layer; the first layer with a hit decides. Building dots carry "egid", hotspot squares "ha",
    # area outlines a "name".
    # The map's state reads like {"selection": {"objects": {layer id: [clicked objects]}}}; each .get(…, {}) gives an empty
    # result instead of an error where a level is missing (no click yet).
    for found in st.session_state.get(key, {}).get("selection", {}).get("objects", {}).values():
        if not found:
            continue
        # The first object of the first layer with a hit; area outlines carry their name under "properties".
        o = found[0]
        name = o.get("name") or (o.get("properties") or {}).get("name")
        # Call the handler for the kind of object, if the page passed one.
        if "egid" in o and "egid" in how:
            how["egid"](int(o["egid"]))
        elif "ha" in o and "ha" in how:
            how["ha"](int(o["ha"]))
        elif name and "area" in how:
            how["area"](str(name))
        # Count the clicks: deck() puts the count into the layer ids, so the next run draws fresh layers without the browser's own selection.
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
    # The empty style of the constants: no background tiles from the internet.
    d.map_style = EMPTY_MAP_STYLE
    d.picking_radius = 7   # a click near a small dot still hits it
    # Without handlers the map is drawn without click handling; with them a click reruns the app and calls on_map_pick.
    if pick is None:
        st.pydeck_chart(d, height=height, key=key)
    else:
        # partial(on_map_pick, key, pick) is on_map_pick with its two arguments already filled in, because Streamlit calls the
        # on_select callback without arguments.
        st.pydeck_chart(d, height=height, on_select=partial(on_map_pick, key, pick), selection_mode="single-object", key=key)


def borders() -> pdk.Layer:
    """Outlines of all municipalities as thin grey lines, not clickable: the base of most maps."""
    # GeoJSON from the metadata; grey lines at alpha 150 of 255, at least one pixel wide.
    return pdk.Layer("GeoJsonLayer", CTX.meta["municipality_outlines"], id="borders", stroked=True, filled=False, get_line_color=rgb(GREY) + [150], line_width_min_pixels=1, pickable=False)


def dot_layer(points: pd.DataFrame, colours: dict, layer: str = "buildings", small: bool = False) -> pdk.Layer:
    """Buildings as dots, each one clickable. `points` needs egid, lon, lat, label and group; `colours` maps group to colour."""
    # Only the columns the layer and its tooltip need.
    p = points[["egid", "lon", "lat", "label", "group"]].copy()
    # One colour per dot from its group, as an n × 3 array of red, green and blue.
    shades = np.array([rgb(colours[g]) for g in p["group"]], dtype="int64").reshape(-1, 3)   # also right for a layer without points
    p["r"], p["g"], p["b"] = shades[:, 0], shades[:, 1], shades[:, 2]
    # `small` (for many dots): a smaller radius and no outline.
    # get_position "[lon, lat]" and get_fill_color "[r, g, b]" are expressions pydeck evaluates for every row.
    return pdk.Layer("ScatterplotLayer", p, id=layer, get_position="[lon, lat]", get_fill_color="[r, g, b]", get_line_color=rgb(TOKENS[CTX.theme]["surface"]), stroked=not small, line_width_min_pixels=1,
                     get_radius=16 if small else 30, radius_min_pixels=3 if small else 5, radius_max_pixels=6 if small else 10, pickable=True)


def selected_layer(egid, name: str = "Selected building") -> list:
    """The building that is open next to the map (or the building of the page): a larger yellow dot with a ring in the text colour,
    drawn on top, so that it stands out among dots of every colour. An empty list if there is none."""
    if egid is None or egid not in CTX.df.index:
        return []
    # A one-row frame (loc with a list keeps a frame), with the group name for the tooltip.
    point = CTX.df.loc[[egid], ["egid", "lon", "lat", "label"]].assign(group=name)
    # Radius in metres, but at least 8 and at most 13 pixels, so that the mark stays visible at every zoom.
    return [pdk.Layer("ScatterplotLayer", point, id="selected", get_position="[lon, lat]", get_fill_color=rgb(SUN), get_line_color=rgb(TOKENS[CTX.theme]["ink"]), stroked=True, filled=True, line_width_min_pixels=3,
                      get_radius=45, radius_min_pixels=8, radius_max_pixels=13, pickable=True)]


def legend(colours: dict, used, extra: str = "", selected: str = "") -> None:
    """Legend under a map: a dot for each group in `used`, led by the mark of the chosen building if `selected` names it, then a note."""
    # The mark of the chosen building: a yellow dot with an outline, as on the map.
    mark = f"<span class='sf-dot' style='background:{SUN};outline:2px solid {TOKENS[CTX.theme]['ink']};margin:0 4px 0 2px'></span> {selected} &nbsp; " if selected else ""
    # Then a dot and the name of every group that occurs, in the order of `colours`, and the note.
    # &nbsp; is a space that HTML neither merges with others nor breaks a line at; it keeps the entries apart.
    st.html("<div class='sf-legend'>" + mark + " &nbsp; ".join(f"<span class='sf-dot' style='background:{colours[k]}'></span> {k}" for k in colours if k in set(used)) + (f" &nbsp;·&nbsp; {extra}" if extra else "") + "</div>")


def steps_legend(theme: str, low: str = "fewer", high: str = "more") -> None:
    """Legend for the five steps of RAMP: the `low` text, five colour boxes, the `high` text."""
    # Five boxes of 22 × 10 px in the colours of RAMP, between the two texts.
    st.html(f"<div class='sf-legend'>{low} " + "".join(f"<span style='display:inline-block;width:22px;height:10px;background:{c}'></span>" for c in RAMP[theme]) + f" {high}</div>")


# ---- maps and charts: charts (Altair)
def chart(c: alt.Chart, height: int = 260) -> None:
    """Draws an Altair chart at full width with the app's common settings: Swiss number format, no frame, small axis labels, theme text colour."""
    # The settings are applied to the whole chart (configure_*), so that every chart looks the same; the width follows the column.
    st.altair_chart(c.properties(height=height).configure(locale=SWISS).configure_view(strokeWidth=0).configure_axis(labelFontSize=11, titleFontSize=11, gridOpacity=0.5).configure_text(color=TOKENS[CTX.theme]["ink"]), width="stretch")


def hbars(data: pd.DataFrame, label: str, value: str, theme: str, fmt: str = ",.0f", height: int = 260, title: str = "") -> None:
    """Thin horizontal bars with the value at the end; one series, so no legend."""
    # One encoding for bars and labels: category on y in the data's order (sort=None), value on x without an axis, tooltip with both.
    # Altair's shorthand after the column name: ":N" for names (categories), ":Q" for numbers. The default fmt ",.0f" groups
    # thousands and shows no decimals (the separator is the apostrophe of SWISS).
    base = alt.Chart(data).encode(y=alt.Y(f"{label}:N", sort=None, title=None, axis=alt.Axis(labelLimit=220)), x=alt.X(f"{value}:Q", title=title or None, axis=alt.Axis(grid=False, labels=False, ticks=False, domain=False)),
                                  tooltip=[alt.Tooltip(f"{label}:N"), alt.Tooltip(f"{value}:Q", format=fmt)])
    # Bars, plus the value as text 5 px right of each bar's end (layered with +).
    chart(base.mark_bar(color=ACCENT[theme], cornerRadiusEnd=4, size=14) + base.mark_text(align="left", dx=5, fontSize=11).encode(text=alt.Text(f"{value}:Q", format=fmt)), height)


def compare_bars(rows_: list[tuple[str, float, float]], names: tuple[str, str], theme: str, height: int = 300) -> None:
    """Two series side by side per row (shares in percent): the selection in blue, the reference in grey."""
    # Long format: two rows per line of `rows_`, e.g. ("Type: 1 dwelling", 40.0, 35.0) -> (…, selection, 40.0), (…, reference, 35.0).
    data = pd.DataFrame([{"what": r[0], "who": names[i], "value": r[i + 1]} for r in rows_ for i in (0, 1)])
    # yOffset puts the two bars of a line side by side; the selection blue, the reference grey.
    c = alt.Chart(data).mark_bar(cornerRadiusEnd=3, size=9).encode(
        y=alt.Y("what:N", sort=None, title=None, axis=alt.Axis(labelLimit=220)), yOffset=alt.YOffset("who:N", sort=list(names)), x=alt.X("value:Q", title="Share of buildings (%)"),
        color=alt.Color("who:N", sort=list(names), scale=alt.Scale(domain=list(names), range=[ACCENT[theme], GREY]), legend=alt.Legend(orient="top", title=None)), tooltip=["what:N", "who:N", alt.Tooltip("value:Q", format=".1f")])
    chart(c, height)


def composition(a: pd.DataFrame, b: pd.DataFrame) -> list[tuple[str, float, float]]:
    """Shares of residential buildings without PV, in percent: this selection (`a`) against a reference (`b`). Returns lines of
    (label, share in a, share in b) for compare_bars()."""
    # Rows: the three main building types, the four construction periods, the first four heating groups of the data file, a heat
    # pump added recently, and heritage-protected buildings while the user includes them (otherwise neither side holds any).
    # mean() of a true/false column is the share of true; e.g. 40 of 100 -> 40.0.
    out = [(f"Type: {k}", 100 * float((a["building_type"] == k).mean()), 100 * float((b["building_type"] == k).mean())) for k in TYPES[:3]]
    out += [(f"Built: {k.lower()}", 100 * float((a["built_band"] == k).mean()), 100 * float((b["built_band"] == k).mean())) for k in BUILT[1:]]
    out += [(f"Heating: {k.lower()}", 100 * float((a["heating_group"] == k).mean()), 100 * float((b["heating_group"] == k).mean())) for k in CTX.meta["heating_groups"][:4]]
    out += [("Heat pump added recently", 100 * float(a["hp_recent"].mean()), 100 * float(b["hp_recent"].mean()))]
    return out + ([("Heritage-protected", 100 * float(a["listed"].mean()), 100 * float(b["listed"].mean()))] if CTX.include_protected else [])


# ---- maps and charts: page switches and filter presets
def go(page: str, **state) -> None:
    """Switch to another page from inside a page: `page` is a key of PAGES, `state` sets session values for it (e.g. the campaign
    to open). The rerun lets the shell do the switch before anything is drawn."""
    # The same request as open_building() and open_customer(): "goto" names the page. The next time the shell runs (after
    # st.rerun() here, or right after the callback where a button calls open_building()), it pops "goto" and calls
    # st.switch_page() before the sidebar or any page is drawn.
    st.session_state.update(goto=page, **state)
    # st.rerun() ends this run at once (nothing after it is drawn) and starts a new run from the top of the file.
    st.rerun()


def preset(**values) -> None:
    """Set filters of a page the user is about to open (see `sticky`), or of this page for its next run. Used for example by views
    (preset_view), by buttons that open another page on a filter ("Leads in this area", the pool of the sales pipeline tile) and by
    Audiences when it opens an audience."""
    # The values go into the store of sticky() and the widget keys are dropped, so that sticky() sets the widgets from the store when the
    # page draws them. Writing the widget keys directly would fail where this run has already drawn the widget: Streamlit refuses a
    # new value for a widget it has drawn.
    store = st.session_state.setdefault("_sticky", {})
    for k, v in values.items():
        store[k] = v
        st.session_state.pop(k, None)


def preset_view(name: str, **more) -> None:
    """Open the lead list in a named view: every filter of the view is set, not only its name, so that nothing of the view before is left."""
    # The merge order: defaults, then the view's filters (built-in or saved), then `more`; the list starts at page 1.
    # In {**a, **b, **c} a later dict wins where two of them hold the same key.
    preset(l_view=name, **{**LEAD_DEFAULTS, **view_filters(name), **more}, l_page=1)


def view_filters(name: str) -> dict:
    """The filters of a built-in or saved view, only those the lead list still has. Views saved by App 4 may hold "l_listed" (the
    old switch "Hide listed buildings"); it is ignored, because heritage-protected buildings now follow one switch for the whole app."""
    # A built-in view of that name first, else a saved one, else no filters; then only the keys the lead list still has.
    return {k: v for k, v in VIEWS.get(name, ws()["views"].get(name, {})).items() if k in LEAD_DEFAULTS}


# ----------------------------------------------------------------------------------------------------- building: shared pieces
# Pieces used by the building page and by the quick view next to lists and maps (preview): talking points, the model's reasons,
# the pills of a building, the rank of one building and the stage control.
#
# ---- building: talking points
def parcel_rate(segment: str) -> str:
    """How often buildings with PV on the same parcel installed in the validation years, against others of their type (data file)."""
    # Rows of the data file per segment and PV-on-parcel flag; only the row that pools all validation years is used.
    parcel = CTX.meta.get("parcel") or {}
    rows_ = {(q["segment"], q["pv_on_parcel"]): q for q in parcel.get("validation", []) if q["reference_year"] == "all"}
    # a: buildings with PV on the parcel, b: the others of the same type.
    a, b = rows_.get((segment, True)), rows_.get((segment, False))
    # Without both rows, or with a zero rate to compare with, the sentence stays general.
    if not a or not b or not b["per_100"]:
        return "less often than others"
    # The validation rows are kept by reference date; a building ranked on 31 Dec 2021 installed (or not) in 2022, so the outcome years are named.
    return f"{a['per_100']:.1f} in 100 a year against {b['per_100']:.1f} for other buildings of this type ({', '.join(str(y + 1) for y in parcel.get('validation_years', []))})"


def parcel_pv_elsewhere(row: pd.Series) -> bool:
    """True when the PV on the same parcel must stand in a neighbouring 100 m square: the building's own square has no other
    building with PV, neither up to the end of last year (pv_in_hectare) nor among this year's first systems (pv_new_in_hectare)."""
    # Both counts must be known and zero.
    return all(known(row[c]) and int(row[c]) == 0 for c in ("pv_in_hectare", "pv_new_in_hectare"))


def talking_points(row: pd.Series) -> list[str]:
    """Up to six sentences for a sales conversation: recent heat pump, roof, PV on or around the building, new PV of neighbours this
    year, heating, PV share of the municipality, electricity price, heritage protection. Built only from facts of the data file."""
    c, out = CTX, []
    # Recent heat pump: with the figure from the final test, how many times as often as the average building such buildings installed.
    if row["stage"] == "no_pv" and row["hp_recent"]:
        # ql: the final test's figures for buildings with the signal; ft: the whole final test (metadata final_test).
        ql, ft = (c.meta.get("final_test") or {}).get("qualified_leads"), c.meta.get("final_test") or {}
        # e.g. 3.0 against 1.0 in 100 -> "about 3.0 times as often"; without those figures: "more often than others".
        # Worded as an association, not as a sequence: the register date is the date of the entry, and heat pump and solar panels are
        # often one renovation project.
        often = f"about {ql['signal_per_100'] / ft['base_rate_per_100']:.1f} times as often as the average building, {ql['signal_per_100']:.1f} against {ft['base_rate_per_100']:.1f} in 100 in {ft['outcome_year']} (often one renovation project). The register sometimes enters the date late" if ql and ft.get("base_rate_per_100") else "more often than others"
        out.append(f"Heat pump entered in the register in {int(row['heating_year'])}: older buildings with a recently registered heat pump got solar panels {often}." if known(row["heating_year"]) else "Heat pump entered in the register recently.")
    # Roof: suitable area, potential and the orientation of the best face.
    if known(row["roof_potential_kwp"]) and row["roof_potential_kwp"] >= 1:
        side = str(row["roof_orientation"]) if known(row["roof_orientation"]) else ""
        # "Flat" for a flat roof, else the direction of the best face.
        face = ". Flat roof" if side == "Flat" else (f". The best roof face points {side.lower()}" if side else "")
        out.append(f"{fmt_int(row['roof_area_m2'])} m² of suitable roof, room for up to {fmt_int(row['roof_potential_kwp'])} kWp{face}.")
    # PV: on the building itself, in the same building complex, on the same parcel, or in the same 100 m square (the first that applies).
    if row["stage"] == "has_pv":
        power, note_ = pv_power(row)
        out.append(f"Solar panels since {int(row['pv_first_year'])}: " + (f"{power} installed" + (f" ({note_})" if note_ else "") if power != "not reported" else "power not reported") + (f", about {fmt_int(row['expansion_kwp'])} kWp of roof still unused." if known(row["expansion_kwp"]) and row["expansion_kwp"] >= 1 else "."))
    elif row["covered"]:
        out.append("Another building of the same complex already has solar panels. This roof may be covered by that system: ask before you offer.")
    elif row.get("pv_on_parcel", False):
        out.append(f"Another building on the same parcel already has solar panels{', in a neighbouring 100 m square' if parcel_pv_elsewhere(row) else ''}, perhaps a barn or garage of the same owner. Buildings like this installed {parcel_rate(row['segment'])}: ask what the existing system covers.")
    elif known(row["pv_in_hectare"]) and (int(row["pv_in_hectare"]) > 0 or not (known(row["pv_new_in_hectare"]) and int(row["pv_new_in_hectare"]) > 0)):
        # Older PV in the same 100 m square, or none at all (also none this year): "new ground".
        out.append(f"{int(row['pv_in_hectare'])} solar installation{'s' if int(row['pv_in_hectare']) != 1 else ''} within the same 100 m square by the end of {c.meta['pv_new_year'] - 1}." if int(row["pv_in_hectare"]) > 0 else "No solar panels within the same 100 m square yet: new ground.")
    # A neighbour who has just installed: first PV systems of this year in the same 100 m square, registered so far.
    if row["stage"] == "no_pv" and known(row["pv_new_in_hectare"]) and int(row["pv_new_in_hectare"]) > 0:
        n, year = int(row["pv_new_in_hectare"]), c.meta["pv_new_year"]
        out.append(f"{'A neighbour' if n == 1 else f'{n} neighbours'} in the same 100 m square installed solar panels in {year}: ask about their experience. "
                   f"Registered by {fmt_date(c.meta['pv_register_as_of'])}, more are still being reported.")
    # Heating from the register, unless the heat pump point above already covers it.
    if not row["hp_recent"] and known(row["heating_group"]) and row["heating_group"] not in ("Other or unknown",):
        out.append(f"Heating according to the register: {str(row['heating_group']).lower()}" + (f", entered {int(row['heating_year'])}." if known(row["heating_year"]) else "."))
    # Context: the PV share of the municipality and the electricity price with its change.
    share = c.extras["pv_share_municipality"].get(row["municipality"])
    if share is not None:
        out.append(f"{100 * share:.0f} % of the residential buildings in {row['municipality']} already have solar panels.")
    if known(row["tariff_rp_kwh"]):
        # price_change() adds the change against one and three years before, e.g. ": 5 % more than in 2025".
        out.append(f"Electricity costs {row['tariff_rp_kwh']:.1f} Rp/kWh here without VAT (household tariff {c.meta['tariff']['category']}, {c.meta['tariff']['year']})" + price_change(row, c.meta["tariff"]["year"]) + ".")
    if row["listed"]:
        out.append("Heritage-protected: ask what the permit allows before you make an offer.")
    # At most six, in the order above.
    return out[:6]


# ---- building: the model's reasons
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
    # e.g. with up-limits [0.1, 0.3]: Roof +0.4 -> "strong", Building age +0.05 -> "slight"; the drag is the most negative value.
    up = [(n, x, word(x, cut["up"])) for n, x in sorted(values, key=lambda v: -v[1])[:3] if x > 0]
    down = [(n, x, word(-x, cut["down"])) for n, x in sorted(values, key=lambda v: v[1])[:1] if x < 0]
    return up, down


def reason_fact(theme: str, row: pd.Series) -> str:
    """A fact from the data file that belongs to the theme, so that a reason reads as more than a heading. Themes about the
    neighbourhood have no single fact in the file."""
    # Roof: area and potential, if the roof carries at least 1 kWp.
    if theme == "Roof" and known(row["roof_potential_kwp"]) and row["roof_potential_kwp"] >= 1:
        return f"{fmt_int(row['roof_area_m2'])} m² suitable, room for up to {fmt_int(row['roof_potential_kwp'])} kWp"
    # Newer buildings often have no roof data in Sonnendach yet; the model then weighs the missing data, not a good roof.
    if theme == "Roof" and not known(row["roof_potential_kwp"]):
        return "no roof data for this building yet"
    if theme == "Roof":
        return "little suitable roof, room for less than 1 kWp"
    # Age: "around" when the year is estimated.
    if theme == "Building age" and known(row["year_built"]):
        return f"built {'around ' if row.get('year_estimated') else ''}{int(row['year_built'])}"
    # Type and size: the number of dwellings only above two, because the type already says one or two.
    if theme == "Building type and size":
        return str(row["building_type"]) + (f", {int(row['dwellings'])} dwellings" if known(row["dwellings"]) and int(row["dwellings"]) > 2 else "")
    if theme == "Solar installations nearby" and known(row["pv_in_hectare"]):
        # The model counts the installations up to the end of the last complete year; this year's are a signal of their own.
        n, year = int(row["pv_in_hectare"]), CTX.meta["pv_new_year"] - 1
        if n:
            return f"{n} installation{'s' if n != 1 else ''} within the same 100 m square by the end of {year}"
        return f"none within the same 100 m square by the end of {year}" if known(row["pv_new_in_hectare"]) and int(row["pv_new_in_hectare"]) > 0 else "none within the same 100 m square yet"
    # Uptake in the municipality: the PV share computed in load().
    if theme == "Solar uptake in the municipality":
        share = CTX.extras["pv_share_municipality"].get(row["municipality"])
        return f"{100 * share:.0f} % of the residential buildings in {row['municipality']} have solar panels" if share is not None else ""
    if theme == "Heritage protection":
        return "heritage-protected building" if row["listed"] else "no protection recorded"
    # Themes of the neighbourhood (buildings, people, zoning) have no single fact.
    return ""


def reasons_html(row: pd.Series) -> str:
    """The model's reasons as HTML lines: ▲ for themes that lift the likelihood, ▼ for the one that lowers it, each with its fact and strength."""
    up, down = reasons(row)

    def line(sign: str, colour: str, item: tuple) -> str:
        """One reason as an HTML line: arrow, theme, fact, and e.g. "strong lift" or "slight drag"."""
        fact = reason_fact(item[0], row)
        return (f"<div class='sf-point'><b style='color:{colour}'>{sign}</b><div><strong>{esc(item[0])}</strong>{': ' + esc(fact) if fact else ''}"
                f"<span style='color:var(--sf-muted)'> · {item[2]} {'lift' if item[1] > 0 else 'drag'}</span></div></div>")

    # Lifts in the accent blue, the drag in grey.
    return "".join(line("▲", "var(--sf-accent)", x) for x in up) + "".join(line("▼", "var(--sf-muted)", x) for x in down)


def price_change(row: pd.Series, year: int) -> str:
    """How the electricity price moved, as words: against last year and against three years ago. Empty if the data file has no such columns."""
    parts = []
    # The two change columns of the data file: against one and against three years before `year`.
    for column, back in (("tariff_change_1y_pct", 1), ("tariff_change_3y_pct", 3)):
        if column in row.index and known(row[column]):
            v = float(row[column])
            shown = f"{abs(v):.0f}"   # rounded as shown: 0.5 rounds to 0, which reads as "the same"
            # e.g. +5.2 -> "5 % more than in 2025"; -0.4 -> "the same as in 2025".
            parts.append(f"{shown} % {'more' if v > 0 else 'less'} than in {year - back}" if shown != "0" else f"the same as in {year - back}")
    # ": " and both parts, or nothing if neither column has a value.
    return ": " + ", ".join(parts) if parts else ""


# ---- building: pills, rank and stage control
def lead_pills(row: pd.Series) -> str:
    """Pills for the header of a building: "Has PV" or its class with its reference (territory or canton), its stage, and its signals."""
    theme, out = CTX.theme, []
    # First pill: "Has PV", or the class with the reference it was ranked in.
    if row["stage"] == "has_pv":
        out.append(pill("Has PV", SUN))
    elif known(row.get("cls")):
        # A building outside the territory is ranked in the canton (see one()), so its pill names the canton.
        where = "territory" if CTX.scope == "territory" and not row.get("outside") else "canton"
        out.append(pill(f"{row['cls']} of the {where}" if row["cls"] != "Other" else f"Below top 20% of the {where}", CLASS_COLOURS[theme][row["cls"]]))
    # Then the pipeline stage and the signals.
    stage = stage_of(row["egid"])
    out += ([pill(stage, STAGE_COLOURS[stage])] if stage else []) + [pill(s) for s in signals(row)]
    return " ".join(out)


def one(egid: int) -> pd.Series:
    """One building with its rank. A building outside the chosen territory has no rank in it: it gets its rank in the canton, and
    `outside` says so, so that the page names the right reference."""
    # The building page and the quick view use it; both can show any building, also one outside the chosen territory (found by
    # the search, or a customer's building). In a territory such a building has no rank there (pct is NaN), so it takes its rank
    # and class in the canton, and lead_pills() names the canton. A building without any rank (with PV, or a new build while they
    # are left out) keeps NaN; the pages then say that it is not ranked, or show "Has PV".
    # with_ranks() on a one-row frame; .copy() so that the row can be changed.
    # loc[[egid]] (a list) keeps a table, which with_ranks() needs; .iloc[0] then takes its only row as a Series.
    row = with_ranks(CTX.df.loc[[egid]]).iloc[0].copy()
    row["outside"] = False
    # Outside the territory: take the canton's rank and class, and mark the row as outside.
    if CTX.scope == "territory" and not known(row["pct"]) and known(row["pct_canton"]):
        r = CTX.ranks.loc[egid]
        row["pct"], row["rank"], row["size"], row["outside"] = float(r["pct_canton"]), r["rank_can"], r["size_can"], True
        # class_of() works on a Series, so the one percentile goes in as a Series of one value and [0] takes its class.
        row["cls"], row["strong"] = str(class_of(pd.Series([row["pct"]]))[0]), bool(row["pct"] <= 0.05)
    return row


def stage_chosen(egid: int, box: str) -> None:
    """Callback of the stage box: writes the chosen stage into the deal (set_deal also logs the change in the timeline)."""
    set_deal(egid, stage=st.session_state[box])


def stage_control(egid: int, key: str, container=st) -> None:
    """Add to the pipeline, or change the stage. The deal decides what the box shows, because the stage also changes elsewhere
    (logging a call moves a new deal on); what the user chooses arrives through the callback."""
    d = deal(egid)
    # Not in the pipeline yet: a button that creates the deal.
    if d is None:
        container.button("Add to pipeline", key=f"{key}_add_{egid}", on_click=set_deal, args=(egid,), width="stretch", icon=":material/add:")
        return
    # A key per page and building, so that boxes of different buildings never share a state.
    box = f"{key}_stage_{egid}"
    # The box shows the deal's current stage on every run; a choice reaches the deal through the callback.
    st.session_state[box] = d["stage"]
    # on_change: when the user picks another stage, Streamlit calls stage_chosen(egid, box) first and then runs the page again.
    container.selectbox("Stage", STAGES, key=box, on_change=stage_chosen, args=(egid, box), label_visibility="collapsed")


# ---- building: quick view
def preview(egid: int, key: str) -> None:
    """The quick view next to a list or a map: the essentials and the next action, without leaving the page."""
    # Leads draws it beside its list and its map, for the building chosen there; one() supplies the rank, of the territory or, for
    # a building outside it, of the canton.
    row = one(egid)
    # Header: label, place, type and year, then the pills.
    st.markdown(f"**{row['label']}**")
    st.html(f"<div class='sf-note' style='margin:-8px 0 8px'>{esc(row['municipality'])}{' · ' + esc(row['district']) if row['district'] else ''} · {esc(row['building_type'])}{' · built ' + str(int(row['year_built'])) if known(row['year_built']) else ''}</div><div class='sf-chips'>{lead_pills(row)}</div>")
    # Two facts: the roof potential (what kWp means is in its (i) box), and the adoption rate (no PV, ranked), "Not ranked" (no PV, no
    # rank in this run) or the installed system (PV). The
    # adoption rate names the class it belongs to, the class in the whole canton, because the badge above may show another class (ranked
    # in the territory; decision E-055).
    # The class of the adoption rate as text; "Other" reads "below top 20%".
    rate_class = str(row["class_segment"]) if row["class_segment"] != "Other" else "below top 20%"
    # A building without PV that has no rank in this run (a new build while "Include new builds" is off, or no rank in the current
    # selection) says so, as the building page does, instead of an adoption rate with a class: lists and expected numbers leave it out
    # (eighth app test: a new build showed "class Top 1% in the canton" here and "not ranked" on its page).
    if row["stage"] == "no_pv" and not known(row["pct"]):
        second = ("Rank", "Not ranked", "new build: only with “Include new builds”" if row["new_build"] else "not in the current selection")
    elif row["stage"] == "no_pv":
        # The building's own rate, and the plain rate of its class in the canton for comparison (decision E-060).
        second = ("Adoption rate", f"{100 * row['rate']:.1f} in 100" if known(row["rate"]) else "–",
                  f"{CTX.meta['rates_expected_year']} · class {rate_class}: {100 * row['class_rate']:.1f}" if known(row["class_rate"]) else str(CTX.meta["rates_expected_year"]))
    else:
        power, note_ = pv_power(row)
        second = ("Installed", power, note_ or f"since {int(row['pv_first_year'])}")
    facts([("Roof potential", fmt_roof_kwp(row["roof_potential_kwp"]), "", about_roof()), second])
    # The first three talking points. The model's themes are not repeated here: the talking points cover them, and the building page
    # shows them with facts and strength (decision E-058).
    st.html("".join(f"<div class='sf-point'><b>›</b><div>{p}</div></div>" for p in talking_points(row)[:3]))
    # Actions without leaving the page: open the building page, add it to the pipeline or change its stage, log a call, schedule a meeting.
    b1, b2 = st.columns(2)
    # "Open" goes to the building page; keys carry the page prefix and the building, so that buttons of two views never clash.
    b1.button("Open", key=f"{key}_open_{egid}", on_click=open_building, args=(int(egid),), type="primary", width="stretch", icon=":material/open_in_new:")
    stage_control(egid, key, b2)
    b3, b4 = st.columns(2)
    # "Log activity" opens the dialog for a done call, "Schedule" one for a meeting.
    if b3.button("Log activity", key=f"{key}_log_{egid}", width="stretch", icon=":material/edit_note:"):
        activity_dialog(egid=egid, kind="Call", done=True)
    if b4.button("Schedule", key=f"{key}_plan_{egid}", width="stretch", icon=":material/event:"):
        activity_dialog(egid=egid, kind="Meeting")
    # An overdue activity in red, then what happens next, or an amber warning if an open deal has nothing planned from today on.
    late, nxt = overdue_activity(egid), next_activity(egid)
    if late:
        st.html(f"<div class='sf-note' style='color:var(--sf-bad)'>Overdue: {esc(late['kind'].lower())} · {when(late)}</div>")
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
# What each stage means: the tooltip of every step and box of the pipeline strip on the sales home (tile_pipeline); the help of the
# stage box in the deal form names "Qualified".
STAGE_NOTES = {"New": "in the pipeline, not yet contacted", "Contacted": "first contact made", "Qualified": "owner interested, roof and ownership fit", "Site visit": "visit on site planned or done", "Offer": "offer sent",
               "Negotiation": "offer discussed, decision pending", "Won": "contract signed", "Lost": "closed without a deal"}


def my_deals() -> dict[int, dict]:
    """The deals on buildings of the chosen territory, as {building number: deal}. Used by home tiles and the pipeline."""
    # Deal keys are text (JSON keys), so int() turns them back into building numbers. The territory's index holds the building
    # numbers, so `in CTX.territory.index` keeps the deals on buildings of the chosen territory.
    return {int(e): d for e, d in ws()["deals"].items() if int(e) in CTX.territory.index}


# ---- Home: tiles of the sales home
def tile_pipeline() -> None:
    """Tile "Sales pipeline": strong leads not yet in the pipeline, the open stages with their deals and kWp, and won and lost this year.
    A click on the pool opens the lead list on untouched Top 5 % leads; a click on a stage or box opens the pipeline."""
    # How the figures are made: the pool counts strong leads without a deal; each open stage counts its deals and adds up their
    # values (deal_value(): the value typed on the deal, else the system price for its size); the boxes Won and Lost count only
    # the deals that entered that stage in the current calendar year (stage_since), as their labels say.
    c, deals = CTX, my_deals()
    # Title only, without an (i) box: each step and each box carries the note of its stage (STAGE_NOTES) as a tooltip.
    section("Sales pipeline")
    # The pool: strong leads (Top 5 % of the scope) that are not in the pipeline yet.
    # `&` keeps the rows where both conditions are True; `~` turns True into False, so `~….isin(…)` means "not among the deals".
    free = c.pool[c.pool["strong"] & ~c.pool["egid"].isin(list(deals))]
    # The deals of each stage, e.g. {"New": [building numbers], "Contacted": […], …}.
    by_stage = {s: [e for e, d in deals.items() if d["stage"] == s] for s in STAGES}
    # The current year as text, e.g. "2026", to compare with the first four characters of stage_since.
    year = today()[:4]

    def closed_box(stage: str) -> dict:
        """Won and lost stand apart from the open stages, each with one fact: where the last deal was won, why deals are lost."""
        # Deals that reached this stage in the current year, the latest first.
        mine = sorted((e for e in by_stage[stage] if str(deals[e].get("stage_since", ""))[:4] == year), key=lambda e: deals[e].get("stage_since", ""), reverse=True)
        # For lost deals: how often each reason was given.
        reasons = pd.Series([str(deals[e].get("lost_reason") or "").strip() for e in mine], dtype="object")
        # Empty reasons are dropped; value_counts() counts each reason and puts the most frequent first, so index[0] below is that
        # reason and iloc[0] how often it was given.
        reasons = reasons[reasons != ""].value_counts()
        # One fact per box: none yet; for Lost the most frequent reason; otherwise the date and place of the latest deal.
        if not mine:
            fact = "none yet this year"
        elif stage == "Lost" and len(reasons):
            # The top reason with a small first letter, and how many of this year's lost deals gave it.
            fact = f"most often: {reasons.index[0][:1].lower() + reasons.index[0][1:]} ({reasons.iloc[0]} of {len(mine)})"
        else:
            fact = f"last: {fmt_date(deals[mine[0]].get('stage_since', ''))} · {c.df.at[mine[0], 'municipality']}"
        # Won: the value of this year's won deals in front, e.g. "CHF 84k · last: 03.12.2026 · Uster" (decision E-062).
        if stage == "Won" and mine:
            fact = f"{fmt_chf(sum(deal_value(e) for e in mine), short=True)} · {fact}"
        return {"id": stage, "label": f"{stage} in {year}", "value": fmt_int(len(mine)), "sub": fact, "color": STAGE_COLOURS[stage], "note": STAGE_NOTES[stage]}

    # Data for the component (see PIPE_CSS): the pool, one step per open stage with its deals and their value (deal_value, decision
    # E-062; short, e.g. "CHF 84k", because six steps share the tile's width), and the boxes for won and lost.
    # The pool in blue, without a note (owner's wish of 5.12.2026, decision E-064).
    data = {"pool": {"value": fmt_int(len(free)), "label": "strong leads, not in your pipeline yet", "go": "Open leads →"},
            "steps": [{"id": s, "label": s, "note": STAGE_NOTES[s], "value": fmt_int(len(by_stage[s])), "sub": fmt_chf(sum(deal_value(e) for e in by_stage[s]), short=True), "color": STAGE_COLOURS[s]} for s in OPEN_STAGES],
            "closedTitle": "Closed deals", "closed": [closed_box(s) for s in CLOSED_STAGES]}
    # Draw the component; `picked` is what the user clicked in this run, if anything.
    # A click is an event: it starts a new run, and only in that run got() returns the clicked id ("pool" or a stage), else None.
    picked = got(C_PIPE(key="h_pipe", data=data, on_pick_change=_noop), "pick")
    # The pool opens the lead list on untouched Top 5 % leads of the whole territory, the leads the tile counts (an area chosen before
    # is reset, so that the list shows as many); a stage or a box opens the pipeline.
    if picked == "pool":
        preset_view(DEFAULT_VIEW, l_strength="Top 5%", l_status="Untouched", l_area=WHOLE)
        go("leads")
    elif picked in STAGES:
        go("pipeline")


def tile_agenda() -> None:
    """Tile "Agenda": open activities of the next seven days, as a list or as a strip of seven days. The choice is kept in the
    workspace."""
    # Today and the six days after it; t and end as ISO text for comparing with the activities' dates.
    days = [dt.date.today() + dt.timedelta(days=i) for i in range(7)]
    t, end = days[0].isoformat(), days[-1].isoformat()
    # The view starts from the choice saved in the workspace ("Calendar" if none or unknown).
    # Calendar first and by default (owner's wish of 5.12.2026, decision E-064); a saved "List" stays.
    # setdefault() writes the value only while the key does not exist yet; once it exists, the switch keeps the user's choice.
    st.session_state.setdefault("h_agenda_view", setting("agenda_view", "Calendar") if setting("agenda_view", "Calendar") in ("List", "Calendar") else "Calendar")
    # Heading on the left, the switch Calendar / List on the right.
    left, right = st.columns([3, 2], vertical_alignment="center")
    with left:
        # Title only: the seven days show in the list and the strip themselves (decision E-058).
        section("Agenda")
    with right:
        # on_change=keep stores the choice in the workspace setting "agenda_view".
        view = st.segmented_control("Agenda as", ["Calendar", "List"], key="h_agenda_view", required=True, label_visibility="collapsed", on_change=keep, args=("agenda_view", "h_agenda_view"))
    # Open, dated activities of the next seven days, notes left out, only on buildings in the data file (or on no building); the
    # entries of today are the ones the key figure "Appointments today" counts.
    items = planned(t, end)
    # List: up to eight rows.
    if view != "Calendar":
        handle_activity(rows("h_agenda", [activity_row(a) for a in items[:8]], empty="Nothing planned in the next seven days.", dense=True))
        if len(items) > 8:
            st.html(f"<div class='sf-note'>and {len(items) - 8} more in the calendar</div>")
        return
    # Calendar: a strip of seven day cells (the calendar component in mode "Strip"), up to five entries per day.
    # One cell per day with its entries; `tip` is the tooltip: time, kind, subject, building and customer.
    # Empty parts (no time, no building, no customer) are left out of the tooltip by `if x`, so that no " · " stands alone.
    cells = [{"date": d.isoformat(), "label": f"{d.day}.{d.month}.", "out": False, "today": i == 0,
              "items": [{"id": a["id"], "time": a["time"], "title": a["title"] or a["kind"], "color": activity_colour(a), "done": False, "late": False,
                         "tip": " · ".join(x for x in (a["time"], a["kind"], a["title"], str(CTX.df.at[a["egid"], "label"]) if a["egid"] in CTX.df.index else "", customer_name(a["customer"])) if x)} for a in items if a["date"] == d.isoformat()]}
             for i, d in enumerate(days)]
    # "weekdays": each day's short name (f"{d:%a}" writes the weekday's abbreviation), because the strip starts today, not on a
    # Monday.
    r = C_CAL(key="h_agenda_cal", data={"days": cells, "weekdays": [f"{d:%a}" for d in days], "mode": "Strip", "max": 5}, on_day_change=_noop, on_item_change=_noop)
    # A click on an entry opens it; a click elsewhere in a day opens a new activity on that date.
    if got(r, "item") in ws()["activities"]:
        activity_dialog(aid=got(r, "item"))
    elif got(r, "day"):
        activity_dialog(date=dt.date.fromisoformat(got(r, "day")))


def tile_next() -> None:
    """Tile "Next best leads": the five best-ranked buildings of the pool that are not in the pipeline and not set back, each with a
    button to add it to the pipeline. A click opens the building."""
    c = CTX
    section("Next best leads")
    # The pool is best-ranked first: leave out buildings with a deal and set-back ones, then take five.
    # The filters keep the pool's order (percentile within the building type, both types interleaved), so head(5) takes the five
    # best that are left. Set-back buildings (PV already on the same parcel or, for larger buildings, in the same building complex)
    # installed less often; this tile leaves them out, while the lead list keeps them and can move them to its end.
    free = c.pool[~c.pool["egid"].isin([int(e) for e in ws()["deals"]]) & ~c.pool["set_back"]].head(5)
    r = rows("h_next", lead_rows(free, cols=("Type and year", "Roof")), actions=(("add", "Add to pipeline"),), empty="No untouched lead left in this territory.", dense=True)
    # "Add to pipeline" creates the deal; a click on a row opens the building.
    if r.act and r.act.get("a") == "add":
        # set_deal() adds the deal; st.rerun() stops this run and starts a new one, so that every tile shows it at once.
        set_deal(int(r.act["id"]))
        st.rerun()
    if r.pick is not None:
        open_building(int(r.pick))
        st.rerun()


def alert_rows(items: list[dict]) -> list[dict]:
    """Alerts (from alerts()) as rows: a coloured chip for the type, building and customer, and a button: "Done" for an overdue activity,
    "Plan" for the others."""
    # Chip text and colour per alert type.
    label = {"overdue": ("Overdue", SIG["bad"]), "no_next": ("No next step", SIG["warn"]), "first": ("To contact", SIG["warn"]), "stalled": ("Stalled", SIG["warn"])}
    out = []
    for x in items:
        # Second line: building and municipality (if in the data file) and customer.
        place = " · ".join(([str(CTX.df.at[x["egid"], "label"]), str(CTX.df.at[x["egid"], "municipality"])] if x["egid"] in CTX.df.index else []) + ([customer_name(x["customer"])] if customer_name(x["customer"]) else []))
        # An overdue activity gets "Done", the other alerts "Plan".
        out.append({"id": x["id"], "title": x["title"], "sub": place, "chips": [[label[x["type"]][0], label[x["type"]][1], ""]], "right": x["when"], "actions": [["done", "Done"]] if x["type"] == "overdue" else [["plan", "Plan"]]})
    return out


def tile_alerts() -> None:
    """Tile "Alerts" on the sales home: up to eight alerts about the territory (or about no building), as many as the Agenda lists."""
    # Alerts about buildings of the territory, and those without a building: the same list the key figure "Alerts" counts.
    items = open_alerts()
    section("Alerts")
    # alerts() sorts overdue activities first (the oldest first), then deals without a next step, then stalled deals, so the eight
    # rows shown start with the overdue activities. One deal can appear twice: without a next step and stalled.
    r = rows("h_alerts", alert_rows(items[:8]), empty="Nothing needs your attention.", dense=True)
    # Look up an alert by its row id.
    by_id = {x["id"]: x for x in items}
    # "Done" closes an overdue activity; "Plan" opens a new call for the building. A click on a row opens the overdue activity or the building.
    if r.act and r.act.get("id") in by_id:
        x = by_id[r.act["id"]]
        # st.rerun() ends the run at once, so after "Done" the dialog below never opens; the other button ("Plan") opens it.
        if r.act.get("a") == "done":
            complete_activity(x["id"])
            st.rerun()
        activity_dialog(egid=x["egid"], kind="Call")
    elif r.pick in by_id:
        x = by_id[r.pick]
        if x["type"] == "overdue":
            activity_dialog(aid=x["id"])
        elif x["egid"] is not None:
            open_building(x["egid"])
            st.rerun()
    # The tile lists eight alerts at most (App 5.1.3: the demo's eight all show); the rest is only counted.
    if len(items) > 8:
        st.html(f"<div class='sf-note'>and {len(items) - 8} more</div>")


# ---- Home: tiles of the marketing home
def campaign_since(k: dict) -> str:
    """The day from which a campaign's results count (ISO text): the later of its launch and its start. A deal that moved before it is not
    a result of the campaign; a campaign launched to start later counts nothing until it starts."""
    # ISO dates compare as text, so max() gives the later date; a missing date counts as "", which is smaller than any date.
    return max(k.get("launched") or "", k.get("start") or "")


def campaign_stats(k: dict) -> dict:
    """What became of the recipients of a campaign, read from the stages of their deals: recipients, contacted (beyond New),
    qualified (Qualified to Won), won, and the expected number stored at launch. Only deals opened since the campaign started count
    (campaign_since, stage_from). Also used by the Campaigns page."""
    since = campaign_since(k)
    # One entry per recipient: the stage of its deal if that deal was opened on or after `since`, else None (stage_from()).
    stages = [stage_from(e, since) for e in k.get("recipients", [])]
    # Contacted: in any stage after "New" (lost deals included); qualified: from "Qualified" to "Won".
    # sum() over True and False counts the True ones (True counts as 1). A recipient without a deal opened since the start (None)
    # counts in none of them.
    return {"recipients": len(stages), "contacted": sum(s in STAGES[1:] for s in stages), "qualified": sum(s in QUALIFIED_OR_FURTHER for s in stages), "won": sum(s == "Won" for s in stages), "expected": float(k.get("expected") or 0.0)}


def campaign_row(k: dict, compact: bool = False) -> dict:
    """A campaign as a row: name, channel, recipients and dates, a chip for its status and, once launched, how many were reached and won
    against the expected number. `compact` leaves bar and result out (the campaign list on the campaign page)."""
    s = campaign_stats(k)
    # e.g. "01.12.2026 to 31.12.2026" (no dash between words, a writing rule of version 5, decision E-058); only the
    # dates that are set.
    period = " to ".join(fmt_date(k[x]) for x in ("start", "end") if k.get(x))
    # Row: name; channel, recipients and period; status chip; once launched also the bar of reached recipients and the number won. The
    # expected number is not shown after launch (owner's wish of 5.12.2026, decision E-064; independent test of App 5.4.0, K2). fmt_n
    # writes "1 recipient" for a single one.
    # `**{…}` unpacks a dict into this one: "bar" and "right" are added only when the campaign has recipients and the row is not
    # compact; otherwise nothing is added.
    return {"id": k["id"], "title": k["name"], "sub": " · ".join([k["channel"]] + ([fmt_n(s["recipients"], "recipient")] if s["recipients"] else ["no recipients yet"]) + ([period] if period else [])),
            "chips": [[k["status"], state_colour(k["status"]), ""]], **({"bar": [s["contacted"] / s["recipients"], f"{s['contacted']} of {fmt_int(s['recipients'])} reached"], "right": f"{s['won']} won"} if s["recipients"] and not compact else {})}


def tile_campaigns() -> None:
    """Tile "Campaigns": up to five campaigns with their progress; a click opens the campaign."""
    section("Campaigns")   # each launched campaign's row says "{n} of {N} reached" and "{w} won" (campaign_row(); no expected number, decision E-064)
    # Running campaigns first (index 2 of CAMPAIGN_STATES), then by start date, undated ones last.
    # The key is a pair, compared part by part: False sorts before True, so running campaigns (False) come first; "9999" puts
    # campaigns without a start date after all dated ones.
    ks = sorted(ws()["campaigns"].values(), key=lambda k: (CAMPAIGN_STATES.index(k["status"]) not in (2,), k.get("start") or "9999"))
    r = rows("h_camp", [campaign_row(k) for k in ks[:5]], empty="No campaign yet. Plan one under Campaigns.", dense=True)
    # A click opens the campaign on the Campaigns page (k_open).
    if r.pick is not None:
        go("campaigns", k_open=r.pick)


def tile_upcoming() -> None:
    """Tile "Coming up": starts and ends of campaigns in the next 30 days."""
    t, end = today(), (dt.date.today() + dt.timedelta(days=30)).isoformat()
    section("Coming up", "next 30 days")
    # (date, text, campaign) for every start and end within the next 30 days, by date. A campaign of one day shows once, as "On",
    # instead of "Starts" and "Ends" on the same day.
    def label(k: dict, x: str) -> str:
        return "On" if k.get("start") == k.get("end") else ("Starts" if x == "start" else "Ends")
    events = sorted([(k[x], f"{label(k, x)}: {k['name']}", k) for k in ws()["campaigns"].values() for x in ("start", "end")
                     if k.get(x) and t <= k[x] <= end and not (x == "end" and k.get("start") == k.get("end"))], key=lambda e: e[0])
    # At most six rows; the row id adds a counter to the campaign id, because one campaign can start and end in the window.
    r = rows("h_up", [{"id": f"{k['id']}{i}", "time": fmt_day(d), "title": text, "sub": k["channel"], "chips": [[k["status"], state_colour(k["status"]), ""]]} for i, (d, text, k) in enumerate(events[:6])], empty="No campaign starts or ends in the next 30 days.", dense=True)
    # Row ids are the campaign id plus a counter (one campaign can have two dates); the first nine characters are the campaign id.
    if r.pick is not None:
        go("campaigns", k_open=str(r.pick)[:9])


def tile_areas() -> None:
    """Tile "Where to go next": the five areas of the territory with the most installations per 100 buildings, by the area forecast as on
    the page Areas (decision E-058, D-2: the number tested for whole areas; a click opens the area there)."""
    section("Where to go next", "per 100 buildings", about=about_area())
    # The area table of the territory: areas with a forecast, the five highest per 100 buildings.
    t = area_table()
    t = t[~t["small"]].sort_values("per_100", ascending=False).head(5)   # areas under area_ranges["too_small_below"] buildings (300) get no forecast: too uncertain
    # Bars relative to the highest rate shown (at least 0.01, so that nothing divides by 0). keep_bar: the rate is what the tile ranks
    # by, so its bar stays in a narrow column too (tenth app test: invisible at 375 px).
    # itertuples() gives one row at a time as a named tuple (x.per_100 is that row's value); zip() pairs each row with its area.
    r = rows("h_areas", [{"id": a, "n": i + 1, "title": a, "sub": f"{fmt_n(x.buildings, 'building')} without PV · {x.share_pv:.0f} % already have PV", "bar": [x.per_100 / max(t["per_100"].max(), 0.01), f"{x.per_100:.1f} per 100"], "right": f"{fmt_count(x.expected)} forecast"}
                          for i, (a, x) in enumerate(zip(t.index, t.itertuples()))], empty=f"No area in this territory has the {fmt_int(CTX.meta['area_ranges']['too_small_below'])} buildings without solar panels a forecast needs.", dense=True, keep_bar=True)
    # A click opens the area on the Areas page.
    if r.pick is not None:
        go("areas", a_area=r.pick)


def marketing_alerts() -> list[dict]:
    """Campaign alerts as rows: running past its end date, running and ending within 7 days, draft or planned with a start within 7 days
    (or already past), and drafts without dates."""
    t, out = dt.date.today(), []
    for k in ws()["campaigns"].values():
        # Start and end as dates, None where not set.
        start, end = (dt.date.fromisoformat(k[x]) if k.get(x) else None for x in ("start", "end"))
        # The first rule that applies sets the alert of a campaign.
        if k["status"] == "Running" and end and end < t:
            out.append((k, "Ended, not closed", SIG["bad"], f"ended {fmt_date(k['end'])}"))
        elif k["status"] == "Running" and end and (end - t).days <= 7:
            out.append((k, "Ends soon", SIG["warn"], fmt_day(k["end"])))
        # A launched campaign that starts later is Planned too; it needs no alert until its start has passed (independent test of
        # App 5.3.0, U5: it read "Starts soon, not launched").
        elif k["status"] in ("Draft", "Planned") and start and (start - t).days <= 7 and not k.get("recipients"):
            out.append((k, "Starts soon, not launched" if start >= t else "Start date passed", SIG["warn"] if start >= t else SIG["bad"], fmt_day(k["start"])))
        elif k["status"] == "Planned" and start and start < t:
            out.append((k, "Started, still Planned", SIG["warn"], fmt_day(k["start"])))
        elif k["status"] == "Draft" and not start:
            out.append((k, "Draft without dates", SIG["off"], ""))
    # As rows for rows(): name, channel, a chip with the alert, and the date on the right.
    return [{"id": k["id"], "title": k["name"], "sub": k["channel"], "chips": [[text, colour, ""]], "right": right} for k, text, colour, right in out]


def tile_malerts() -> None:
    """Tile "Alerts" on the marketing home: campaign alerts; a click opens the campaign."""
    items = marketing_alerts()
    section("Alerts")
    r = rows("h_malerts", items[:7], empty="Nothing needs your attention.", dense=True)
    if r.pick is not None:
        go("campaigns", k_open=r.pick)


# ---- Home: chart tiles and their helpers
def bars_with_labels(data: pd.DataFrame, x: str, y: str, height: int = 230, colour: str | None = None, ordinal: bool = True) -> None:
    """Vertical bars with the value on top, one series. x is an ordinal axis (years, weeks) unless `ordinal` is False."""
    # x: ordinal (O) keeps the order of the data, nominal (N) is for names; y has no axis, the value stands on each bar.
    # Altair reads a column's type after the colon: ":Q" a number (quantitative), ":N" a name (nominal), ":O" an ordered category.
    base = alt.Chart(data).encode(x=alt.X(f"{x}:{'O' if ordinal else 'N'}", sort=None, title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y(f"{y}:Q", title=None, axis=alt.Axis(labels=False, ticks=False, domain=False, grid=False)), tooltip=[alt.Tooltip(f"{x}:N"), alt.Tooltip(f"{y}:Q", format=",.0f")])
    # Bars, plus the value 8 px above each bar.
    # `+` lays the text layer over the bar layer: one chart with the same axes.
    chart(base.mark_bar(color=colour or ACCENT[CTX.theme], cornerRadiusEnd=4, size=22) + base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text(f"{y}:Q", format=",.0f")), height)


def installations_per_year(buildings: pd.DataFrame) -> pd.DataFrame:
    """First installations per year among the buildings: the ten years up to the latest complete year of the PV register, a year
    without an installation as 0, so that every area shows the same ten years. Systems of the current year are still being
    reported, so its bar would look like a drop; it is left out, and the caption on Areas says so."""
    # The latest complete year of the PV register (CTX.complete_year, set in the shell).
    last = CTX.complete_year
    # First-installation years of the buildings with PV.
    seen = buildings.loc[buildings["stage"] == "has_pv", "pv_first_year"].dropna().astype(int)
    # Count per year, put onto the ten years with 0 for years without any, as a frame with the columns year and installations.
    # value_counts() counts the buildings per year; reindex() puts the counts onto the ten years up to `last`, 0 where a year is
    # missing, and drops years outside them; reset_index() turns the years into the column "year".
    return seen.value_counts().reindex(pd.RangeIndex(last - 9, last + 1, name="year"), fill_value=0).reset_index(name="installations")


def installation_years() -> str:
    """The ten years the installation charts show, e.g. "2016–2025" (see installations_per_year)."""
    return f"{CTX.complete_year - 9}–{CTX.complete_year}"


def tile_market() -> None:
    """Tile "Installations per year": first installations in the territory per year, the ten years up to the latest complete year
    of the PV register. It counts the buildings of CTX.territory, the whole canton if no territory is chosen; the title has no
    subtitle."""
    section("Installations per year")
    # One bar per year.
    bars_with_labels(installations_per_year(CTX.territory), "year", "installations")


def tile_strength() -> None:
    """Tile "Leads by strength and type": buildings in the Top 20 % of the scope per building type, stacked by class."""
    c = CTX
    section("Leads by strength and building type", f"top 20 % of the {'territory' if c.scope == 'territory' else 'canton'}")
    # Number of Top 20 % leads (classes Top 1% to Top 20%) per building type and class.
    # size() counts the rows of each (type, class) pair; reset_index() turns the result into a table with the columns
    # building_type, cls and buildings, the long form Altair draws from.
    data = c.pool[c.pool["cls"] != "Other"].groupby(["building_type", "cls"]).size().rename("buildings").reset_index()
    # Stacked in the order of CLASSES (Top 1% first): the calculated field "rank" is the position of the class in that list.
    cc = alt.Chart(data).mark_bar(size=18, stroke=TOKENS[c.theme]["card"], strokeWidth=2).encode(
        y=alt.Y("building_type:N", sort=TYPES, title=None), x=alt.X("buildings:Q", title="Buildings"), order=alt.Order("rank:Q"),
        color=alt.Color("cls:N", sort=CLASSES[:4], scale=alt.Scale(domain=CLASSES[:4], range=[CLASS_COLOURS[c.theme][k] for k in CLASSES[:4]]), legend=alt.Legend(orient="top", title=None)),
        tooltip=["building_type:N", "cls:N", alt.Tooltip("buildings:Q", format=",.0f")]).transform_calculate(rank=f"indexof({json.dumps(CLASSES)}, datum.cls)")
    chart(cc, 230)


def tile_activity() -> None:
    """Tile "Activities per week": contacts marked done per week (Monday to Sunday), the last eight weeks."""
    section("Activities per week", "calls, visits, meetings and letters done")
    # The Monday of this week, and the Mondays of the seven weeks before, oldest first.
    # weekday() is 0 on a Monday, so subtracting it gives this week's Monday; range(7, -1, -1) counts 7, 6, …, 0.
    monday = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    weeks = [monday - dt.timedelta(days=7 * i) for i in range(7, -1, -1)]
    # Calls, visits, meetings and letters marked done; entries the app wrote itself are not counted.
    done = [dt.date.fromisoformat(a["date"]) for a in activities() if a["done"] and not a["auto"] and a["date"] and a["kind"] in KINDS[:4]]
    # Per week: the done contacts dated from its Monday to the Sunday after; labels such as "30.11.".
    data = pd.DataFrame({"week": [f"{w:%d.%m.}" for w in weeks], "activities": [sum(w <= d < w + dt.timedelta(days=7) for d in done) for w in weeks]})
    bars_with_labels(data, "week", "activities")


def tile_value() -> None:
    """Tile "Pipeline value by stage": the value in CHF of the open deals in each stage (deal_value, decision E-062; up to App 5.1.3 in kWp)."""
    deals = my_deals()
    section("Pipeline value by stage")
    # Value, kWp and number of the open deals per stage; the bars show the value, the tooltip all three.
    stage_bars(pd.DataFrame({"stage": OPEN_STAGES, "CHF": [sum(deal_value(e) for e, d in deals.items() if d["stage"] == s) for s in OPEN_STAGES],
                             "kWp": [sum(deal_kwp(e) for e, d in deals.items() if d["stage"] == s) for s in OPEN_STAGES], "deals": [sum(d["stage"] == s for d in deals.values()) for s in OPEN_STAGES]}), "CHF", OPEN_STAGES)


def months_around(back: int, ahead: int = 0) -> list[str]:
    """Months as ISO text ("2026-11"), oldest first: `back` months before this one, this month and `ahead` after it; e.g. in February
    2027 with back=5: "2026-09" to "2027-02"."""
    first = dt.date.today().replace(day=1)
    # Month number counted from year 0 (year × 12 + month − 1), shifted by i and split back into year and month.
    # `//` divides and drops the remainder, `%` gives the remainder: the quotient is the year and the remainder + 1 the month,
    # so a count past December goes on with January of the next year, and a count back past January with December of the year
    # before.
    return [f"{(first.year * 12 + first.month - 1 + i) // 12}-{(first.year * 12 + first.month - 1 + i) % 12 + 1:02d}" for i in range(-back, ahead + 1)]


def month_label(ym: str) -> str:
    """A month of months_around() as the charts write it, e.g. "2026-11" -> "11.2026"."""
    return f"{ym[5:]}.{ym[:4]}"


def tile_closed() -> None:
    """Tile "Won and lost by month": deals won and lost per month in the last six months, by the date they reached that stage."""
    deals = my_deals()
    section("Won and lost by month")
    # Won and lost deals per month, by the month of stage_since (e.g. "2026-11").
    rows_ = [{"month": month_label(ym), "result": s, "deals": sum(1 for d in deals.values() if d["stage"] == s and str(d.get("stage_since", ""))[:7] == ym)} for ym in months_around(5) for s in ("Won", "Lost")]
    # Two bars per month side by side (xOffset): green for won, red for lost.
    cc = alt.Chart(pd.DataFrame(rows_)).mark_bar(cornerRadiusEnd=3).encode(x=alt.X("month:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)), xOffset=alt.XOffset("result:N", sort=["Won", "Lost"]), y=alt.Y("deals:Q", title=None, axis=alt.Axis(tickMinStep=1)),
                                                                           color=alt.Color("result:N", sort=["Won", "Lost"], scale=alt.Scale(domain=["Won", "Lost"], range=[STAGE_COLOURS["Won"], STAGE_COLOURS["Lost"]]), legend=alt.Legend(orient="top", title=None)), tooltip=["month:N", "result:N", "deals:Q"])
    chart(cc, 230)


def tile_revenue() -> None:
    """Tile "Won value by month": the value of the deals won in each of the last six months, by the month they were marked won (owner's
    wish of 4.12.2026, decision E-062). Title only: the year's total stands under the key figure "Won in …" (decision E-064).
    It shows the value of orders taken, without VAT, not revenue booked. TILE_NAMES maps the old name "Revenue by month", so that a
    saved tile choice keeps the tile."""
    won = {e: d for e, d in my_deals().items() if d["stage"] == "Won"}
    section("Won value by month", about=ABOUT_VALUE)
    # Value of the deals won per month, by the month of stage_since; a month without a win shows 0.
    # stage_since is the day a deal entered its current stage, so each won deal counts once, in the month it was marked won, at
    # its value today (deal_value()).
    data = pd.DataFrame({"month": [month_label(ym) for ym in months_around(5)], "CHF": [sum(deal_value(e) for e, d in won.items() if str(d.get("stage_since", ""))[:7] == ym) for ym in months_around(5)]})
    bars_with_labels(data, "month", "CHF", colour=STAGE_COLOURS["Won"])


def sales_velocity(deals: dict[int, dict]) -> dict | None:
    """Sales velocity (owner's wish of 4.12.2026, decision E-062): what the open deals bring in a month at the pace of the last twelve
    months, open deals × win rate × average won deal ÷ days to win × 30. The usual measure in sales software, read from the user's own
    deals only. Win rate, average and days come from the deals won or lost in the last 365 days; days to win run from the day a deal
    was opened (created) to the day it was marked won, at least 1, from the won deals with a known opening date. None while no deal was
    won in that time, or none of them has an opening date.
    e.g. 12 open deals, 3 won of 5 closed, CHF 30'000 per won deal, 40 days to win: 12 × 0.6 × 30'000 ÷ 40 × 30 = CHF 162'000 a month."""
    since = (dt.date.today() - dt.timedelta(days=365)).isoformat()
    # ISO dates compare as text, so `>= since` keeps the deals closed in the last 365 days.
    closed = {e: d for e, d in deals.items() if d["stage"] in CLOSED_STAGES and str(d.get("stage_since", "")) >= since}
    won = [e for e, d in closed.items() if d["stage"] == "Won"]
    if not won:
        return None
    # Days from opening to winning, at least 1 (a deal opened and won on one day), only for won deals whose opening date is known and not
    # after the win: a workspace of an older version has deals without "created", which counted as 1 day and inflated the result many
    # times (independent test of 4.12.2026). None if no won deal has such a date.
    days = [max(1, (dt.date.fromisoformat(closed[e]["stage_since"]) - dt.date.fromisoformat(closed[e]["created"])).days) for e in won
            if closed[e].get("created") and closed[e]["created"] <= closed[e]["stage_since"]]
    if not days:
        return None
    # Open deals count from Contacted on: a deal in New is only a lead put on the list, and a click on "Add to pipeline" for 200 leads
    # would make the figure ten times larger. Same stages as the KPI "Deals in progress".
    # rate: won deals ÷ closed deals (won and lost) of the last 365 days; average: the mean value of those won deals
    # (deal_value()).
    out = {"open": sum(d["stage"] in OPEN_STAGES[1:] for d in deals.values()), "won": len(won), "closed": len(closed), "rate": len(won) / len(closed),
           "average": float(np.mean([deal_value(e) for e in won])), "days": float(np.mean(days))}
    # open × rate × average is the value the open deals are expected to win; ÷ days spreads it over the days a win takes, and × 30
    # turns that value per day into a value per month.
    out["month"] = out["open"] * out["rate"] * out["average"] / out["days"] * 30
    return out


def tile_velocity() -> None:
    """Tile "Sales velocity": the expected won value a month from the open deals (sales_velocity), with the four figures it is made of, so
    that the lever is visible: more deals, a higher win rate, larger deals or a shorter cycle."""
    v = sales_velocity(my_deals())
    section("Sales velocity", about="<p><b>Formula:</b> open deals (Contacted to Negotiation) × win rate × average won deal (last 12 months) ÷ days to win, for 30 days.</p>")
    if v is None:
        st.html("<div class='sf-note'>Shows once a deal added in this app has been won in the last 12 months.</div>")
        return
    # The result, then the four figures with the operators between them (class sf-formula); they wrap onto two lines in a narrow column.
    # The result rounded to CHF 100: it is an estimate from averages, so single francs would claim too much.
    # round(x, -2) rounds to whole hundreds.
    st.html(f"<div class='sf-velo'><div class='v'>{fmt_chf(round(v['month'], -2))}</div><div class='s'>expected won value a month from the open deals</div></div>"
            "<div class='sf-formula'>"
            f"<div class='sf-fact'><div class='l'>Open deals</div><div class='v'>{fmt_int(v['open'])}</div></div><span class='op'>×</span>"
            f"<div class='sf-fact'><div class='l'>Win rate</div><div class='v'>{100 * v['rate']:.0f} %</div><div class='s'>{fmt_int(v['won'])} of {fmt_int(v['closed'])} closed</div></div><span class='op'>×</span>"
            f"<div class='sf-fact'><div class='l'>Average won deal</div><div class='v'>{fmt_chf(v['average'])}</div></div><span class='op'>÷</span>"
            f"<div class='sf-fact'><div class='l'>Days to win</div><div class='v'>{fmt_int(v['days'])}</div><div class='s'>on average</div></div></div>")


def tile_strong_areas() -> None:
    """Tile "Strong leads by area": the eight areas with the most Top 5 % leads."""
    c = CTX
    section("Strong leads by area", f"top 5 % of the {'territory' if c.scope == 'territory' else 'canton'}")
    # Top 5 % leads per area, the eight with the most.
    # Read the chain from left to right: strong leads only, counted per area, most first, the first eight; then the count is named
    # "leads", the index "area", and reset_index() makes both columns for the chart.
    hbars(c.pool[c.pool["strong"]].groupby("area").size().sort_values(ascending=False).head(8).rename("leads").rename_axis("area").reset_index(), "area", "leads", c.theme, height=250)


def tile_share_areas() -> None:
    """Tile "Solar share by area": the eight areas with the highest share of residential buildings with PV."""
    section("Solar share by area", "% of residential buildings")
    t_ = area_table()
    # Only areas large enough for a forecast (area_ranges["too_small_below"], 300 buildings without PV) if there are at least five of them;
    # otherwise all areas (e.g. in a small territory). The minimum comes from the data file, so that it follows notebook 03.
    least = int(CTX.meta["area_ranges"]["too_small_below"])
    t_ = t_[t_["buildings"] >= (least if (t_["buildings"] >= least).sum() >= 5 else 0)].sort_values("share_pv", ascending=False).head(8)
    # The share in percent with one decimal, the eight highest.
    hbars(t_["share_pv"].round(1).rename("percent").rename_axis("area").reset_index(), "area", "percent", CTX.theme, fmt=".1f", height=250)


def tile_recent_areas() -> None:
    """Tile "Heat pump added recently by area": the eight areas with the most buildings with that signal."""
    section("Heat pump added recently by area", f"buildings without PV, heat pump {CTX.ref_year - 1} or {CTX.ref_year}", about=about_recent())
    # Buildings with the signal per area, the eight with the most.
    hbars(CTX.pool[CTX.pool["hp_recent"]].groupby("area").size().sort_values(ascending=False).head(8).rename("buildings").rename_axis("area").reset_index(), "area", "buildings", CTX.theme, height=250)


def stage_bars(data: pd.DataFrame, value: str, stages: list[str], fmt: str = ",.0f") -> None:
    """One bar per stage in the colour of the stage, the value on top."""
    # x: the stages in their order; tooltip: the value and every further column of `data` (e.g. the number of deals).
    base = alt.Chart(data).encode(x=alt.X("stage:N", sort=stages, title=None, axis=alt.Axis(labelAngle=0, labelOverlap=False, labelFontSize=10)), y=alt.Y(f"{value}:Q", title=None, axis=alt.Axis(labels=False, ticks=False, domain=False, grid=False)),
                                  tooltip=["stage:N"] + [alt.Tooltip(f"{k}:Q", format=fmt if k == value else ",.0f") for k in data.columns if k != "stage"])
    # Bars in the colours of the stages, and the value above each bar.
    chart(base.mark_bar(cornerRadiusEnd=4, size=26).encode(color=alt.Color("stage:N", sort=stages, scale=alt.Scale(domain=stages, range=[STAGE_COLOURS[s] for s in stages]), legend=None))
          + base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text(f"{value}:Q", format=fmt)), 230)


def tile_days() -> None:
    """Tile "Days in stage": for each open stage, the average number of days its deals have been in it (0 for an empty stage)."""
    deals, t = my_deals(), dt.date.today()
    section("Days in stage", "average, open deals")
    # The days each open deal has been in its stage, per stage; a deal without stage_since counts 0.
    waits = {s: [(t - dt.date.fromisoformat(d.get("stage_since") or t.isoformat())).days for d in deals.values() if d["stage"] == s] for s in OPEN_STAGES}
    # The average per stage, 0 for an empty one; the tooltip also shows the number of deals.
    stage_bars(pd.DataFrame({"stage": OPEN_STAGES, "days": [float(np.mean(v)) if v else 0.0 for v in waits.values()], "deals": [len(v) for v in waits.values()]}), "days", OPEN_STAGES)


def tile_heating() -> None:
    """Tile "Strong leads by heating": Top 5 % leads by the heating group of the register."""
    c = CTX
    section("Strong leads by heating", f"top 5 % of the {'territory' if c.scope == 'territory' else 'canton'}")
    # Top 5 % leads per heating group, most first (observed=True: only groups that occur).
    hbars(c.pool[c.pool["strong"]].groupby("heating_group", observed=True).size().sort_values(ascending=False).rename("leads").rename_axis("heating").reset_index(), "heating", "leads", c.theme, height=250)


def tile_expected_areas() -> None:
    """Tile "Expected installations by area": the eight areas with the highest expected number (the app's area estimate), only areas with a forecast."""
    # The same (i) box as every area forecast (about_area()).
    section("Expected installations by area", about=about_area())
    t = area_table()
    t = t[~t["small"]]   # areas under area_ranges["too_small_below"] buildings (300) get no forecast: too uncertain
    if len(t) == 0:
        st.html(f"<div class='sf-note'>No area in this territory has the {fmt_int(CTX.meta['area_ranges']['too_small_below'])} buildings without solar panels a forecast needs.</div>")
        return
    # The eight highest expected numbers, rounded to whole installations.
    hbars(t["expected"].sort_values(ascending=False).head(8).round(0).rename("installations").rename_axis("area").reset_index(), "area", "installations", CTX.theme, height=250)


def tile_roof_areas() -> None:
    """Tile "Untapped roof potential by area": roof potential of the buildings without PV in MWp, the eight areas with the most."""
    section("Untapped roof potential by area", "MWp on roofs without PV")
    # Roof potential per area in MWp (kWp ÷ 1'000), the eight highest.
    hbars((CTX.pool.groupby("area")["roof_potential_kwp"].sum() / 1000).sort_values(ascending=False).head(8).round(1).rename("MWp").rename_axis("area").reset_index(), "area", "MWp", CTX.theme, fmt=",.1f", height=250)


def tile_periods() -> None:
    """Tile "Buildings without PV by period": buildings without PV per construction period (buildings without a year left out)."""
    section("Buildings without PV by period")
    # Buildings without PV per known construction period, in the order of BUILT (0 for an empty period).
    g = CTX.pool[CTX.pool["built_band"].isin(BUILT[1:])].groupby("built_band", observed=True).size().reindex(BUILT[1:]).fillna(0)
    bars_with_labels(g.rename("buildings").rename_axis("period").reset_index(), "period", "buildings", ordinal=False)


def tile_campaign_funnel() -> None:
    """Tile "Campaign funnel": the recipients of all running and finished campaigns, and how many were reached, qualified and won."""
    section("Campaign funnel")
    # The figures of every launched campaign (running or done).
    stats = [campaign_stats(k) for k in ws()["campaigns"].values() if k["status"] in ("Running", "Done")]
    if not stats:
        st.html("<div class='sf-note'>No campaign launched yet. Plan and launch one under Campaigns.</div>")
        return
    steps = ["Recipients", "Reached", "Qualified", "Won"]
    # Each step summed over the campaigns.
    data = pd.DataFrame({"step": steps, "buildings": [sum(x[k] for x in stats) for k in ("recipients", "contacted", "qualified", "won")]})
    base = alt.Chart(data).encode(x=alt.X("step:N", sort=steps, title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("buildings:Q", title=None, axis=alt.Axis(labels=False, ticks=False, domain=False, grid=False)), tooltip=["step:N", alt.Tooltip("buildings:Q", format=",.0f")])
    # Grey for the recipients, then the colours of the stages the steps stand for; values above the bars.
    chart(base.mark_bar(cornerRadiusEnd=4, size=34).encode(color=alt.Color("step:N", sort=steps, scale=alt.Scale(domain=steps, range=[GREY, STAGE_COLOURS["Contacted"], STAGE_COLOURS["Qualified"], STAGE_COLOURS["Won"]]), legend=None))
          + base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text("buildings:Q", format=",.0f")), 230)


def campaign_cost(k: dict) -> float:
    """What a campaign costs in CHF: once launched, its recipients × its cost per contact, before that its budget. e.g. 303 letters
    at CHF 2.50 = CHF 757.50."""
    # Recipients × cost if launched, else the budget. rappen() gives whole Rappen; ÷ 100 turns them back into francs.
    return len(k.get("recipients", [])) * (rappen(k["cost"]) / 100 if k.get("cost") else 0.0) if k.get("launched") else float(k.get("budget") or 0)


def tile_spend() -> None:
    """Tile "Marketing spend by month" (owner's wish of 4.12.2026, decision E-062): the cost of the campaigns per month, from three months
    back to two ahead, launched campaigns in blue and those not launched yet (drafts, and planned ones before their launch) in grey. A campaign's cost is spread evenly over the days
    from its start to its end (all on its start day without an end), so a campaign over two months counts in both. Campaigns without a
    start date have no month and are named in a note."""
    months = months_around(3, 2)
    section("Marketing spend by month", about="<p><b>Cost:</b> recipients × cost per contact once launched, else the budget, spread evenly "
                                             "from start to end.</p>")
    # CHF per month and kind, e.g. {("2026-12", "Launched"): 757.5, …}; "Not launched" holds the budgets of the campaigns
    # not launched yet (drafts, and planned ones before their launch).
    spend: dict[tuple[str, str], float] = {}
    undated = 0
    # A dated campaign is spread over all of its days, whatever the window; only the six months of `months` are drawn below.
    for k in ws()["campaigns"].values():
        # A launched campaign without a start date counts from its launch day.
        first = k.get("start") or k.get("launched")
        if not first:
            undated += 1
            continue
        start = dt.date.fromisoformat(first)
        # The last day: the end date if it is set and not before the start, else the start day.
        end = max(start, dt.date.fromisoformat(k["end"])) if k.get("end") else start
        # Both the first and the last day count (+ 1).
        days, kind = (end - start).days + 1, "Launched" if k.get("launched") else "Not launched"
        # Each day gets an equal part of the cost, added to the day's month (isoformat()[:7] is the year and month of its ISO
        # date), so a campaign over two months counts in each with the share of its days that fall there.
        for i in range(days):
            ym = (start + dt.timedelta(days=i)).isoformat()[:7]
            spend[(ym, kind)] = spend.get((ym, kind), 0.0) + campaign_cost(k) / days
    kinds = ["Launched", "Not launched"]
    data = pd.DataFrame([{"month": month_label(ym), "kind": x, "CHF": spend.get((ym, x), 0.0)} for ym in months for x in kinds])
    # Totals per month for the labels; sort=False keeps the months in time order (sorted as text, the labels "MM.YYYY" would mix
    # up the years).
    totals = data.groupby("month", sort=False, as_index=False)["CHF"].sum()
    # Stacked bars (launched below, not launched on top), the month's total above each bar.
    x = alt.X("month:N", sort=[month_label(ym) for ym in months], title=None, axis=alt.Axis(labelAngle=0))
    bars = alt.Chart(data).mark_bar(size=22).encode(x=x, y=alt.Y("CHF:Q", title=None, stack=True, axis=alt.Axis(labels=False, ticks=False, domain=False, grid=False)), order=alt.Order("rank:Q"),
                                                    color=alt.Color("kind:N", sort=kinds, scale=alt.Scale(domain=kinds, range=[ACCENT[CTX.theme], GREY]), legend=alt.Legend(orient="top", title=None)),
                                                    tooltip=["month:N", "kind:N", alt.Tooltip("CHF:Q", format=",.0f")]).transform_calculate(rank="datum.kind == 'Launched' ? 0 : 1")
    labels = alt.Chart(totals).mark_text(dy=-8, fontSize=11).encode(x=x, y="CHF:Q", text=alt.Text("CHF:Q", format=",.0f"))
    chart(bars + labels, 230)
    if undated:
        st.html(f"<div class='sf-note'>{fmt_n(undated, 'campaign')} without a start date not shown.</div>")


def campaign_value(k: dict) -> dict:
    """The value of the deals a campaign brought in (decision E-062): its recipients' deals opened since it started (stage_from, as
    campaign_stats counts them), won and still open, by deal_value."""
    # Only buildings in the data file: a recipient that a newer data file no longer has has no size to value (independent test of
    # 4.12.2026: KeyError), as the campaign page leaves such buildings out too.
    stages = {e: stage_from(e, campaign_since(k)) for e in k.get("recipients", []) if e in CTX.df.index}
    # Won and open deals count at their value (deal_value()); lost deals and deals opened before the start (None) count in
    # neither.
    return {"won": sum(deal_value(e) for e, s in stages.items() if s == "Won"), "open": sum(deal_value(e) for e, s in stages.items() if s in OPEN_STAGES),
            "deals": sum(s == "Won" for s in stages.values())}


def tile_campaign_value() -> None:
    """Tile "Cost and deal value by campaign" (owner's wish of 4.12.2026, decision E-062): for each launched campaign, what it cost against
    the value of the deals its recipients opened since it started, won and still open."""
    ks = sorted((k for k in ws()["campaigns"].values() if k.get("launched")), key=lambda k: k.get("start") or k["launched"], reverse=True)[:5]
    section("Cost and deal value by campaign", about="<p><b>Cost:</b> recipients × cost per contact.</p>"
                                                    "<p><b>Deals:</b> deals the recipients opened since the campaign started, won and open.</p>" + ABOUT_VALUE)
    if not ks:
        st.html("<div class='sf-note'>No campaign launched yet. Plan and launch one under Campaigns.</div>")
        return
    parts = ["Cost", "Won", "Open deals"]
    # Three bars per campaign (the five latest launched, newest first): cost in grey, won value green, open value in the colour of Offer.
    # One row per campaign: a name used twice (every new campaign starts as "New campaign") gets its start date, and a number if that
    # repeats too, so that two campaigns never share a row (independent test of 4.12.2026).
    names = [k["name"] for k in ks]
    labels = [n if names.count(n) == 1 else f"{n} · {fmt_date(k.get('start') or k['launched'])}" for n, k in zip(names, ks)]
    labels = [x if labels.count(x) == 1 else f"{x} ({i + 1})" for i, x in enumerate(labels)]
    rows_ = []
    for k, label in zip(ks, labels):
        v = campaign_value(k)
        rows_ += [{"campaign": label, "part": p, "CHF": x} for p, x in zip(parts, (campaign_cost(k), v["won"], v["open"]))]
    data = pd.DataFrame(rows_)
    base = alt.Chart(data).encode(y=alt.Y("campaign:N", sort=labels, title=None, axis=alt.Axis(labelLimit=200)), yOffset=alt.YOffset("part:N", sort=parts),
                                  x=alt.X("CHF:Q", title=None, axis=alt.Axis(labels=False, ticks=False, domain=False, grid=False)), tooltip=["campaign:N", "part:N", alt.Tooltip("CHF:Q", format=",.0f")])
    bars = base.mark_bar(cornerRadiusEnd=3, size=12).encode(color=alt.Color("part:N", sort=parts, scale=alt.Scale(domain=parts, range=[GREY, STAGE_COLOURS["Won"], STAGE_COLOURS["Offer"]]), legend=alt.Legend(orient="top", title=None)))
    # Amounts at the bar ends; a 0 (a campaign without a win yet) gets no label, so that it does not sit on top of the cost's label.
    labels = base.mark_text(align="left", dx=4, fontSize=10).encode(text=alt.Text("CHF:Q", format=",.0f")).transform_filter("datum.CHF > 0")
    # The chart grows with the campaigns: 62 px for each and 50 px more, at least 190 px.
    chart(bars + labels, max(190, 62 * len(ks) + 50))


# ---- Home: tile registry and the two home pages
# Tile name -> function that draws it, for the sales home (TILES) and the marketing home (MTILES).
TILES = {"Sales pipeline": tile_pipeline, "Agenda": tile_agenda, "Next best leads": tile_next, "Alerts": tile_alerts, "Installations per year": tile_market, "Leads by strength and type": tile_strength, "Activities per week": tile_activity,
         "Pipeline value by stage": tile_value, "Won and lost by month": tile_closed, "Strong leads by area": tile_strong_areas, "Days in stage": tile_days, "Strong leads by heating": tile_heating,
         "Won value by month": tile_revenue, "Sales velocity": tile_velocity}
MTILES = {"Campaigns": tile_campaigns, "Coming up": tile_upcoming, "Where to go next": tile_areas, "Alerts": tile_malerts, "Installations per year": tile_market, "Solar share by area": tile_share_areas, "Leads by strength and type": tile_strength,
          "Heat pump added recently by area": tile_recent_areas, "Expected installations by area": tile_expected_areas, "Untapped roof potential by area": tile_roof_areas, "Buildings without PV by period": tile_periods,
          "Campaign funnel": tile_campaign_funnel, "Marketing spend by month": tile_spend, "Cost and deal value by campaign": tile_campaign_value}


def home(sales: bool) -> None:
    """One home per department: four figures, then the tiles the user has chosen, two per row."""
    c, s = CTX, ws()["settings"]
    # Defaults and options of this home, the key of the saved choice in the workspace, and the tile functions.
    default, extra, name, drawn = (SALES_TILES, SALES_EXTRA, "tiles_sales", TILES) if sales else (MARKETING_TILES, MARKETING_EXTRA, "tiles_marketing", MTILES)
    options = default + extra
    # The saved choice, with tiles renamed since App 4 under their new name (TILE_NAMES), so that an older workspace keeps them.
    # dict.get(x, x): the new name if the tile was renamed, else the name itself.
    saved = [TILE_NAMES.get(x, x) for x in s.get(name, default)]
    # Title on the left, the button Customise on the right.
    left, right = st.columns([6, 1], vertical_alignment="bottom")
    left.html(f"<div class='sf-title'>{'Sales' if sales else 'Marketing'} home</div>")
    # Customise: choose and order the tiles; the sales home also sets after how many days in one stage a deal counts as stalled.
    with right.popover("Customise", icon=":material/tune:", width="stretch"):
        # The saved tiles (only names that still exist) are the default; on_change=keep saves a new choice in the workspace.
        st.multiselect("Tiles, in this order", options, default=[x for x in saved if x in options], key=f"h_{name}", on_change=keep, args=(name, f"h_{name}"),
                       help="**Order:** tiles appear in the order you pick them, two per row.")
        if sales:
            st.number_input("Stalled after (days)", min_value=3, max_value=120, value=int(s.get("stall_days", 14)), key="h_stall", on_change=keep, args=("stall_days", "h_stall"),
                            help="**Alert:** an open deal longer than this in one stage.")
    # Only names that still exist are drawn (a saved choice may name a tile that is gone).
    tiles = [x for x in saved if x in options]
    if sales:
        # Sales figures: appointments today, open alerts in the territory, deals from Contacted to Negotiation, deals won this year.
        deals, t_ = my_deals(), today()
        # The figures read the same functions as the tiles below (planned(), open_alerts()), so that each figure equals its list.
        now = planned(t_, t_)
        alerts_ = open_alerts()
        # The note under "Alerts" splits them: overdue activities, and alerts on open deals (no next step, first contact not planned,
        # stalled); e.g. "2 overdue · 2 on open deals", "nothing open" if there is none (decision E-058). The two parts add up to the figure.
        late = sum(x["type"] == "overdue" for x in alerts_)
        # Inside the generator, t_ is a new name for each part; the t_ that holds today's date outside it does not change. Empty
        # parts are dropped (`if t_`), and `or "nothing open"` applies when both are empty.
        alert_note = " · ".join(t_ for t_ in ((f"{late} overdue" if late else ""), (f"{len(alerts_) - late} on open deals" if len(alerts_) > late else "")) if t_) or "nothing open"
        working = [e for e, d in deals.items() if d["stage"] in OPEN_STAGES[1:]]
        won = [e for e, d in deals.items() if d["stage"] == "Won" and str(d.get("stage_since", ""))[:4] == t_[:4]]
        # "Deals in progress" leaves out New, while Pipeline counts New as open; its (i) box says which stages count.
        stall = int(setting("stall_days", 14))
        # "next": the first appointment from now on, else one for all day, so that in the afternoon the morning's appointments do not
        # show as next.
        clock = dt.datetime.now().strftime("%H:%M")
        # Times are "HH:MM" text with leading zeros, which compares correctly. next(…, default) returns the first appointment
        # ahead that has a time, else the first one left (all day), else None.
        ahead = [x for x in now if not x["time"] or x["time"] >= clock]
        nxt = next((x for x in ahead if x["time"]), ahead[0] if ahead else None)
        kpis([("Appointments today", fmt_int(len(now)), (f"next: {nxt['time'] or 'all day'} · {esc(nxt['title'] or nxt['kind'])}" if nxt else "none left today") if now else "nothing planned"),
              ("Alerts", fmt_int(len(alerts_)), alert_note, "alert" if alerts_ else "",
               f"<p><b>Counted:</b> overdue activities, open deals without a next step and open deals over {stall} days in one stage.</p>"),
              ("Deals in progress", fmt_int(len(working)), money(working), "", "<p><b>Counted:</b> deals from Contacted to Negotiation.</p>"),
              (f"Won in {t_[:4]}", fmt_int(len(won)), money(won), "good")])
    else:
        # Marketing figures: buildings without PV, expected first installations (adoption rates), running campaigns, and the share of the
        # recipients of launched campaigns that are in the pipeline beyond "New". `note_` is the note under the figure, EXP_NOTE ("next
        # 12 months"), not a range (exp_text(), decision E-064).
        e, note_ = exp_text(c.pool)
        ks = [k for k in ws()["campaigns"].values() if k["status"] in ("Running", "Done")]
        stats = [campaign_stats(k) for k in ks]
        sent, reached = sum(x["recipients"] for x in stats), sum(x["contacted"] for x in stats)
        running = [k for k in ks if k["status"] == "Running"]
        kpis([("Buildings without PV", fmt_int(len(c.pool)), ""), ("Expected first installations", e, note_, "model", about_expected()),
              ("Campaigns running", fmt_int(len(running)), fmt_n(sum(len(k.get('recipients', [])) for k in running), "recipient")),
              ("Reached by campaigns", f"{100 * reached / sent:.0f} %" if sent else "–", f"{fmt_int(reached)} of {fmt_n(sent, 'recipient')}" if sent else "no campaign launched yet", "", ABOUT_REACHED)])
    # range(0, n, 2) gives 0, 2, 4, …; tiles[i:i + 2] are the one or two tiles of that row.
    for i in range(0, len(tiles), 2):   # two tiles per row, so that the rows line up
        # Each tile in a bordered card of the row's height; drawn[tile]() calls the tile function.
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
# quick view of one building. A view is a named set of filters. "Best leads for PV expansion" (EXPAND) lists buildings with PV instead,
# ranked by the room left on their roof: a second stage computed from the roof, not a forecast.
# Since version 5.0.0 the map lives here ("Show as" Split, List or Map): dots for the buildings of the list page and the further
# matches, or hotspots (100 m squares with many matches). The former page Map is gone. The keys of this page's filters and controls
# start with "l_"; their values survive page switches through sticky(), and views and other pages set them through preset() and
# preset_view(). The two switches of the whole app in its popover "More" keep their own keys (t_new, t_protected).
#
# Built-in views (decision E-058, D-5): the filters each one sets on top of LEAD_DEFAULTS. The names are the keys of the view pills and
# never change; view_label() adds the year to "Neighbour got PV". Views the user saves live in the workspace.
DEFAULT_VIEW, EXPAND = "Best leads without PV", "Best leads for PV expansion"
VIEWS = {DEFAULT_VIEW: {}, EXPAND: {}, "Heat pump added recently": {"l_recent": True, "l_strength": "All"}, "Neighbour got PV": {"l_newpv": True, "l_strength": "Top 20%"},
         "No PV nearby yet": {"l_new": True, "l_strength": "Top 5%"}}
# The built-in views of App 4 and the view that takes their place, so that a list opened under an old name shows the right filters.
# "Qualified leads" (top 20 % and a recent heat pump) is no longer a built-in view; it opens the default view.
OLD_VIEWS = {"Best leads": DEFAULT_VIEW, "Qualified leads": DEFAULT_VIEW, "Heating replaced recently": "Heat pump added recently", "New PV nearby": "Neighbour got PV",
             "New ground": "No PV nearby yet", "Has PV, room to expand": EXPAND}
# Default value of every lead filter, keyed by its widget key. The default view shows the Top 1 % (decision E-058, D-5).
LEAD_DEFAULTS = {"l_strength": "Top 1%", "l_type": [], "l_status": "Any", "l_built": "Any", "l_heat": [], "l_roof": 0, "l_new": False, "l_recent": False, "l_newpv": False, "l_covered": True,
                 "l_order": ORDERS[0]}
# The filters in the popover "More" with their defaults, the two switches of the whole app included; the popover's label counts those
# that differ (more_label()). The area (WHOLE: no area chosen) is a place, like the territory: views neither set nor save it.
WHOLE = "Whole territory"
MORE_DEFAULTS = {"l_area": WHOLE, "l_built": "Any", "l_heat": [], "l_roof": 0, "l_recent": False, "l_new": False, "l_newpv": False, "l_covered": True, "t_new": False, "t_protected": False}
# Status filter: any building, not in the pipeline, in the pipeline, or one stage.
LEAD_STATUS = ["Any", "Untouched", "In pipeline"] + STAGES


def view_label(name: str) -> str:
    """The text of a view pill: the year of the PV register in "Neighbour got PV" (e.g. "Neighbour got PV in 2026"), a saved name as typed."""
    return f"{name} in {CTX.meta['pv_new_year']}" if name == "Neighbour got PV" else md_plain(name)


def more_label(defaults: dict, label: str = "More") -> str:
    """The label of a popover "More": the number of its settings that differ from their defaults, e.g. "More (2)", so that a filter
    hidden in the popover is not forgotten."""
    # A widget's own state if this run has it, else the value sticky() kept, else the default.
    store = st.session_state.get("_sticky", {})
    # Each comparison is True where a setting differs from its default; sum() counts them.
    n = sum(st.session_state.get(k, store.get(k, v)) != v for k, v in defaults.items())
    return f"{label} ({n})" if n else label


def apply_view() -> None:
    """Callback of the view pills: a view is a named set of filters, so choosing one sets them all (the defaults first, then the
    view's filters) and starts the list at page 1."""
    name = st.session_state.get("l_view") or DEFAULT_VIEW
    # A built-in view, else a saved one (an unknown name sets only the defaults).
    # {**a, **b} merges two dicts; where both hold a key, the value of b wins, so the view's filters replace the defaults. This is
    # a callback, which runs before the page is drawn again, so it may write the widget keys directly.
    for k, v in {**LEAD_DEFAULTS, **view_filters(name)}.items():
        st.session_state[k] = v
    # A view saved by App 4 with "Hide listed buildings" off (l_listed False) showed heritage-protected buildings. Today one switch for the
    # whole app decides that (decision E-058, D-1), so a view does not change it; the page names the switch instead (tenth app test).
    if name not in VIEWS and ws()["views"].get(name, {}).get("l_listed") is False and not app_flag("t_protected"):
        st.session_state["l_view_note"] = ("This view was saved with heritage-protected buildings. A view no longer includes them. "
                                           "Switch on “Include heritage-protected buildings” under More to see them.")
    # The page through the store of sticky(), not the widget key: see the paging in page_leads (N-4).
    preset(l_page=1)


def lead_filters(base: pd.DataFrame, f: dict, ranked: bool = True) -> pd.DataFrame:
    """Applies the lead filters `f` (values by widget key, see LEAD_DEFAULTS) to `base` and returns the matching rows. With
    ranked=False the strength filter is skipped: a lead listed by its stage never disappears. Heritage-protected buildings are not a
    filter of this list: the pool leaves them out for the whole app unless the user includes them (counted())."""
    # Each filter keeps some of the rows in their order, so a frame sorted best first stays sorted, and the order of the filters
    # does not change the result.
    if ranked:
        # Strength: percentile at or below the class share, e.g. "Top 5%" keeps pct <= 0.05, the Top 1 % included.
        # base[condition] keeps the rows where the condition is True; each filter below narrows `base` further.
        base = base[base["pct"] <= STRENGTHS[f["l_strength"]]]
    # Type, period, heating and roof potential: each only if it is set.
    if f["l_type"]:
        base = base[base["building_type"].isin(f["l_type"])]
    if f["l_built"] != "Any":
        base = base[base["built_band"] == f["l_built"]]
    if f["l_heat"]:
        base = base[base["heating_group"].isin(f["l_heat"])]
    if f["l_roof"]:
        base = base[base["roof_potential_kwp"] >= f["l_roof"]]
    if f["l_new"]:   # no PV in the 100 m square (not even this year's), and none on the same parcel or in the same building complex (as the signal "No PV nearby yet")
        base = base[(base["pv_in_hectare"] == 0) & (base["pv_new_in_hectare"] == 0) & ~base["set_back"]]
    if f["l_recent"]:
        base = base[base["hp_recent"]]
    if f.get("l_newpv"):   # a first PV system of this year in the same 100 m square (signal "Neighbour got PV"); audiences do not use it
        base = base[base["pv_new_in_hectare"] > 0]
    return base


def page_leads() -> None:
    """Page "Leads": the ranked buildings without PV in the territory, with filters, saved views, key figures, list, map, quick view and export."""
    c, w = CTX, ws()
    head("Leads")
    # The built-in views, then the user's saved views; choosing one sets all its filters (apply_view).
    views = list(VIEWS) + [v for v in w["views"] if v not in VIEWS]
    # A view name that is not among the pills (a built-in view of App 4, or a saved view deleted meanwhile) opens the view that took its
    # place (OLD_VIEWS) or the default view, with all its filters; st.pills would not accept the old name.
    # The view of this run: the widget's value if it exists, else the one kept by sticky(), else the default view.
    shown = st.session_state.get("l_view", st.session_state.get("_sticky", {}).get("l_view", DEFAULT_VIEW))
    if shown is not None and shown not in views:
        preset_view(OLD_VIEWS.get(shown, DEFAULT_VIEW))
    # st.pills: view_label shows the year of "Neighbour got PV" and saved names as typed; sticky keeps the view across page switches; `or`
    # falls back if none is chosen.
    view = st.pills("View", views, format_func=view_label, key=sticky("l_view", DEFAULT_VIEW), on_change=apply_view, label_visibility="collapsed") or DEFAULT_VIEW
    # The note apply_view() leaves for an old view saved with heritage-protected buildings, shown once.
    if st.session_state.get("l_view_note"):
        st.info(st.session_state.pop("l_view_note"), icon=":material/info:")
    # The view "Best leads for PV expansion" lists buildings with PV, ranked by the room left on their roof: the model's filters (status,
    # order, signals) are switched off there, the strength control ranks by room.
    with_pv = view == EXPAND
    # Areas (municipality, in Zurich and Winterthur the city district) of the territory, for the filter "Area"; one chosen earlier that
    # is not in this territory falls back to the whole territory.
    areas = sorted(c.territory["area"].unique())
    if st.session_state.get("l_area", st.session_state.get("_sticky", {}).get("l_area", WHOLE)) not in [WHOLE] + areas:
        preset(l_area=WHOLE)
    # Filter bar, in two rows of columns.
    with st.container(border=True):
        # Row 1: strength, building type, layout. Row 2: status, order, More, Columns, Save. The choice of rows per page went in App 5.4
        # (decision E-064: always LEAD_PAGE rows) and "Compared with" in App 5.5 (decision E-065: always the territory), so the building
        # type moved up to row 1. Row 1 is a horizontal container that wraps, not columns: its two button groups need their full width
        # (about 370 and 175 px), which columns cut at 1280 px and below with the sidebar open (independent test of App 5.5.0, U4). With
        # the building type at a fixed 190 px, all three fit on one line from 1280 px, spread to the row's edges; on a narrower window the
        # building type and the layout move to a second line. Row 2 uses columns, whose widths are relative: "More" keeps room for a count, e.g. "More (2)"; the other
        # columns fit their longest value ("Rank in building type", "Negotiation").
        row1 = st.container(horizontal=True, vertical_alignment="bottom", horizontal_alignment="distribute")
        f4, g1, g5, g3, g6 = st.columns([1.5, 2.2, 1.5, 1.5, 1.3], vertical_alignment="bottom")
        # Status "In pipeline" or a stage lists every building in the pipeline, whatever its lead strength and also if heritage-protected
        # (lead_filters with ranked=False); the strength filter is then greyed out and says why.
        # sticky() runs first, so that st.session_state["l_status"] exists before the status box is drawn.
        by_stage = not with_pv and (st.session_state[sticky("l_status", "Any")] in STAGES or st.session_state["l_status"] == "In pipeline")
        if with_pv:
            # The same control ranks buildings with PV by unused roof capacity within their building type (room_ranks()).
            row1.segmented_control("Room to expand", list(STRENGTHS), key=sticky("l_strength", LEAD_DEFAULTS["l_strength"]), required=True,
                                 help=f"**Ranking:** buildings with solar panels and at least {ROOM_MIN} kWp of unused roof, by unused "
                                      "capacity within their building type in your territory, or in the canton if none is chosen.\n\n"
                                      "**Filter:** “Top 10%” includes Top 1% and Top 5%.")
        else:
            # The line in front of CLASS_HELP: why the control is greyed out, else that the filter is cumulative while a badge shows one
            # class. One line, so that at desktop width the tooltip still shows without scrolling (on a phone it scrolls; see CLASS_HELP).
            first = ("**Not used now:** the status shows every building in the pipeline.\n\n" if by_stage
                     else "**Filter:** “Top 10%” includes Top 1% and Top 5%.\n\n")
            row1.segmented_control("Lead strength", list(STRENGTHS), key=sticky("l_strength", LEAD_DEFAULTS["l_strength"]), required=True, disabled=by_stage, help=class_help(first))
        # In "Best leads for PV expansion" the controls that concern buildings without PV are greyed out, and their help starts with this line.
        no_pv_only = "**Not used now:** only for buildings without solar panels.\n\n" if with_pv else ""
        # Building type and status; the status box is greyed out in "Best leads for PV expansion".
        row1.multiselect("Building type", TYPES, key=sticky("l_type", []), placeholder="All", width=190)
        f4.selectbox("Status", LEAD_STATUS, key=sticky("l_status", "Any"), disabled=with_pv, help=no_pv_only + "**Untouched:** not in your pipeline yet.\n\n**In pipeline or a stage:** every building there, whatever its lead strength.")
        # More: area, period, heating, roof, the three signals, "PV on the same plot" and the two switches of the whole app. The label counts the
        # settings that differ from their defaults; the key keeps the popover open while that label changes.
        with g5.popover(more_label(MORE_DEFAULTS), icon=":material/tune:", width="stretch", key="l_more"):
            # Area, period, heating and roof potential. The page Areas opens this list on one area ("Leads in this area").
            st.selectbox("Area", [WHOLE] + areas, key=sticky("l_area", WHOLE), help="**Area:** a municipality, in Zurich and Winterthur a city district.")
            st.selectbox("Built", BUILT, key=sticky("l_built", "Any"))
            st.multiselect("Heating (register)", c.meta["heating_groups"], key=sticky("l_heat", []), placeholder="All")
            st.number_input("Roof potential at least (kWp)", min_value=0, max_value=500, step=5, key=sticky("l_roof", 0))
            # The three signal filters and "PV on the same plot: list last" concern buildings without PV; in "Best leads for PV expansion"
            # they are greyed out and say why (no_pv_only, set above).
            st.toggle("Heat pump added recently", key=sticky("l_recent", False), disabled=with_pv, help=no_pv_only + recent_help())
            st.toggle(view_label("Neighbour got PV"), key=sticky("l_newpv", False), disabled=with_pv, help=no_pv_only + newpv_help())
            st.toggle("No PV nearby yet", key=sticky("l_new", False), disabled=with_pv, help=no_pv_only + NEW_GROUND_HELP)
            st.toggle("PV on the same plot: list last", key=sticky("l_covered", True), disabled=with_pv, help=no_pv_only + COVERED_HELP)
            # The two switches of the whole app, apart from the filters of this list.
            st.divider()
            app_switches()
        # Save the current filters as a named view; it becomes the chosen view on the next run (through the sticky store). A saved view can be
        # deleted again; the list then returns to the default view. A saved view reopens the list of buildings without PV with its filters, so
        # it cannot be saved from "Best leads for PV expansion" (it would come back as a different list); the button is greyed out and says why.
        with g6.popover("Save", icon=":material/bookmark:", width="stretch", disabled=with_pv,
                        help="**Not here:** only for buildings without solar panels." if with_pv else None):
            # A new name that is not one of the built-in views (nor their label with the year); the filters are read from their widget keys.
            name = st.text_input("Save these filters as a view", max_chars=MAX_TEXT, placeholder="Oil-heated houses in Uster")
            taken = name.strip() in VIEWS or name.strip() in {view_label(v) for v in VIEWS}
            # Save: store the current filters under the name and make it the chosen view. The name goes into the sticky store and the widget
            # key is dropped, so that the pills take it from there on the next run.
            # Under the name of one of your own views the button says "Overwrite view" (independent app test of 4.12.2026, A-17).
            if st.button("Overwrite view" if name.strip() in w["views"] else "Save view", disabled=with_pv or not name.strip() or taken, width="stretch"):   # locked here too, not only by the browser
                w["views"][name.strip()] = {k: st.session_state.get(k, v) for k, v in LEAD_DEFAULTS.items()}
                save()
                st.session_state["_sticky"]["l_view"] = name.strip()
                st.session_state.pop("l_view", None)
                st.rerun()
            # Delete only while a saved view is shown.
            if view in w["views"] and view not in VIEWS and st.button(f"Delete the view “{md_plain(view)}”", width="stretch"):
                w["views"].pop(view)
                save()
                preset_view(DEFAULT_VIEW)
                st.rerun()
        # Order, layout and columns; the columns are a workspace setting (keep).
        g1.selectbox("Order by", ORDERS, key=sticky("l_order", ORDERS[0]), disabled=with_pv, help="**Not used now:** this list shows the most room first." if with_pv else ORDER_HELP)
        mode = row1.segmented_control("Show as", ["Split", "List", "Map"], key=sticky("l_mode", "Split"), required=True)
        with g3.popover("Columns", icon=":material/view_column:", width="stretch"):
            st.pills("Shown in each row", LEAD_COLUMNS, selection_mode="multi", default=setting("lead_cols", LEAD_COLUMNS), key="l_cols", on_change=keep, args=("lead_cols", "l_cols"))
    # The current filter values, the user's choice of columns, and the rows per page (always LEAD_PAGE since App 5.4.0, decision E-064).
    f = {k: st.session_state.get(k, v) for k, v in LEAD_DEFAULTS.items()}
    cols, per_page = setting("lead_cols", LEAD_COLUMNS), LEAD_PAGE
    # Buildings that are in the pipeline already (they have a deal).
    touched = [int(e) for e in w["deals"]]
    # cand: the matching buildings in the order the list shows them; key figures, list, map and export all read it. It comes
    # from one of three sources: buildings with PV (the expansion view), the deals of one stage or of the whole pipeline (status
    # filter), or the ranked pool.
    # Best leads for PV expansion: buildings with PV and room to expand (room_pool(), the most room first within each building type), the
    # chosen share of them, type, period, heating and roof potential. The signal filters do not apply to them. Heritage-protected buildings
    # follow the switch of the whole app (counted()), as everywhere.
    if with_pv:
        cand = lead_filters(room_pool(), {**f, "l_recent": False, "l_new": False, "l_newpv": False})
    # Filter by stage: every building in that stage (or in the pipeline at all), whatever its rank; ranked ones first, the best first.
    elif f["l_status"] in STAGES or f["l_status"] == "In pipeline":
        # The buildings of the chosen stage, or of every deal for "In pipeline".
        wanted = [int(e) for e, d in w["deals"].items() if f["l_status"] == "In pipeline" or d["stage"] == f["l_status"]]
        cand = lead_filters(with_ranks(c.territory[c.territory["egid"].isin(wanted)]), f, ranked=False).sort_values("pct", na_position="last")
    # The normal case: the ranked pool of the territory (CTX.pool, best first within each building type), untouched buildings only if asked.
    else:
        cand = lead_filters(c.pool[~c.pool["egid"].isin(touched)] if f["l_status"] == "Untouched" else c.pool, f)
        # "Rank overall": the model's rank among all buildings of the canton, both types together. "Likelihood × roof": expected kWp first.
        # The first order, "Rank in building type", keeps the order of the pool.
        if f["l_order"] == ORDERS[1]:
            cand = cand.sort_values("rank_canton")
        elif f["l_order"] == ORDERS[2]:
            cand = cand.sort_values("kwp_score", ascending=False)
        # Set-back buildings go to the end; both parts keep their order.
        if f["l_covered"] and cand["set_back"].any():
            cand = pd.concat([cand[~cand["set_back"]], cand[cand["set_back"]]])
    # The area, if one is chosen: only its buildings, in the same order. `within` does the same for the totals of the key figures.
    area = st.session_state.get("l_area", WHOLE)

    def within(frame: pd.DataFrame) -> pd.DataFrame:
        """The rows of `frame` in the chosen area (filter "Area" under More), or all rows while the whole territory is shown. The key
        figures use it for their totals ("of 12'345 without PV in …"), so that the list and its totals cover the same place."""
        return frame if area == WHOLE else frame[frame["area"] == area]
    cand = within(cand)
    where = "" if area == WHOLE else f" in {area}"
    if len(cand) == 0:
        # Tenth app test: in a small municipality the Top 1% of the default view holds no building, and the page said only that nothing
        # matches. It now offers the next lead strength. It does not blame the territory, because narrow filters empty the list in
        # Zurich too (independent app test of 4.12.2026, A-08).
        # Not with a stage filter, where the strength control is greyed out (independent test of App 5.4.0, N4).
        # The next, wider entry of STRENGTHS; None for "All" (nothing is wider) and while a stage filter is on.
        wider = list(STRENGTHS)[list(STRENGTHS).index(f["l_strength"]) + 1] if f["l_strength"] in STRENGTHS and f["l_strength"] != "All" and not by_stage else None
        st.warning("No building matches these filters." + (f" A wider lead strength than the {f['l_strength']} may find some." if wider else ""))
        if wider and st.button(f"Show {wider}", key="l_wider"):
            preset(l_strength=wider)
            st.rerun()
        return
    # Key figures of the matches. For buildings with PV: room on the roof and installed capacity.
    if with_pv:
        kpis([("Buildings", fmt_int(len(cand)), f"of {fmt_int(len(within(room_pool())))} with ≥ {ROOM_MIN} kWp unused roof{where}"),
              ("Unused roof capacity", fmt_mwp(cand['expansion_kwp'].sum()), "upper limit", "", "<p><b>Unused:</b> roof potential minus the capacity already installed.</p>"),
              ("Installed today", fmt_mwp(cand['pv_kwp'].sum()), f"median {cand['pv_kwp'].median():.1f} kWp per building"), ("Median room", f"{fmt_int(cand['expansion_kwp'].median())} kWp", "")])
    else:
        # For leads: matches, expected first installations (adoption rates of the ranked matches), the lift against a random pick
        # of as many buildings without PV in the territory (kpi_random), and the roof potential.
        # Only buildings with an adoption rate count (all ranked leads have one; buildings with PV from a stage filter do not).
        ranked = cand[cand["rate"].notna()]
        e = expected(ranked)
        kpis([("Matching buildings", fmt_int(len(cand)), f"of {fmt_int(len(within(c.pool)))} without PV{where}"),
              ("Expected first installations", fmt_count(e), EXP_NOTE, "model", about_expected()),
              kpi_random(e, len(ranked)), ("Roof potential", fmt_mwp(cand['roof_potential_kwp'].sum()), "", "", about_roof())])
    # Paging: `pages` of `per_page` rows each, at least one; `top` is the slice of the current page.
    pages = max(1, math.ceil(len(cand) / per_page))
    # The page survives opening a building and coming back: it is kept in the store of sticky() and handed to the control as its default.
    # Unlike sticky(), nothing is written to the key "l_page": st.pagination always has a default, and a value set through the session
    # state as well logs a warning (N-4 of the ninth app test). The control keeps its state by its key, so the default only counts when
    # the key is gone (first visit, after a page switch, or dropped below).
    store = st.session_state.setdefault("_sticky", {})
    page = min(int(st.session_state.get("l_page", store.get("l_page", 1)) or 1), pages)
    if st.session_state.get("l_page", page) != page:
        st.session_state.pop("l_page")   # fewer pages than before: the control starts again, on the last page (its default)
    store["l_page"] = page
    # The rows of the current page: iloc counts positions from 0 and leaves the end out, so each row belongs to exactly one page.
    top = cand.iloc[(page - 1) * per_page: page * per_page]
    # The buildings of this page are the worklist: Previous and Next on the building page step through them.
    st.session_state["worklist"] = [int(e) for e in top["egid"]]
    # The first building of this page: the quick view shows it until the user clicks another one.
    first = int(top["egid"].iloc[0])
    # Part of the list's key: raising it after an action on ticked rows draws a fresh list without ticks.
    nonce = st.session_state.get("l_nonce", 0)

    def current() -> int:
        """The building in the quick view: the one clicked last, in the list or on the map, if it is among the matches; otherwise the
        first of this page. List, map and quick view all ask here, so they never show different buildings."""
        e = st.session_state.get("peek")
        # cand's index holds the building numbers, so `e in cand.index` asks whether that building is among the matches.
        return int(e) if e in cand.index else first

    def the_list() -> None:
        """The list of this page. Ticked rows get actions above the list: add to the pipeline, add to a campaign, export as CSV."""
        bar = st.container()   # the actions for ticked rows sit above the list
        # The column "Signals" is shown only in the layout "List", where the rows have room. A click on a row shows it in the quick view.
        # The page is part of the key, so that a tick on another page does not stay selected without showing.
        r = rows(f"l_rows_{nonce}_{page}", lead_rows(top, (page - 1) * per_page + 1, [x for x in cols if mode == "List" or x != "Signals"]), selected=current(), checks=True)
        if r.pick is not None:
            st.session_state["peek"] = int(r.pick)
        if r.checked:
            # Ticked rows: a bar of actions above the list.
            picked = [int(x) for x in r.checked]
            b1, b2, b3, b4 = bar.columns([0.8, 1.7, 2.3, 1.1], vertical_alignment="bottom")
            b1.html(f"<div class='sf-note' style='padding-bottom:8px'>{len(picked)} selected</div>")
            # Add to pipeline: a deal for each ticked building that has none yet.
            if b2.button("Add to pipeline", width="stretch", icon=":material/add:"):
                for e in picked:
                    if deal(e) is None:
                        set_deal(e)
                # A new nonce draws the list again without ticks.
                st.session_state["l_nonce"] = nonce + 1
                st.rerun()
            # Ticked buildings join the hand-picked list ("manual") of a campaign not yet launched, which adds them on top of its budget.
            # A launched campaign has fixed recipients and is not offered, whatever its status (tenth app test: a launched campaign
            # that starts later is "Planned").
            drafts = {k["id"]: k["name"] for k in w["campaigns"].values() if not k.get("recipients") and k["status"] != "Done"}
            target = b3.selectbox("Add to campaign", [""] + list(drafts), format_func=lambda k: drafts.get(k, "Add to a campaign …"), label_visibility="collapsed", key=f"l_camp_{nonce}")
            if target:
                # `|` joins two sets, so a building ticked twice is kept once; sorted() makes a list again (JSON has no sets).
                w["campaigns"][target]["manual"] = sorted(set(w["campaigns"][target].get("manual", [])) | set(picked))
                save()
                st.session_state["l_nonce"] = nonce + 1
                st.toast(f"{fmt_n(len(picked), 'building')} added to “{md_plain(drafts[target])}”.")   # "1 building" for a single one
                st.rerun()
            # Export of the ticked buildings: building number, label, municipality, class and coordinates.
            sel = cand[cand["egid"].isin(picked)]
            b4.download_button("Export", pd.DataFrame({"egid": sel["egid"], "building": sel["label"], "municipality": sel["municipality"], "class": sel["cls"], "lat": sel["lat"], "lon": sel["lon"]}).pipe(csv_bytes),
                               file_name="solarfinder_selection.csv", mime="text/csv", width="stretch", icon=":material/download:")

    def the_map(height: int) -> int | None:
        """The map, as dots or as hotspots (decision E-058, D-6). Dots: this page's buildings in their class colour, further matches as
        small grey dots. Hotspots: 100 m squares with at least "Per square, at least" matching buildings, darker the more; a click on a
        square chooses it. The building in the quick view is marked. Returns the chosen square in hotspot mode, else None."""
        m1, m2 = st.columns([1.3, 1], vertical_alignment="bottom")
        style = m1.segmented_control("Map", ["Dots", "Hotspots"], key=sticky("l_dots", "Dots"), required=True,
                                     help="**Hotspots:** 100 m squares with many matching buildings. Click one to list them.")
        mark = selected_layer(current())
        if style == "Hotspots":
            # The minimum per square appears only here.
            minimum = m2.number_input("Per square, at least", min_value=2, max_value=10, key=sticky("l_min", 3), help="**Hotspots:** squares with at least this many matching buildings.")
            # Per 100 m square (ha_id): the number of matches, its centre (ha_lon, ha_lat) and its area. `full` counts every square that
            # meets the minimum, so that the legend can say when only the fullest 600 are drawn.
            # agg(name=(column, function)) makes one column per pair; "first" takes the value of the square's first building (the
            # centre is the same for all of them).
            # The squares count every match in `cand` (in the chosen area), not only the buildings of this page.
            g = cand.groupby("ha_id").agg(n=("egid", "size"), lon=("ha_lon", "first"), lat=("ha_lat", "first"), area=("area", "first"))
            full = g[g["n"] >= minimum]
            hot = full.sort_values("n", ascending=False).head(600)   # a limit of our own for a readable map; the legend says when it applies
            if len(hot) == 0:
                st.info("No 100 m square has that many matching buildings.")
                return None
            # Colour steps start at minimum + 1, + 2, + 4 and + 7; e.g. with minimum 3: 3, 4, 5–6, 7–9, 10 and more. Each square is a
            # polygon of 100 m by 100 m around its centre: 50 m are 50 / 111'195 degrees of latitude and 1 / cos(latitude) times as many
            # degrees of longitude. A dot at the centre keeps small squares visible when the map is zoomed out.
            ramp, cuts, dlat = RAMP[c.theme], [minimum + d for d in (1, 2, 4, 7)], 50 / 111_195
            # One dict per square: id, tooltip, fill colour by step (alpha 225), centre and four corners; `for dl in [...]` computes the half
            # width in degrees of longitude once per square.
            # np.searchsorted(cuts, n, side="right") counts the cuts at or below n, which is the colour step: 0 below the first
            # cut, 4 from the last cut on, one step for each of the five colours of RAMP.
            squares = [{"ha": int(i), "name": f"{r.area}: {fmt_n(int(r.n), 'matching building')} in this square", "fill": rgb(ramp[int(np.searchsorted(cuts, r.n, side='right'))]) + [225], "centre": [r.lon, r.lat],
                        "polygon": [[r.lon - dl, r.lat - dlat], [r.lon + dl, r.lat - dlat], [r.lon + dl, r.lat + dlat], [r.lon - dl, r.lat + dlat]]}
                       for i, r in zip(hot.index, hot.itertuples()) for dl in [50 / (111_195 * math.cos(math.radians(r.lat)))]]
            # The chosen square: the one clicked last if it is still drawn, else the fullest; it gets a yellow outline.
            square = st.session_state.get("l_hot") if st.session_state.get("l_hot") in set(hot.index) else int(hot.index[0])
            # Layers: outlines, dots at the centres, the squares, the outline of the chosen square, the marked building. A click on a square
            # chooses it (l_hot), on the marked building keeps it in the quick view.
            # partial(remember, "peek") is remember() with its first argument fixed: a click on a building calls remember("peek",
            # its number); the same for a square and "l_hot".
            deck([borders(), pdk.Layer("ScatterplotLayer", squares, id="dots", get_position="centre", get_fill_color="fill", get_radius=50, radius_min_pixels=4, radius_max_pixels=7, pickable=True),
                  pdk.Layer("PolygonLayer", squares, id="squares", get_polygon="polygon", get_fill_color="fill", get_line_color=rgb(TOKENS[c.theme]["surface"]), line_width_min_pixels=1, stroked=True, filled=True, pickable=True),
                  pdk.Layer("PolygonLayer", [q for q in squares if q["ha"] == square], id="chosen", get_polygon="polygon", stroked=True, filled=False, get_line_color=rgb(SUN), line_width_min_pixels=3, pickable=False)] + mark,
                 hot, "{name}", "map_leads", height, {"egid": partial(remember, "peek"), "ha": partial(remember, "l_hot")})
            # The legend says when only the fullest squares are drawn ("1 square" for a single one).
            count = f"the fullest {fmt_int(len(hot))} of {fmt_int(len(full))} squares" if len(full) > len(hot) else fmt_n(len(full), "square")
            steps_legend(c.theme, f"{minimum}", f"{cuts[-1]}+ per square · {count} · yellow: chosen")
            return square
        # Dots: further matches beyond this page, at most MAX_DOTS. A click on any dot puts that building into the quick view.
        rest = cand.drop(index=top.index).head(MAX_DOTS)
        # Colours: the class colours (or yellow for "Has PV", as its badge in the list), grey for further matches.
        colours = {"Has PV": SUN, "Other match": CONTEXT_DOT[c.theme]} if with_pv else {**CLASS_COLOURS[c.theme], "Other match": CONTEXT_DOT[c.theme]}
        group = "Has PV" if with_pv else top["cls"].fillna("Other")
        # Layers: outlines, grey further matches, this page's buildings, the marked building on top; a click puts a building into the
        # quick view (peek).
        # assign() returns a copy with a column "group", which picks each dot's colour from `colours`.
        deck([borders(), dot_layer(rest.assign(group="Other match"), colours, "context", small=True), dot_layer(top.assign(group=group), colours)] + mark, top, "{label}\n{group}", "map_leads", height,
             {"egid": partial(remember, "peek")})
        legend(colours, set(top.assign(group=group)["group"]) | {"Other match"}, "grey: further matches", selected="Selected building")
        return None

    def the_square(square: int) -> None:
        """The matching buildings of the chosen hotspot square, the first ten as rows; a click on a row puts that building into the quick
        view. Without the list on the page (layout "Map") they are the worklist for Previous and Next on the building page."""
        inside = cand[cand["ha_id"] == square]
        with st.container(border=True):
            section(f"{inside['area'].iloc[0]}: this square", fmt_n(len(inside), "matching building"))
            r = rows("l_square", lead_rows(inside.head(10), cols=("Type and year", "Status")), selected=current(), dense=True)
            if mode == "Map":
                st.session_state["worklist"] = [int(x) for x in inside["egid"]]
            if r.pick is not None and int(r.pick) != st.session_state.get("peek"):
                st.session_state["peek"] = int(r.pick)
                st.rerun()   # the map is already drawn: draw it again with the mark on this building

    # Layout: "Split" shows list and map side by side with the quick view under the map; "List" or "Map" shows one of them next to it.
    # In hotspot mode the buildings of the chosen square stand above the quick view.
    square = None
    if mode == "Split":
        left, right = st.columns([1.25, 1], gap="medium")
        with left:
            the_list()
        with right:
            square = the_map(360)
            if square is not None:
                the_square(square)
            with st.container(border=True):
                preview(current(), "pv")   # any dot of the map, in colour or grey
    else:
        left, right = st.columns([2.1, 1], gap="medium")
        with left:
            if mode == "List":
                the_list()
            else:
                square = the_map(560)
        with right:
            if square is not None:
                the_square(square)
            with st.container(border=True):
                preview(current(), "pv")
    # Under the list: page numbers and the export of the matches, capped at the first 5'000. What kWp means is in the (i) box of
    # "Roof potential" above (about_roof).
    p1, p2 = st.columns([3, 1], vertical_alignment="center")
    with p1:
        if pages > 1:
            st.pagination(pages, default=page, key="l_page", max_visible_pages=7)
    # Export: building number, label, municipality, type, class, roof potential, stage and coordinates; csv_bytes guards against formulas.
    export = cand.head(5000)   # a limit of our own: a work list, not a copy of the data file
    p2.download_button("Export matches (CSV)", pd.DataFrame({"egid": export["egid"], "building": export["label"], "municipality": export["municipality"], "type": export["building_type"], "class": export["cls"], "roof_kwp": export["roof_potential_kwp"],
                                                             "stage": [stage_of(e) or "" for e in export["egid"]], "lat": export["lat"], "lon": export["lon"]}).pipe(csv_bytes),
                       file_name="solarfinder_leads.csv", mime="text/csv", width="stretch", icon=":material/download:", help="**File:** the first 5'000 matching buildings.")


# ----------------------------------------------------------------------------------------------------- Sales · Building
# The building page: everything about one building in five sections (overview, activity, nearby leads, calculator, facts), with the
# deal and the customer on the right. trip() and calculation() draw two of the sections.
def trip(row: pd.Series) -> None:
    """Section "Make the trip worth it" of the building page: leads around this building within a radius, as a list and a map, with
    actions for ticked rows (add to the pipeline, plan a route) and the planned route."""
    c, egid = CTX, int(row["egid"])
    # Controls: radius (straight line), minimum lead strength, untouched only.
    f1, f2, f3 = st.columns([2.2, 2.6, 1.2], vertical_alignment="bottom")
    radius = f1.segmented_control("Within", RADII, format_func=lambda r: f"{r} km", key=sticky("t_radius", 2), required=True)
    strength = f2.segmented_control("Lead strength, at least", list(STRENGTHS), key=sticky("t_strength", "Top 5%"), required=True, help=class_help("**At least:** “Top 10%” includes Top 1% and Top 5%.\n\n"))
    untouched = f3.toggle("Untouched only", key=sticky("t_free", False))
    # Leads of the ranked pool within the radius and of at least the chosen strength, the nearest first.
    # The ranked pool without this building; km: the straight-line distance of each to this building.
    pool = c.pool[c.pool["egid"] != egid]
    near = pool.assign(km=distance_km(float(row["lat"]), float(row["lon"]), pool["lat"].to_numpy(dtype="float64"), pool["lon"].to_numpy(dtype="float64")))
    near = near[(near["km"] <= radius) & (near["pct"] <= STRENGTHS[strength])]
    # Buildings already in the pipeline.
    touched = [int(e) for e in ws()["deals"]]
    if untouched:
        near = near[~near["egid"].isin(touched)]
    near = near.sort_values("km")
    # Expected first installations of the leads nearby (class adoption rates); `note_` is the note EXP_NOTE (exp_text()).
    e, note_ = exp_text(near)
    kpis([("Leads nearby", fmt_int(len(near)), f"within {radius} km, straight line"), ("Expected first installations", e, note_, "model", about_expected()), ("Roof potential", fmt_mwp(near['roof_potential_kwp'].sum()), "", "", about_roof()),
          ("In your pipeline", fmt_int(int(near["egid"].isin(touched).sum())), "")])
    if len(near) == 0:
        st.info("No lead of this strength within this distance. Widen the radius or lower the strength.")
        return
    # The list shows the 30 nearest; the map up to MAX_DOTS. A click on a row opens that building.
    shown = near.head(30)
    left, right = st.columns([1.25, 1], gap="medium")
    with left:
        nonce, bar = st.session_state.get("t_nonce", 0), st.container()   # the actions for ticked rows sit above the list
        # Rows with the distance on the right; the key carries building, nonce, radius, strength and the untouched switch, so that a new
        # nonce clears the ticks and a tick of a row no longer listed does not stay selected.
        r = rows(f"t_rows_{egid}_{nonce}_{radius}_{strength}_{untouched}", lead_rows(shown, cols=("Type and year", "Roof", "Status"), distances=dict(zip(shown["egid"].astype(int), shown["km"]))), checks=True, dense=True)
        # The cap of the map is named only where it cuts something off.
        if len(near) > len(shown):
            st.html(f"<div class='sf-note'>The {len(shown)} nearest of {fmt_int(len(near))}." + (f" The map shows up to {fmt_int(MAX_DOTS)}." if len(near) > MAX_DOTS else "") + "</div>")
        if r.pick is not None:
            open_building(int(r.pick))
            st.rerun()
        # Actions for ticked rows: add them to the pipeline, or plan a route through them.
        if r.checked:
            picked = [int(x) for x in r.checked]
            b1, b2, b3 = bar.columns([1, 1.4, 1.2], vertical_alignment="center")
            b1.html(f"<div class='sf-note'>{len(picked)} selected</div>")
            # Add to pipeline: a deal for each ticked building that has none yet; a new nonce clears the ticks.
            if b2.button("Add to pipeline", width="stretch", icon=":material/add:"):
                for x in picked:
                    if deal(x) is None:
                        set_deal(x)
                st.session_state["t_nonce"] = nonce + 1
                st.rerun()
            if b3.button("Plan route", width="stretch", icon=":material/route:"):
                # Nearest stop first, then always the nearest of those left: short, not necessarily the shortest.
                # The tour starts at this building, measures straight lines (distance_km()), visits only the ticked rows and does
                # not come back; each stop keeps the length of the leg that leads to it, and the route's total adds them up.
                left_over, at, order = shown[shown["egid"].isin(picked)], (float(row["lat"]), float(row["lon"])), []
                while len(left_over):
                    # Distance from the current stop to every stop left; take the nearest, note the leg, go on from there.
                    d = distance_km(at[0], at[1], left_over["lat"].to_numpy(dtype="float64"), left_over["lon"].to_numpy(dtype="float64"))
                    # np.argmin() gives the position of the smallest distance, i.e. the nearest stop left.
                    i = int(np.argmin(d))
                    stop = left_over.iloc[i]
                    order.append({"egid": int(stop["egid"]), "label": str(stop["label"]), "municipality": str(stop["municipality"]), "lat": float(stop["lat"]), "lon": float(stop["lon"]), "leg_km": round(float(d[i]), 2)})
                    # The next leg starts at this stop; drop() removes it from the stops left, so the loop ends when none is left.
                    at, left_over = (float(stop["lat"]), float(stop["lon"])), left_over.drop(index=left_over.index[i])
                # The route is kept in the session for this building until another one is planned; each stop keeps its distance from the stop before.
                st.session_state["route"] = {"from": egid, "stops": order}
    with right:
        # Map: leads in their class colour, this building marked, and the planned route as a yellow line under the dots.
        colours = CLASS_COLOURS[c.theme]
        # This building as a one-row frame, so that the map frames it too.
        # Double brackets: a list of one building number gives a table of one row; single brackets would give one row (a Series).
        here = c.df.loc[[egid]]
        # Dots: at most MAX_DOTS, drawn small above 1'500.
        dots = near.head(MAX_DOTS)
        layers = [borders(), dot_layer(dots.assign(group=dots["cls"]), colours, small=len(dots) > 1500)] + selected_layer(egid, "This building")
        route = st.session_state.get("route") or {}
        # The route of this building: a line from here through the stops, inserted at position 1 (after the outlines, under the dots).
        if route.get("from") == egid and route.get("stops"):
            path = [[float(row["lon"]), float(row["lat"])]] + [[s["lon"], s["lat"]] for s in route["stops"]]
            layers.insert(1, pdk.Layer("PathLayer", [{"path": path}], id="route", get_path="path", get_color=rgb(SUN) + [230], width_min_pixels=3, pickable=False))
        # A click on a dot opens that building (open_building as the handler).
        deck(layers, pd.concat([dots[["lon", "lat"]], here[["lon", "lat"]]]), "{label}\n{group}", f"map_trip_{egid}", 380, {"egid": open_building})
        legend(colours, set(dots["cls"]), "click a dot to open it", selected="This building")
    # The planned route as a numbered list, with its total straight-line length and a CSV export.
    route = st.session_state.get("route") or {}
    if route.get("from") == egid and route.get("stops"):
        with st.container(border=True):
            # Total straight-line length: the sum of the legs.
            total = sum(s["leg_km"] for s in route["stops"])
            section("Route", f"{fmt_n(len(route['stops']), 'stop')} · {total:.1f} km straight line, starting here")   # "1 stop" for a single one
            rows(f"t_route_{egid}", [{"id": s["egid"], "n": i + 1, "title": s["label"], "sub": s["municipality"], "right": f"+ {s['leg_km']:.1f} km"} for i, s in enumerate(route["stops"])], dense=True)
            # The export adds a column with the order of the stops.
            st.download_button("Export route (CSV)", pd.DataFrame(route["stops"]).assign(stop=range(1, len(route["stops"]) + 1)).pipe(csv_bytes), file_name="solarfinder_route.csv", mime="text/csv", icon=":material/download:")


def calculation(row: pd.Series, title: str) -> None:
    """Is an installation worth it for the owner? A simple payback; every default names its source. Draws its own heading (`title`),
    because the heading's (i) box names figures that follow from the inputs below it."""
    # The calculation in steps: how large a system fits (room) and what one kWp yields here (per_kwp); the inputs, whose defaults
    # follow the size until the user types own figures (size_changed); production, running cost and net investment; the payback
    # for the chosen self-consumption and for 10 points less and more, shown as a range of years; and a note where the payback
    # reaches 25 years, the low end of a system's usual life.
    c, a = CTX, ASSUMPTIONS
    heading = st.container()   # the heading goes here, above the inputs, once its (i) box is known
    # Room for a system: the unused roof for buildings with PV, the roof potential otherwise. Below 1 kWp there is nothing to calculate.
    potential = float(row["roof_potential_kwp"]) if known(row["roof_potential_kwp"]) else 0.0
    room = float(row["expansion_kwp"]) if row["stage"] == "has_pv" and known(row["expansion_kwp"]) else potential
    if room < 1:
        with heading:
            section(title)
        st.write("The roof data show no room for a system of at least 1 kWp." if known(row["roof_potential_kwp"]) else "No roof data for this building, so there is nothing to calculate with.")
        return
    # Yield per kWp: this roof's yield divided by its potential, else the median of the canton.
    own_yield = potential > 0 and known(row["roof_yield_kwh"])
    per_kwp = float(row["roof_yield_kwh"]) / potential if own_yield else c.extras["yield_per_kwp"]
    # Defaults: the typical size of the type, the starting size (default_size), the building's electricity tariff, and whether the building
    # is small (1–2 dwellings), which picks the default self-consumption (35 % or 47 %, see SOURCES["own"]).
    typical, start = c.meta["typical_kwp"].get(row["building_type"], {}).get("median_kwp", 12.0), default_size(row)
    tariff, egid, small = float(row["tariff_rp_kwh"]) if known(row["tariff_rp_kwh"]) else None, int(row["egid"]), (row["segment"] == c.meta["segments"][0] if known(row["segment"]) else row["building_type"] in TYPES[:2])   # buildings with PV carry no segment

    def cost_default(z: float) -> float:
        """The default investment per kWp for size `z`: the price study (price_study), rounded to CHF 10."""
        return float(round(price_study(z), -1))

    def subsidy_default(z: float) -> float:
        """The federal one-off payment per kWp for a system of `z` kWp (SOURCES["subsidy"]): CHF 360 per kW for the first 30 kW, CHF 300
        per kW from 30 to 100 kW and CHF 250 per kW for the part above 100 kW, averaged over the whole size and rounded to whole francs.

        The rates apply per power share, as published payment calculators and installers count them (web search of 4.12.2026 after the
        independent review, R-09; Pronovo's decision is binding): 40 kWp get 30 × 360 + 10 × 300 = CHF 13'800, i.e. CHF 345 per kWp;
        150 kWp get 30 × 360 + 70 × 300 + 50 × 250 = CHF 44'300, i.e. CHF 295 per kWp. A single rate for the whole system made the
        payment drop from 29 to 30 kWp."""
        if z <= 0:
            return 360.0
        return float(round((360.0 * min(z, 30.0) + 300.0 * min(max(z - 30.0, 0.0), 70.0) + 250.0 * max(z - 100.0, 0.0)) / z))

    def own_default(z: float) -> int:
        """The default self-consumption in % for size `z`: 35 % (1–2 dwellings) or 47 % (SOURCES["own"]) up to the starting size, and above
        it lower in proportion, because the building uses about the same electricity while the system produces more. With a fixed share
        a larger system would pay back sooner than a smaller one."""
        # Above the starting size the share falls in proportion to start ÷ z, as the use stays the same; up to it min(1.0, …)
        # keeps the full share. A size of 0 or less also keeps it, so that nothing divides by 0.
        return int(round((35 if small else 47) * min(1.0, start / z))) if z > 0 else (35 if small else 47)

    def size_changed() -> None:
        """Cost, subsidy and self-consumption depend on the size: when the size changes they follow it, unless the user has typed own figures."""
        # A callback: it runs when the size changes, before the page is drawn again, so it may still set the other fields.
        old, new = st.session_state.get(f"size_last_{egid}", start), st.session_state[f"size_{egid}"]
        # A field still at the default of the old size follows the new size; a field the user changed stays as it is.
        for key, rule in ((f"cost_{egid}", cost_default), (f"sub_{egid}", subsidy_default), (f"own_{egid}", own_default)):
            # A field that does not exist yet counts as still at its default.
            if st.session_state.get(key, rule(old)) == rule(old):
                st.session_state[key] = rule(new)
        st.session_state[f"size_last_{egid}"] = new

    # Inputs, each with its default and source in the help text. The keys carry the building number, so each building keeps its own values.
    c1, c2, c3 = st.columns(3)
    # Size between 1 kWp and the room on the roof; a change can move cost and subsidy (size_changed).
    size = c1.number_input("System size (kWp)", min_value=1.0, max_value=float(max(1.0, round(room, 1))), step=1.0, key=sticky(f"size_{egid}", start), on_change=size_changed,
                           help=f"**Default:** {typical} kWp, the median first system on buildings of this type in {c.meta['typical_kwp_year']} (PV register), at most the roof's {fmt_int(room)} kWp.")
    # Default self-consumption: 35 % for 1–2 dwellings, 47 % otherwise (SOURCES["own"]), lower for a larger system (own_default).
    own = c1.slider("Self-consumption (%)", 0, 100, key=sticky(f"own_{egid}", own_default(size)), help=SOURCES["own"])
    # The building's tariff plus VAT, else 27 Rp/kWh with VAT as an assumption (the help says which). The ElCom tariffs in the data file are
    # without VAT, while the owner pays the electricity they buy with VAT, as they pay the system with VAT.
    price = c2.number_input("Electricity price (Rp/kWh)", min_value=0.0, max_value=500.0, step=0.5, key=sticky(f"price_{egid}", float(round(tariff * VAT, 2)) if tariff is not None else 27.0),
                            help=(f"**Default:** the {c.meta['tariff']['year']} household tariff of this building's grid operator (ElCom, category {c.meta['tariff']['category']}), "
                                  f"{tariff:.2f} Rp/kWh, plus 8.1 % VAT, because the owner pays the electricity they buy with VAT." if tariff is not None
                                  else "**Default:** 27 Rp/kWh with VAT, an assumption, because no tariff was found for this building."))
    feed_in = c2.number_input("Feed-in remuneration (Rp/kWh)", min_value=0.0, max_value=500.0, step=0.5, key=sticky(f"feed_{egid}", float(a["feed_in_rp"])), help=SOURCES["feed_in"])
    cost = c3.number_input("Investment (CHF per kWp)", min_value=0.0, max_value=50_000.0, step=100.0, key=sticky(f"cost_{egid}", cost_default(size)), help=SOURCES["cost"])
    subsidy = c3.number_input("One-off subsidy (CHF per kWp)", min_value=0.0, max_value=50_000.0, step=20.0, key=sticky(f"sub_{egid}", subsidy_default(size)), help=SOURCES["subsidy"])
    # Marginal tax rate from 0 to 45 %; 0 leaves the tax saving out.
    tax = c1.number_input("Marginal tax rate (%)", min_value=0, max_value=45, key=sticky(f"tax_{egid}", 0), help=SOURCES["tax"])
    # Production per year; running cost per year as a share of the gross investment; net investment after subsidy and tax saving.
    # e.g. 10 kWp × 1'000 kWh per kWp = 10'000 kWh a year; running cost 1 % of 10 kWp × the cost per kWp.
    production, running = size * per_kwp, size * cost * a["operating_share"] / 100
    # Net investment: size × (cost − subsidy per kWp, at least 0) × (1 − tax rate). The investment after the subsidy is deductible
    # (SOURCES["tax"]), so the owner saves the marginal tax rate on it.
    invest = size * max(cost - subsidy, 0.0) * (1 - tax / 100)

    def payback(share: float) -> float:
        """Years until the yearly benefit (own use at the electricity price, the rest fed in, minus running cost) repays the net investment;
        infinite if the benefit is not positive."""
        # Own use is worth the electricity price, the rest the feed-in remuneration (both in Rp/kWh, hence ÷ 100), minus running cost.
        benefit = production * (share * price + (1 - share) * feed_in) / 100 - running
        return invest / benefit if benefit > 0 else float("inf")

    # Payback with the chosen self-consumption and with 10 points less and more, shown as a range of years.
    # min and max keep each share between 0 and 1.
    # sorted(), because which end is the shorter payback depends on whether the electricity price is above the feed-in
    # remuneration; an infinite payback (no positive benefit) sorts last.
    years = sorted(payback(min(1.0, max(0.0, own / 100 + d))) for d in (-0.10, 0.0, 0.10))
    # Whole years; a range that rounds to one number is shown once, and under half a year (a tiny net investment) as "under 1 year".
    if years[0] == float("inf"):
        text = "no payback"
    elif years[-1] == float("inf"):
        text = f"{years[0]:.0f}+ years"
    elif years[-1] < 0.5:
        text = "under 1 year"
    else:
        # One number if both ends round to the same year, in the singular if that number is 1; else a range.
        text = (f"{years[0]:.0f} year{'' if f'{years[0]:.0f}' == '1' else 's'}" if f"{years[0]:.0f}" == f"{years[-1]:.0f}"
                else f"{years[0]:.0f}–{years[-1]:.0f} years")
    # A payback beyond the usual life of a system (25 to 30 years, an assumption) means it does not pay back; a note says so, e.g. under
    # "155–346 years". If only part of the range reaches 25 years, the middle value (the chosen self-consumption) decides: "22–31 years"
    # with a middle of 26 years may exceed the system's life.
    beyond = years[0] != float("inf") and years[0] >= 25
    maybe = not beyond and years[0] != float("inf") and years[1] >= 25
    # The saving per year uses the chosen self-consumption, the same formula as payback().
    facts([("Payback", text, "longer than a system's life of 25 to 30 years" if beyond else ("may exceed a system's life of 25 to 30 years" if maybe else "self-consumption ±10 points")), ("Production", f"{fmt_int(production)} kWh", "per year"), ("Net investment", f"CHF {fmt_int(invest)}", "after subsidy" + (" and tax saving" if tax else "")),
           ("Saving per year", f"CHF {fmt_int(production * (own / 100 * price + (1 - own / 100) * feed_in) / 100 - running)}", "after running cost")])
    # Where the defaults and the two rates behind production and saving come from, in the (i) box of the heading.
    with heading:
        section(title, about=f"<p><b>Production:</b> {fmt_int(per_kwp)} kWh per kWp a year {'on this roof' if own_yield else 'as the median of the canton, because this roof has no yield data'}.</p>"
                             f"<p><b>Running cost:</b> {a['operating_share']:.0f} % of the investment a year.</p>")


def page_building() -> None:
    """Page "Building": one building with its rank, talking points, reasons, activity, nearby leads, owner calculation and facts, and on the
    right its deal and customer."""
    c, w = CTX, ws()
    egid = st.session_state.get("egid")
    # Without an open building the page points to the lead list.
    if egid not in c.df.index:
        head("Building")
        st.info("Open a building from a list, a map or the search.")
        st.page_link(PAGES["leads"], label="Go to Leads", icon=":material/format_list_bulleted:")
        return
    # Opened from further down another page: scroll the main area to the top (a small script in the parent page).
    if st.session_state.pop("scroll_top", False):
        # unsafe_allow_javascript=True lets this one script run; it only scrolls.
        st.html("<script>for (const s of ['[data-testid=\"stMain\"]', 'section.main']) { const e = window.parent.document.querySelector(s); if (e) e.scrollTo(0, 0); }</script>", unsafe_allow_javascript=True)
    egid = int(egid)
    # The building with its rank (one()) and its deal (None if it is not in the pipeline).
    row, d = one(egid), deal(egid)
    has_pv = row["stage"] == "has_pv"
    # Navigation: back to the page the user came from, and Previous and Next through the worklist of that page.
    worklist, back = st.session_state.get("worklist", []), st.session_state.get("came_from", "leads")
    n1, n2, n3, n4 = st.columns([1.3, 1, 1, 5], vertical_alignment="center")
    # "Back to …": the page the user came from (the shell never stores the building page as that page).
    n1.page_link(PAGES[back if back in PAGES and back not in ("building",) else "leads"], label=f"Back to {PAGES[back].title if back in PAGES else 'Leads'}", icon=":material/arrow_back:")
    if egid in worklist:
        i = worklist.index(egid)
        # Previous and Next open the neighbours in the worklist; greyed out at its ends.
        # on_click runs open_building(building) as a callback on a click; max() and min() keep the position inside the list.
        n2.button("Previous", disabled=i == 0, on_click=open_building, args=(worklist[max(i - 1, 0)],), width="stretch", icon=":material/chevron_left:")
        n3.button("Next", disabled=i == len(worklist) - 1, on_click=open_building, args=(worklist[min(i + 1, len(worklist) - 1)],), width="stretch", icon=":material/chevron_right:", icon_position="right")
        n4.html(f"<div class='sf-note'>{i + 1} of {len(worklist)} in your current list</div>")
    # Title: the label; subtitle: place, grid operator and building number; the pills on the right.
    head(esc(row["label"]), f"{esc(row['municipality'])}{' · ' + esc(row['district']) if row['district'] else ''} · grid operator {esc(row['grid_area'])} · building no. {row['egid']}", [lead_pills(row)])
    # Five sections. "Make the trip worth it" uses the full width; the others leave a column on the right for deal and customer.
    # A building opened from anywhere starts on Overview (open_building sets b_overview); preset() runs before the switch is drawn.
    if st.session_state.pop("b_overview", False):
        preset(b_tab="Overview")
    # The section switch, kept while the user stays on this building (sticky).
    tab = st.segmented_control("Section", ["Overview", "Activity", "Calculator", "Facts", "Make the trip worth it"], key=sticky("b_tab", "Overview"), required=True, label_visibility="collapsed")
    # The trip section takes the whole width; the other sections share the page with the deal column on the right.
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
                    # The same title for every building: a new build left out of the ranking has reasons too, but no rank.
                    section("What the model weighs at this building",
                            about=f"<p><b>Arrows:</b> ▲ lifts the likelihood, ▼ lowers it, against {c.meta.get('reasons_compared_with') or 300} random buildings of the canton.</p>"
                                  "<p><b>Not causes:</b> the reasons describe the model, not the owner.</p>")
                    st.html(why)
            with st.container(border=True):
                if has_pv:
                    section("Room to expand")
                    if known(row["roof_potential_kwp"]):
                        power, note_ = pv_power(row)
                        facts([("Installed", power, note_ or f"since {int(row['pv_first_year'])}"), ("Roof potential", fmt_roof_kwp(row["roof_potential_kwp"]), "", about_roof()),
                               ("Unused", f"{fmt_int(row['expansion_kwp'])} kWp", "upper limit")])
                    else:
                        st.write("No roof data for this building.")
                # No rank: a new build while new builds are left out, or no rank in the current selection.
                elif not known(row["pct"]):
                    section("Where the model ranks it")
                    st.html("<div class='sf-note'>" + ("New build: not ranked unless “Include new builds” is on." if row["new_build"]
                                                       else "No rank for this building in the current selection.") + "</div>")
                else:
                    # The class of the building in the canton (class_segment) decides its adoption rate, because adoption rates are measured for those classes.
                    # seg_rate: the average adoption rate of the whole building type, the class rates weighted by the share of buildings in each class
                    # (Top 1 % = 1 %, Top 5 % = the next 4 %, Top 10 % = 5 %, Top 20 % = 10 %, Other = 80 %). basis names the rates used.
                    seg, cls, year, level = row["segment"], row["class_segment"], c.meta["rates_expected_year"], c.extras["level"]
                    # e.g. rates of 10, 4, 2, 1 and 0.5 in 100, weighted 1, 4, 5, 10 and 80 % -> a type average of 0.86 in 100.
                    seg_rate = level * sum(c.extras["rates"][(seg, k, year, None)] * share for k, share in zip(CLASSES, (0.01, 0.04, 0.05, 0.10, 0.80)))
                    # basis: the year of the rates, with the level factor if it is not 1.
                    basis = str(year) if level == 1 else f"rates of {year} × {level:.2f}"
                    # where: the reference of the rank, territory or canton.
                    where = "your territory" if c.scope == "territory" and not row.get("outside") else "the canton"
                    # The adoption rate of the building counts new builds and all other buildings of its class separately where the data file has both; the bars count the whole class.
                    # Rates are keyed by (type, class, year, new build): None last for the whole class, True or False for a part.
                    split = (seg, cls, year, bool(row["new_build"])) in c.extras["rates"]
                    group = ("new builds of its class only" if row["new_build"] else "its class without new builds") if split else "all buildings of its class"
                    # The (i) box of the heading explains the bars; the building's own rate lies above or below the bar of its class, because
                    # it is weighted by the building's probability within the class (decision E-060). A building outside the territory needs
                    # no note: its fact is labelled "Rank in the canton".
                    section("Where the model ranks it",
                            about="<p><b>Blue:</b> the class of this building.</p>")
                    # Three facts: rank in the reference, the building's adoption rate with its class rate and the type average, the class
                    # behind the rate.
                    facts([(f"Rank in {where}", fmt_int(row["rank"]), f"of {fmt_int(row['size'])} · {seg}"),
                           ("Adoption rate of this building", f"{100 * row['rate']:.1f} in 100", f"{basis} · class {100 * row['class_rate']:.1f} · type {100 * seg_rate:.1f}",
                            f"<p><b>Class rate:</b> of 100 buildings of its class, how many got a first solar system in {year}.</p>"
                            "<p><b>This building:</b> the class rate, weighted by the building's probability within its class.</p>"),
                           ("Class for the adoption rate", str(cls) if cls != "Other" else "Below top 20%", "",
                            f"<p><b>Basis:</b> classes among all buildings of a type in the canton. Its class rate counts {group}.</p>")])
                    # Bars: the adoption rate of every class of this building type; the building's class in blue.
                    data = pd.DataFrame({"class": CLASSES, "per_100": [100 * level * c.extras["rates"][(seg, k, year, None)] for k in CLASSES], "this": [k == cls for k in CLASSES]})
                    # Class on x in the order of CLASSES, rate on y; the building's class blue (condition on `this`), the others grey; values above.
                    base = alt.Chart(data).encode(x=alt.X("class:N", sort=CLASSES, title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("per_100:Q", title=f"Installed per 100 buildings ({basis})"), tooltip=["class:N", alt.Tooltip("per_100:Q", format=".1f")])
                    chart(base.mark_bar(cornerRadiusEnd=4, size=34).encode(color=alt.condition("datum.this", alt.value(ACCENT[c.theme]), alt.value(GREY))) + base.mark_text(dy=-8, fontSize=11).encode(text=alt.Text("per_100:Q", format=".1f")), 180)
        # Activity: the full timeline, and the open activities to edit or tick off.
        elif tab == "Activity":
            with st.container(border=True):
                section("Timeline")
                timeline(activities(egid=egid), limit=30)
            # The open activities of the building, with "Done" buttons.
            open_items = [a for a in activities(egid=egid) if not a["done"]]
            if open_items:
                with st.container(border=True):
                    section("Open")
                    handle_activity(rows(f"b_open_{egid}", [activity_row(a) for a in open_items], dense=True))
        elif tab == "Calculator":
            with st.container(border=True):
                calculation(row, "Is it worth it for the owner?" + (" (extension)" if has_pv else ""))
        # Facts from the registers and the roof data; "–" where a value is missing.
        else:
            with st.container(border=True):
                section("Facts", f"register and roof data as of {fmt_date(c.meta['facts_as_of'])}")
                # Dwellings only above one.
                dwell = f"{int(row['dwellings'])}" if known(row["dwellings"]) and int(row["dwellings"]) > 1 else "–"
                # Heating: the energy source and the year of the entry; vague sources (undetermined, none, other) are left out.
                heating = " · ".join(([str(row["heating_source"]).lower()] if known(row["heating_source"]) and str(row["heating_source"]).lower() not in ("undetermined", "none", "other") else []) + ([f"entered {int(row['heating_year'])}"] if known(row["heating_year"]) else [])) or "register, today"
                # Protection: listed, townscape and core zone inventories; "none" if none applies.
                protection = ", ".join((["heritage-protected"] if row["listed"] else []) + ([f"townscape ({row['townscape']})"] if known(row["townscape"]) else []) + ([f"core zone ({row['core_zone']})"] if known(row["core_zone"]) else [])) or "none"
                # Built: "by <year>" when the year is estimated, because the data file then gives the end of the construction period.
                # Storeys through fmt_n: 9'161 buildings of the data file have one storey and read "1 storeys" before (4.12.2026).
                facts([("Type", str(row["building_type"]), " · ".join(([f"{dwell} dwellings"] if dwell != "–" else []) + ([fmt_n(int(row["storeys"]), "storey")] if known(row["storeys"]) else []))),
                       ("Built", (f"{'by ' if row['year_estimated'] else ''}{int(row['year_built'])}" if known(row["year_built"]) else "–"), "end of the construction period" if row["year_estimated"] else (f"footprint {fmt_int(row['footprint_m2'])} m²" if known(row["footprint_m2"]) else "")),
                       ("Suitable roof", f"{fmt_int(row['roof_area_m2'])} m²" if known(row["roof_area_m2"]) else "–", (f"best face: {str(row['roof_orientation']).lower()}" if known(row["roof_orientation"]) else "no roof data")),
                       ("Possible yield", f"{fmt_int(row['roof_yield_kwh'])} kWh" if known(row["roof_yield_kwh"]) else "–", "per year, whole roof" if known(row["roof_yield_kwh"]) else ""),
                       ("Heating", ("No heating" if str(row["heating_system"]) == "None" else str(row["heating_system"])) if known(row["heating_system"]) else "–", heating),
                       ("Protection", protection, "", "<p><b>Source:</b> the canton's heritage and townscape inventories.</p>")])
                # Notes on doubtful or special data: shared roof, roof data much larger than the footprint, PV in the same complex or on the same parcel.
                # Each part is a list of zero or one note, and the parts are joined with +. nb_year (assigned with := inside) is the construction
                # year of the newest buildings in the data file.
                notes = (["Shared roof: only the part above this building's footprint is counted."] if row["roof_shared"] and known(row["roof_area_m2"]) else []) + \
                        ([f"The PV register links solar panels from {int(row['pv_first_year'])} to this building, which was built in {int(row['year_built'])}: the system may have stood on a building this one replaced."]
                         if row["stage"] == "has_pv" and known(row["pv_first_year"]) and known(row["year_built"]) and not row["year_estimated"] and int(row["pv_first_year"]) < int(row["year_built"]) else []) + \
                        ([f"Check on site: the roof data cover {float(row['roof_to_footprint']):.1f} times the footprint and probably include neighbouring roofs."] if row["doubtful_roof"] else []) + \
                        ([f"Built in {nb_year}: the solar roof cadastre has no roof data for it yet. Its grid operator, tariff and area are taken from the nearest building in {row['municipality']}, because the data behind this app do not link buildings this new to them."]
                         if known(row["year_built"]) and int(row["year_built"]) == (nb_year := c.meta["new_build_facts"]["year_built"]) else []) + \
                        (["Another building of the same complex already has solar panels. Larger buildings in that situation hardly ever add their own installation."] if row["covered"] else
                         ([f"The register of electricity production plants shows solar panels on another building of the same parcel{', in a neighbouring 100 m square' if parcel_pv_elsewhere(row) else ''}. Buildings like this installed {parcel_rate(row['segment'])}. The model does not know this."]
                          if row.get("pv_on_parcel", False) and row["stage"] == "no_pv" else []))
                if notes:
                    st.html("<div class='sf-note' style='margin-top:8px'>" + "<br>".join(notes) + "</div>")
    # Right column: the deal, buttons for activities, the customer, and the next and last activities.
    with right:
        with st.container(border=True):
            section("Deal")
            if d is None:
                st.button("Add to pipeline", on_click=set_deal, args=(egid,), type="primary", width="stretch", icon=":material/add:")
            else:
                # A demo deal hangs an invented case on a real building number: say so.
                if d.get("demo"):
                    st.html("<div class='sf-note'>Demo: invented case, not about the owner.</div>")
                # Deal form: stage, owner, size, reason if lost, and note. The reason field always shows: a form only reruns on "Save", so a field
                # that appeared only for "Lost" would need a second save. Saving logs a stage change.
                with st.form(f"deal_{egid}", border=False):
                    # The help explains the stage "Qualified" (STAGE_NOTES).
                    stage = st.selectbox("Stage", STAGES, index=STAGES.index(d["stage"]), help=f"**Qualified:** {STAGE_NOTES['Qualified']}.")
                    owner = st.text_input("Owner", d.get("owner", ""), max_chars=MAX_TEXT, placeholder="Who works this deal")
                    c1, c2 = st.columns(2)
                    kwp = c1.number_input("Size (kWp)", min_value=0.0, max_value=100_000.0, value=float(d["kwp"]) if d.get("kwp") is not None else default_size(row), step=1.0)
                    # Value: the deal's own figure, else the suggestion for its size (decision E-062). The field shows the value in whole francs;
                    # the help names the suggestion, also once an own figure hides it.
                    shown = int(round(deal_value(egid)))
                    value = c2.number_input("Value (CHF)", min_value=0, max_value=1_000_000_000, value=shown, step=1000,
                                            help=f"**Suggested:** {fmt_chf(system_price(deal_kwp(egid)))} for {fmt_int(deal_kwp(egid))} kWp, the system price by the "
                                                 "price study without VAT. It follows the size until you type your own figure.")
                    reason = st.text_input("Reason, if lost", d.get("lost_reason", ""), max_chars=MAX_TEXT, placeholder="Only needed when the stage is Lost")
                    note = st.text_area("Note", d.get("note", ""), height=70, max_chars=MAX_TEXT)
                    # Save writes all fields at once; set_deal logs a change of stage.
                    if st.form_submit_button("Save", type="primary", width="stretch"):
                        # A field left as it was keeps what the deal had: no figure (it follows the size) or its own figure. A typed figure is the
                        # deal's own value, unless it is the suggestion for the size saved, which lets the value follow the size again.
                        # e.g. 12 kWp suggested CHF 24'800: saved untouched with 15 kWp, the deal is worth the suggestion for 15 kWp; typed as
                        # CHF 30'000, it stays CHF 30'000 whatever the size. Comparing an untouched own figure with the new suggestion dropped
                        # it when a new size happened to cost the same (independent test of 4.12.2026).
                        own = d.get("value") if int(value) == shown else (None if int(value) == int(system_price(float(kwp))) else int(value))
                        set_deal(egid, stage=stage, owner=owner.strip(), kwp=float(kwp), value=own, note=note.strip(), lost_reason=reason.strip() if stage == "Lost" else "")
                        st.rerun()
                st.html(f"<div class='sf-note'>In this stage since {fmt_date(d.get('stage_since', ''))}</div>")
        # Log a done call or schedule a meeting for this building.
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
                # Kind, name and contact details as a fact box, escaped because the user typed them.
                facts([(esc(cu["kind"]), esc(cu["name"]), esc(" · ".join(x for x in (cu.get("contact"), cu.get("phone"), cu.get("email")) if x)) or "no contact details")])
                # Open the customer's page, or unlink the customer from this deal.
                k1, k2 = st.columns(2)
                k1.button("Open customer", on_click=open_customer, args=(cid,), width="stretch", icon=":material/person:")
                if k2.button("Unlink", width="stretch"):
                    set_deal(egid, customer="")
                    st.rerun()
            else:
                # No customer: choose one to link, or create one (customer_dialog links it to this deal).
                names = {k: v["name"] for k, v in w["customers"].items()}
                pick = st.selectbox("Link a customer", [""] + list(names), format_func=lambda k: names.get(k, "Choose a customer …"), label_visibility="collapsed", key=f"b_cust_{egid}")
                # Link the chosen customer, or create a new one.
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
# Customers: the people and firms who decide about buildings. A customer is linked to buildings through their deals (deal field
# "customer"), so one customer can hold several buildings, as a property manager or a cooperative does. page_customers() lists them,
# page_customer() shows one, opened through open_customer() (session key "customer"). Everything here is typed by the user, so
# every name and note is escaped before it is written into HTML (esc() here, E() inside the components).
def customer_summary(cid: str) -> dict:
    """Buildings, open deals, the next step (the earliest open activity dated today or later, as next_activity() takes it), whether an
    activity is overdue, and the last done activity (not one the app wrote itself) of a customer."""
    # The customer's buildings that are in the data file.
    mine = buildings_of(cid)
    # Open activities from today on (earliest first), open ones before today, and done ones the user logged (latest last).
    t = today()
    # Notes are no step and never overdue, as in next_activity() and alerts().
    ahead = [a for a in activities(customer=cid) if not a["done"] and a["kind"] != "Note" and a["date"] and a["date"] >= t]
    late = [a for a in activities(customer=cid) if not a["done"] and a["kind"] != "Note" and a["date"] and a["date"] < t]
    past = [a for a in activities(customer=cid) if a["done"] and not a["auto"]]
    return {"buildings": mine, "open": [e for e in mine if stage_of(e) in OPEN_STAGES], "next": ahead[0] if ahead else None, "late": bool(late), "last": past[-1] if past else None}


def page_customers() -> None:
    """Page "Customers": search, filter, key figures and the list of customers; a click opens a customer."""
    w = ws()
    head("Customers")
    f1, f2, f3 = st.columns([2.6, 1.3, 1], vertical_alignment="bottom")
    # Search by name or contact person, filter by type, or create a customer.
    text = f1.text_input("Search", key=sticky("c_q", ""), placeholder="Name or contact", label_visibility="collapsed", icon=":material/search:").strip().lower()
    kind = f2.selectbox("Type", ["All types"] + CUSTOMER_KINDS, key=sticky("c_kind", "All types"), label_visibility="collapsed")
    if f3.button("New customer", type="primary", width="stretch", icon=":material/person_add:"):
        customer_dialog()
    # A summary per customer, for the key figures and the rows.
    summaries = {cid: customer_summary(cid) for cid in w["customers"]}
    # Key figures: customers, linked buildings, customers with open deals, and those of them without a next step (amber).
    kpis([("Customers", fmt_int(len(w["customers"])), ""), ("Buildings linked", fmt_int(sum(len(s["buildings"]) for s in summaries.values())), ""),
          ("With open deals", str(sum(bool(s["open"]) for s in summaries.values())), ""), ("Without next step", str(sum(bool(s["open"]) and s["next"] is None for s in summaries.values())), "customers, not deals", "warn" if any(s["open"] and s["next"] is None for s in summaries.values()) else "", ABOUT_NEXT)])
    items = []
    # One row per matching customer, by name: type, contact, phone, number of buildings, open deals and the next step.
    for cid, cu in sorted(w["customers"].items(), key=lambda x: x[1]["name"].lower()):
        # Skip customers of another type, or whose name and contact person do not contain the search text.
        if (kind != "All types" and cu["kind"] != kind) or (text and text not in f"{cu['name']} {cu.get('contact', '')}".lower()):
            continue
        s = summaries[cid]
        # Chips: number of buildings, and open deals with their value in violet (e.g. "2 open · CHF 54k"); right: the next step, or an amber
        # "no next step".
        items.append({"id": cid, "title": cu["name"], "sub": " · ".join(x for x in (cu["kind"], cu.get("contact"), cu.get("phone")) if x),
                      "chips": [[f"{len(s['buildings'])} building{'s' if len(s['buildings']) != 1 else ''}", None, "soft"]] + ([[f"{len(s['open'])} open · {fmt_chf(sum(deal_value(e) for e in s['open']), short=True)}", STAGE_COLOURS["Contacted"], ""]] if s["open"] else []),
                      "right": when(s["next"]) if s["next"] else ("no next step" if s["open"] else ""), "rwarn": bool(s["open"]) and s["next"] is None, "rbad": s["late"]})
    # The empty text depends on whether there are customers at all.
    r = rows("c_rows", items, empty="No customer yet. Create one here, or link one on a building." if not w["customers"] else "No customer matches.")
    # A click on a row opens that customer.
    if r.pick is not None:
        open_customer(str(r.pick))
        st.rerun()


def page_customer() -> None:
    """Page "Customer": contact details, actions, the linked buildings, linking another building, the note and the timeline."""
    c, w = CTX, ws()
    # The customer set by open_customer; a note if none is open or it no longer exists.
    cid = st.session_state.get("customer")
    st.page_link(PAGES["customers"], label="Back to Customers", icon=":material/arrow_back:")
    if cid not in w["customers"]:
        st.info("No customer is open.")
        return
    cu, s = w["customers"][cid], customer_summary(cid)
    # Name and details were typed by the user, so they are escaped.
    head(esc(cu["name"]), esc(" · ".join(x for x in (cu["kind"], cu.get("contact"), cu.get("phone"), cu.get("email")) if x)))
    # Action buttons in one row: edit, log, schedule, delete.
    # `_`: a fifth column left empty, so that the four buttons stay narrow.
    a1, a2, a3, a4, _ = st.columns([1, 1.2, 1.1, 1, 3])
    if a1.button("Edit", width="stretch", icon=":material/edit:"):
        customer_dialog(cid=cid)
    if a2.button("Log activity", width="stretch", icon=":material/edit_note:"):
        activity_dialog(customer=cid, kind="Call", done=True)
    if a3.button("Schedule", width="stretch", icon=":material/event:"):
        activity_dialog(customer=cid, kind="Meeting")
    # Deleting a customer unlinks it from its deals; buildings, deals and activities stay.
    with a4.popover("Delete", icon=":material/delete:", width="stretch"):
        st.write("The customer is removed. Buildings, deals and activities stay.")
        if st.button("Delete this customer", type="primary"):
            # Deals and activities keep no reference to the deleted customer.
            for d in list(w["deals"].values()) + list(w["activities"].values()):
                if d.get("customer") == cid:
                    d["customer"] = ""
            w["customers"].pop(cid)
            save()
            go("customers")
    # The customer's buildings with their rank in the current scope.
    # Without buildings: iloc[:0], an empty table with the same columns, so that len(mine) and its columns still work.
    mine = with_ranks(c.df.loc[s["buildings"]]) if s["buildings"] else c.df.iloc[:0]
    # Roof potential of the buildings with roof data; buildings without them are named, not counted as 0 kWp (tenth app test: a customer
    # with one building of 2023 showed "0 kWp").
    roof_ = mine["roof_potential_kwp"].astype("float64") if len(mine) else pd.Series(dtype="float64")
    no_roof = int(roof_.isna().sum())
    roof_value = f"{fmt_int(roof_.sum())} kWp" if roof_.notna().any() else "–"
    # The (i) says that it is an upper limit, so the note names only missing roof data (independent test of App 5.3.0, K3).
    roof_sub = "" if not no_roof else ("no roof data" if roof_.isna().all() else f"{fmt_n(no_roof, 'building')} without roof data")
    # Key figures: buildings, roof potential, open deals, next step (amber if open deals have none).
    kpis([("Buildings", fmt_int(len(mine)), ""), ("Roof potential", roof_value, roof_sub if len(mine) else "", "", about_roof()),
          ("Open deals", fmt_int(len(s["open"])), ""), ("Next step", when(s["next"]) if s["next"] else "none", esc(s["next"]["title"] or s["next"]["kind"]) if s["next"] else "nothing planned", "" if s["next"] or not s["open"] else "warn")])
    left, right = st.columns([1.5, 1], gap="medium")
    with left:
        with st.container(border=True):
            section("Buildings")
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
                # A building whose deal belongs to another customer is not taken over without a word.
                other = (deal(pick) or {}).get("customer", "")
                if other and other != cid and other in w["customers"]:
                    st.html(f"<div class='sf-note'>This building belongs to {esc(w['customers'][other]['name'])}. Link moves it to this customer.</div>")
                if l2.button("Link", width="stretch"):
                    set_deal(pick, customer=cid)
                    st.rerun()
        if cu.get("note"):
            with st.container(border=True):
                section("Note")
                # Plain text, not Markdown: as Markdown, a note could load an image from another server.
                st.html(f"<div style='white-space:pre-wrap'>{esc(cu['note'])}</div>")
    with right, st.container(border=True):
        section("Timeline")
        timeline([a for a in activities(customer=cid) if not a["auto"]], limit=20)


# ----------------------------------------------------------------------------------------------------- Sales · Pipeline
# The pipeline: every deal on a building of the territory, as a board (drag a card to change its stage) or as a list. A deal is the
# sales case of one building (workspace part "deals", keyed by the building number); its stage moves from New to Negotiation and
# closes as Won or Lost. Every change of stage goes through set_deal(), which restarts "days in stage" and writes a note to the
# building's timeline.
def page_pipeline() -> None:
    """Page "Pipeline": filter by owner, key figures, the board or the list of deals, and a CSV export."""
    c = CTX
    # stall: days after which an open deal counts as stalled; t: today.
    stall, t = int(setting("stall_days", 14)), dt.date.today()
    # The (i) box of the title says what red and amber mean on this page. sticky() is called here already, before the control
    # "Show as" is drawn, so that its key holds the remembered choice.
    sticky("p_mode", "Board")
    head("Pipeline",
         about=f"<p><b>Colours:</b> red, an activity is overdue. Amber, no next step or more than {stall} days in one stage.</p>")
    deals = my_deals()
    # Filter by owner; deals without an owner count as "Unassigned".
    # The braces make a set, which keeps each owner once; sorted() turns it into a list in alphabetical order.
    owners = sorted({d.get("owner") or "Unassigned" for d in deals.values()})
    f1, f2, _ = st.columns([1.4, 1.6, 4], vertical_alignment="bottom")   # the third column only keeps the two controls narrow
    mode = f1.segmented_control("Show as", ["Board", "List"], key=sticky("p_mode", "Board"), required=True, label_visibility="collapsed")
    # Not sticky: the owner filter is back on "All owners" after a page switch.
    who = f2.selectbox("Owner", ["All owners"] + owners, key="p_owner", label_visibility="collapsed")
    # Keep the deals of the chosen owner.
    deals = {e: d for e, d in deals.items() if who == "All owners" or (d.get("owner") or "Unassigned") == who}
    # Key figures: open deals, offers out (offer or negotiation), won as a share of closed deals, open deals without a next step.
    by_stage = {s: [e for e, d in deals.items() if d["stage"] == s] for s in STAGES}
    closed = len(by_stage["Won"]) + len(by_stage["Lost"])
    working = [e for s in OPEN_STAGES for e in by_stage[s]]
    offers = by_stage["Offer"] + by_stage["Negotiation"]
    kpis([("Open deals", fmt_int(len(working)), money(working), "", ABOUT_VALUE), ("Offers out", fmt_int(len(offers)), money(offers), "", "<p><b>Counted:</b> deals in Offer and Negotiation.</p>" + ABOUT_VALUE),
          ("Won", fmt_int(len(by_stage["Won"])), f"{100 * len(by_stage['Won']) / closed:.0f} % of closed deals" if closed else "no closed deal yet", "good"), ("Without next step", str(sum(next_activity(e) is None for e in working)), "", "warn" if any(next_activity(e) is None for e in working) else "", ABOUT_NEXT)])
    # No deal to show: only a hint where deals come from.
    if not deals:
        st.info("No deal yet. Add a building to the pipeline from Leads or from a building page, or load the demo data in the sidebar.")
        return

    def card(e: int) -> dict:
        """A deal as a board card: label, municipality and customer, value, size and days in the stage, and on the right the next step (today
        or later) or, without one, "no next step" ("not contacted yet" for a new deal). Every deal the key figure "Without next step"
        counts says so on its card, as the alerts list it. Red while an activity of the deal is overdue; else amber if it has no next
        step or sits longer than the alert limit in its stage."""
        d, nxt = deals[e], next_activity(e)
        # Days in the current stage.
        days = (t - dt.date.fromisoformat(d.get("stage_since") or t.isoformat())).days
        # Only open deals get warnings.
        working_ = d["stage"] in OPEN_STAGES
        # The card in the format of BOARD_JS: id, title, sub, left, right, bad, warn.
        return {"id": str(e), "title": str(c.df.at[e, "label"]), "sub": " · ".join(x for x in (str(c.df.at[e, "municipality"]), customer_name(d.get("customer", ""))) if x), "left": f"{fmt_chf(deal_value(e), short=True)} · {fmt_int(deal_kwp(e))} kWp · {days} d",
                "right": when(nxt) if nxt else (("not contacted yet" if d["stage"] == "New" else "no next step") if working_ else ""),
                "bad": working_ and overdue_activity(e) is not None, "warn": working_ and (nxt is None or days > stall)}

    # Board: open stages as columns, cards sorted by the date of an overdue activity, else of their next step (none last); won and
    # lost below, the latest first.
    if mode == "Board":
        # Sort key of the cards: the date of an overdue activity, else of the next step; `or {}` and `or "9999"` put cards with
        # neither last.
        columns = [{"id": s, "title": s, "color": STAGE_COLOURS[s], "meta": f"{fmt_int(len(by_stage[s]))} · {fmt_chf(sum(deal_value(e) for e in by_stage[s]), short=True)}",
                    "cards": [card(e) for e in sorted(by_stage[s], key=lambda e: ((overdue_activity(e) or next_activity(e) or {}).get("date") or "9999"))]} for s in OPEN_STAGES]
        # Won with its value, Lost with its number only: a sum of lost deals would read like revenue (independent test of 4.12.2026).
        shut = [{"id": s, "title": s, "color": STAGE_COLOURS[s], "meta": f"{fmt_int(len(by_stage[s]))}" + (f" · {fmt_chf(sum(deal_value(e) for e in by_stage[s]), short=True)}" if s == "Won" else ""), "empty": f"Drop a card here when the deal is {s.lower()}",
                 "cards": [card(e) for e in sorted(by_stage[s], key=lambda e: deals[e].get("stage_since", ""), reverse=True)]} for s in CLOSED_STAGES]
        # The board's key carries a nonce: after a move the board is drawn fresh from the new data.
        r = C_BOARD(key=f"p_board_{st.session_state.get('p_nonce', 0)}", data={"columns": columns, "closed": shut, "closedTitle": "Closed deals"}, on_move_change=_noop, on_open_change=_noop)
        move, opened = got(r, "move"), got(r, "open")
        # A card dropped on another column changes the stage; the board then gets a new key and is drawn from the new data.
        # The checks ignore a drop on the card's own column and anything that is not a deal of this board.
        # set_deal() then restarts the deal's days in stage and writes the change of stage into the building's timeline.
        if move and move.get("to") in STAGES and int(move["id"]) in deals and deals[int(move["id"])]["stage"] != move["to"]:
            set_deal(int(move["id"]), stage=move["to"])
            st.session_state["p_nonce"] = st.session_state.get("p_nonce", 0) + 1
            st.rerun()
        # A click on a card opens the building; all deals of the board become the worklist.
        if opened:
            st.session_state["worklist"] = [e for s in STAGES for e in by_stage[s]]
            open_building(int(opened))
            st.rerun()
    # List: the same deals as lead rows, in the order of the stages.
    else:
        keys = [e for s in STAGES for e in by_stage[s]]
        # The deals' buildings with their ranks, as lead rows.
        frame = with_ranks(c.df.loc[keys])
        r = rows("p_rows", lead_rows(frame, cols=("Type and year", "Status", "Next step")))
        # A click opens the building; the deals of the list become the worklist for Previous and Next.
        if r.pick is not None:
            st.session_state["worklist"] = keys
            open_building(int(r.pick))
            st.rerun()
    # CSV export of the deals shown, with stage, owner, customer, size, value, dates and note.
    keys = [e for s in STAGES for e in by_stage[s]]
    # One row per deal with its fields; next_step is the date of the next open activity.
    table = pd.DataFrame({"egid": keys, "building": [c.df.at[e, "label"] for e in keys], "municipality": [c.df.at[e, "municipality"] for e in keys], "stage": [deals[e]["stage"] for e in keys], "owner": [deals[e].get("owner", "") for e in keys],
                          "customer": [customer_name(deals[e].get("customer", "")) for e in keys], "kwp": [round(deal_kwp(e), 1) for e in keys], "value_chf": [round(deal_value(e)) for e in keys], "in_stage_since": [deals[e].get("stage_since", "") for e in keys],
                          "next_step": [(next_activity(e) or {}).get("date", "") for e in keys], "note": [deals[e].get("note", "") for e in keys]})
    st.download_button("Export pipeline (CSV)", table.pipe(csv_bytes), file_name="solarfinder_pipeline.csv", mime="text/csv", icon=":material/download:")


# ----------------------------------------------------------------------------------------------------- Sales · Calendar
# The calendar: activities by month or week, or as an agenda, with the dates of campaigns, and an export as .ics file. Notes are
# never shown here. The month and week grids are the component "sf_calendar"; the session key
# "cal_anchor" (an ISO date) decides which month or week is shown.
def ics_text(text: str) -> str:
    """Text for an iCalendar field: backslash, semicolon and comma escaped, line breaks written as \\n (RFC 5545), so that a text cannot
    start a new line of the file."""
    # Backslash first, so that the backslashes added afterwards are not doubled; "\r\n" before "\n" and "\r", so that one line break
    # gives one "\n".
    return str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def ics(items: list[dict]) -> bytes:
    """The activities as an iCalendar file (.ics) for Outlook, Apple or Google Calendar: one event per dated activity, as bytes."""
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Solarfinder//EN"]
    # One event per dated activity: with a time a timed event (local time, no time zone), else an all-day event. Texts are escaped
    # as the iCalendar format requires (ics_text); the id keeps only letters and digits.
    for a in items:
        if not a["date"]:
            continue
        # The date as YYYYMMDD.
        day = a["date"].replace("-", "")
        # Location: label and municipality of the building, if it is in the data file.
        place = f"{CTX.df.at[a['egid'], 'label']}, {CTX.df.at[a['egid'], 'municipality']}" if a["egid"] in CTX.df.index else ""
        # e.g. 2026-12-03 at 09:30 -> "DTSTART:20261203T093000"; without a time an all-day event.
        start = f"DTSTART:{day}T{a['time'].replace(':', '')}00" if a["time"] else f"DTSTART;VALUE=DATE:{day}"
        text = f"{a['kind']}: {a['title'] or customer_name(a['customer']) or place}"
        # The pattern [^A-Za-z0-9] matches every character that is not a letter or a digit; re.sub() replaces each with "".
        uid = re.sub(r"[^A-Za-z0-9]", "", str(a["id"]))
        # One VEVENT block; DTSTAMP is the time the file is made.
        out += ["BEGIN:VEVENT", f"UID:{uid}@solarfinder", f"DTSTAMP:{dt.datetime.now():%Y%m%dT%H%M%S}", start, f"SUMMARY:{ics_text(text)}", f"LOCATION:{ics_text(place)}", "END:VEVENT"]
    # Lines end in CRLF, as RFC 5545 asks.
    return ("\r\n".join(out + ["END:VCALENDAR"]) + "\r\n").encode("utf-8")


def page_calendar() -> None:
    """Page "Calendar": month, week or agenda view of activities (notes left out) and campaign dates; new activities and export."""
    head("Calendar", about="<p><b>Use:</b> click a day to add an appointment.</p>")
    t = dt.date.today()
    # The anchor date decides which month or week is shown; the arrows and "Today" move it.
    anchor = dt.date.fromisoformat(st.session_state.setdefault("cal_anchor", t.isoformat()))
    # The row of controls: back, forward, Today, the title, the view, the kinds.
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

    # The arrows move the anchor (shift); "Today" sets it to today (remember).
    # The agenda always lists from today on, so arrows and "Today" are greyed out there (independent app test of 4.12.2026, A-06: the
    # arrows changed only the title).
    f1.button("", icon=":material/chevron_left:", on_click=shift, args=(-1,), width="stretch", disabled=mode == "Agenda")
    f2.button("", icon=":material/chevron_right:", on_click=shift, args=(1,), width="stretch", disabled=mode == "Agenda")
    f3.button("Today", on_click=remember, args=("cal_anchor", t.isoformat()), width="stretch", disabled=mode == "Agenda")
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
        # Six weeks are the most a month can touch. days[35] is the Monday of the sixth week, five weeks after the first Monday.
        if days[35].month != anchor.month:
            days = days[:35]
    if mode == "Agenda":
        title = "From today on"
    # The title, e.g. "Week of 30.11.2026" or "December 2026".
    f4.html(f"<div class='sf-title' style='font-size:1.2rem;padding-bottom:6px'>{title}</div>")
    # Dated activities per day: ISO date -> list of activities.
    by_day: dict[str, list] = {}
    for a in items:
        if a["date"]:
            # setdefault() puts an empty list under a new date and returns the date's list, so the activity is added in one step.
            by_day.setdefault(a["date"], []).append(a)
    # Agenda: activities from today on, plus older ones that are still open; at most 60.
    # activities() is sorted by date and time, so the overdue entries come first, then those of today and later.
    if mode == "Agenda":
        ahead = [a for a in items if a["date"] and (a["date"] >= t.isoformat() or not a["done"])][:60]
        handle_activity(rows("cal_agenda", [activity_row(a) for a in ahead], empty="Nothing planned. Add an appointment below or from a building."))
    else:
        # One cell per day; an entry is late when it is open and dated before today.
        # Month view: the day number only, days outside the month dimmed; week view: day and month.
        cells = [{"date": d.isoformat(), "label": f"{d.day}." if mode == "Month" else f"{d:%d.%m.}", "out": mode == "Month" and d.month != anchor.month, "today": d == t,
                  "items": [{"id": a["id"], "time": a["time"], "title": f"{a['kind']} · {a['title']}" if a["title"] else a["kind"], "color": activity_colour(a), "done": a["done"], "late": (not a["done"]) and a["date"] < t.isoformat(),
                             "tip": " · ".join(x for x in (a["kind"], a["title"], str(CTX.df.at[a["egid"], "label"]) if a["egid"] in CTX.df.index else "", customer_name(a["customer"])) if x)} for a in by_day.get(d.isoformat(), [])]} for d in days]
        # Campaign starts and ends as yellow entries on their day; their id is "K" + campaign id + "s" or "e".
        marks: dict[str, list] = {}
        for k_ in ws()["campaigns"].values():
            for x_, word in (("start", "starts"), ("end", "ends")):
                if k_.get(x_):
                    marks.setdefault(k_[x_], []).append({"id": f"K{k_['id']}{x_[0]}", "time": "", "title": f"Campaign {word} · {k_['name']}", "color": SUN, "done": False, "late": False, "tip": f"Campaign {word}: {k_['name']} ({k_['status']})"})
        # Campaign dates come first in each day.
        for cell in cells:
            cell["items"] = marks.get(cell["date"], []) + cell["items"]
        # At most 4 entries per day in the month view, 14 in the week view.
        r = C_CAL(key="cal_grid", data={"days": cells, "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "mode": mode, "max": 4 if mode == "Month" else 14}, on_day_change=_noop, on_item_change=_noop)
        # A click on an activity opens it, on a campaign date the campaign (the nine characters after "K"), elsewhere in a day a new activity.
        if got(r, "item") in ws()["activities"]:
            activity_dialog(aid=got(r, "item"))
        elif got(r, "item") and str(got(r, "item"))[1:10] in ws()["campaigns"]:
            go("campaigns", k_open=str(got(r, "item"))[1:10])
        elif got(r, "day"):
            activity_dialog(date=dt.date.fromisoformat(got(r, "day")))
        legend({"Planned": SIG["info"], "Done": SIG["good"], "Overdue": SIG["bad"], "Campaign date": SUN}, {"Planned", "Done", "Overdue", "Campaign date"})
    # A new activity, and the open activities as an .ics file for other calendar programs.
    b1, b2, _ = st.columns([1.2, 1.4, 4])
    if b1.button("New activity", type="primary", width="stretch", icon=":material/add:"):
        activity_dialog()
    b2.download_button("Export (.ics)", ics([a for a in items if not a["done"]]), file_name="solarfinder_calendar.ics", mime="text/calendar", width="stretch", icon=":material/download:", help="**File:** open appointments and tasks, for Outlook, Apple or Google Calendar.")
    # Open activities without a date, listed below the calendar.
    loose = [a for a in items if not a["date"] and not a["done"]]
    if loose:
        with st.container(border=True):
            section("Without a date")
            handle_activity(rows("cal_loose", [activity_row(a) for a in loose], dense=True))


# ----------------------------------------------------------------------------------------------------- Marketing · Areas
# Areas: municipalities, and the districts of the cities of Zurich and Winterthur. This section ranks them for campaigns. Whole areas
# use the app's area estimate (the canton's expected number shared out by the model's probabilities); chosen buildings use the class adoption rates.
# Both ways are kept on purpose, each where it was tested (decision E-046).
# Since version 5.0.0 the page offers two orders, "Per 100 buildings" (where the share of likely buyers is highest: letters, flyers)
# and "Expected installations" (where most future customers live: events, door to door), and no size filter (decision E-058, D-8).
# Areas under the minimum size of the data file (300 buildings without PV) get no forecast; they stay in the list, at its end and
# grey on the map, because a forecast for so few buildings would be too uncertain.
def area_table() -> pd.DataFrame:
    """One row per area of the chosen territory, with the app's area estimate ("Area forecast", tested for whole areas in notebook
    04): the canton's expected number is shared out by the sum of the model's building probabilities, so the areas add up to the
    canton. Columns: buildings (without PV), expected, strong, recent, with_pv, per_100, share_pv and small (True: under the data
    file's minimum size, so no forecast is shown).
    The table always covers the current territory (CTX.pool)."""
    c = CTX
    # pool: buildings without PV of the territory; with_pv: those with PV, for the PV share. Both follow the switch for heritage-protected
    # buildings (counted()), so the share compares like with like.
    pool, with_pv = c.pool, counted(c.territory[c.territory["stage"] == "has_pv"])
    # Per area: buildings without PV, the sum of their class adoption rates (replaced just below), strong leads, buildings with the heat pump signal.
    t = pool.groupby("area").agg(buildings=("egid", "size"), expected=("rate", "sum"), strong=("strong", "sum"), recent=("hp_recent", "sum"))
    # The app's area estimate: the area's share of the canton's summed model probabilities (p_expected) times the canton's expected number from the
    # class adoption rates, with the same setting for new builds. e.g. an area with 2 % of the probabilities gets 2 % of the canton's number.
    # canton: buildings without PV of the whole canton (new builds as the switch of the whole app says); weight: the sum of their probabilities.
    canton = no_pv(c.df)
    # The canton's sums, not the territory's: each area gets its share of the whole canton's number, so the areas of any
    # territory add up to that territory's share of it. canton and pool follow the same two switches, so both sides count the
    # same buildings.
    weight = float(canton["p_expected"].astype("float64").sum())
    # Without probabilities (weight 0) the sum of adoption rates from above stays.
    t["expected"] = pool.groupby("area")["p_expected"].sum().astype("float64").reindex(t.index) / weight * float(canton["rate"].sum()) if weight > 0 else t["expected"]
    # share_pv: buildings with PV as a share of all residential buildings of the area.
    # reindex(t.index) lines the counts up with the rows of t; an area without any building with PV gets 0 instead of NaN (empty).
    t["with_pv"] = with_pv.groupby("area").size().reindex(t.index).fillna(0)
    # per_100: expected per 100 buildings without PV; share_pv in percent of all residential buildings of the area.
    t["per_100"], t["share_pv"] = 100 * t["expected"] / t["buildings"], 100 * t["with_pv"] / (t["with_pv"] + t["buildings"])
    # Areas under the minimum size of the data file (metadata area_ranges, now 300 buildings without PV) get no forecast of their own.
    t["small"] = t["buildings"] < c.meta["area_ranges"]["too_small_below"]
    return t


# Ready-made audiences compared in the area profile ("Whom to address here"); each spec uses the keys of saved audiences.
AUDIENCE_IDEAS = [("Heat pump added recently", {"recent_heating": True}), ("1 dwelling, built 1981–2000", {"types": ["1 dwelling"], "built": ["1981–2000"]}), ("1 dwelling, built since 2001", {"types": ["1 dwelling"], "built": ["Since 2001"]}),
                  ("Heat pump", {"heating": ["Heat pump"]}), ("Heating oil, 1–2 dwellings", {"types": ["1 dwelling", "2 dwellings"], "heating": ["Heating oil"]}), ("3+ dwellings, potential from 30 kWp", {"types": ["3+ dwellings"], "roof_min": 30}),
                  ("No PV nearby yet", {"new_ground": True})]


def best_audiences(part: pd.DataFrame, limit: int = 4) -> list[tuple]:
    """The ready-made audiences (AUDIENCE_IDEAS) with the highest expected rate in this selection, at most `limit`, as (name,
    buildings, expected per 100, ratio to the selection's average rate)."""
    # base: the average adoption rate of the selection.
    base, out = (float(part["rate"].mean()) if len(part) else 0.0), []
    for name, spec in AUDIENCE_IDEAS:
        a = audience_filter(part, spec)
        # Only audiences with at least 15 buildings here (a limit of our own, so that a suggestion is not a handful of buildings): size,
        # rate per 100 and the ratio to the selection's average rate.
        if len(a) >= 15:
            out.append((name, len(a), 100 * float(a["rate"].mean()), float(a["rate"].mean()) / base if base > 0 else 0.0))
    # Highest rate first.
    # x[2] is the rate per 100; the minus sign sorts the highest first.
    return sorted(out, key=lambda x: -x[2])[:limit]


def opportunity_matrix(t: pd.DataFrame, chosen: str) -> None:
    """Every area by how much PV it already has and how many installations the model expects: four fields, split at the medians."""
    c = CTX
    # One row per area; `chosen` marks the area of the profile.
    data = t.reset_index()[["area", "buildings", "share_pv", "per_100"]].assign(chosen=lambda d: d["area"] == chosen)
    # Axes: PV share and expected per 100; zero=False lets them start near the data instead of at 0.
    x = alt.X("share_pv:Q", title="Already with PV (% of residential buildings)", scale=alt.Scale(zero=False))
    y = alt.Y("per_100:Q", title="Area forecast per 100 buildings", scale=alt.Scale(zero=False))
    # Circles: x = PV share, y = expected per 100, size = buildings without PV; the chosen area yellow and drawn last, on top.
    points = alt.Chart(data).mark_circle(opacity=0.85, stroke=TOKENS[c.theme]["card"], strokeWidth=1).encode(
        x=x, y=y, size=alt.Size("buildings:Q", legend=None, scale=alt.Scale(range=[30, 600])), color=alt.condition("datum.chosen", alt.value(SUN), alt.value(ACCENT[c.theme])), order=alt.Order("chosen:Q"),
        tooltip=["area:N", alt.Tooltip("share_pv:Q", format=".1f", title="Already with PV (%)"), alt.Tooltip("per_100:Q", format=".1f", title="Expected per 100"), alt.Tooltip("buildings:Q", format=",.0f", title="Buildings without PV")])
    # Dashed lines at the medians split the chart into four fields, named in the corners.
    # The medians are those of the areas shown (the areas with a forecast), so each dashed line splits them into two halves.
    rules = alt.Chart(pd.DataFrame({"x": [float(data["share_pv"].median())]})).mark_rule(color=GREY, strokeDash=[4, 3]).encode(x="x:Q") + alt.Chart(pd.DataFrame({"y": [float(data["per_100"].median())]})).mark_rule(color=GREY, strokeDash=[4, 3]).encode(y="y:Q")
    # The corners for the four labels: lowest and highest PV share, highest and lowest rate.
    lo, hi, bottom, top = float(data["share_pv"].min()), float(data["share_pv"].max()), float(data["per_100"].min()), float(data["per_100"].max())
    # Labels on the left are aligned left, those on the right aligned right.
    names = alt.Chart(pd.DataFrame({"x": [lo, lo], "y": [top, bottom], "label": ["Untapped: little PV, high expectation", "Slow: little PV, low expectation"]})).mark_text(align="left", fontSize=11, opacity=0.8, dy=-2).encode(x="x:Q", y="y:Q", text="label:N") + \
        alt.Chart(pd.DataFrame({"x": [hi, hi], "y": [top, bottom], "label": ["Proven: much PV, high expectation", "Much PV, low expectation"]})).mark_text(align="right", fontSize=11, opacity=0.8, dy=-2).encode(x="x:Q", y="y:Q", text="label:N")
    chart(rules + points + names, 440)
    # The PV share of an area is itself an input of the model, so most areas lie near a diagonal; the labels only describe the fields
    # and draw no conclusion.
    st.html("<div class='sf-note'>Circle size: buildings without PV · yellow: chosen area · dashed: medians · the PV share is itself a model input, "
            "so the two axes go together</div>")


def page_areas() -> None:
    """Page "Areas": the areas of the territory ranked for campaigns, as a map or an opportunity matrix, with the profile of one area,
    a ranked list and an export."""
    c = CTX
    # The page in steps: the area table (area_table()), ordered by the chosen measure with the small areas last; the key figures;
    # the map (coloured by rank groups) or the opportunity matrix; the profile of the chosen area on the right; the ranked list.
    head("Areas", about="<p><b>Area:</b> a municipality, in Zurich and Winterthur a city district.</p>")
    # `full`: all areas of the territory (decision E-058, D-8: no size filter any more, areas under 300 buildings stay grey at the end);
    # `t`: the same areas in the chosen order.
    full = area_table()
    if len(full) == 0:
        st.warning("No building without PV in your territory.")
        return
    f1, f2, _ = st.columns([2.4, 0.8, 3], vertical_alignment="bottom")
    # The two switches of the whole app (new builds, heritage-protected buildings); the area table already follows them (area_table()).
    switches_popover(f2)
    # Two orders (decision E-058, D-8): rate and volume. "Strong leads" is no longer an order: across the 175 areas with a forecast
    # (canton, data version 10, 4.12.2026) it ranked much like the volume (Spearman 0.76), while rate and volume shared no area in their
    # top 10. A value saved by App 4 or by an earlier build of version 5 ("Expected per 100 buildings", "Strong leads") falls back to the rate.
    measures = {"Per 100 buildings": "per_100", "Expected installations": "expected"}
    if st.session_state.setdefault("_sticky", {}).get("a_measure") not in measures:
        st.session_state["_sticky"]["a_measure"] = "Per 100 buildings"
        st.session_state.pop("a_measure", None)
    measure = f1.segmented_control("Rank by", list(measures), key=sticky("a_measure", "Per 100 buildings"), required=True, help=RANK_HELP.format(small=fmt_int(c.meta["area_ranges"]["too_small_below"])))
    # The column to rank by. Both come from the area forecast, so areas under 300 buildings (no forecast, too uncertain) come last,
    # by size, and grey on the map: ranking them by a number they do not get would rank them after all.
    column = measures[measure]
    t = pd.concat([full[~full["small"]].sort_values(column, ascending=False), full[full["small"]].sort_values("buildings", ascending=False)])
    # Areas with a forecast.
    big = t[~t["small"]]
    # Expected number of the areas: none if no area gets a forecast; one area with its own forecast; several areas as a sum, without
    # range since App 5.4.0 (decision E-064). The sum takes every area, the small ones too, so that the canton's total is the
    # canton's expected number, as on every other page (decision E-058). Tenth app test: the (i) box said that small areas get no
    # forecast but not that the total counts them (Winterthur 281, of which 90 from 26 small areas); it now says so (about_area).
    if len(big) == 0:
        e, note_ = "–", f"under {fmt_int(c.meta['area_ranges']['too_small_below'])} buildings per area: no forecast"
    elif len(t) == 1:   # one area: its own forecast, as in its profile
        x = t.iloc[0]
        e, note_ = fmt_count(x["expected"]), EXP_NOTE
    else:
        total = float(t["expected"].sum())
        e, note_ = fmt_count(total), EXP_NOTE
    # Key figures as numbers, the area's name below (D-8): the best rate and the most installations among the areas with a forecast.
    # The (i) box of the forecast says how areas are counted and how many small areas a total still counts (about_area(); decisions
    # E-046, E-058 D-2). fmt_n writes "1 building" for a single one.
    none = "no area large enough for a forecast"
    kpis([("Areas", fmt_int(len(t)), f"{fmt_n(t['buildings'].sum(), 'building')} without PV"), ("Area forecast", e, note_, "model", about_area(int(t["small"].sum()) if len(big) else 0)),
          ("Best per 100 buildings", f"{big['per_100'].max():.1f}", esc(big["per_100"].idxmax()), "model") if len(big) else ("Best per 100 buildings", "–", none, "model"),
          ("Most installations", fmt_count(big["expected"].max()), esc(big["expected"].idxmax()), "model") if len(big) else ("Most installations", "–", none, "model")])
    # The area in the profile: the one clicked last if it is still shown, else the first of the ranking.
    chosen = st.session_state.get("a_area") if st.session_state.get("a_area") in set(t.index) else t.index[0]
    # Map colours: up to five equal groups by rank (quantiles); the first colour of RAMP for the lowest group, the last for the highest,
    # and with fewer than five groups the last steps. Areas without a forecast are grey.
    ranked = big
    groups = min(5, len(ranked))
    # qcut on the ranks (method "first" breaks ties) gives groups 0 to groups − 1 of equal size.
    # qcut needs distinct cut points: on the values themselves, ties could make two cut points equal and stop the page with an
    # error; ranks without ties always give distinct ones.
    step = pd.qcut(ranked[column].rank(method="first"), groups, labels=False) if groups else pd.Series(dtype=float)
    # Colour per area, e.g. with three groups the RAMP steps 2, 3 and 4; areas outside the ranking grey and mostly transparent.
    # `|` joins the two dicts. The fourth number of a colour is its opacity, from 0 (invisible) to 255 (solid).
    colour = {a: rgb(RAMP[c.theme][int(s) + 5 - groups]) + [225] for a, s in zip(ranked.index, step)} | {a: rgb(GREY) + [70] for a in t.index if a not in set(ranked.index)}
    # Area outlines from the data file, with their fill colour and the value for the tooltip.
    features = [{"type": "Feature", "geometry": x["geometry"], "properties": {"name": x["properties"]["name"], "fill": colour[x["properties"]["name"]],
                                                                              "value": "too small for a forecast" if t.at[x["properties"]["name"], "small"] else f"{t.at[x['properties']['name'], column]:.1f}"}}
                for x in c.meta["area_outlines"]["features"] if x["properties"]["name"] in colour]
    # The outline of the chosen area, drawn yellow on top.
    edge = [x for x in features if x["properties"]["name"] == chosen]
    left, right = st.columns([1.15, 1], gap="medium")
    # Left: the map or the opportunity matrix. The map is framed by the territory's buildings, taking every n-th of them so that the
    # number of points stays small.
    with left:
        show = st.segmented_control("Show", ["Map", "Opportunity matrix"], key=sticky("a_show", "Map"), required=True, label_visibility="collapsed")
        if show == "Map":
            # Layers: the coloured areas (clickable) and the yellow edge; framed by every n-th building of the territory.
            # iloc[::n] takes every n-th building, n chosen so that fewer than 10'000 points frame the map (every building of a
            # territory with fewer than 10'000).
            deck([pdk.Layer("GeoJsonLayer", {"type": "FeatureCollection", "features": features}, id="areas", stroked=True, filled=True, get_fill_color="properties.fill", get_line_color=rgb(TOKENS[c.theme]["surface"]), line_width_min_pixels=1, pickable=True),
                  pdk.Layer("GeoJsonLayer", {"type": "FeatureCollection", "features": edge}, id="chosen", stroked=True, filled=False, get_line_color=rgb(SUN), line_width_min_pixels=3, pickable=False)],
                 c.territory.iloc[:: max(1, len(c.territory) // 5000)], "{name}\n{value}", "map_areas", 440, {"area": partial(remember, "a_area")})
            # The legend names the grey areas only if some are shown.
            steps_legend(c.theme, "fewer", f"more · {measure.lower()}" + (f" · grey: under {fmt_int(c.meta['area_ranges']['too_small_below'])} buildings, no forecast" if len(big) < len(t) else ""))
        elif len(big):
            # The matrix shows only areas with a forecast.
            opportunity_matrix(big, chosen)
            if len(big) < len(t):
                st.html(f"<div class='sf-note'>Not shown: {fmt_int(len(t) - len(big))} {'area' if len(t) - len(big) == 1 else 'areas'} under {fmt_int(CTX.meta['area_ranges']['too_small_below'])} buildings, which get no forecast"
                        + (f", among them {esc(chosen)}, the area shown on the right" if chosen not in set(big.index) else "") + ".</div>")
        else:
            st.html(f"<div class='sf-note'>No area in this territory has {fmt_int(c.meta['area_ranges']['too_small_below'])} buildings or more, so none gets a forecast.</div>")
    # Right: the profile of the chosen area: key facts, composition, installations per year, electricity price and voting,
    # audiences, comparison with other areas, and links to its leads and to a new campaign.
    with right, st.container(border=True):
        # x: the chosen area's row of the table; part: its buildings without PV.
        x, part = t.loc[chosen], c.pool[c.pool["area"] == chosen]
        # The territory's figure for "Per 100 buildings": the area estimate per 100 buildings without PV over the areas of the territory
        # that get a forecast; None if none of them gets one. Eighth app test:
        # counted over all areas, a territory of one small municipality showed "territory: 0.5", the estimate the page refuses that area.
        forecast_areas = full[~full["small"]]
        base = 100 * float(forecast_areas["expected"].sum()) / float(forecast_areas["buildings"].sum()) if len(forecast_areas) else None
        # The (i) box of that fact names its basis: the area forecast per 100 buildings without PV (decision E-046).
        # So both numbers of the fact "Per 100 buildings", the area's and the territory's, are area forecasts and compare like
        # with like.
        about_per_100 = "<p><b>Basis:</b> the area forecast per 100 buildings without solar panels.</p>"
        section(str(chosen))
        # Planned residential buildings come from the building register of today; they are not part of the model. How the area forecast
        # is made is in its (i) box (about_area).
        # ar: size classes and the minimum size; planned: planned buildings of the area by state (None if there are none).
        ar, planned = c.meta["area_ranges"], c.meta["planned_by_area"].get(str(chosen))
        # small: no forecast for this area.
        small = bool(x.get("small", False))
        not_model = "<p><b>Planned:</b> residential buildings under construction, approved or projected. The forecast does not count them.</p>"
        # Fact boxes with short titles on one line (decision E-058, D-8): buildings, the area forecast, per 100 against the territory, strong
        # leads, heat pumps added recently, heat pumps, planned buildings. The territory's figure is left out where no area of the
        # territory gets a forecast.
        facts([("Buildings", fmt_int(x["buildings"]), f"without PV · {x['share_pv']:.1f} % have PV"),
               ("Area forecast", "–" if small else fmt_count(x["expected"]), f"too small for a forecast (under {fmt_int(ar['too_small_below'])} buildings)" if small else EXP_NOTE,
                about_area()),
               ("Per 100 buildings", "–" if small else f"{x['per_100']:.1f}", f"{'territory' if c.has_territory else 'canton'}: {base:.1f}" if base is not None else "", about_per_100),
               ("Strong leads", fmt_int(x["strong"]), f"top 5 % of the {'territory' if c.scope == 'territory' else 'canton'}"),
               ("Heat pump added recently", fmt_int(x["recent"]), f"heat pump {c.ref_year - 1} or {c.ref_year}", about_recent())]
              + ([("Heat pumps", f"{100 * c.extras['hp_share_area'][chosen]:.0f} %", "of all residential buildings")] if chosen in c.extras.get("hp_share_area", {}) else [])
              + ([("Planned buildings", fmt_int(sum(planned.values())), f"{fmt_int(planned['under_construction'])} under construction · {fmt_int(planned['approved'])} approved · {fmt_int(planned['projected'])} projected", not_model)] if planned else
                 [("Planned buildings", "0", "none under construction, approved or projected", not_model)]))
        with st.expander("What the area consists of"):
            # The composition of the area against the territory.
            compare_bars(composition(part, c.pool), (str(chosen), "Territory"), c.theme, 330)
        with st.expander("Installations per year"):
            st.caption(f"{installation_years()} · {CTX.complete_year + 1} still being reported")
            bars_with_labels(installations_per_year(c.territory[c.territory["area"] == chosen]), "year", "installations", 180)
        # Median electricity price of the area's buildings and its change; party shares of the area's municipality (for a city district, the city).
        with st.expander("Electricity price and voting here"):
            # Only if the data file has the tariff columns and the area has a tariff.
            if "tariff_change_1y_pct" in part.columns and part["tariff_rp_kwh"].notna().any():
                year_ = c.meta["tariff"]["year"]
                # Medians of the changes against one and three years before.
                one, three = part["tariff_change_1y_pct"].median(), part["tariff_change_3y_pct"].median()

                def change(v) -> str:
                    """A median change in percent with one decimal and its sign, e.g. "+4.2 %" or "−0.5 %"; "±0.0 %" if it rounds to zero;
                    "–" if unknown. One decimal, because whole percent showed −0.5 % and +0.5 % (city of Zurich) both as "±0 %" (eighth
                    app test)."""
                    if not known(v):
                        return "–"
                    # "+.1f" writes the number with one decimal and always with its sign, "+" included.
                    shown = f"{float(v):+.1f}"
                    # A typographic minus sign (−) instead of the hyphen of Python's format.
                    return "±0.0 %" if shown in ("+0.0", "-0.0") else shown.replace("-", "−") + " %"

                facts([(f"Electricity price {year_}", f"{part['tariff_rp_kwh'].median():.1f} Rp/kWh", f"{c.meta['tariff']['category']} tariff without VAT, median"),
                       (f"Against {year_ - 1}", change(one), ""), (f"Against {year_ - 3}", change(three), "")])
            election = c.meta.get("election")
            # Party shares of the area's municipality (the municipality of its first building).
            place = str(part["municipality"].iloc[0]) if len(part) else ""
            if election and place in election["by_municipality"]:
                shares = pd.DataFrame({"party": election["parties"], "percent": election["by_municipality"][place]})
                hbars(shares, "party", "percent", c.theme, fmt=".1f", height=170)
                # Party shares describe the municipality; the note keeps them from being read as a fact about an owner.
                st.html(f"<div class='sf-note'>National Council {election['year']}, {esc(place)} (FSO). About the municipality, not about owners.</div>")
        # Which ready-made audiences have the highest expected rate in this area.
        with st.expander("Whom to address here"):
            found = best_audiences(part)
            # One row per audience: name, buildings, expected per 100, ratio to the area. The ratio divides by the average adoption rate of
            # the area's buildings (best_audiences), not by the area forecast of the fact "Per 100 buildings" above, so its header names
            # its base (eighth app test: 3.5 against 3.7 per 100 read "1.0×"). That average is what a random pick of the area's buildings
            # brings, so the column uses the one name of that comparison (decision E-058, D-4; tenth app test, T10-08).
            st.html("<table class='sf-table'><tr><th>Audience</th><th>Buildings</th><th>Expected per 100</th><th>Against a random pick in the area</th></tr>" + "".join(f"<tr><td>{n_}</td><td>{fmt_int(k_)}</td><td>{r_:.1f}</td><td>{f_:.1f}×</td></tr>" for n_, k_, r_, f_ in found) + "</table>"
                    if found else "<div class='sf-note'>Too few buildings for a comparison.</div>")
        # Compare with up to two other areas, side by side.
        others = st.multiselect("Compare with", [a_ for a_ in t.index if a_ != chosen], max_selections=2, key="a_cmp", placeholder="Compare with up to two areas", label_visibility="collapsed")
        if others:
            cols_ = [chosen] + others
            # The lines of the comparison table: a label and a function that formats the value of one area row.
            lines = [("Buildings without PV", lambda r: fmt_int(r["buildings"])), ("Already with PV", lambda r: f"{r['share_pv']:.1f} %"), ("Area forecast", lambda r: "too small" if r.get("small", False) else fmt_count(r["expected"])), ("Expected per 100", lambda r: "too small" if r.get("small", False) else f"{r['per_100']:.1f}"),
                     ("Strong leads", lambda r: fmt_int(r["strong"])), ("Heat pump added recently", lambda r: fmt_int(r["recent"]))]
            # A table with one column per area.
            # The header row holds one cell per area; then one row per line: its label and f_(row) for each area.
            st.html("<table class='sf-table'><tr><th></th>" + "".join(f"<th>{esc(a_)}</th>" for a_ in cols_) + "</tr>" + "".join("<tr><td>" + name_ + "</td>" + "".join(f"<td>{f_(t.loc[a_])}</td>" for a_ in cols_) + "</tr>" for name_, f_ in lines) + "</table>")
        # Open the lead list on this area (filter "Area" under More), or start a new campaign aimed at it.
        b1, b2 = st.columns(2)
        if b1.button("Leads in this area", width="stretch", icon=":material/format_list_bulleted:"):
            preset(l_area=str(chosen), l_page=1)
            go("leads")
        if b2.button("Plan a campaign here", width="stretch", icon=":material/campaign:"):
            go("campaigns", k_new={"target": "Areas", "areas": [str(chosen)], "name": f"Campaign {chosen}"})
    # The ranked list of areas, 12 per page; bars relative to the highest value; areas without a forecast show "no forecast".
    per, top = 12, float(big[column].max()) if len(big) else 1.0
    pages = max(1, math.ceil(len(t) / per))
    # The page of the list: the control's value while it exists, else the page kept from the last visit (the sticky store survives page
    # switches), at most the last page. It reaches the control as its default and is never written into st.session_state["a_page"]:
    # st.pagination always has a default, and Streamlit logs a warning for a widget whose value is also set through the Session State
    # API (eighth app test). Where the control holds a page beyond the last one (fewer areas than before), st.pagination itself falls
    # back to this default, so the list and the control still show the same page.
    store = st.session_state.setdefault("_sticky", {})
    page = min(int(st.session_state.get("a_page") or store.get("a_page", 1)), pages)
    store["a_page"] = page
    part = t.iloc[(page - 1) * per: page * per]
    # One row per area: rank, name, size and PV share; a bar of the ranking measure (or "no forecast"); the expected number with
    # the forecast on the right, without range since App 5.4.0 (decision E-064; independent test of App 5.4.0, U1). fmt_n writes "1
    # building" and "1 strong lead" for a single one.
    # getattr(x, column) reads from the row the column whose name the variable `column` holds (the measure chosen to rank by).
    r = rows("a_rows", [{"id": a, "n": (page - 1) * per + i + 1, "title": a, "sub": f"{fmt_n(x.buildings, 'building')} without PV · {x.share_pv:.0f} % already have PV · {fmt_n(x.strong, 'strong lead')}",
                         "bar": [0.0, "no forecast"] if x.small else [float(getattr(x, column)) / max(top, 0.01), f"{getattr(x, column):.1f} per 100" if column == "per_100" else fmt_count(float(getattr(x, column)))],
                         "right": "too small for a forecast" if x.small else f"{fmt_count(x.expected)} forecast"} for i, (a, x) in enumerate(zip(part.index, part.itertuples()))], selected=chosen, dense=True)
    # A click chooses the area of the profile.
    if r.pick is not None and r.pick != chosen:
        st.session_state["a_area"] = r.pick
        st.rerun()
    # Under the list: page numbers on the left, the export on the right.
    p1, p2 = st.columns([3, 1], vertical_alignment="center")
    with p1:
        if pages > 1:
            st.pagination(pages, default=page, key="a_page")
    # CSV export of the areas shown; expected numbers stay empty for areas without a forecast. No range since App 5.4.0 (decision E-064).
    # where(~t["small"]) keeps a value where the condition is True and leaves it empty (NaN) for small areas.
    table = pd.DataFrame({"area": t.index, "buildings_without_pv": t["buildings"].to_numpy(), "expected": t["expected"].round(1).where(~t["small"]).to_numpy(),
                          "per_100": t["per_100"].round(2).where(~t["small"]).to_numpy(), "already_with_pv_percent": t["share_pv"].round(1).to_numpy(), "strong_leads": t["strong"].astype(int).to_numpy()})
    p2.download_button("Export areas (CSV)", table.pipe(csv_bytes), file_name="solarfinder_areas.csv", mime="text/csv", width="stretch", icon=":material/download:")
    # How areas are counted is in the (i) box of "Area forecast" (about_area); how well the area estimate does against
    # other area models is in notebook 04, not in the app (decision E-050).


# ----------------------------------------------------------------------------------------------------- Marketing · Audiences
# Audiences: target groups built from building attributes, with their expected first installations and the lift against a random
# pick of the territory. Saved audiences can be loaded again or used as the target of a campaign. Since version 5.0.0 the page is
# built like Campaigns (decision E-058, D-9): the list on the left, the open audience on the right. A saved audience stores spec
# keys (types, built, heating, strength, roof_min, new_ground, recent_heating); the filters on the page are widgets with the keys
# of AUDIENCE_KEYS. An audience never stores buildings: it is applied to the pool of the current territory each time.
def audience_filter(pool: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """The buildings of `pool` that match an audience spec (keys types, built, heating, strength, roof_min, new_ground, recent_heating).
    It uses the lead filters; heritage-protected buildings follow the pool (counted())."""
    # The audience spec mapped onto the lead filters; the construction periods are filtered below, because an audience may name
    # several.
    out = lead_filters(pool, {"l_strength": spec.get("strength", "All"), "l_type": spec.get("types", []), "l_built": "Any", "l_heat": spec.get("heating", []), "l_roof": spec.get("roof_min", 0),
                              "l_new": spec.get("new_ground", False), "l_recent": spec.get("recent_heating", False)})
    return out[out["built_band"].isin(spec["built"])] if spec.get("built") else out


def suggested_audiences(pool: pd.DataFrame, limit: int = 5) -> list[dict]:
    """Combinations of building type, period and heating with the highest expected rate, large enough to be worth a campaign. `pool`
    is CTX.pool, so a suggestion counts the same buildings as the audience it loads (ninth app test: a suggestion of 52 buildings
    loaded as 13)."""
    # Only the three main types, known periods and the first six heating groups; groups of at least 50 buildings or 0.3 % of the pool,
    # whichever is more. The spec uses the widget keys, so that preset() can put it into the filters.
    ok = pool[pool["built_band"].isin(BUILT[1:]) & pool["building_type"].isin(TYPES[:3]) & pool["heating_group"].isin(CTX.meta["heating_groups"][:6])]
    # Per combination: number of buildings and average adoption rate.
    g = ok.groupby(["building_type", "built_band", "heating_group"], observed=True).agg(n=("egid", "size"), rate=("rate", "mean"))
    # int(0.003 * len(pool)) is 0.3 % of the pool, rounded down; max() takes the larger of the two minimums. Then the highest
    # average rate first, and the first `limit` of them.
    g = g[g["n"] >= max(50, int(0.003 * len(pool)))].sort_values("rate", ascending=False).head(limit)
    # Each suggestion: a name, its filters by widget key, its size and its rate.
    # The index of g holds the three grouping values of each row; (bt, bb, hg) unpacks them: type, period and heating.
    return [{"name": f"{bt}, {bb.lower()}, {hg.lower()}", "spec": {"s_type": [bt], "s_built": [bb], "s_heat": [hg], "s_strength": "All", "s_roof": 0, "s_new": False, "s_recent": False}, "n": int(r.n), "rate": float(r.rate)}
            for (bt, bb, hg), r in zip(g.index, g.itertuples())]


# Spec key -> widget key: saved audiences store spec keys, the filters on the right are widgets. AUDIENCE_START: the widgets of a new
# audience (no filter, so it holds every building without PV of the territory).
AUDIENCE_KEYS = {"types": "s_type", "built": "s_built", "heating": "s_heat", "strength": "s_strength", "roof_min": "s_roof", "new_ground": "s_new", "recent_heating": "s_recent"}
AUDIENCE_START = {"s_type": [], "s_built": [], "s_heat": [], "s_strength": "All", "s_roof": 0, "s_new": False, "s_recent": False}


def audience_widgets(spec: dict) -> dict:
    """A saved audience as widget values: every filter, those the spec leaves out at their start value (a spec may lack keys added
    later, and the demo audience carries a key "demo")."""
    return {**AUDIENCE_START, **{AUDIENCE_KEYS[k]: v for k, v in spec.items() if k in AUDIENCE_KEYS}}


def open_audience(name: str | None, widgets: dict, label: str) -> None:
    """Opens an audience on the right at the next run: `name` of a saved audience (None for a new one or a suggestion), its filters as
    widget values and the text of the field "Name". The values wait in s_pending, because the widgets of this run may already exist and
    Streamlit refuses a new value for a widget it has drawn."""
    st.session_state["s_pending"] = {"open": name, "widgets": {**AUDIENCE_START, **widgets}, "label": label}
    st.rerun()


def page_audiences() -> None:
    """Page "Audiences", built like Campaigns (decision E-058, D-9): on the left "New audience", the saved audiences and suggestions; on
    the right the open audience with its name, filters, key figures, what it consists of, where it lives, and the buttons Save, Plan a
    campaign, Export and Delete."""
    c, w = CTX, ws()
    pool, own = c.pool, w["audiences"]
    head("Audiences", about="<p><b>Audience:</b> a saved group of buildings without solar panels, the target of one or more campaigns.</p>")
    # An audience chosen in the last run (open_audience): its filters go into the sticky store before any widget is drawn.
    pending = st.session_state.pop("s_pending", None)
    if pending:
        preset(**pending["widgets"], s_name=pending["label"])
        st.session_state["s_open"] = pending["open"]
    # The open saved audience, None for a new audience or a suggestion (also when the open one was deleted elsewhere).
    opened = st.session_state.get("s_open") if st.session_state.get("s_open") in own else None
    # Each saved audience and each suggestion applied to this territory; the bars of both lists share one scale, the highest rate shown.
    parts, ideas = {n: audience_filter(pool, s) for n, s in own.items()}, suggested_audiences(pool)
    # 0.01 keeps the scale above 0 when both lists are empty, so that no bar divides by 0.
    top = max([100 * float(p["rate"].mean()) for p in parts.values() if len(p)] + [100 * x["rate"] for x in ideas] + [0.01])
    left, right = st.columns([1, 2.3], gap="medium")
    with left:
        # "New audience": no filter and no name.
        if st.button("New audience", type="primary", width="stretch", icon=":material/add:"):
            open_audience(None, {}, "")
        # The saved audiences; a click opens one. Each row: name, size and expected per 100 as a bar (fmt_n writes "1 building").
        section("Your audiences", "in this territory")
        r = rows("s_rows", [{"id": n, "title": n, "sub": fmt_n(len(p), "building"), "bar": [100 * float(p["rate"].mean()) / top if len(p) else 0.0, f"{100 * float(p['rate'].mean()):.1f} per 100" if len(p) else "none here"]}
                            for n, p in parts.items()], selected=opened, empty="No saved audience yet.", dense=True, keep_bar=True)
        if r.pick is not None and r.pick != opened and r.pick in own:
            open_audience(r.pick, audience_widgets(own[r.pick]), r.pick)
        # Suggestions: combinations of type, period and heating with the highest rate here; a click opens one as a new audience with its
        # name. The row id is the position in the list; int() makes sure it is a whole number when it comes back from the
        # JavaScript.
        section("Suggestions", "highest rate here")
        # The filters as they stand: a widget's value if the user just changed it, else the value kept by sticky() (the right side draws
        # the widgets only after this list).
        current = {k: st.session_state.get(k, st.session_state.get("_sticky", {}).get(k, v)) for k, v in AUDIENCE_START.items()}
        # The suggestion whose filters equal the current ones is marked; None if none does or a saved audience is open.
        shown = next((i for i, x in enumerate(ideas) if opened is None and x["spec"] == current), None)
        r2 = rows("s_ideas", [{"id": i, "title": x["name"], "sub": fmt_n(x["n"], "building"), "bar": [100 * x["rate"] / top, f"{100 * x['rate']:.1f} per 100"]} for i, x in enumerate(ideas)],
                  selected=shown, empty="Too few buildings for a suggestion.", dense=True, keep_bar=True)
        if r2.pick is not None and int(r2.pick) < len(ideas) and int(r2.pick) != shown:
            idea = ideas[int(r2.pick)]
            open_audience(None, idea["spec"], idea["name"][:1].upper() + idea["name"][1:])
    with right:
        with st.container(border=True):
            # First row: the name, whether it is saved, and the two switches of the whole app (the pool already follows them).
            n1, n2, n3 = st.columns([2.6, 1, 0.8], vertical_alignment="bottom")
            name = n1.text_input("Name", key=sticky("s_name", ""), max_chars=MAX_TEXT, placeholder="Oil-heated houses 1946–1980").strip()
            switches_popover(n3)
            # Filters, named as on Leads and with the same help texts (D-8): the attributes, then lead strength and roof potential, then the
            # two signals. Three multiselects per row at most: in this column four left about 120 px each, and a chosen "Since 2001"
            # showed as "S…" (1440 px, sidebar open). "Lead strength" keeps the 368 px of its five options (eighth app test).
            f1, f2, f3 = st.columns(3)
            f1.multiselect("Building type", TYPES, key=sticky("s_type", []), placeholder="All")
            f2.multiselect("Built", BUILT[1:], key=sticky("s_built", []), placeholder="Any")
            f3.multiselect("Heating (register)", c.meta["heating_groups"], key=sticky("s_heat", []), placeholder="All")
            f4, f5 = st.columns([1.7, 1], vertical_alignment="bottom")
            f4.segmented_control("Lead strength", list(STRENGTHS), key=sticky("s_strength", "All"), required=True, help=class_help("**Filter:** “Top 10%” includes Top 1% and Top 5%.\n\n"))
            f5.number_input("Roof potential at least (kWp)", min_value=0, max_value=500, step=5, key=sticky("s_roof", 0))
            f6, f7 = st.columns(2)
            f6.toggle("Heat pump added recently", key=sticky("s_recent", False), help=recent_help())
            f7.toggle("No PV nearby yet", key=sticky("s_new", False), help=NEW_GROUND_HELP)
            # The audience as the filters define it. changed: a saved audience differs from its filters or name; a new one has filters
            # or a name worth keeping.
            # spec: the filters under the keys a saved audience uses; widgets: the same values under the widget keys.
            spec = {k: st.session_state[v] for k, v in AUDIENCE_KEYS.items()}
            widgets = {v: st.session_state[v] for v in AUDIENCE_KEYS.values()}
            changed = (widgets != audience_widgets(own[opened]) or name != opened) if opened else bool(name)
            n2.html(pill("Unsaved changes", SIG["warn"]) if opened and changed else pill("Saved", SIG["good"]) if opened else pill("Not saved yet", SIG["off"]))
        part = audience_filter(pool, spec)
        if len(part):
            e, note_ = exp_text(part)   # note_: the note EXP_NOTE (exp_text())
            # Key figures: size, expected first installations (class adoption rates), the lift against a random pick of as many buildings
            # (kpi_random, as on Leads and Campaigns) and the roof potential.
            # The share of the territory's buildings without PV; under 0.1 % it says so instead of "0.0 %".
            share = 100 * len(part) / len(pool)
            kpis([("Buildings", fmt_int(len(part)), ("under 0.1 %" if share < 0.05 else f"{share:.1f} %") + " of buildings without PV"), ("Expected first installations", e, note_, "model", about_expected()),
                  kpi_random(float(part["rate"].sum()), len(part)), ("Roof potential", fmt_mwp(part["roof_potential_kwp"].sum()), "", "", about_roof())])
            with st.expander("What the audience consists of"):
                compare_bars(composition(part, pool), ("Audience", "Territory"), c.theme, 350)
            with st.expander("Where it lives"):
                hbars(part.groupby("area").size().sort_values(ascending=False).head(8).rename("buildings").rename_axis("area").reset_index(), "area", "buildings", c.theme, height=250)
        else:
            st.warning("No building in your territory matches this audience.")
        # Buttons. Save keeps the filters under the name (a renamed audience keeps its campaigns); a name of another saved audience is
        # refused, so that nothing is overwritten unnoticed.
        taken = bool(name) and name in own and name != opened
        b1, b2, b3, b4 = st.columns(4)
        if b1.button("Save", type="primary", width="stretch", icon=":material/save:", disabled=not name or taken or not changed,
                     help="**Name taken:** another saved audience has this name." if taken else ("**No name:** give the audience a name first." if not name else None)):
            if opened and name != opened:
                own.pop(opened)
                for k in w["campaigns"].values():
                    if k.get("audience") == opened:
                        k["audience"] = name
            own[name] = dict(spec)
            save()
            st.session_state["s_open"] = name
            st.rerun()
        # A campaign aims at a saved audience, so the button waits until the audience is saved without changes.
        if b2.button("Plan a campaign", width="stretch", icon=":material/campaign:", disabled=not opened or changed,
                     help="**Save first:** a campaign aims at the saved audience." if not opened or changed else None):
            go("campaigns", k_new={"target": "Audience", "audience": opened, "name": f"Campaign {opened}"})
        b3.download_button("Export", pd.DataFrame({"egid": part["egid"].to_numpy(), "building": part["label"].to_numpy(), "municipality": part["municipality"].to_numpy(), "class": part["cls"].to_numpy()}).pipe(csv_bytes),
                           file_name="solarfinder_audience.csv", mime="text/csv", icon=":material/download:", width="stretch", disabled=not len(part))
        # Delete: only a saved audience. Campaigns that aim at it keep their recipients once launched; a draft asks for another audience.
        # Confirmed in a popover, as for campaigns (independent app test of 4.12.2026, A-23: it went without asking).
        with b4.popover("Delete", icon=":material/delete:", width="stretch", disabled=not opened):
            waiting = sum(k_.get("audience") == opened and not k_.get("launched") for k_ in w["campaigns"].values())
            if waiting:
                st.markdown(f"{fmt_n(waiting, 'campaign')} not yet launched {'aims' if waiting == 1 else 'aim'} at it and will need another audience.")
            if st.button("Delete this audience", type="primary", disabled=not opened, help="**Launched campaigns:** keep their recipients."):
                own.pop(opened)
                save()
                open_audience(None, {}, "")


# ----------------------------------------------------------------------------------------------------- Marketing · Campaigns
# Campaigns: plan what a budget buys (the best-ranked buildings first), launch to freeze the recipients, then follow what became of
# them in the pipeline.
#
# The life of a campaign (workspace part "campaigns", keyed by an id of "k" and eight hex digits, see new_id()):
#   Not launched      Target (whole territory, areas or a saved audience), channel, budget and cost per contact can change; the
#                     target's size shows as "Potential contacts". The plan (scenario()) takes the best-ranked buildings of the target until the
#                     budget is spent (campaign_pool() puts set-back buildings last). Buildings added by hand from the lead list
#                     ("manual") come on top of the budget.
#   Launch            Freezes "recipients" (the budget's buildings and those added by hand) and stores the expected number of that
#                     moment ("expected"). Buildings already in the pipeline are not drawn, nor those another running or planned campaign was
#                     sent to (campaign_pool()). The status becomes
#                     Running if the start date has come (or none is set), else Planned. Budget, cost and target are then locked;
#                     the dates can still change. Until App 5.2 a launch held back a random share as control group (removed by
#                     the owner's decision E-063); older workspaces keep their "control_group" as a field the app no longer reads.
#   Running, Done     The results are read from the pipeline, not typed in: only deals opened since the campaign started count;
#                     a recipient counts as reached once such a deal has moved beyond New, as won once it reached Won
#                     (campaign_since(), stage_from()). "Reopen planning" drops the recipients and sets the campaign back to Draft.
# A campaign stores building numbers only; labels, areas and stages are looked up in the data file and the workspace on every run.
def scenario(pool: pd.DataFrame, budget: float, cost: float) -> dict | None:
    """What a budget buys: the first buildings of `pool` in its order, i.e. the best-ranked first, or for a channel that cannot be aimed at
    buildings the random order the campaign page gives the target. Counted in Rappen, so that 5 francs at 10 Rappen are 50 contacts
    (in francs, 5 // 0.1 gives 49 in floating point, because 0.1 has no exact binary form). Returns None if the budget buys no
    contact, else a dict:
    top (the buildings bought), reach (their number), pool (the target's size), expected (expected(): the potential customers
    reached), random (what as many random buildings expect) and spent (reach × cost, which is less than the budget when the target
    is smaller)."""
    # e.g. CHF 20'000 at CHF 8.00 per contact -> 2'500 contacts.
    rp = rappen(cost)
    # In Rappen: the budget × 100 divided by the cost in Rappen (`//` divides and drops the remainder); at most as many as the
    # pool holds.
    reach = int(min(len(pool), int(round(budget * 100)) // rp))
    if reach == 0:
        return None
    # The first `reach` buildings of the pool and their expected number.
    top = pool.head(reach)
    e = expected(top)
    # random: what a random pick of as many buildings without PV in the territory would expect (contacts × random_rate(); decision
    # E-058, D-4), the same comparison as on Leads and Audiences, whatever the target.
    # spent counts in the same whole Rappen as the contacts, so that cost and number of contacts always agree.
    return {"top": top, "reach": reach, "pool": len(pool), "expected": e, "random": reach * random_rate(), "spent": reach * rp / 100}


def launch(k: dict, sent: list[int]) -> None:
    """Launch: freezes the recipients `sent`, the expected number of that moment, the date and the status (Running if the start date has
    come or none is set, else Planned), saves and draws again."""
    # expected: the sum of the recipients' adoption rates at this moment, kept with the campaign. ISO dates compare as text, so
    # `start <= today()` means the start date has come.
    k.update(recipients=sent, expected=float(CTX.df.loc[sent, "rate"].sum()), launched=today(), status="Running" if not k.get("start") or k["start"] <= today() else "Planned")
    save()
    st.rerun()


def launch_by_hand(k: dict) -> None:
    """Where the budget buys no contact or the target is empty, a campaign can still go to the buildings added by hand from the lead list."""
    hand = [int(x) for x in k.get("manual", []) if x in CTX.df.index]
    if hand and st.button(f"Launch to the {fmt_n(len(hand), 'building')} added by hand", type="primary", icon=":material/rocket_launch:", key=f"k_launch_hand_{k.get('id', '')}"):
        launch(k, hand)


def campaign_pool(k: dict, with_deals: bool = False, with_campaigns: bool = False) -> tuple[pd.DataFrame | None, str]:
    """The buildings a campaign can address, best-ranked first, and what is missing if there are none. They come from the pool, so
    heritage-protected buildings are among them only if the user includes them (decision E-058, D-1). Buildings whose parcel or
    building complex already has PV come last, as in the lead list (they installed less often or hardly ever).

    Buildings that already have a deal in the pipeline are left out (independent review of 4.12.2026, R-05): sales is in contact with
    them, so they could not count as something the campaign brought in. The user can still add
    them by hand. `with_deals=True` keeps them, to count how many the target lost.

    Buildings that another launched campaign has sent to and that is not done yet are left out too: otherwise a deal on such a building
    would count as a success of both campaigns, and a second campaign with the same target would draw the same buildings again.
    `with_campaigns=True` keeps them, to count how many the target lost."""
    # The steps: set-back buildings to the end, buildings with a deal out, the recipients of other launched campaigns out, then
    # the target (areas, audience or everything). Each removal can be skipped, so that the page can count what each one removed.
    # A stable sort keeps the rank order within both parts.
    pool = CTX.pool.sort_values("set_back", kind="stable")
    if not with_deals and ws()["deals"]:
        # Deals are keyed by the building number as text.
        pool = pool[~pool["egid"].astype(str).isin(ws()["deals"])]
    if not with_campaigns:
        # The recipients of the other campaigns that are launched (Planned or Running), not of this one (k has no id while the demo draws).
        # Two loops in one: for each other campaign that has recipients and is not done, each of its recipients.
        busy = {int(e) for kid_, o in ws()["campaigns"].items() if kid_ != k.get("id") and o.get("recipients") and o.get("status") != "Done" for e in o["recipients"]}
        if busy:
            pool = pool[~pool["egid"].isin(busy)]
    if k["target"] == "Areas":
        # Areas: the pool's buildings in the chosen areas.
        return (pool[pool["area"].isin(k["areas"])], "") if k.get("areas") else (None, "Choose at least one area.")
    if k["target"] == "Audience":
        # Audience: the buildings of the saved audience.
        return (audience_filter(pool, ws()["audiences"][k["audience"]]), "") if k.get("audience") in ws()["audiences"] else (None, "Choose a saved audience (create one under Audiences).")
    # Whole territory: the whole pool.
    return pool, ""


def protected_left_out(k: dict) -> int:
    """How many heritage-protected buildings the campaign's target would hold if the user included them: in the whole territory, the
    chosen areas or the saved audience. 0 while they are included, because then none is left out. The help of "Potential contacts"
    names the number, and an empty target says that all of its buildings are heritage-protected."""
    c = CTX
    if c.include_protected:
        return 0
    # The heritage-protected buildings without PV of the territory, with the same rule for new builds as the pool.
    t = c.territory
    # c.include_new | ~new_build is True for every building while new builds are included, else only for those that are not new.
    out = t[(t["stage"] == "no_pv") & (c.include_new | ~t["new_build"]) & t["listed"]]
    if k["target"] == "Areas":
        out = out[out["area"].isin(k.get("areas", []))]
    elif k["target"] == "Audience":
        spec = ws()["audiences"].get(k.get("audience"))
        # with_ranks(): the audience may filter by lead strength, and ranks() ranks these buildings too.
        out = audience_filter(with_ranks(out), spec) if spec else out.iloc[:0]
    return len(out)


def status_chosen(kid: str) -> None:
    """The user changed the status in the form. The campaign decides what the box shows, because launching and reopening set the status too."""
    k = ws()["campaigns"].get(kid)
    if k:
        k["status"] = st.session_state[f"k_status_{kid}"]
        save()


def channel_changed(kid: str) -> None:
    """A new channel brings its usual cost per contact, as a starting value the user can overwrite."""
    k = ws()["campaigns"].get(kid)
    # Only before launch: the new channel's usual cost goes into the cost field.
    if k and not k.get("recipients"):
        st.session_state[f"k_cost_{kid}"] = CHANNEL_COST[st.session_state[f"k_channel_{kid}"]]


def page_campaigns() -> None:
    """Page "Campaigns": the list of campaigns on the left; on the right the open campaign with its settings, then either the plan
    (before launch) or what became of the recipients (after launch)."""
    c, w = CTX, ws()
    ks = w["campaigns"]
    head("Campaigns")
    # A campaign started from another page (Areas, Audiences) arrives in `k_new` with its target already set.
    fresh = st.session_state.pop("k_new", None)
    left, right = st.columns([1, 2.3], gap="medium")
    with left:
        # A new campaign starts as a draft with a default budget and cost, and opens.
        if st.button("New campaign", type="primary", width="stretch", icon=":material/add:") or fresh is not None:
            kid = new_id("k")
            # `fresh` overrides the defaults (target, areas or audience, name).
            ks[kid] = {"id": kid, "name": "New campaign", "status": "Draft", "channel": "Letter", "budget": 20000, "cost": CHANNEL_COST["Letter"], "start": "", "end": "", "target": "Whole territory", "areas": [], "audience": "", "manual": [], "recipients": [],
                       "expected": 0.0, "launched": "", **(fresh or {})}
            save()
            st.session_state["k_open"] = kid
            st.rerun()
        # The list: drafts first, then planned, running and done (the order of CAMPAIGN_STATES), each by start date.
        order = sorted(ks.values(), key=lambda k: (CAMPAIGN_STATES.index(k["status"]), k.get("start") or "9999"))
        # The open campaign: the one chosen last if it still exists, else the first of the list.
        kid = st.session_state.get("k_open") if st.session_state.get("k_open") in ks else (order[0]["id"] if order else None)
        # The list of campaigns; a click opens another one.
        r = rows("k_rows", [campaign_row(k, compact=True) for k in order], selected=kid, empty="No campaign yet.")
        if r.pick is not None and r.pick != kid:
            st.session_state["k_open"] = r.pick
            st.rerun()
    with right:
        if kid is None:
            st.info("No campaign yet. Create one to see what a budget buys.")
            return
        k = ks[kid]
        # Launched means the recipients are frozen; budget, cost and target are then locked.
        launched = bool(k.get("recipients"))
        with st.container(border=True):
            e1, e2, e3 = st.columns([2.4, 1.2, 1.2])
            # The status box shows the campaign's status on every run; a choice arrives through status_chosen. A launched campaign
            # cannot go back to Draft (only "Reopen planning" does that), so that a draft always means a campaign without recipients
            # (tenth app test); a launched campaign saved as Draft by an older version keeps it as an option.
            # Before launch only Draft and Planned: Running and Done need recipients, which only Launch sets (independent app test of
            # 4.12.2026, A-03: a campaign set to Running without launch counted as running with 0 recipients). A status saved by an
            # older version stays as an option, so that the box can show it.
            states = ([x for x in CAMPAIGN_STATES if x != "Draft" or k["status"] == "Draft"] if launched
                      else [x for x in CAMPAIGN_STATES if x in ("Draft", "Planned") or x == k["status"]])
            st.session_state[f"k_status_{kid}"] = k["status"]
            # Name, status (callback) and channel (callback sets the usual cost).
            # A stored channel that is not in CHANNELS is added as an option, so that the box can show it.
            fields = {"name": e1.text_input("Name", k["name"], key=f"k_name_{kid}", max_chars=MAX_TEXT).strip() or k["name"], "status": e2.selectbox("Status", states, key=f"k_status_{kid}", on_change=status_chosen, args=(kid,)),
                      "channel": e3.selectbox("Channel", CHANNELS + ([k["channel"]] if k["channel"] not in CHANNELS else []), index=(CHANNELS + [k["channel"]]).index(k["channel"]),
                                              key=f"k_channel_{kid}", on_change=channel_changed, args=(kid,), disabled=launched)}
            e4, e5, e6, e7 = st.columns([1.2, 1.2, 1.2, 1.2])
            # Budget and cost are locked after launch; the dates can always change.
            fields["budget"] = e4.number_input("Budget (CHF)", min_value=0, max_value=1_000_000_000, value=int(k["budget"]), step=1000, key=f"k_budget_{kid}", disabled=launched)
            # The value comes from the session state only, because channel_changed() sets it there: a default as well would make
            # Streamlit warn that the widget got its value twice (independent app test of 4.12.2026, A-21; N-4 of the ninth app test).
            st.session_state.setdefault(f"k_cost_{kid}", float(k["cost"]))
            fields["cost"] = e5.number_input("Cost per contact (CHF)", min_value=0.01, max_value=1_000_000.0, step=0.05, format="%.2f", key=f"k_cost_{kid}", disabled=launched,
                                             help=f"**Default:** CHF {CHANNEL_COST[k['channel']]:.2f} {CHANNEL_UNIT[k['channel']]}, " + ("from public prices." if k["channel"] in CHANNEL_PRICED else "an assumption of ours.")
                                                  + (f" {CHANNEL_NOTE[k['channel']]}" if k["channel"] in CHANNEL_NOTE else "")
                                                  + " Overwrite it with yours." if k["channel"] in CHANNEL_COST else None)
            start = e6.date_input("Start", value=dt.date.fromisoformat(k["start"]) if k.get("start") else None, format="DD.MM.YYYY", key=f"k_start_{kid}")
            end = e7.date_input("End", value=dt.date.fromisoformat(k["end"]) if k.get("end") else None, format="DD.MM.YYYY", key=f"k_end_{kid}")
            # Dates as ISO text, "" if empty.
            fields["start"], fields["end"] = start.isoformat() if start else "", end.isoformat() if end else ""
            # An end before the start is kept as entered but named (independent app test of 4.12.2026, A-13). No min_value on the
            # field: a stored end before a new start would then stop the page with an error.
            if start and end and end < start:
                st.warning("The end date is before the start date.")
            e8, e9, e10, e11 = st.columns([1.2, 2.2, 1.3, 1.1], vertical_alignment="bottom")
            # Target; then areas or audience, depending on the target; then the target's size as "Potential contacts".
            targets = ["Whole territory", "Areas", "Audience"]
            fields["target"] = e8.selectbox("Target", targets, index=targets.index(k["target"]), key=f"k_target_{kid}", disabled=launched)
            if fields["target"] == "Areas":
                # The areas of the pool, plus areas saved earlier that lie outside the current territory.
                options = sorted(set(c.pool["area"].unique()) | set(k.get("areas", [])))
                fields["areas"] = e9.multiselect("Areas", options, default=k.get("areas", []), placeholder="Choose areas", key=f"k_areas_{kid}", disabled=launched)
            elif fields["target"] == "Audience":
                names = list(w["audiences"])
                # index None: no audience chosen yet.
                fields["audience"] = e9.selectbox("Audience", names, index=names.index(k["audience"]) if k.get("audience") in names else None, placeholder="Choose a saved audience", key=f"k_aud_{kid}", disabled=launched) or ""
            # Potential contacts (owner's wish of 4.12.2026, decision E-063): how many buildings the chosen target holds that the
            # campaign can contact, read from the choice just made, so the field follows a new audience at once. It cannot be edited:
            # the target sets it. The budget buys at most this many contacts (scenario()), and the curve below stops there.
            chosen_, _ = campaign_pool({**k, **fields})
            # What the target lost: buildings with a deal, buildings another running or planned campaign was sent to, heritage-protected ones.
            in_deals_ = campaign_pool({**k, **fields}, with_deals=True, with_campaigns=True)[0] if chosen_ is not None else None
            in_other_ = campaign_pool({**k, **fields}, with_campaigns=True)[0] if chosen_ is not None else None
            # Counted as differences: (deals and campaigns kept) − (campaigns kept) = buildings with a deal; (campaigns kept) −
            # target = buildings of other campaigns. `if n_` leaves out a reason that removed nothing.
            left_ = ([f"{fmt_int(n_)} {what_}" for n_, what_ in ((len(in_deals_) - len(in_other_), "already in your pipeline"),
                                                              (len(in_other_) - len(chosen_), "sent to by another running or planned campaign"),
                                                              (protected_left_out({**k, **fields}), "heritage-protected")) if n_]
                     if chosen_ is not None else [])
            # The value is part of the key, so that the field shows a new value: Streamlit keeps the old one under the same key, and
            # "no target" and "0 buildings" shared one (independent test of App 5.3.0, U1).
            shown_ = fmt_int(len(chosen_)) if chosen_ is not None else "–"
            e10.text_input("Potential contacts", shown_, disabled=True, key=f"k_potential_{kid}_{shown_}",
                           help="**Potential contacts:** buildings without solar panels in the target." + (f"\n\n**Left out:** {' and '.join(left_)}." if left_ else ""))
            # The two switches of the whole app: before launch they decide which buildings the plan may take; after launch the
            # recipients are fixed and the switches change only the other pages.
            switches_popover(e11)
            # Any change is written to the campaign at once, and the page is drawn again with it.
            if any(k.get(a) != b for a, b in fields.items()):
                k.update(fields)
                save()
                st.rerun()
        # The buildings the campaign can address (best-ranked first), or what is missing to plan it.
        pool, missing = campaign_pool(k)
        # After launch: what became of the recipients, read from the stages of their deals.
        if launched:
            # The recipients' rows, those still in the data file.
            got_ = c.df.loc[[e for e in k["recipients"] if e in c.df.index]]
            s = campaign_stats(k)
            # Key figures: recipients, reached (beyond New) and won. The expected number at launch is no longer shown (owner's wish of
            # 5.12.2026, decision E-064); the campaign still stores it ("expected"). Three tiles fill the row.
            kpis([("Recipients", fmt_int(s["recipients"]), f"launched {fmt_date(k.get('launched', ''))}"), ("Reached", fmt_int(s["contacted"]), f"{100 * s['contacted'] / max(1, s['recipients']):.0f} % of recipients", "", ABOUT_REACHED),
                  ("Won", str(s["won"]), f"{s['qualified']} qualified or further")])
            with st.container(border=True):
                section("What became of the recipients", "read from your pipeline")
                # At least 1, so that the shares below never divide by 0.
                top = max(s["recipients"], 1)
                # The funnel: recipients, reached, qualified, won; bar widths relative to the recipients.
                C_FUNNEL(key=f"k_funnel_{kid}", data={"stages": [{"id": n, "label": n, "note": note, "value": fmt_int(v), "sub": f"{100 * v / top:.0f} %", "w": v / top, "color": colour} for n, note, v, colour in (
                    ("Recipients", k["channel"].lower(), s["recipients"], GREY), ("Reached", "contacted or further", s["contacted"], STAGE_COLOURS["Contacted"]), ("Qualified", "qualified or further", s["qualified"], STAGE_COLOURS["Qualified"]),
                    ("Won", "contract signed", s["won"], STAGE_COLOURS["Won"]))]}, on_pick_change=_noop)
            # Export the recipients with their stage, or reopen the planning (drops the frozen recipients).
            b1, b2, _ = st.columns(3)   # the third column keeps the two buttons as wide as the three of the plan
            b1.download_button("Export recipients (CSV)", pd.DataFrame({"egid": got_["egid"].to_numpy(), "building": got_["label"].to_numpy(), "municipality": got_["municipality"].to_numpy(), "area": got_["area"].to_numpy(), "stage": [stage_of(e) or "" for e in got_["egid"]]}).pipe(csv_bytes),
                               file_name="solarfinder_campaign.csv", mime="text/csv", width="stretch", icon=":material/download:")
            # Reopen asks first, as Delete does, because it drops the recipients and their results.
            with b2.popover("Reopen planning", width="stretch", icon=":material/undo:"):
                st.write("Drops the frozen recipients, so that budget and target can change again. The campaign no longer shows what became of them.")
                if st.button("Reopen planning", type="primary", key=f"k_reopen_{kid}"):
                    # Reopen: drop the recipients, back to Draft.
                    k.update(recipients=[], expected=0.0, launched="", status="Draft")
                    save()
                    st.rerun()
        elif pool is None:
            st.warning(missing)
        elif len(pool) == 0:
            # An empty target: its buildings are all heritage-protected, or its areas (saved earlier) lie outside the current territory.
            # The message says which, instead of blaming the budget (ninth app test).
            # An audience that matches nothing here says so (independent app test of 4.12.2026, A-04: the message blamed the territory).
            # A target whose buildings are all in the pipeline said that its audience matched no building (independent test of App 5.3.0, U4).
            in_pipe_ = campaign_pool(k, with_deals=True, with_campaigns=True)[0]
            in_pipe_, prot_ = (len(in_pipe_) if in_pipe_ is not None else 0), protected_left_out(k)
            st.warning("No building of this target can be addressed. " + (("All of its buildings are already in your pipeline or in another running or planned campaign" + (", or heritage-protected" if prot_ else "") + ".")
                                                                          if in_pipe_ else "All of its buildings are heritage-protected, and the app leaves them out unless you include them."
                                                                          if prot_ else "Its audience matches no building without solar panels in your current territory. Change it under Audiences."
                                                                          if k["target"] == "Audience" else "It has no building without solar panels in your current territory."))
            launch_by_hand(k)
        # Before launch: what the budget buys.
        else:
            # Flyers, ads and bill inserts cannot be aimed at single buildings (CHANNEL_UNTARGETED): their contacts are a random pick of
            # the target, not its best-ranked buildings. The target is shuffled once, in an order that stays the same on every run of this
            # campaign (the seed comes from its id), and the budget takes the first buildings of that order. So the key figures, "Compare
            # budgets", "Where the contacts go", the export and the recipients that Launch freezes all count the same buildings. The curve
            # keeps the ranked order (`ranked`) to show what a channel aimed at buildings would reach.
            untargeted, ranked = k["channel"] in CHANNEL_UNTARGETED, pool
            if untargeted:
                # sample(frac=1.0) returns all rows in a random order; zlib.crc32() turns the campaign id into a fixed number, the
                # seed of that order, so it is the same on every run.
                # Python's own hash() of a text changes with every start of the server; crc32 does not. The order stays the same
                # as long as the target holds the same buildings.
                pool = pool.sample(frac=1.0, random_state=zlib.crc32(kid.encode()))
            # What the budget buys from the pool; None if it buys not one contact.
            s = scenario(pool, k["budget"], k["cost"])
            if s is None:
                st.warning("With this budget and this cost per contact you reach no building.")
                launch_by_hand(k)
            else:
                # Buildings added by hand (from the lead list): extra, those not already among the budget's buildings, and absorbed, how many
                # of them are among those buildings anyway.
                in_top = set(s["top"]["egid"])
                # Potential customers reached: the expected first installations of the budget's buildings, best-ranked first or, for an
                # untargeted channel, the random pick above.
                e, extra = s["expected"], [x for x in k.get("manual", []) if x in c.df.index and x not in in_top]
                absorbed = sum(1 for x in k.get("manual", []) if x in c.df.index and x in in_top)
                # What the buildings added by hand expect on top (Launch counts them in its expected number; ninth app test). The heritage-
                # protected buildings the target lost are named by "Potential contacts" above (protected_left_out()).
                by_hand = float(c.df.loc[extra, "rate"].sum()) if extra else 0.0
                # pv_hand: how many of them already have solar panels.
                pv_hand = int((c.df.loc[extra, "stage"] == "has_pv").sum()) if extra else 0
                # Three key figures without notes (owner's wish of 5.12.2026, decisions E-064 and E-065): contacts in budget, potential
                # customers reached (the expected first installations among the contacts, from any installer: the likely buyers the campaign
                # reaches, not the ones it wins over) and the cost per potential customer (cost ÷ potential customers). What a note said stands
                # in the (i) box: the buildings added by hand in that of the contacts, and for a channel that cannot be aimed at buildings,
                # why its number counts a random pick (E-063, N2). The lift against a random pick is gone from the tiles; "Compare budgets"
                # and the curve still show it. At most three paragraphs per box (tooltip rule, E-063), so the hand-picked buildings, which add
                # to neither tile, are told with the contacts.
                # Grammar for one building and a plain sentence where the hand-picked buildings add (almost) nothing (independent test of
                # App 5.4.0, K4); "best-ranked first" only where the channel can be aimed at buildings (K5). The box says that the three
                # figures leave the extra buildings out while Launch adds them to the recipients, and names picks that are among the
                # budget's buildings anyway (independent test of App 5.5.0, K3).
                n_hand = len(extra)
                one = n_hand == 1
                among = (f" {fmt_n(absorbed, 'more building')} you added {'is' if absorbed == 1 else 'are'} already among the contacts." if absorbed else "")
                if not extra and not absorbed:
                    hand_ = "<p><b>Added by hand:</b> buildings you add from the lead list come on top of the budget.</p>"
                elif not extra:
                    hand_ = (f"<p><b>Added by hand:</b> the {fmt_n(absorbed, 'building')} you added from the lead list "
                             f"{'is' if absorbed == 1 else 'are'} already among these contacts.</p>")
                elif pv_hand == n_hand:
                    # Buildings with solar panels have no adoption rate for a first system (decision E-060, N-4).
                    hand_ = (f"<p><b>Added by hand:</b> {fmt_n(n_hand, 'building')} from the lead list {'comes' if one else 'come'} on top "
                             f"of the budget and {'has' if one else 'have'} solar panels, so {'it adds' if one else 'they add'} no potential customer. "
                             f"Launch adds {'it' if one else 'them'} to the recipients.{among}</p>")
                else:
                    hand_ = (f"<p><b>Added by hand:</b> {fmt_n(n_hand, 'building')} from the lead list {'comes' if one else 'come'} on top of the budget"
                             + (f", {pv_hand} with solar panels" if pv_hand else "") + ". "
                             + ("It adds" if one else "They add") + (f" about {fmt_count(by_hand)}" if by_hand >= 0.05 else " less than 0.1")
                             + f" potential customers, which the figures here leave out. Launch adds {'it' if one else 'them'} to the recipients.{among}</p>")
                kpis([("Contacts in budget", fmt_int(s["reach"]), "", "",
                       "<p><b>Contacts in budget:</b> budget ÷ cost per contact" + (", a random pick of the potential contacts" if untargeted else ", best-ranked potential contacts first") + ".</p>" + hand_),
                      ("Potential customers reached", fmt_count(e), "", "model",
                       about_expected("contact")
                       + ("<p><b>Untargeted:</b> flyers, ads and bill inserts reach everyone in the area, not the best-ranked buildings first, so the "
                          "contacts are a random pick of the target's buildings and this counts what they expect.</p>" if untargeted else "")),
                      ("Cost per potential customer", f"CHF {fmt_amount(s['spent'] / e)}" if e > 0 else "–", "", "model",
                       "<p><b>Formula:</b> campaign cost ÷ potential customers reached.</p>")])
                g1, g2 = st.columns([1.3, 1], gap="medium")
                with g1, st.container(border=True):
                    section("Potential customers by number of contacts")
                    # upto: four times the budget's contacts, at least 1'000, never more than the target holds.
                    upto = int(min(len(ranked), max(4 * s["reach"], 1000)))   # the part of the curve around the budget, not the whole territory
                    # Potential customers (cumulative expected first installations) down the ranked pool against a straight line for a random
                    # pick; the yellow point marks the budget.
                    # Best-ranked first, the curve rises steeply and then flattens, as the buildings further down mostly have
                    # lower rates; the random line rises evenly by the average rate. The gap between the two lines is what the
                    # ranking adds.
                    # About 100 points of the curve between 1 and `upto` contacts (np.unique drops repeated points).
                    idx = np.unique(np.linspace(1, upto, 100).astype(int))
                    # Cumulative sum of the adoption rates down the ranked pool: expected installations after n contacts.
                    cum = ranked["rate"].cumsum().to_numpy()
                    # Two lines: best-ranked first (the cumulative sum at n) and a random pick in the territory (n × random_rate(), as the key figure).
                    # cum counts from position 0, so the sum after n contacts is cum[n − 1].
                    curve = pd.concat([pd.DataFrame({"contacts": idx, "customers": cum[idx - 1], "pick": "Best-ranked first"}), pd.DataFrame({"contacts": idx, "customers": idx * random_rate(), "pick": "Random pick"})])
                    # Solid blue for best-ranked, dashed grey for random.
                    # Dash patterns in px: [1, 0] draws a solid line, [4, 3] dashes of 4 px with gaps of 3 px.
                    lines = alt.Chart(curve).mark_line(strokeWidth=2).encode(x=alt.X("contacts:Q", title="Contacts"), y=alt.Y("customers:Q", title="Potential customers"), strokeDash=alt.StrokeDash("pick:N", legend=None, scale=alt.Scale(domain=["Best-ranked first", "Random pick"], range=[[1, 0], [4, 3]])),
                                                                            color=alt.Color("pick:N", scale=alt.Scale(domain=["Best-ranked first", "Random pick"], range=[ACCENT[c.theme], GREY]), legend=alt.Legend(orient="top", title=None)),
                                                                            tooltip=[alt.Tooltip("pick:N", title="Order"), alt.Tooltip("contacts:Q", title="Contacts", format=",.0f"),
                                                                                     alt.Tooltip("customers:Q", title="Potential customers", format=".1f")])
                    # The yellow point: this budget's contacts and potential customers, with the names of the two tiles in its tooltip. For an
                    # untargeted channel it lies near the random line, as the contacts are a random pick.
                    mark = alt.Chart(pd.DataFrame({"contacts": [s["reach"]], "customers": [e]})).mark_point(size=120, filled=True, color=SUN, stroke=TOKENS[c.theme]["card"], strokeWidth=2).encode(
                        x="contacts:Q", y="customers:Q", tooltip=[alt.Tooltip("contacts:Q", title="Contacts in budget", format=",.0f"), alt.Tooltip("customers:Q", title="Potential customers reached", format=".1f")])
                    chart(lines + mark, 280)
                with g2, st.container(border=True):
                    section("Where the contacts go")
                    # Contacts per area, the eight with the most.
                    hbars(s["top"].groupby("area").size().sort_values(ascending=False).head(8).rename("contacts").rename_axis("area").reset_index(), "area", "contacts", c.theme, height=250)
                # Half, this and twice the budget side by side.
                with st.expander("Compare budgets"):
                    # Scenarios for half, this and twice the budget (None where one buys nothing).
                    # All three take the first buildings of the same order (ranked, or shuffled for an untargeted channel): a
                    # smaller budget stops earlier in it, a larger one goes further.
                    options_ = [(name_, scenario(pool, k["budget"] * f_, k["cost"])) for name_, f_ in (("Half the budget", 0.5), ("This budget", 1.0), ("Twice the budget", 2.0))]
                    # Half or twice the budget that buys the same contacts as this budget (it covers the whole target either way) would
                    # repeat its row, so it is left out (independent app test of 4.12.2026, A-22: three rows of CHF 462'605).
                    options_ = [(name_, o_) for name_, o_ in options_ if name_ == "This budget" or o_ is None or o_["reach"] != s["reach"]]
                    # One table row per scenario; rows without a random pick to compare with are left out. The first number is what the
                    # contacts cost (contacts × cost per contact), not the budget: a budget larger than the pool spends less, so the column
                    # is headed "Cost" (eighth app test: three budgets in a small municipality all read 768).
                    st.html("<table class='sf-table'><tr><th></th><th>Cost (CHF)</th><th>Contacts</th><th>Potential customers</th><th>CHF per potential customer</th><th>Against a random pick</th></tr>" +
                            "".join(f"<tr><td>{name_}</td><td>{fmt_amount(o_['spent'])}</td><td>{fmt_int(o_['reach'])}</td><td>{fmt_count(o_['expected'])}</td><td>{fmt_amount(o_['spent'] / o_['expected']) if o_['expected'] > 0 else '–'}</td>"
                                    f"<td>{o_['expected'] / o_['random']:.1f}×</td></tr>" for name_, o_ in options_ if o_ is not None and o_["random"] > 0) + "</table>")
                # Break-even: deals needed = campaign cost ÷ value of one won deal (kept with the campaign), compared with the contacts, the potential
                # customers and a random pick.
                with st.expander("Does it pay off?"):
                    # The default kid_ = kid stores this campaign's id in the function when it is defined; Streamlit calls the
                    # callback later, at the start of the next run.
                    def value_changed(kid_: str = kid) -> None:
                        """Stores the value with the campaign in a callback, i.e. before the next run, so that the export in the sidebar holds it."""
                        ws()["campaigns"][kid_]["deal_value"] = int(st.session_state[f"k_value_{kid_}"])
                        save()

                    worth = st.number_input("Value of one won deal (CHF)", min_value=0, max_value=1_000_000_000, value=int(k.get("deal_value") or 0), step=500, key=f"k_value_{kid}", on_change=value_changed,
                                            help="**Value:** what one signed contract is worth to you after your own costs.")
                    if worth > 0 and s["reach"] > 0:
                        # deals: whole deals needed to cover the cost (a part of a deal cannot be won); the three figures below all use
                        # this number, so that they agree with "Deals to break even" (until App 5.5.0 the shares took the fraction, and
                        # 0.2 deals read "0.00 %" next to "1"). of_likely: that number as a share of the potential customers reached.
                        # math.ceil() rounds up to the next whole number.
                        deals = math.ceil(s["spent"] / worth)
                        # Shares under 1 % keep one decimal, so that 2 deals of 401 potential customers read 0.5 %, not 0 % (independent
                        # test of App 5.5.0, K4).
                        def share_(x: float) -> str:
                            return "under 0.1 %" if x < 0.05 else (f"{x:.1f} %" if x < 1 else f"{x:.0f} %")
                        of_likely = share_(100 * deals / e) if e > 0 and deals <= e else ("more than all" if e > 0 else "–")
                        rate_ = 100 * deals / s["reach"]
                        # The expander's title cannot carry an (i) box, so the explanations sit at the two facts they belong to.
                        facts([("Deals to break even", fmt_int(deals), f"CHF {fmt_amount(s['spent'])} for the campaign ÷ CHF {fmt_int(worth)} per deal"),
                               ("Close rate needed", "under 0.01 %" if rate_ < 0.005 else f"{rate_:.2f} %", f"of the {fmt_n(s['reach'], 'contact')}"),
                               ("Share of the potential customers", of_likely, f"of about {fmt_count(e)} potential customers",
                                "<p><b>Not won:</b> a potential customer may still buy from a competitor.</p>"),
                               ("With a random pick", share_(100 * deals / s["random"]) if 0 < deals <= s["random"] else "more than all", f"of about {fmt_count(s['random'])} with random contacts")])
                    else:
                        st.html("<div class='sf-note'>Enter the value of one won deal to see the break-even.</div>")
                # Launch: the recipients are the budget's buildings plus those added by hand. The status becomes Running if the start
                # date has come (or none is set), else Planned.
                b1, b2, b3 = st.columns(3)
                if b1.button("Launch", type="primary", width="stretch", icon=":material/rocket_launch:", help="**Launch:** freezes the recipients. From then on the campaign shows what became of them."):
                    # The budget's contacts, the first of the target's order (best-ranked, or the random order of an untargeted channel), then
                    # those added by hand that are not among them.
                    top_ = [int(x) for x in pool["egid"].head(s["reach"])]
                    sent = top_ + [int(x) for x in k.get("manual", []) if x in c.df.index and int(x) not in set(top_)]
                    # Freeze the recipients, the expected number at launch, the date and the status.
                    launch(k, sent)
                # Export before launch: the same buildings "Launch" takes, the budget's buildings and then those added by hand (with
                # their class from with_ranks; one outside the ranking has none).
                top = pd.concat([s["top"], with_ranks(c.df.loc[extra])]) if extra else s["top"]
                b2.download_button("Export recipients (CSV)", pd.DataFrame({"egid": top["egid"].to_numpy(), "building": top["label"].to_numpy(), "municipality": top["municipality"].to_numpy(), "area": top["area"].to_numpy(), "class": top["cls"].to_numpy()}).pipe(csv_bytes),
                                   file_name="solarfinder_campaign.csv", mime="text/csv", width="stretch", icon=":material/download:")
        # Delete the campaign (confirmed in a popover).
        with st.popover("Delete campaign", icon=":material/delete:"):
            if st.button("Delete this campaign", type="primary"):
                ks.pop(kid)
                save()
                st.session_state.pop("k_open", None)
                st.rerun()


# ----------------------------------------------------------------------------------------------------- shell
# The shell runs from top to bottom on every interaction: page setup, data, theme, page registry, sidebar (territory, search, menu,
# workspace, footer), the ranks and the pool for the chosen territory and switches, the demo workspace on a session's first run,
# and then the chosen page. The two switches of the whole app (new builds, heritage-protected buildings) are not in the sidebar:
# since version 5.0.0 they sit in the popover "More" of Leads, Areas, Audiences and Campaigns, and the shell only reads them.
#
# ---- shell: page setup and data
# Browser tab title and icon, wide layout. The sidebar opens on wide screens and starts closed on phones ("auto"): at 375 px it
# covered the whole page at the start (found in the phone test of version 5).
st.set_page_config(page_title="Solarfinder", page_icon=":material/solar_power:", layout="wide", initial_sidebar_state="auto")
# The data file: stop with a clear message if it is missing or breaks the data contract.
path = data_path()
if not path.exists():
    # Only the file name is shown, not the server's folders.
    hint = "Check the path given with --data." if argument("--data") else "Put it into the folder 'data' next to app.py (notebook 03 writes it there)."
    st.error(f"Data file not found: {path.name}. {hint}")
    st.stop()
try:
    # load() is cached; the file's modification time in the cache key makes a new file be read again.
    df, meta, extras = load(str(path), path.stat().st_mtime)
except ValueError as problem:   # a data file that breaks the data contract: say what is missing (error details are hidden in config.toml)
    st.error(f"The data file cannot be used. {problem}")
    st.stop()
# The search finds addresses only where a local data file has them; the public file is searched by building number.
SEARCH_HINT = "Address or building no." if "address" in df.columns else "Building no."
# The viewer's theme; the colours of maps and charts follow it.
# st.context.theme.type is "light" or "dark"; getattr() falls back to light where it is not available.
theme = "dark" if getattr(getattr(st.context, "theme", None), "type", None) == "dark" else "light"
# Write the style sheet in the viewer's theme.
style(theme)

# ---- shell: run context and theme colours
# CTX holds what every page needs in this run. It is made again on every run, so one visitor's choices never reach another's;
# the large tables in it (df, ranks, pool, room) are cached and shared, and pages only read them. The fields:
#   df, meta, extras        the buildings, the metadata and the figures derived from the whole canton, as load() returns them
#   theme                   "light" or "dark": the palette of maps and charts
#   ref_year                the year of the building register that was ranked (metadata 'reference_date'); outcome_year is the
#                           metadata value of the same name, kept here for completeness (no page reads it at present)
#   complete_year           the latest complete year of the PV register, the year before the date of the register (the project
#                           counts a year as complete only in the course of the next year, because systems are reported late);
#                           the installation charts end with it
#   territory, territory_name, has_territory   the buildings (with and without PV) of the municipalities or grid operator areas
#                           chosen in the sidebar, their name for subtitles, and whether any are chosen (else the whole canton)
#   include_new, include_protected   the two switches of the whole app
#   scope                   "territory" or "canton": what ranks, classes and "strong leads" are compared with; the territory
#                           whenever one is chosen (decision E-065)
#   ranks, pool, room       ranks() of this run; the buildings without PV that the pages count, best first (ranked_pool());
#                           the ranks of buildings with PV by unused roof (room_ranks())
# The sidebar and the lines after it fill in the fields of the territory, the switches, the scope and the three tables.
CTX = SimpleNamespace(df=df, meta=meta, extras=extras, theme=theme, ref_year=int(meta["reference_date"][:4]), outcome_year=int(meta["outcome_year"]),
                      complete_year=int(meta["pv_register_as_of"][:4]) - 1, territory=df, territory_name="Whole canton", include_new=False, include_protected=False, has_territory=False,
                      scope="canton", ranks=None, pool=None, room=None)

STAGE_COLOURS, SIG = STAGE_PALETTE[theme], SIGNAL_PALETTE[theme]   # one colour concept, in the palette of the theme

# ---- shell: pages and navigation
# Every page of the app: key -> st.Page(function, title, icon, url_path). The keys are what go() and st.session_state["goto"] name;
# url_path gives each page its own address in the browser (/leads, /areas, …). Building and customer are reached from lists and
# searches, not from the menu. There is no page Map (its map moved into Leads in version 5.0.0) and no page on the model (4.1.0).
PAGES = {"home": st.Page(page_home, title="Home", icon=":material/dashboard:", url_path="home", default=True),
         "mhome": st.Page(page_mhome, title="Home", icon=":material/space_dashboard:", url_path="marketing-home"),
         "leads": st.Page(page_leads, title="Leads", icon=":material/format_list_bulleted:", url_path="leads"),
         "customers": st.Page(page_customers, title="Customers", icon=":material/group:", url_path="customers"),
         "pipeline": st.Page(page_pipeline, title="Pipeline", icon=":material/view_kanban:", url_path="pipeline"),
         "calendar": st.Page(page_calendar, title="Calendar", icon=":material/calendar_month:", url_path="calendar"),
         "areas": st.Page(page_areas, title="Areas", icon=":material/travel_explore:", url_path="areas"),
         "audiences": st.Page(page_audiences, title="Audiences", icon=":material/groups:", url_path="audiences"),
         "campaigns": st.Page(page_campaigns, title="Campaigns", icon=":material/campaign:", url_path="campaigns"),
         "building": st.Page(page_building, title="Building", icon=":material/home_work:", url_path="building"),
         "customer": st.Page(page_customer, title="Customer", icon=":material/person:", url_path="customer")}
# The menu in the sidebar: page keys under their headings.
NAV = [("Sales", ["home", "leads", "customers", "pipeline", "calendar"]), ("Marketing", ["mhome", "areas", "audiences", "campaigns"])]
# Streamlit's own menu is hidden; the sidebar draws the menu of NAV instead.
# st.navigation() registers the pages and returns the one the browser asks for (by its address, url_path); current.run() at the
# end of the file draws it.
current = st.navigation(list(PAGES.values()), position="hidden")
# A page asked to switch (go, open_building, open_customer): switch before anything is drawn.
# How the switch works: those functions store the key of the target page under "goto", next to the values that page needs. go()
# then reruns at once; the other two run as callbacks of buttons and maps (Streamlit runs a callback before the next run of this
# file) or are followed by st.rerun() on the page. Either way the next run reaches this line before the sidebar or any page is
# drawn.
goto = st.session_state.pop("goto", None)
if goto:
    # st.switch_page() stops this run and starts a new one on that page. "goto" was removed with pop() first, so it switches once.
    st.switch_page(PAGES[goto])
# The key of the current page (two pages share the title "Home", so the page object is compared first). The building page is not
# stored as "here", so "Back to …" on it leads to the page the user came from, the customer page included.
# next(…, default): the first key whose page object is `current` itself (`is`), else one with the same title, else "home".
here = next((k for k, p_ in PAGES.items() if p_ is current), next((k for k, p_ in PAGES.items() if p_.title == current.title), "home"))
if here != "building":
    st.session_state["here"] = here

# ---- shell: sidebar
with st.sidebar:
    # Brand line: logo and name.
    st.html("<div class='sf-brand'><span class='sf-logo'></span>Solarfinder</div>")
    # Territory: whole canton, municipalities or grid operator areas. Municipalities can also come from the link (?m=…, repeated).
    # Only names that occur in the data file.
    # get_all("m") returns every value of the parameter m in the link, as a list (empty without one). The names only fill the
    # defaults of the two boxes below, which sticky() uses only while the session has no stored choice yet.
    given = [x for x in st.query_params.get_all("m") if x in set(df["municipality"])]
    # Default: municipalities if the link names some, else the whole canton.
    kind = st.selectbox("Territory", ["Whole canton", "Municipalities", "Grid operator area"], key=sticky("t_kind", "Municipalities" if given else "Whole canton"))
    # column: the data column of the territory ("" for none); chosen: the chosen names. Both go into the cache keys of ranks(),
    # ranked_pool() and room_ranks() below, so each territory is ranked once and then shared. A kind without any chosen name counts
    # as the whole canton.
    column, chosen = "", []
    if kind == "Municipalities":
        chosen = st.multiselect("Municipalities", sorted(df["municipality"].unique()), placeholder="Choose one or more", label_visibility="collapsed", key=sticky("t_mun", given))
        column = "municipality" if chosen else ""
    elif kind == "Grid operator area":
        # Grid areas without "Unknown".
        chosen = st.multiselect("Grid operator area", sorted(g for g in df["grid_area"].unique() if g != "Unknown"), placeholder="Choose one or more", label_visibility="collapsed", key=sticky("t_grid", []))
        column = "grid_area" if chosen else ""
    # With a territory chosen, pages work on its buildings; its name is the single municipality or grid area, or a count (e.g. "3 municipalities").
    if column:
        CTX.territory, CTX.has_territory = df[df[column].isin(chosen)], True
        CTX.territory_name = chosen[0] if len(chosen) == 1 else f"{len(chosen)} {'municipalities' if column == 'municipality' else 'grid areas'}"
    # Search: up to five buildings and up to four customers; a click opens them.
    query = st.text_input("Search", key=sticky("q", ""), placeholder="Building, address or customer" if "address" in df.columns else "Building number or customer", label_visibility="collapsed", icon=":material/search:").strip()
    if query:
        # Buildings: label and municipality on a button that opens the building.
        for found in find_buildings(query, 5):
            # Each button gets its own key (the building number): two buttons with the same text would otherwise clash.
            st.button(f"{df.at[found, 'label']} · {df.at[found, 'municipality']}", key=f"hit_{found}", on_click=open_found, args=("building", found), type="tertiary", width="stretch", icon=":material/home_work:")
        # Customers whose name contains the text.
        people = [cid for cid, cu in ws()["customers"].items() if query.lower() in cu["name"].lower()][:4]
        for cid in people:
            st.button(md_plain(ws()["customers"][cid]["name"]), key=f"hitc_{cid}", on_click=open_found, args=("customer", cid), type="tertiary", width="stretch", icon=":material/person:")
        # Nothing found: neither customer nor building.
        if not people and not find_buildings(query, 1):
            st.html("<div class='sf-note'>Nothing found.</div>")
    # The menu.
    for name, keys_ in NAV:
        # The heading of each group, then a link per page.
        if name:
            st.html(f"<div class='sf-nav'>{name}</div>")
        for key_ in keys_:
            st.page_link(PAGES[key_], label=PAGES[key_].title, icon=PAGES[key_].icon)
    # Workspace: what it holds, where it is kept, the user's name, demo data, export and import.
    with st.popover("Workspace", icon=":material/database:", width="stretch"):
        w_ = ws()
        # What the workspace holds ("1 customer" for a single one) and where it is kept.
        st.html(f"<div class='sf-note'>{fmt_n(len(w_['customers']), 'customer')} · {fmt_n(len(w_['deals']), 'deal')} · {fmt_n(len(w_['activities']), 'activity', 'activities')} · {fmt_n(len(w_['campaigns']), 'campaign')}<br>" +
                (f"Saved in the file {esc(workspace_path().name)}." if workspace_path() else "Kept in the server's memory for this browser session only: export to keep it.") + "</div>")
        if st.session_state.get("ws_error"):
            st.warning(st.session_state["ws_error"])
        # The name becomes the owner of new deals (setting "me").
        st.text_input("Your name", setting("me", ""), max_chars=MAX_TEXT, key="w_me", on_change=keep, args=("me", "w_me"), placeholder="Owner of new deals")
        # Demo: remove it if loaded, else load it (a flag; the shell loads it once the pool exists).
        if setting("demo", False):
            st.button("Remove demo data", on_click=remove_demo, width="stretch", icon=":material/delete_sweep:")
        else:
            st.button("Load demo data", on_click=remember, args=("do_demo", True), width="stretch", icon=":material/science:", help="**Demo:** invented customers, deals and campaigns on buildings of your territory. Remove them here at any time.")
        # Export: the whole workspace as JSON.
        st.download_button("Export workspace (JSON)", json.dumps(w_, ensure_ascii=False, indent=1).encode("utf-8"), file_name="solarfinder_workspace.json", mime="application/json", width="stretch", icon=":material/download:")
        # Import: accepted only if it passes the checks of clean_workspace(); otherwise the current workspace stays as it is. The same upload
        # is not imported twice (file_id). RecursionError: a JSON file nested thousands of levels deep; OverflowError: a number too large
        # for a float, e.g. 10**400.
        upload = st.file_uploader("Import a workspace", type="json")
        if upload is not None and st.session_state.get("imported") != upload.file_id:
            try:
                incoming = clean_workspace(json.loads(upload.getvalue().decode("utf-8-sig")), CTX.meta["heating_groups"])
                # Replace the workspace, remember the file id, write the file if one is named, draw again.
                st.session_state["ws"], st.session_state["imported"] = incoming, upload.file_id
                # Forms that show workspace values (campaigns, home tiles, lead columns) keep their old values under their widget keys and
                # would write them back over the imported ones, e.g. turn an imported budget of 9'000 into the old 3'000. Dropping these
                # keys makes them read the imported workspace.
                # startswith() with a tuple is True if the key starts with any of these prefixes (the fields of the campaign page
                # start with "k_").
                for key in [x for x in st.session_state if isinstance(x, str) and x.startswith(("k_", "h_tiles", "h_stall", "l_cols"))]:
                    del st.session_state[key]
                for key in [x for x in st.session_state.get("_sticky", {}) if x.startswith(("k_", "h_tiles", "h_stall", "l_cols"))]:
                    del st.session_state["_sticky"][key]
                save()
                st.rerun()
            except (ValueError, RecursionError, OverflowError) as problem:
                # Errors of JSON or text encoding (both are ValueErrors) say little to a user; a problem found by clean_workspace() names what is wrong.
                readable = isinstance(problem, ValueError) and not isinstance(problem, (UnicodeDecodeError, json.JSONDecodeError))
                st.error(f"This file cannot be imported: {problem if readable else 'it is not a readable JSON file'}.")
    # Footer: one (i) "About the data" (decision E-061, owner's wish of 4.12.2026: no small print under the menu). Its box holds, in
    # this order, the note that decision E-048 asks of the public app (estimates, nothing about owners), the stock that was ranked
    # (date of the building register), the date of the PV register and the version, and the full attribution of the README (section
    # "Data sources", paragraph "Attribution"). The open licences ask for attribution where the data are published (Energie Reporter:
    # CC BY 4.0, which names its authors, geoimpact AG and EnergieSchweiz; swisstopo: "© swisstopo"; opendata.swiss "terms_by"), so the
    # app itself carries it: visitors of the public app may never see the README (eighth app test). The addresses stand as text, not as
    # links. Three paragraphs and the one list a box may hold (tooltip rule, decision E-063).
    stock = f"Buildings as of {fmt_date(meta['reference_date'])}" + (f", PV register of {fmt_date(meta['pv_register_as_of'])}" if meta.get("pv_register_as_of") else "")
    about_data = ("<p><b>Estimates:</b> from open data on buildings, not from the plans or wishes of individual owners.</p>"
                  f"<p><b>Data:</b> {stock}. App v{APP_VERSION}, open data" + ("" if "address" in df.columns else ", no addresses") + ".</p>")
    attribution = ("<p><b>Sources:</b> open data of these publishers, under the terms of opendata.swiss/en/terms-of-use.</p><ul style='margin:0 0 8px;padding-left:1.1em'>"
                   "<li>Federal Statistical Office (FSO): Federal Register of Buildings and Dwellings, STATPOP and GWS from GEOSTAT, register of "
                   "municipalities, federal elections.</li><li>Swiss Federal Office of Energy (SFOE): electricity production plants, Sonnendach, "
                   "thermal networks.</li><li>Canton of Zurich: zoning, monuments, townscapes, grid areas, energy plan, cadastral survey via "
                   "geodienste.ch.</li><li>ElCom: electricity tariffs.</li><li>© swisstopo: swissBOUNDARIES3D.</li><li>Energie Reporter "
                   "(energiereporter.ch), with geoimpact AG and EnergieSchweiz, licensed under CC BY 4.0.</li></ul>")
    # On every page, because the sidebar is (decision E-048: the app is public and must not read as knowledge about a person).
    st.html(f"<div class='sf-note' style='margin-top:10px'>About the data {info('the data', about_data + attribution)}</div>")

# ---- shell: ranks, pool, demo workspace and the chosen page
# Scope of the ranks: the territory chosen in the sidebar, else the canton. Until App 5.4 the control "Compared with" on Leads
# could set the canton for a territory as well; the owner chose on 5.12.2026 to always compare with what is chosen (decision E-065),
# because a team works in its territory and needs a top group there. Which areas are strong in the whole canton, Areas shows.
CTX.scope = "territory" if CTX.has_territory else "canton"
# Ranks for this territory and setting of new builds (cached); then the pool: buildings without PV in the territory, best rank first.
# pct is a percentile within the building type, so sorting by it interleaves both types.
# Heritage-protected buildings: one switch for the whole app (decision E-058, D-1), read here because the pool depends on it and the
# page draws the switch only later; app_flag() takes the value the user set last, on whichever page.
# New builds likewise (decision E-058, D-7 B): the switch moved from the sidebar into the popovers "More".
CTX.include_new, CTX.include_protected = app_flag("t_new"), app_flag("t_protected")
CTX.ranks = ranks(str(path), path.stat().st_mtime, bool(CTX.include_new), column, tuple(chosen))
CTX.pool = ranked_pool(str(path), path.stat().st_mtime, bool(CTX.include_new), CTX.include_protected, column, tuple(chosen), CTX.scope)
# Ranks of buildings with PV by the room left on their roof, for the view "Best leads for PV expansion" (cached like ranks()).
CTX.room = room_ranks(str(path), path.stat().st_mtime, column, tuple(chosen))
# Demo data are placed on the best buildings of the pool, so they are loaded once the pool exists; the sidebar button only sets a flag.
# A new session starts with the demo workspace (decision E-050), so that the dashboards show at once how the app is used: only on the
# session's first run and only into an empty workspace. A workspace file with entries is left alone, and "Remove demo data" stays done.
# first_run: the session has not been checked for the demo workspace yet.
first_run = "demo_checked" not in st.session_state
st.session_state["demo_checked"] = True
# asked: the user pressed "Load demo data". load_demo() returns False in a territory with fewer than 6 buildings without PV, and then the
# sidebar says so instead of doing nothing (independent app test of 4.12.2026, A-16).
asked = st.session_state.pop("do_demo", False)
# Not over a workspace file that could not be read, which the demo would otherwise replace without a word.
if asked or (first_run and not any(ws()[part] for part in ("customers", "deals", "activities", "campaigns")) and not st.session_state.get("ws_error")):
    if load_demo():
        st.rerun()
    elif asked:
        st.sidebar.warning("This territory is too small for the demo. It needs at least 6 buildings without solar panels.")
# Finally the chosen page draws itself.
current.run()
