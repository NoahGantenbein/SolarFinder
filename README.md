# Solarfinder

**Which homes in the canton of Zurich will install solar panels next, and where does a campaign pay off?**
Solarfinder is a Streamlit app for the sales and marketing teams of solar installers and utilities. It ranks the residential
buildings without solar panels by how likely they are to get a first PV system in the next 12 months, and turns that ranking
into lead lists, maps, a sales pipeline and campaign plans. It uses open data only.

**Live app:** [solarfinder-zurich.streamlit.app](https://solarfinder-zurich.streamlit.app/)

Group project of group 2 in *Business Analytics & Data Science Applications* (University of St. Gallen, autumn 2026). How we
built it, how good the model is and where its limits are: [docs/project_documentation.md](docs/project_documentation.md).
This README covers running the app and the notebooks, updating them for a new year, the data sources and privacy.

## What the app does

| Who | Pages | What it helps decide |
|---|---|---|
| Sales | Home, Leads | which buildings to contact next, as a list or on a map, with the reasons behind each rank; pipeline value, won value by month and sales velocity |
| Sales | Building, Customers, Pipeline, Calendar | how to work a lead: owner, deal stage and value, activities, a first calculation for the owner |
| Marketing | Home, Areas | which municipalities or city districts to target, with the expected first PV systems; spend by month and cost against deal value per campaign |
| Marketing | Audiences, Campaigns | whom to address, how many potential customers a budget reaches and whether it is likely to pay off |

The app shows estimates from open data on buildings. It knows nothing about the plans of individual owners, and it measures
who is likely to install, not whether contacting them changes anything.

## How it works

The notebooks retrieve the data (01), build the features (02), test the model and measure the adoption rate of each
lead-strength class (04), then fit the final model, rank today's buildings and write `data/solarfinder.parquet` (03). The app
runs no model: it reads that one file, checks it against the columns and metadata it needs (`REQUIRED_COLUMNS`,
`REQUIRED_META` in `app.py`), and then only filters, sums and draws. Lead strength (Top 1% to Other) compares a building with
the buildings of its type in the territory chosen in the sidebar, or in the whole canton if none is chosen. What users enter
(customers, deals, activities, audiences, campaigns) stays in the server's memory for this browser session only; export it to
keep it. The sidebar menu *Workspace* exports and imports it as a JSON file and removes or loads the demo data a new session
starts with.

## Repository map

```
├── app.py                        the Streamlit app
├── requirements.txt              packages of the app (what Streamlit Community Cloud installs)
├── .streamlit/config.toml        theme and settings for a public app
├── data/solarfinder.parquet      precomputed results the app reads, no address text
├── notebooks/                    the pipeline: notebooks 01 to 04 and their own requirements.txt
│   ├── modelling_process.md      how we chose the model: every model round with its candidates, settings and results
│   ├── reference/                fingerprints and frozen results the notebooks check against
│   └── results/                  adoption rates per class, from notebook 04 for notebook 03
├── tests/check_data.py           the data contract: checks the data file, notebook 03 runs it when writing the file
└── docs/
    ├── project_documentation.md  what we built, how, what we learned, decisions, limits, use of AI
    └── figures/                  the four charts for the slides, each PNG with a CSV of its numbers (notebook 04)
```

## Run the app locally

With Python 3.12, the version the app was tested with and the deployment uses:

```bash
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py               # opens http://localhost:8501
streamlit run app.py -- --workspace data/workspace_local.json   # optional: keep the workspace in a git-ignored file
streamlit run app.py -- --data path/to/other.parquet            # optional: read another data file
```

`python tests/check_data.py` checks the data file: the columns and metadata the app reads, no column that could hold addresses,
one row per building, under GitHub's 100 MB limit. Notebook 03 runs the same check when it writes the file.

## Run the notebooks

Four notebooks build `data/solarfinder.parquet`. Notebooks 01 and 02 run from open data. Notebooks 03 and 04 also read files
prepared by the project run that are not in this repository (see *What comes from the project run* below). The notebooks are
stored with every output, so they can be read without the data.

1. Make a separate environment with Python 3.12 and `notebooks/requirements.txt` (its first lines show how).
2. Notebook 01 needs the program `unzip` for the Sonnendach archive (Deflate64, which Python's `zipfile` cannot read). macOS
   and Linux include it. On Windows, use WSL.
3. Run the notebooks from the folder `notebooks/`, because every path is relative to it: in Jupyter, or with
   `jupyter nbconvert --to notebook --execute --inplace <notebook>` (installed with the pipeline's packages). Run each notebook
   from top to bottom, in this order:

| Step | Notebook | What it does | Writes |
|---|---|---|---|
| 1 | `01_raw_data_retrieval.ipynb` | lists the 21 open data sources, checks the 76 raw files against their recorded fingerprints (or downloads them again), unpacks the archives | `data/unpacked/`, and `data/raw/` only when downloading |
| 2 | `02_feature_engineering.ipynb` | cleans and links the sources over the building, builds the target and the 55 features at each reference date (31 Dec 2019 to 2024) and for today's stock | `data/work/`, `data/model/feature_table.parquet` |
| 3 | `04_evaluation.ipynb` | fits the app's model again on the years before each test year, measures the adoption rates per class, re-scores the recorded predictions of four benchmarks in the final test (fitted in the project's working scripts, not in this repository; the model rounds are described in [modelling_process.md](notebooks/modelling_process.md)), draws the charts for the slides | `results/hit_rates_by_class.csv`, `../docs/figures/` |
| 4 | `03_final_model.ipynb` | fits the final model on the reference dates 2019 to 2024, ranks today's buildings, adds the adoption rates and the reasons per building, writes and checks the app's data file | `../data/solarfinder.parquet` |

**Why 04 runs before 03.** Notebook 03 reads the adoption rates that notebook 04 measures. The numbers of the notebooks follow
the story (the model, then its evaluation), the order of running follows the files.

**Data folders.** Everything under `notebooks/data/` stays out of git (`.gitignore`): 3.4 GB of downloads, 8.2 GB unpacked and
0.8 GB of intermediate tables, several of them with one row per building. A new download gives a newer state of the data; the
exact results need the files of our retrieval of 18 November 2026, which the team keeps.

| Folder | Content | Other folder with |
|---|---|---|
| `data/raw/<source>/<date>/` | the files as published, one folder per source (q01 to q24) and retrieval date | `SOLARFINDER_RAW` |
| `data/unpacked/<source>/<date>/` | the archives, unpacked unchanged; it must hold exactly the archives in `data/raw/`, else notebook 01 stops and names the archive | `SOLARFINDER_UNPACKED` |
| `data/work/` | the intermediate tables of notebook 02 | `SOLARFINDER_WORK` |
| `data/model/` | the feature table and feature list (02), the inputs of notebook 03 prepared from the project run, and `reasons_cache/` (03) | `SOLARFINDER_MODEL` (02 only) |
| `data/evaluation/` | the predictions recorded in the final test and the area estimates, prepared from the project run (04) | |

The environment variables point the notebooks to other folders without changing the code. `SOLARFINDER_APP_FILE` sets the
data file notebook 03 writes, `SOLARFINDER_FIG_DIR` the folder of the charts of notebook 04. In git are `reference/` (the size
and sha256 of each raw file, a fingerprint of each feature column, the project's adoption rates and the frozen results of the
final test, and `column_names.csv` with each column's English and German name) and `results/hit_rates_by_class.csv` (the
adoption rates per class: counts per outcome year, building type and class, no single building).

**Run time** on a Mac with Apple M4 Pro (14 cores, 24 GB memory), 4 Dec 2026: notebook 01 a few seconds when the files are
unpacked (unpacking all 8.2 GB about half a minute, a new download about five minutes more); 02 about three minutes with up to 8
GB of memory; 04 about a quarter of an hour; 03 about two minutes with the reasons in the cache, about two hours without (SHAP
values in 12 processes; the cache keeps one file per block of 1'000 leads and computes a block again only when its inputs
change).

**Reproducing our results.** With the files of our retrieval (18 November 2026) in `data/raw/`, every notebook ends with its own
checks: 01 reports all 76 raw files identical to the recorded fingerprints, 02 rebuilds the feature table exactly, 04 gets
exactly the predictions recorded in the final test, and 03 checks its inputs, the reasons of every lead and the data contract.
Notebooks 02, 03 and 04 print `ALL CHECKS PASSED`. On 4 Dec 2026 the file notebook 03 wrote matched the repository's data file
in columns, types, values and metadata, apart from the time of writing. A new download gives a newer state of the data, because
the publishers update most sources, some daily; notebook 02 then reports the differences.

**What comes from the project run.** Notebook 03 computes the model, the ranking, the classes, the expected numbers and the
reasons itself. It takes over the facts per building the app shows (register, roof, heating, tariff, flags), the area ranges and
some further facts, which the project run's scripts prepared for the buildings built up to 2025. Those scripts are not in this
repository. Notebook 03 checks their fingerprints and builds the facts of the buildings built in 2026 itself, with the same
rules. Notebook 04 reads the recorded predictions of the app's model and the four benchmarks and the area estimates from
`data/evaluation/`.

## Update for a new year

A new year changes the data file, not the code. The model learns from every reference date whose outcome year the PV register
counts as complete. PV systems are reported late, so with a retrieval in November 2027 the model learns from the reference
dates 2019 to 2025 and ranks the stock of November 2027. Run the notebooks in the order 01, 02, 04, 03:

1. Notebook 01. Set `RETRIEVAL_DATE`, the date folder of the election results (q24) and the retrieval plans that name a
   year or a state (`plan_q09`, `plan_q11`, `plan_q22`, `plan_q23`). Run it with `DOWNLOAD = True`, then adapt `UNPACK` to the
   new archive names and run it until every archive is unpacked.
2. Notebook 02. Set `RETRIEVAL_DATE`, `REFERENCE_YEARS`, `TODAY` and `PV_COMPLETE_YEAR`, and adapt `HECTARE_FILES`, the
   check of the column `NOLOC` and the municipality files. Its comparisons with our project run will report differences. Its
   checks of form stop where a publisher changed a format, and the code must then follow.
3. Notebook 04. Move `RATE_YEARS` on by one year and run it. It writes the new adoption rates to `notebooks/results/`. The
   final test on 2025 stays as it is, apart from its check of the expected numbers in the app's situation.
4. Facts per building. Notebook 03 takes the facts the app shows per building (register, roof, heating, tariff, flags) and
   some area figures from our project run, prepared for the buildings of November 2026. They must be rebuilt with the
   project's scripts, which are not in this repository. With the old facts notebook 03 stops at its own checks.
5. Notebook 03. Set `LEARN_YEARS`, `TODAY`, `AS_OF` and `DATA_VERSION` and run it. It writes a new data file and checks it.
6. Publish. Commit the data file and the new rates to `main`.

## Deploy on Streamlit Community Cloud

1. Push the repository to GitHub, branch `main`. The data file (17 MB) needs no Git LFS.
2. On [share.streamlit.io](https://share.streamlit.io), choose *Create app* with this repository, branch `main` and main file
   `app.py`.
3. Under *Advanced settings*, choose Python 3.12. The app needs no secrets.

Community Cloud installs `requirements.txt` from the root and redeploys on every push to `main`. Logs and *Reboot app* are
under *Manage app*. An app without visitors falls asleep, so open it before a demo. We work on `main` only; a ruleset on GitHub
that blocks force pushes and deletion of `main` keeps its history safe.

## Data sources

All sources are open data, used with attribution: from federal offices, the canton of Zurich and ElCom, and the Energie Reporter
of geoimpact AG and EnergieSchweiz.

| Source | Publisher | Used for | Terms |
|---|---|---|---|
| Register of buildings and dwellings (GWR) | Federal Statistical Office | buildings, dwellings, heating, coordinates | open use, attribution |
| Population and building statistics per hectare (STATPOP, GWS) | Federal Statistical Office | neighbourhood | open use, attribution (some years: commercial use on request) |
| Register of electricity production plants | Swiss Federal Office of Energy | existing PV, the target of the model | open use, attribution |
| Sonnendach (suitability of roofs for solar energy) | Swiss Federal Office of Energy | roof area, suitability, yield | open use, attribution |
| Zoning, heritage and townscape inventories | Canton of Zurich | location, protection | open use |
| Official survey, grid areas | Canton of Zurich | footprints, parcels, grid operator | open use, attribution |
| Heat planning and thermal networks | Canton of Zurich and Swiss Federal Office of Energy | distance to district heating | open use (networks: attribution) |
| Energie Reporter | geoimpact AG and EnergieSchweiz | type of municipality | open use, attribution (CC BY 4.0) |
| Register of municipalities (mergers since 1999) | Federal Statistical Office | today's municipality for older figures | open use |
| Electricity tariffs | ElCom | price per kWh | open use |
| National Council elections, party shares by municipality | Federal Statistical Office | shown in the area profile, not in the model | open use, attribution (2019: commercial use on request) |
| Boundaries | swisstopo | maps | open use, attribution (© swisstopo) |

**Attribution.** Federal Statistical Office (FSO): Federal Register of Buildings and Dwellings, STATPOP and GWS from GEOSTAT,
register of municipalities, federal elections. Swiss Federal Office of Energy (SFOE): electricity production plants,
Sonnendach, thermal networks. Canton of Zurich: zoning, monuments, townscapes, grid areas, energy plan, cadastral survey via
geodienste.ch. ElCom: electricity tariffs. © swisstopo: swissBOUNDARIES3D. Energie Reporter
([energiereporter.ch](https://energiereporter.ch)), with geoimpact AG and EnergieSchweiz, licensed under CC BY 4.0. The
terms of opendata.swiss apply: <https://opendata.swiss/en/terms-of-use>.

Notebook 01 lists every source with publisher, licence, address and retrieval date, and checks each file against its
fingerprint.

## Privacy

The public data file holds every residential building's official building number, location and facts from the open
registers, and for buildings without PV the model's estimate: probability, rank, lead-strength class and the contributions of
nine themes. It holds no names and no address text. The building number (EGID) and the coordinates are themselves public in
the open building register (GWR), where an address can be looked up, so the app is in effect a public map of estimated
likelihoods to install. We chose to publish it this way for the course, and the app says on every page what the estimates are
and are not. We keep the building level, not the hectare, because a lead list needs the building. Use in production would need
a login with access rights and a data-protection check under the Swiss Federal Act on Data Protection (FADP, in German DSG).
`.gitignore` keeps files with "address", "adress", "_local"
or "_lokal" in their name and saved workspaces out of git, and the data check (`tests/check_data.py`) refuses a data file with
a column that could hold addresses.
