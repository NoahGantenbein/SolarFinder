# Modelling process: model rounds, candidates, validation and results

How we chose the app's model, round by round. The final model is fitted in [notebook 03](03_final_model.ipynb) and tested in
[notebook 04](04_evaluation.ipynb). Plan sections (e.g. plan 9.5) refer to our written model plan and E-numbers to our decision
log; both are kept in our project folder, not in this repository.

**AI-Disclaimer:** We used Claude Fable 5.2, Claude Opus 5.5 and GPT-6.2 Codex for developing, evaluating and improving all models. We supervised them, tried to understand all the code and what the model does, and which is best suited for our Solarfinder use case.

**Validation (all versions):** time-based, rolling forward. The validation years are the cut-offs on 31 Dec 2021, 2022 and 2023. The target is a first solar system in the following year. Each model trains on all earlier cut-offs from 2019 unless stated otherwise. The final test (cut-off 2024, systems built in 2025) is not part of these rounds.

**H (main metric from version 2):** lift in the top 5 % within each of the two building types we defined (1–2 dwellings, and 3 or more dwellings and other), averaged over the two types, without buildings demolished since. A lift of 2.9 means 2.9 times as many future adopters in our top 5 % list as in a list randomly including 5 % of the population.

**Selection metric:** In version 1 we chose by the top-5 % lift over all buildings, in versions 2 and 3 by H, and in version 4 we searched by average precision (AP) per building type, averaged. ¹ marks an H recomputed later from the stored predictions with the same function as the protocol values. These values did not influence any choice.

**Ensemble** means that several models are combined. Random forest and gradient boosting are ensembles of trees by themselves.

## Final choice: V22 for buildings, MA for areas

The app runs on **V22**: the average of the probabilities of a random forest (V07 settings) and a gradient boosting model (V11 settings), with 55 features. For the app, V22 was trained again with the same settings on all cut-offs from 2019 to 2024 and applied to today's buildings. The forecast per area is **MA**, the sum of the V22 probabilities per area, because no other area model beat it. All other models below were tried and not used. Why V22:

1. **Version 1:** averaging a random forest and gradient boosting (V19) gave the highest mean lift of all 20 configurations.
2. **Version 2:** V19 was cleaned. Six features that could leak the answer were removed (C-22 uses knowledge from after the cut-off, B-11 to B-15 hint at the year through missing values), and demolished buildings were left out of training. V22 also drops five municipal features from outside sources. It is 0.04 below V21 in H but simpler, and the rule fixed before the results (plan 9.5) takes the simpler model if it stays within 0.05 of V21.
3. **Versions 3 and 4:** new information, new tuning and other blends did not beat V22 in a way the tests could confirm. The only challenger, M-2, was 0.02 higher in H, but with a 95 % range of −0.18 to +0.23. Some version 4 models show a slightly higher H recomputed later (at most 2.94, T-3, among the models in competition; the pre-trained TabICLv2, out of competition, reached 3.08). These gaps are smaller than that range and did not count for the choice. TabICLv2 was out of competition by plan, because it is built for tables up to 48'000 rows and our training data has 410'000 to 818'000 rows per validation year. Version 4 ran after the final test (point 4), with its result known; like all rounds it validated on the cut-offs 2021 to 2023 only.
4. **Final test:** after the choice, V22 ran once on the systems built in 2025 and reached H 2.82, close to its validation years. V19 reached 2.91 there, but the test was run to measure V22, not to choose again.

## Version 1: three course methods, 20 configurations

Tuning: a manual grid fixed in the plan before any result (16 configurations over three methods, budget 20), chosen by the top-5 % lift over the three years. V17 and V18 vary only the training window, V19 and V20 combine the best random forest (V07) and gradient boosting (V11). 66 features.

| ID | Model | Ensemble | Hyperparameters | Tuning | Lift all, mean (2021, 2022, 2023) | H, mean (2021, 2022, 2023) | AUC | Decision |
|---|---|---|---|---|---|---|---|---|
| V01 | Decision tree (DecisionTreeClassifier) | no | depth 4, min leaf 2'000 | manual grid | 2.00 (1.90, 1.99, 2.12) | – | 0.674 | not chosen |
| V02 | Decision tree (DecisionTreeClassifier) | no | depth 6, min leaf 1'000 | manual grid | 2.22 (2.10, 2.21, 2.34) | 2.09 (2.11, 2.20, 1.96) ¹ | 0.682 | not chosen |
| V03 | Decision tree (DecisionTreeClassifier) | no | depth 10, min leaf 500 | manual grid | 2.17 (2.33, 2.07, 2.10) | 2.13 (2.37, 2.02, 2.00) ¹ | 0.659 | not chosen |
| V04 | Random forest (RandomForestClassifier) | no | depth 12, max features sqrt, row share 0.25, min leaf 200, trees 300 | manual grid | 2.77 (2.74, 2.91, 2.65) | 2.59 (2.66, 2.72, 2.40) ¹ | 0.705 | not chosen |
| V05 | Random forest (RandomForestClassifier) | no | depth none, max features sqrt, row share 0.25, min leaf 200, trees 300 | manual grid | 2.79 (2.82, 2.93, 2.63) | 2.58 (2.75, 2.66, 2.34) ¹ | 0.706 | not chosen |
| V06 | Random forest (RandomForestClassifier) | no | depth none, max features sqrt, row share 0.25, min leaf 50, trees 300 | manual grid | 2.78 (2.74, 2.94, 2.66) | 2.72 (2.94, 2.72, 2.51) ¹ | 0.703 | not chosen |
| V07 | Random forest (RandomForestClassifier) | no | depth none, max features 0.3, row share 0.25, min leaf 200, trees 300 | manual grid | 2.81 (2.82, 2.94, 2.67) | 2.68 (2.86, 2.69, 2.50) ¹ | 0.708 | not chosen |
| V08 | Random forest (RandomForestClassifier) | no | depth none, max features 0.3, row share 0.25, min leaf 50, trees 300 | manual grid | 2.72 (2.84, 2.72, 2.59) | 2.56 (2.77, 2.52, 2.39) ¹ | 0.700 | not chosen |
| V09 | Gradient boosting (HistGradientBoostingClassifier) | no | learning rate 0.1, iterations 200, leaves 15, min leaf 200 | manual grid | 2.73 (2.53, 2.86, 2.80) | 2.70 (2.90, 2.71, 2.48) ¹ | 0.708 | not chosen |
| V10 | Gradient boosting (HistGradientBoostingClassifier) | no | learning rate 0.1, iterations 200, leaves 31, min leaf 200 | manual grid | 2.63 (2.60, 2.66, 2.63) | 2.40 (2.25, 2.42, 2.54) ¹ | 0.701 | not chosen |
| V11 | Gradient boosting (HistGradientBoostingClassifier) | no | learning rate 0.05, iterations 400, leaves 15, min leaf 200 | manual grid | 2.88 (2.90, 3.02, 2.72) | 2.66 (2.74, 2.83, 2.41) ¹ | 0.712 | not chosen |
| V12 | Gradient boosting (HistGradientBoostingClassifier) | no | learning rate 0.05, iterations 400, leaves 31, min leaf 200 | manual grid | 2.68 (2.57, 2.80, 2.67) | 2.57 (2.65, 2.62, 2.43) ¹ | 0.707 | not chosen |
| V13 | Gradient boosting (HistGradientBoostingClassifier) | no | learning rate 0.05, iterations 400, leaves 31, min leaf 1'000 | manual grid | 2.75 (2.59, 2.90, 2.75) | 2.55 (2.64, 2.58, 2.44) ¹ | 0.706 | not chosen |
| V14 | Gradient boosting (HistGradientBoostingClassifier) | no | learning rate 0.05, iterations 400, leaves 63, min leaf 1'000 | manual grid | 2.73 (2.80, 2.72, 2.67) | 2.54 (2.51, 2.62, 2.50) ¹ | 0.702 | not chosen |
| V15 | Gradient boosting (HistGradientBoostingClassifier) | no | L2 1, learning rate 0.03, iterations 800, leaves 31, min leaf 200 | manual grid | 2.70 (2.50, 2.91, 2.70) | 2.69 (2.79, 2.73, 2.54) ¹ | 0.710 | not chosen |
| V16 | Gradient boosting (HistGradientBoostingClassifier) | no | learning rate 0.1, depth 3, iterations 300, leaves none, min leaf 200 | manual grid | 2.83 (2.88, 2.89, 2.71) | 2.76 (3.19, 2.68, 2.41) ¹ | 0.714 | not chosen |
| V17 | Gradient boosting (HistGradientBoostingClassifier) (latest cut-off only) | no | learning rate 0.05, iterations 400, leaves 15, min leaf 200 | none, V11 settings | 2.61 (2.47, 2.70, 2.67) | 2.60 (2.61, 2.71, 2.48) ¹ | 0.704 | not chosen |
| V18 | Gradient boosting (HistGradientBoostingClassifier) (two latest cut-offs) | no | learning rate 0.05, iterations 400, leaves 15, min leaf 200 | none, V11 settings | 2.81 (2.90, 2.86, 2.66) | 2.62 (2.74, 2.55, 2.56) ¹ | 0.710 | not chosen |
| V19 | Average of V07 and V11 | yes, average of probabilities (soft voting) | RF as V07, GB as V11 | none, best setting per method | 2.93 (2.92, 3.08, 2.78) | 2.88 (3.25, 2.88, 2.51) ¹ | 0.715 | chosen in version 1 (E-028), replaced by V22 in version 2 |
| V20 | Stacking of V07 and V11 | yes, StackingClassifier as in class (cv=5, logistic regression on top) | RF as V07, GB as V11, defaults | none | 0.69 (0.03, 0.07, 1.96) | 0.65 (0.05, 0.17, 1.73) ¹ | 0.391 | not chosen, fails the minimum (beat the strongest baseline every year) |

## Version 2: cleaner data and building blocks, chosen by H (plan section 9)

Model: average of probabilities (soft voting) of a random forest (settings of V07) and gradient boosting (settings of V11) unless stated. No new tuning. Each configuration changes only the building blocks listed.

| ID | Change | Model | Features | Lift all, mean | H, mean (2021, 2022, 2023) | Decision |
|---|---|---|---|---|---|---|
| V19 | V19 from version 1, baseline | RF + GB | 66 | 2.93 | 2.88 (3.25, 2.88, 2.51) | baseline |
| V21 | 6 features removed (C-22, B-11 to B-15) and demolished buildings left out of training | RF + GB | 60 | 2.85 | 2.91 (3.37, 2.79, 2.59) | not chosen |
| V28 | 6 features removed (C-22, B-11 to B-15) and demolished buildings left out of training, gradient boosting only | GB only (V11 settings) | 60 | 2.79 | 2.73 (2.99, 2.68, 2.51) | not chosen |
| V23 | 6 features removed (C-22, B-11 to B-15) and demolished buildings left out of training, drifting features as rank within each cut-off | RF + GB | 60 | 2.80 | 2.91 (3.28, 2.79, 2.65) | not chosen |
| V24 | 6 features removed (C-22, B-11 to B-15) and demolished buildings left out of training, plus 2 market saturation features | RF + GB | 62 | 2.85 | 2.79 (3.13, 2.78, 2.46) | not chosen |
| V27 | 6 features removed (C-22, B-11 to B-15) and demolished buildings left out of training, only the two latest cut-offs | RF + GB | 60 | 2.77 | 2.87 (3.37, 2.69, 2.55) | not chosen |
| V25 | 6 features removed (C-22, B-11 to B-15) and demolished buildings left out of training, separate models per building type | RF + GB, separate pair per building type | 60 | 2.85 | 2.70 (2.85, 2.71, 2.54) | not chosen |
| V26 | 6 features removed (C-22, B-11 to B-15) and demolished buildings left out of training, separate models per building type, drifting features as rank within each cut-off | RF + GB, separate pair per building type | 60 | 2.86 | 2.71 (2.81, 2.70, 2.63) | not chosen |
| V22 | 6 features removed (C-22, B-11 to B-15) and demolished buildings left out of training, without group E (5 municipal features from outside sources) | RF + GB | 55 | 2.85 | 2.87 (3.37, 2.75, 2.49) | **final model**, chosen by plan 9.5, confirmed in E-037 |

## Version 3: trying to add new information on top of V22

Model and settings as V22, no new tuning. A candidate replaces V22 only if the lower bound of the 95 % range of H minus H(V22) is above 0 (paired bootstrap over buildings).

| ID | Change | Model | Features | H, mean (2021, 2022, 2023) | H minus V22 (95 % range) | Decision |
|---|---|---|---|---|---|---|
| V31 | plus group F (party strengths, median income in Zurich city districts, electricity tariff change) | RF + GB | 64 | 2.73 (3.13, 2.54, 2.51) | -0.147 (-0.273 to -0.029) | rejected, V22 stays |
| V32 | plus party strengths only | RF + GB | 60 | 2.83 (3.19, 2.77, 2.52) | -0.043 (-0.156 to +0.074) | rejected, V22 stays |
| V33 | plus tariff change as rank | RF + GB | 57 | 2.79 (3.43, 2.63, 2.31) | -0.082 (-0.176 to +0.018) | rejected, V22 stays |
| V34 | random forest part of V22 only (no retraining) | RF only (V07 settings) | 55 | 2.71 (3.01, 2.73, 2.39) | -0.164 (-0.291 to -0.038) | rejected, V22 stays |

## Version 4: rounds 0 to 4 and model M

Search metric: AP per building type, averaged. Rounds 1 to 3 lead by fixed rules to exactly one challenger. Only that challenger is then tested on H against V22 (plan 12.10).

### Round 0: baselines

| ID | Model | Ensemble | Hyperparameters | Tuning | AP, mean (2021, 2022, 2023) | H, mean (2021, 2022, 2023) | AUC | Role |
|---|---|---|---|---|---|---|---|---|
| B01 | Rule of thumb from the proposal: single-family houses first, then largest footprint | no | – | none | 0.0236 (0.0141, 0.0267, 0.0299) | 1.41 (1.53, 1.32, 1.38) | 0.632 | baseline, later dropped from the benchmarks of notebook 04 |
| B02 | Strongest single feature | no | one feature | none | 0.0227 (0.0135, 0.0250, 0.0295) | 1.58 (1.68, 1.48, 1.58) | 0.593 | baseline |
| B03 | Two-feature rule: single-family house, 11 to 30 years old | no | – | none | 0.0207 (0.0122, 0.0234, 0.0265) | 1.27 (1.23, 1.25, 1.33) | 0.566 | baseline |
| B04 | Decision tree as in class (DecisionTreeClassifier) | no | depth 4, min leaf 2'000 | none | 0.0261 (0.0182, 0.0301, 0.0302) | 1.91 (2.27, 1.88, 1.58) | 0.666 | baseline |
| B05 | Logistic regression (pipeline of our project scripts) | no | C 1.0 | GridSearchCV over the three time folds, C in 0.01, 0.1, 1, 10, by AP | 0.0325 (0.0207, 0.0374, 0.0394) | 2.58 (2.84, 2.47, 2.44) | 0.695 | baseline |
| V22 | V22, current model: average of RF (V07) and GB (V11) | yes, soft voting | RF as V07, GB as V11 | none | 0.0371 (0.0238, 0.0431, 0.0444) | 2.87 (3.37, 2.75, 2.49) | 0.709 | reference, final model |

### Round 1: new feature groups

Model and settings as V22 (RF + GB, soft voting), no tuning. A group is kept only if both of these hold (plan 12.5, made stricter before the run by its addendum 13): its gain in AP over V22, averaged over the three years, is larger than one standard error of the paired difference to V22, and the gain is positive in at least two of the three years. The standard error comes from a bootstrap over the 234 areas with 1'000 draws. The first condition was added because a review estimated that with five groups about two would pass the old rule (above V22 on average and in two of the three years) by chance alone. The price is that a group with a small real gain can fail.

| ID | Change | Features | AP, mean (2021, 2022, 2023) | H, mean (2021, 2022, 2023) | AUC | Decision |
|---|---|---|---|---|---|---|
| V41 | plus G1 plot (parcel size, built share, residential buildings and PV on the same plot) | 59 | 0.0381 (0.0231, 0.0442, 0.0471) | 2.83 (3.09, 2.84, 2.55) ¹ | 0.716 | group kept for rounds 2 to 4, not in the final model |
| V42 | plus G2 neighbourhood by distance and age of nearby systems | 64 | 0.0374 (0.0230, 0.0438, 0.0453) | 2.79 (3.07, 2.73, 2.56) ¹ | 0.709 | group not kept ² |
| V43 | plus G3 finer hectare data (age groups, household size, recent movers, large flats) | 60 | 0.0371 (0.0225, 0.0441, 0.0448) | 2.81 (3.20, 2.74, 2.50) ¹ | 0.708 | group not kept |
| V44 | plus G4 ratios at the building (roof and yield per dwelling, flat roof) | 60 | 0.0370 (0.0237, 0.0422, 0.0452) | 2.82 (3.11, 2.81, 2.55) ¹ | 0.709 | group not kept |
| V45 | plus G5 ownership and property sales in the municipality | 58 | 0.0366 (0.0229, 0.0426, 0.0443) | 2.77 (3.18, 2.75, 2.38) ¹ | 0.710 | group not kept |
| V46 | plus all kept groups (equals V41) | 59 | – | – | – | not rerun (equals V41) |

² V42 against V22: a gain in AP of +0.00026 (2021 −0.00084, 2022 +0.00066, 2023 +0.00096) with a standard error of 0.00047, so 0.55 standard errors, and a 95 % range of −0.00071 to +0.00112 that includes 0. The second condition holds, the first does not: the gain is too small to tell apart from chance. For comparison, V41 gained +0.00102 with a standard error of 0.00059 (1.74 standard errors). Our reading, not tested: systems nearby are among the strongest signals in the literature, but V22 already knew the neighbourhood per hectare and per municipality, so the new rings by distance probably added little information (report in our project folder).

### Round 2: hyperparameter search

One search per model type over the three time folds, by AP. The setting carried to round 3 is the simplest within one standard error of the best (one-standard-error rule, plan 12.3), so it need not be the one with the highest AP. Every point with its settings is in a CSV file in our project folder. H exists only for the best eight points per search, whose predictions were stored.

| Search | Model and search space | Points | Best by AP | Carried to round 3 (AP): settings | H of that setting | H of best eight |
|---|---|---|---|---|---|---|
| S-RF | Random forest, 300 trees. GridSearchCV, 45 combinations: min leaf 50, 100, 200, 400, 800 × max features 0.15, 0.3, 0.5 × row share 0.1, 0.25, 0.5 | 45 | S-RF-24 (0.0370) | **S-RF-25** (0.0367): max features 0.3, row share 0.25, min leaf 800, trees 300 | 2.68 ¹ | 2.68 to 2.76 ¹ |
| S-GB | Gradient boosting (HistGradientBoostingClassifier). RandomizedSearchCV, 40 draws plus up to 10 at the edge: learning rate 0.03 to 0.2 (log), leaves 8 to 64, min leaf 50 to 2'000, L2 0.01 to 100 (log), max features 0.3 to 1. Trees by early stopping on the last training cut-off (AP, patience 30, at most 1'500) | 56 | S-GB-44 (0.0398), from the first run (see below) | **S-GB-22** (0.0388): L2 0.047, learning rate 0.0466, max features 0.875, leaves 8, min leaf 1'978, trees per fold by early stopping 29/118/193 | 2.84 ¹ | 2.68 to 2.92 ¹ |
| S-XGB | XGBoost (XGBClassifier). RandomizedSearchCV, 30 draws plus up to 10 at the edge: learning rate 0.02 to 0.1 (log), depth 3 to 8, min child weight 1 to 20, row share 0.5 to 1, column share per node 0.3 to 1, L2 0.1 to 100 (log). Early stopping as for gradient boosting | 40 | S-XGB-40 (0.0398) | **S-XGB-22** (0.0394): column share per node 0.334, learning rate 0.0759, depth 4, min child weight 12.1, L2 0.161, row share 0.973, trees per fold by early stopping 73/97/117 | 2.90 ¹ | 2.86 to 2.94 ¹ |

The 6 points S-GB-41, S-GB-42, S-GB-43, S-GB-44, S-GB-45, S-GB-46 exist only in the first gradient boosting run, before early stopping was corrected (found in a review). S-GB-42 was chosen in that run and is replaced by S-GB-22.

### Round 3: single models and blends

Built from the settings carried over from round 2, no new tuning. The challenger is chosen by the one-standard-error rule in the order single model, average, rank average, stacking (plan 12.7).

| ID | Model | Ensemble | AP, mean (2021, 2022, 2023) | H, mean (2021, 2022, 2023) | AUC | Decision |
|---|---|---|---|---|---|---|
| E-RF | Random forest alone (S-RF-25) | no | 0.0367 (0.0240, 0.0440, 0.0422) | 2.68 (2.96, 2.67, 2.42) ¹ | 0.709 | not challenger |
| E-GB | Gradient boosting alone (S-GB-22) | no | 0.0388 (0.0225, 0.0453, 0.0486) | 2.84 (2.85, 2.89, 2.79) ¹ | 0.715 | not challenger |
| E-XGB | XGBoost alone (S-XGB-22) | no | 0.0394 (0.0234, 0.0458, 0.0491) | 2.90 (3.16, 2.90, 2.66) ¹ | 0.718 | not challenger |
| M-2 | Average of RF and GB | yes, soft voting | 0.0394 (0.0247, 0.0458, 0.0476) | 2.89 (3.02, 3.01, 2.65) ¹ | 0.715 | **challenger**, fails the acceptance rule, V22 stays (E-045) |
| M-3 | Average of RF, GB and XGB | yes, soft voting | 0.0399 (0.0243, 0.0463, 0.0490) | 2.93 (3.21, 2.90, 2.67) ¹ | 0.718 | not challenger |
| R-2 | Rank average of RF and GB | yes, mean rank per cut-off | 0.0383 (0.0247, 0.0452, 0.0451) | 2.85 (2.96, 2.97, 2.61) ¹ | 0.715 | not challenger |
| R-3 | Rank average of RF, GB and XGB | yes, mean rank per cut-off | 0.0389 (0.0254, 0.0454, 0.0459) | 2.89 (3.16, 2.89, 2.61) ¹ | 0.717 | not challenger |
| T-2 | Stacking of RF and GB | yes, stacking by hand in time order (logistic regression on earlier predictions) | 0.0390 (0.0247, 0.0457, 0.0467) | 2.87 (2.96, 3.01, 2.63) ¹ | 0.715 | not challenger |
| T-3 | Stacking of RF, GB and XGB | yes, stacking by hand in time order (logistic regression on earlier predictions) | 0.0398 (0.0246, 0.0461, 0.0487) | 2.94 (3.26, 2.89, 2.67) ¹ | 0.718 | not challenger |

Acceptance test of M-2 against V22 (plan 12.10): H minus H(V22) +0.02 with a 95 % range of −0.18 to +0.23. The lower bound is below 0, so V22 stays (report in our project folder).

### Round 4: pre-trained model, out of competition

TabICLv2 reads training rows as context and is not trained on our data. The context is all adopters of the two latest training cut-offs plus random non-adopters, five draws averaged. GB-10 is gradient boosting (settings S-GB-22) trained on the same small contexts, for a fair comparison (plan 12.8).

| ID | Model | Hyperparameters | Tuning | AP, mean (2021, 2022, 2023) | H, mean (2021, 2022, 2023) | AUC |
|---|---|---|---|---|---|---|
| F-10 | TabICLv2 (TabICLClassifier), context 10'000 rows | 8 passes, KV cache | none (pre-trained) | 0.0383 (0.0238, 0.0448, 0.0462) | 3.08 (3.51, 2.94, 2.80) ¹ | 0.719 |
| F-50 | TabICLv2 (TabICLClassifier), context 50'000 rows | no setting ran (GPU memory) | none (pre-trained) | – | – | – |
| GB-10 | Gradient boosting on the F-10 contexts | L2 0.047, learning rate 0.0466, max features 0.875, leaves 8, min leaf 1'978 | none, S-GB-22 | 0.0340 (0.0231, 0.0430, 0.0358) | 2.54 (2.82, 2.83, 1.98) ¹ | 0.692 |

### Model M: expected first installations per area

Model M predicts numbers per area, so H does not apply. The selection metric is the distribution error: half the sum of the absolute differences between predicted and actual share per area, read as the share of installations that fell in other areas than predicted (lower is better). A candidate B replaces A only if it beats A and the best baseline in every year and the 95 % range of the difference excludes 0 (plan 12.11).

Names elsewhere: MA is `model_m` in the reference files of notebook 04, "Sum of probabilities (app)" in notebook 04 and its chart 4, and "Area forecast" in the app and the project documentation. Notebook 04 calls MB-klein "Poisson regression, 2 features", MB-voll "Poisson regression, 7 features" and MC "Gradient boosting, 7 features". The IDs MB-klein (small) and MB-voll (full) keep the German names of the project run, under which `reference/column_names.csv` lists them.

| ID | Model | Hyperparameters | Tuning | Distribution error, mean (2021, 2022, 2023) | Lift of top fifth of areas | Decision |
|---|---|---|---|---|---|---|
| MA | A: sum of building probabilities of V22 per area | – | none | 0.129 (0.149, 0.117, 0.121) | 1.47 | **final area model**, no B candidate met the rule |
| MB-klein | B small: Poisson regression on the area rate relative to the canton | alpha 0.1, 2 features | none, fixed | 0.135 (0.161, 0.126, 0.117) | 1.46 | not chosen |
| MB-voll | B full: as B small, standardised | alpha 0.1, 7 features | none, fixed | 0.132 (0.157, 0.120, 0.120) | 1.47 | not chosen |
| MC | C: shallow gradient boosting with Poisson loss | learning rate 0.05, loss poisson, depth 2, iterations 200, min leaf 20 | none, fixed | 0.136 (0.166, 0.118, 0.124) | 1.40 | not chosen |
