# Solarfinder

**Which homes in the canton of Zurich will install solar panels next, and where does a campaign pay off?**
Solarfinder is a Streamlit app for the sales and marketing teams of solar installers and utilities. It ranks the residential
buildings without solar panels by how likely its owners are to install a first PV system within the next 12 months, and turns
that ranking into lead lists, maps, a sales pipeline and campaign plans. It uses open government data only.

**Live app:** _add the link here after deploying (see [Deploy](#deploy-on-streamlit-community-cloud))_

Group project of group 2 in the course *Business Analytics & Data Science Applications* (University of St. Gallen, autumn 2026).

---

## What the app does

| Who | Page | Decision it supports |
|---|---|---|
| Sales | Home, Leads | Which buildings to contact this week, in my territory, with the reasons the model sees, as a list or a map |
| Sales | Building, Customers, Pipeline, Calendar | Working a lead: owner, stage, activities, a first calculation for the owner, a trip with nearby leads |
| Marketing | Home, Areas | Which municipalities or city districts to target, with expected first PV systems and their range |
| Marketing | Audiences, Campaigns | Whom to address in an area, what a campaign costs and whether it is likely to pay off |

How good the ranking is (final test on a year the model never saw), how to read it, and its sources and limits are in
`notebooks/04_evaluation.ipynb` and `docs/project_documentation.md`, not in the app (decision E-050).

The app shows **estimates from open data on buildings**. It knows nothing about the plans or wishes of individual owners, and it
measures who is likely to install, not whether contacting them changes anything.

## How it works

```
open data (see below)           notebooks/                                data/solarfinder.parquet           app.py
──────────────────────►  01 raw data retrieval                ──►  one row per building (220'814),  ──►  reads the file once,
                         02 feature engineering                     ranking, lead-strength class,        filters, sums, draws.
                         04 evaluation   ─ adoption rates, charts    facts, reasons; metadata with        Runs no model:
                         03 final model  ─ writes the data file ─►  adoption rates and area ranges       fast for users.
```

- **The model works in the backend, the app only reads results.** Notebook 03 fits the model on every year with a known
  outcome, ranks today's residential buildings without PV and writes everything the app shows into one data file. The app
  loads it once into memory for all visitors and never trains or predicts. Buildings built in 2026 are in the data file too:
  notebook 03 builds their facts from the tables of notebook 02; they have no roof data yet (see "One limit").
- **The evaluation keeps its own years.** Notebook 04 tests the model on 2025 with models that learned only from the years
  before, and measures the adoption rates per class that the app turns into expected numbers: the share of buildings in a
  lead-strength class that got a first PV system in the year, from any installer. It runs before notebook 03. The app
  uses the rates measured in its own situation: its model learned up to two years before the ranking, because the PV register
  counts a year as complete only in the course of the next one (notebook 04, section 4; notebook 03 shows the expected numbers
  with the rates of a model that learned up to the year before, for comparison).
- **A recent signal next to the model.** The PV register already lists first installations of the current year, though not
  all yet. The app shows them as a signal and a filter ("Neighbour got PV": a neighbour in the same 100 m square installed PV this
  year); the model does not use them, because the year is not complete (decision E-054).
- **A data contract keeps app and data in step.** `app.py` lists every column and metadata key it reads (`REQUIRED_COLUMNS`,
  `REQUIRED_META`). The app refuses a file that lacks one, and the check on every push does the same before a file goes live.
- **Users' entries stay with the user.** Customers, deals, activities and campaigns (the *workspace*) live in the browser
  session. The sidebar exports them as a JSON file and imports them again. An imported file is checked field by field; a file
  the app cannot use is refused, and the current workspace stays as it is.
- **A new session starts with demo data.** Invented customers, deals, appointments and campaigns are placed on top-ranked
  buildings, so the dashboards show at once how the app is used. *Remove demo data* in the sidebar clears them for the rest of
  the session; *Load demo data* brings them back.

## Repository map

```
├── app.py                        the Streamlit app (entry point); only app code, documented in English
├── requirements.txt              packages of the app: what Streamlit Community Cloud installs
├── data/solarfinder.parquet      precomputed results for the app (no address text)
├── notebooks/                    the pipeline: 01 retrieval, 02 features, 03 model, 04 evaluation, with their own requirements
├── docs/                         project documentation and the charts for the slides
├── tests/check_data.py           checks the data file against the app's data contract
├── tests/smoke_test.py           opens every page of the app without a browser
├── tests/check_texts.py          checks the texts the app shows for its writing rules (run by the smoke test)
├── .streamlit/config.toml        theme and settings for a public app
└── .github/                      the check on every push, and Dependabot for package updates
```

> **Status (3 Dec 2026):** app, data file, checks and the four notebooks are complete; `docs/project_documentation.md`
> follows.

## Run locally

Python 3.12 (the version the checks and the deployment use).

```bash
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py               # opens http://localhost:8501
```

Without options the app reads `data/solarfinder.parquet` and keeps the workspace in the browser session, as on Streamlit
Community Cloud. Options (after `--`):

```bash
streamlit run app.py -- --workspace data/workspace_local.json   # keep the workspace in a local file (git-ignored)
streamlit run app.py -- --data path/to/other.parquet            # another data file, e.g. one written by a new run of notebook 03
```

Checks, the same as on every push:

```bash
python tests/check_data.py
python tests/smoke_test.py
```

## Deploy on Streamlit Community Cloud

1. Push this repository to GitHub (branch `main`). The data file (17 MB) is a normal file; Git LFS is not needed.
2. On [share.streamlit.io](https://share.streamlit.io), sign in with GitHub, choose **Create app** → *Yup, I have an app*,
   and fill in: repository `<owner>/<repository>`, branch `main`, main file path `app.py`; the app URL is optional.
3. Under **Advanced settings**, choose **Python 3.12** (the version the checks use). Leave *Secrets* empty: the app needs none.
4. Deploy. Community Cloud installs `requirements.txt` from the repository root (it reads only the root and the folder of
   `app.py`, so `notebooks/requirements.txt` is not installed) and starts `app.py` without options.

Running it:
- A push to `main` updates the running app almost at once (a changed `requirements.txt` installs the packages again), whether
  or not the check on GitHub (tab *Actions*) has passed.
- Logs and *Reboot app*: **Manage app**, lower right of the app (visible only to people with write access to the repository).
- An app without visitors for 12 hours goes to sleep; any visitor can wake it with one click. Open it before a demo.
- Community Cloud gives an app between 690 MB and 2.7 GB of memory. One session of this app used about 0.75 GB in the test
  runner (macOS, 4 Dec 2026), each further session little more. If the app shows "Oh no.", reboot it under *Manage app*.

## Update for a new year

The app's code does not change when the model is retrained; the data file does. The app always ranks the stock of the day the
data were retrieved. Each source enters with its latest usable state (the PV register with its latest complete year, the
hectare statistics with their newest edition, the registers and the Energie Reporter as retrieved), and the model learns from
every reference date whose outcome year the PV register counts as complete. New PV systems are reported with a delay, so the latest complete year is
usually the year before the one just ended: with a retrieval in November 2027, the register counts 2026 as complete, the model
learns from the reference dates 2019 to 2025 and ranks the stock of November 2027. A new year runs like this:

1. Notebook 01: set `RETRIEVAL_DATE` (first code cell) to the date of the new retrieval, and the date folder of the election
   results (q24, retrieved on 1 December 2026) in the list of sources (section 1). Adapt the retrieval plans that name a year
   or a state (section 3): `plan_q09` and `plan_q11` (the STATPOP and GWS archives by year and the newest year as a single
   file, `_2025_ha_2056.csv`), `plan_q22` (the municipality state of 1 January 2026) and `plan_q23` (the spatial divisions of
   1 January 2025). Set `DOWNLOAD = True` and run the notebook. It fetches the current open data into `notebooks/data/raw/`
   and stops at the first archive in `UNPACK` whose name has changed.
2. Notebook 01 again: adapt `UNPACK` (section 4) to the new names (the STATPOP and GWS archives with the asset numbers of the
   Federal Statistical Office, the boundaries edition `swissboundaries3d_2026-01`, the dated ISOS files) and run it until
   every archive is unpacked.
3. Notebook 02: set `RETRIEVAL_DATE` and adapt the STATPOP and GWS file lists (`HECTARE_FILES`, section 4.3), the check
   that only the newest edition has the column `NOLOC` (section 4.4), the municipality files (section 4.9), and
   `REFERENCE_YEARS`, `TODAY` and `PV_COMPLETE_YEAR` (section 5). Then run it. Its comparisons with the project run report
   differences, which is expected. Its checks of the data's form (expected files and columns, readable dates) stop the run
   where a publisher has changed a format; the code must then be adapted.
4. Notebook 04: move `RATE_YEARS` on by one year (the three latest complete outcome years) and run it. It measures the
   adoption rates per class with models that learned only from the reference dates before each year, and writes them to
   `notebooks/results/` (the file notebook 03 reads). The final test on 2025 stays as it is (it reads its recorded predictions),
   except its check of the expected numbers in the app's situation (section 8), which uses the adoption rates measured anew. The
   checks against the project run (section 10) then report the changed rows and rates of sections 1, 2 and 4 and of that
   check, which is expected.
5. Prepare the facts per building and the carried metadata again from the new registers (see "One limit" below).
6. Notebook 03: set `LEARN_YEARS`, `TODAY`, `AS_OF` and `DATA_VERSION` (first code cell) and run it. It writes a new
   `data/solarfinder.parquet`.
7. Run `python tests/check_data.py` and `python tests/smoke_test.py`, then commit the new data file and the new rates in
   `notebooks/results/` to `main`. Streamlit Cloud redeploys the app with them.

One limit. Notebook 03 takes the facts per building that the app shows (register, roof, heating, tariff, flags), the area
ranges and some further figures over from the project run (listed in its first cell, among them the dates the app's footer
shows). The project prepared them for its ranking of 31 Dec 2025: the residential buildings of the register of 18 Nov 2026
built up to 2025, each with its PV status of 12 Nov 2026. The 845 residential buildings built in 2026 (631 without PV, 214
with PV) are not among them. Notebook 03 builds their facts itself from the tables of notebook 02, with the rules of the
project's scripts, after checking those rules against the facts of the buildings already there. Their city district, area,
grid operator and tariff come from the nearest building of the same municipality, and they have no roof data yet: the solar
roof cadastre does not cover buildings this new. For a new year the facts must still be rebuilt with the project's scripts,
which are not in this repository. With the old facts, notebook 03 stops at its check that every building without PV in the
facts still has a row today (some have got PV or were demolished since), and the footer would keep the dates of 2026.

Details, and how to add a data source or a feature, are in `docs/project_documentation.md`.

## Checks on every push

`.github/workflows/check_app.yml` runs on every push and pull request: it installs `requirements.txt`, checks the data file
(columns and metadata the app reads, no column that could hold addresses, one row per building, under GitHub's 100 MB limit)
and opens every page of the app, with checks that the same number reads the same on every page and that a workspace of an
older version still loads. The workflow only reads the repository, and its actions are pinned to fixed versions.

Recommended settings on GitHub (Settings): turn on *Secret scanning* with *Push protection* and *Dependabot alerts*; protect
`main` with a ruleset (changes by pull request, the check must pass, no force push). Review Dependabot's pull requests;
never merge them unread.

## Data sources

All sources are open government data of Switzerland and the canton of Zurich, used with attribution.

| Source | Publisher | Used for | Terms |
|---|---|---|---|
| Register of buildings and dwellings (GWR) | Federal Statistical Office | buildings, dwellings, heating, coordinates | open use, attribution |
| Population and building statistics per hectare (STATPOP, GWS) | Federal Statistical Office | neighbourhood | open use, attribution (some years: commercial use on request) |
| Register of electricity production plants | Swiss Federal Office of Energy | existing PV, the target of the model | open use, attribution |
| Sonnendach (suitability of roofs for solar energy) | Swiss Federal Office of Energy | roof area, suitability, yield | open use, attribution |
| Zoning, heritage and townscape inventories | Canton of Zurich | location, protection | open use |
| Official survey, grid areas | Canton of Zurich | footprints, parcels, grid operator | open use, attribution |
| Heat planning and thermal networks | Canton of Zurich; Swiss Federal Office of Energy | distance to district heating | open use (networks: attribution) |
| Energie Reporter | geoimpact AG and EnergieSchweiz | type of municipality | open use, attribution (CC BY 4.0) |
| Register of municipalities (mergers since 1999) | Federal Statistical Office | today's municipality for older figures | open use |
| Electricity tariffs | ElCom | price per kWh | open use |
| National Council elections, party shares by municipality | Federal Statistical Office | shown as a fact in the area profile, not in the model | open use, attribution (2019: commercial use on request) |
| Boundaries | swisstopo | maps | open use, attribution (© swisstopo) |

**Attribution.** Federal Statistical Office (FSO): Federal Register of Buildings and Dwellings; STATPOP and GWS (GEOSTAT);
register of municipalities; federal elections. Swiss Federal Office of Energy (SFOE): electricity production plants,
Sonnendach, thermal networks. Canton of Zurich: zoning, monuments, townscapes, grid areas, energy plan, cadastral survey (via
geodienste.ch). ElCom: electricity tariffs. © swisstopo: swissBOUNDARIES3D. Energie Reporter
([energiereporter.ch](https://energiereporter.ch)), with geoimpact AG and EnergieSchweiz, licensed under CC BY 4.0. The
terms of opendata.swiss apply: <https://opendata.swiss/en/terms-of-use>.

Notebook 01 lists every source it retrieves with publisher, licence, download address and retrieval date (section 1),
including five sources the project tested that neither the model nor the app uses, and checks each file against its
fingerprint (section 2, `notebooks/reference/raw_files.csv`).

## Privacy

The public data file holds, for every residential building of the register of 18 Nov 2026, its official building number (EGID), its
location and facts from the open registers. For buildings without PV it also holds the model's estimate: the probability, the
rank in the canton and within the building type, the lead-strength class, and the contributions of nine topics to the
estimate. It holds **no address text**. The building number can be looked up in the public register of buildings, so the app is, in effect, a public map of buildings with an estimated likelihood to install. The team
decided to publish it this way for the course (decision E-048), and to say on every page what the estimates are and are not.
Files with addresses exist only on team computers. `.gitignore` keeps files with "address", "adress", "_local" or "_lokal" in
their name out of git, as well as saved and exported workspaces (`*workspace*.json`), and the check on every push refuses a
data file with a column that could hold addresses.
