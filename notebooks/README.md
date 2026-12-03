# Notebooks: the pipeline behind the app

Run in this order, in an environment built from `requirements.txt` in this folder (Python 3.12):

| Notebook | What it does |
|---|---|
| `01_raw_data_retrieval.ipynb` | Downloads the open data, or checks files already there against their recorded fingerprints |
| `02_feature_engineering.ipynb` | Cleans, joins and prepares the data; builds the features at each reference date |
| `03_final_model.ipynb` | Fits the final model, ranks today's buildings and writes `../data/solarfinder.parquet` for the app |
| `04_evaluation.ipynb` | Final test, benchmarks and the charts for the slides (saved to `../docs/figures/`) |

> **Status (3 Dec 2026):** the notebooks are being added in the next steps of the project.
