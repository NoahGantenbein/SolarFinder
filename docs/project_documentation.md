# Solarfinder: project documentation

Group 2, Business Analytics & Data Science Applications, University of St. Gallen, autumn 2026.

This document explains what we built, how, what we found and where the limits are. The [README](../README.md) covers running the
app and the notebooks, updating them for a new year, the data sources and privacy. Every number here comes from a file our code
wrote: the notebook outputs, the data file `data/solarfinder.parquet`, the tables in `notebooks/reference/` and
`notebooks/results/`, and the chart data in `docs/figures/`. The few figures that come from our project run instead are marked
as such.

## What we built and for whom

Solarfinder is a Streamlit app for the sales and marketing teams of solar installers and energy utilities in the canton of
Zurich. It ranks every residential building without solar panels by how likely it is to get a first photovoltaic (PV) system in
the next twelve months. Today these are 190'490 buildings. Sales gets lead lists with a map, a page per building with the
reasons behind its rank and a first calculation for the owner, a customer list, a deal pipeline with the value of each deal, and a
calendar. Marketing gets a table of areas with expected first installations, audiences, and campaigns on eight channels with
the potential customers a budget reaches, their spend by month and their cost against the value of the deals their recipients
opened.

Our professor asked us to design the interface for the most value and to show which model serves which part of it. The app
uses open government data only and knows buildings, not people: it measures who is likely to install, not whether a call
changes that.

## Why it matters

Solar panels have become more and more important in Switzerland in recent years: because of the energy crisis, but also for
climate protection and the climate targets the country has set itself, among them targets for the emissions of buildings. Many
companies now offer solar systems in Switzerland and compete in the same market. Many pick their leads by rules of thumb, such
as the largest roof first or single-family houses first. In practitioner interviews with utilities, owners and planners, roof
size came up as the usual way to pre-select buildings, and our mini proposal combined both into one rule: single-family houses
first, then the largest building footprint. On the validation years, the top 5% of this rule of thumb held 1.41 times as many
buildings that installed as a random pick, against 2.87 for our model (H, see notebooks/modelling_process.md, B01). In a market
that is slowly becoming saturated, finding qualified leads quickly matters all the more.

This is where Solarfinder comes in: it tells sales whom to contact first and marketing where a campaign is likely to reach
buyers. For an installer the business case is simple. A contact pays off when what it is likely to bring is worth more than
what the contact costs, and what it brings depends on how likely the owner is to install, how many of these owners the
installer wins and the margin on a system. The app supplies the first part, the adoption rate of each lead-strength class, and
the cost per potential customer of a campaign. The installer adds the rest: under "Does it pay off?" on the campaign page they
enter what one won deal is worth to them, and the app shows how many deals the campaign must win to break even and what share
of the potential customers that is. The model measures who is likely to install, not whether a contact changes that (see the
limits below).

## How we went about it

Four notebooks carry the work, run in the order 01, 02, 04, 03, because notebook 03 needs the adoption rates of notebook 04.

### Getting the data ([notebook 01](../notebooks/01_raw_data_retrieval.ipynb))

We retrieved 21 open data sources with 76 files and 3.4 GB, from federal offices, the canton and the city of Zurich, ElCom,
swisstopo and the Energie Reporter. Twelve feed the model, four give facts the app shows, and five we tested but use nowhere.
The notebook records a fingerprint for every file (a sha256 checksum that changes when one byte changes), so a reader can tell
whether they hold exactly our data.

What we learned: open data can carry a project like this, but each publisher has its own formats and terms, and some allow
commercial use only on request. Some things are not open at all, such as the feed-in tariffs per grid operator.

### Building the features ([notebook 02](../notebooks/02_feature_engineering.ipynb))

Notebook 02 links the sources over the building and builds one row per residential building without PV for each reference date,
31 December of 2019 to 2024. The target is whether the building got its first PV system in the next calendar year. Each row
holds 55 features about the building, its roof, its plot, its neighbourhood and its municipality. These rows number 1'230'116,
and the last cell confirms that all 60 columns match our project run exactly. A last block builds the same features for today's
buildings.

What we learned: linking is the hard part. PV systems reach a building only through the building number in the PV register, and
roofs from the federal roof cadastre (Sonnendach) only through the footprints of the cadastral survey. Time matters too. A
feature may only use what was known at its reference date, so each date uses the hectare statistics (counts per 100 m by 100 m
square) of the year before, as the app must. Features that exist only for recent years made the model learn the year instead of
the building, so we removed them.

### Testing the model ([notebook 04](../notebooks/04_evaluation.ipynb))

The model rounds that chose our model, V22, validated only on the reference dates 2021 to 2023, each predicted from earlier
years: a walk-forward (time-series) validation over reference dates. An early prototype in November 2026, outside this
repository, had already been scored on 2025 in two rounds (four models); the idea to average a forest and a boosting model came
from it. The model rounds that chose V22 did not use 2025. The year 2025 served as the temporal final test on 1 December 2026.
The model had learned from the reference dates 2019 to 2023 and ranked the 195'939 buildings of 31 December 2024, and we
recorded its predictions before looking at the 3'901 first installations of 2025. After the test we used 2025 again (see the
decisions below), so it is no longer an untouched test year. Notebook 04 refits the model, matches the recorded predictions
exactly and re-scores the recorded predictions of four benchmarks, which were fitted in the project's working scripts, not in
this repository. How the models and benchmarks were tuned and chosen, round by round, is described in
[notebooks/modelling_process.md](../notebooks/modelling_process.md).

Our main measure H is the lift in the top 5% within each of two building types, (a) one or two dwellings and (b) three or more
dwellings and other, averaged over the two. Lift says how many times as often the top-ranked buildings installed as an average
building, so 1 is a random pick. Ranges in brackets are 95% ranges from a cluster bootstrap over the canton's 234 areas. They
cover the choice of areas, not the change between years: learned each time only from earlier reference dates, V22 reached H 2.75
on the installations of 2023, 2.49 on those of 2024 and 2.82 on those of 2025.

| Model | H (fresh) | Lift in the top 5%, all buildings (fresh) |
|---|---|---|
| Solarfinder model (V22) | 2.82 (2.49 to 3.14) | 2.89 (2.62 to 3.17) |
| Logistic regression | 2.70 | 2.35 |
| Strongest single feature (zoning) | 1.61 | 1.88 |
| Decision tree | 1.42 | 1.89 |
| Two-feature rule | 1.26 | 1.83 |

*Fresh*: the models learned up to 2023, the year before the ranking. The AUC, the chance that a building that installed is
ranked above one that did not, was 0.69 for our model and 0.68 for the logistic regression.

What we learned: the model clearly beats every simple rule we tested. The logistic regression of the course, our linear
baseline, comes close on H. The difference of 0.12 ranges from −0.27 to 0.39, so on H we cannot call our model better. Over all
buildings the lift difference is 0.53 (0.28 to 0.75) in our favour. The first 1'000 buildings of the canton's list, without new
builds, held 71 first installations in 2025, 3.6 times a random pick. In the app's real situation the model is one year older,
because the PV register reports late, and H drops to 2.54 (2.18 to 2.89). The logistic regression then reaches 2.53, level with
our model, and without new builds it is ahead, 2.56 against 2.46. Our model's clear advantage is the one list for the whole
canton (the order "Rank overall" in the app), where its lift stays 0.33 higher one year old (0.02 to 0.58).

The expected numbers were weaker. Each lead-strength class gets the adoption rate it had in an earlier year: the share of its
buildings that got a first PV system from any installer. In the app's situation, 85 first installations happened in 2025 for
every 100 expected, 77 for buildings with one or two dwellings and 122 for the larger ones. Over all classes the gap is the
market level: the rates of 2023 that this situation uses expected 2.36 first installations per 100 buildings, and 2.01
happened. The market had fallen from 2.52 first installations per 100 buildings in 2024 to 2.01 in 2025.

Within a class the model keeps separating. In the largest class, the bottom 80% of the houses with one or two dwellings, the
fifth with the lowest probabilities got 0.50 first installations per 100 buildings in 2025 and the fifth with the highest
2.97, while one rate per class gave all of them 1.88. So since App 5.1 each building carries its class rate weighted by its
probability within the class. Every class keeps its total, and in the final test this fit the areas and the building types by
construction period clearly better than one rate per class.

For marketing, the app shares the canton's expected number out to areas by the sum of building probabilities. In 2025 that put
12.5% of the installations in the wrong areas (11.1% to 13.8%). Three other area models and three simple numbers a team could
look up, like each area's rate of the last three years, did about as well, between 12.6% and 13.5%. Only the size of the area
alone was clearly worse, at 20.0%.

### The final model and the data file ([notebook 03](../notebooks/03_final_model.ipynb))

Notebook 03 fits the final model, V22, on the reference dates 2019 to 2024. V22 averages the probabilities of a random forest
and a gradient boosting model from scikit-learn. It ranks the residential buildings of the building register of 18 November
2026 that the PV register of 12 November 2026 shows without a system, including 631 of the 845 buildings built in 2026 (the
other 214 already have PV).

Each building gets a rank within its type and a lead-strength class, from Top 1% to Other, and each class gets the adoption
rate that notebook 04 measured in the app's situation. For every lead the notebook computes reasons with SHAP, a method that
splits one prediction into the contributions of its features, against 300 comparison buildings, summed into nine themes such as
roof, building age and solar installations nearby. Everything goes into `data/solarfinder.parquet`: 220'814 rows, one per
residential building, 17 MB, no address text.

What we learned: complete data beat fresh data. The current year is only partly reported, and learning from it brought no
reliable gain when we tried, so the model learns from complete years and the app shows this year's new installations nearby
only as a signal.

### How the app uses the results

The app runs no model. It reads the data file once, keeps it in memory for all visitors and then only filters, sums and draws,
which keeps it fast. Expected numbers add up each building's adoption rate: the rate of its class, weighted by the building's
probability within the class, so that every class keeps its measured total. Whole areas use the area forecast instead, on Areas
and in the area tiles of the marketing home, and for one area of 300 buildings or more the two differ by less than 4%. In the
lists, lead strength ranks a building within its type in the territory the user chooses, or in the whole canton if none is
chosen, because a team works in its territory and needs a top group there. The adoption rates stay those of the canton's
classes. On a campaign plan the expected number is called potential customers reached: the likely buyers among the contacts,
from any installer, not the ones the campaign wins over. A campaign leaves out buildings that already have a deal and the
recipients of other running or planned campaigns, so that a deal counts for one campaign only. Flyers, ads and bill inserts
cannot be aimed at single buildings, so for them the plan takes a random pick of the target as its contacts, in every figure,
in the export and at launch.

The four charts for our slides are in `docs/figures/`, each PNG next to a CSV of its numbers, drawn by notebook 04.

## What we learned overall

Start from the decision, not from the model. Thinking the interface through before the final test changed the model: classes
and measures per building type, observed adoption rates instead of raw probabilities, and new builds kept but marked.

Fix the rules before you look. We froze a model plan with target, split, main measure, benchmarks and a budget before computing
results, and V22 was fixed before the final test. After the test we used 2025 again, openly: for the repeated benchmarks, the
level of the expected numbers, the rate per building and the decision to drop the range. A fourth model round also ran with the
test result known; like all rounds it validated on 2021 to 2023 only, and its challenger, whose rule was fixed in advance,
failed, so V22 stayed. So 2025 is no longer an untouched test year.

More was not better. New features, a search over settings, mixtures of models and stacking did not beat the plain average of
two tree ensembles by a margin we could trust. With a rare event and features about buildings rather than owners, the signal
has a ceiling.

Markets move. The ranking still worked in 2025, but the share of buildings that installed fell by about a fifth. Up to
version 5.3 the app showed totals with a range for that reason. Since version 5.4 it shows the expected number alone, because
the range was narrower than the true uncertainty (see the limits below) and did not change a sales or marketing decision.

Some features should stay out even when they work. The share of foreign residents in a hectare separated installations more
strongly than almost any other feature. Using it would nudge sales teams to avoid neighbourhoods by the origin of the people
living there, so we decided before comparing models to keep it out of the app's model. Related features still carry part of
that pattern. The app still shows the party shares of the National Council election per municipality, in a collapsed box on
Areas: they describe a municipality's electorate, are no feature of the model and say nothing about an owner.

## Our decisions in brief

This section only summarises our decision log. The full log, with the alternatives we weighed and the reasons for each choice,
is kept in German in our project folder, and we are glad to give access to it on request.

### Inherited decisions

Every earlier choice from the proposal and the prototype got its own entry and was confirmed, changed or dropped. We kept the
target, a first PV system in the calendar year after the reference date. We dropped building permits, which are published only
for recent years and which most solar systems do not need, and a second model for system size, because the roof potential
estimates it.

### Test lock, final test and model choices

We chose models only on the reference dates 2021 to 2023, each predicted from earlier years (walk-forward validation), and kept
2025 for the temporal final test. Only the early prototype had been scored on 2025 before (see Testing the model). The first
round compared decision trees, random forests and gradient boosting within a fixed budget and chose V19, the average of the best
forest and the best boosting model. A second plan, shaped by the interface, led to V22 with 55 features. A third round tested
new features under a stricter rule, and none was accepted. In the final test on 1 December 2026 V19 scored slightly higher on H
than V22, but the plan's rule had fixed V22 before the test, so we kept it. Afterwards we lifted the lock for the final model
and the app, and used 2025 again: for the repeated benchmarks of 3 December 2026 (E-043), the level of the expected numbers
(E-042), the rate per building (E-060) and dropping the range (E-064). A fourth model round ran with the test result known but
validated, like all rounds, on 2021 to 2023 only; no challenger qualified (E-045). Methods beyond the course, such as SHAP and
the cluster bootstrap, each got a written reason. Every round with its candidates, settings and results is listed in
[notebooks/modelling_process.md](../notebooks/modelling_process.md).

### Sources tested but not used

Five sources stayed out of model and app, among them municipal figures on income, wealth and electric cars, federal votes and
the Energy City label. Election results were tested as features and not accepted, and the app shows them only in the area
profile.

### Expected numbers

An independent test of the app showed that the two ways of computing expected numbers can disagree for the same area, so the
area forecast now appears only where whole areas are compared, on Areas and in the area tiles of the marketing home, under its
own name. The level is the calendar year 2025. A rule written before the test would have raised the numbers while the market
fell, so we chose the full year and recorded this as a deviation from the plan.

### The app's redesigns

Versions 0.1 to 3.8 were built in our project folder between 21 November and 3 December 2026. Version 1 was a full draft with
every function, version 3 added separate home pages for sales and marketing, and version 3.6 switched from the test year to the
stock of 31 December 2025. Version 4 moved into this repository, dropped the page about the model and starts with demo data, and
version 4.2 switched to today's buildings. Version 5 followed a full review: the same number reads the same on every page, the
map moved into Leads, and Audiences works like Campaigns. Version 5.2 added money to the CRM: each deal is worth the system
price at its size by the price study, without VAT, until the user enters a figure of their own. We chose what the installer
takes in, not the owner's price: the VAT goes to the tax office, and the federal one-off payment and the tax saving go to the
owner. The calculator keeps the owner's view. The sales home now shows the value won by month and the sales velocity (open deals
from Contacted to Negotiation × win rate × average won deal ÷ days to win, for 30 days), the marketing home the spend by month
and each campaign's cost against the value of the deals its recipients opened. Version 5.3 made the campaign page simpler: it
shows the potential contacts of the chosen target next to the contacts the budget buys, offers eight channels with a starting
cost each (five of them from public prices, three our own assumptions), and drops the control group. After launch the app
follows the planned recipients as if they were the buildings reached, which for flyers, ads and bill inserts is a
simplification. Every tooltip now says only what a figure means or where it comes from. Version 5.4 followed a further review by
the project owner: no ranges around expected numbers, a calendar as the first view of the agenda, 25 leads per page, and three
larger tiles in the campaign plan, among them the cost per potential customer. Version 5.5 dropped the choice to compare a
territory's leads with the whole canton and renamed the campaign plan's expected number to potential customers reached, with a
tooltip that names the classes behind the adoption rates. It no longer computes the ranges it had stopped showing. A second
review round brought version 5.6 with further fixes, and made this document and the README consistent with the notebooks.

Before each version we tested the app in two ways: an automated test that opens every page in about 200 situations with
Streamlit's own test runner and checks, among other things, that the same figure reads the same on every page, and a separate
AI agent without our session history that probed edge cases. These test scripts belong to our working files, not to the app,
so this repository keeps only the check of the data file (`tests/check_data.py`), which notebook 03 runs.

### Publishing

The app and its data file are public, without names and without address text. The file holds each building's official number
(EGID) and coordinates and, for buildings without PV, the estimated probability, rank, class and reasons. Number and coordinates
are themselves public in the open building register (GWR), where an address can be looked up, so the app is in effect a public
map of estimates per building. We chose this openness for the course and kept the building level, not the hectare, because a
lead list needs the building. Use in production would need a login with access rights and a data-protection check under the
Swiss Federal Act on Data Protection (FADP, in German DSG). On every page, the box "About the data" under the menu says that the
app knows buildings, not owners, and names the sources of the data.

## Limits, improvement potential and why the model performs as it does

The event is rare. In 2025 about two of every 100 buildings without PV got a first system, and even the best class reached only
a few: in the final test, the top 1% of buildings with one or two dwellings installed at 7.6 per 100 fresh and at 6.4 per 100 in
the app's situation. Most contacts will not buy this year, whatever the model says.

The target includes first systems on new builds, where the law often requires solar panels. Of the first installations of 2020
to 2025 on buildings that stood at the reference date and still stand, about 1.9% (project run) came on buildings at most one
year old. The app leaves new builds out unless the user includes them.

The data describe buildings, not owners. Money, plans to renovate or sell and convictions are in no open source, and neither is
ownership. The model ranks well on average but cannot pick single buyers. Our reading is that this is also why a linear model
comes close: the features hold a limited signal, and both models find most of it.

Today's data stand in for the past. The building register, roofs, zoning and protection exist only in today's state, so for
past reference dates the model sees facts the app would not have had, such as a plot feature that is missing almost only for
buildings demolished later. We left the buildings demolished since out of learning and out of H, but part of the measured
quality may still come from such facts. In all, 32 of the 55 features (from group C of notebook 02) and the flag for an
approximate construction year (`flag_year_from_period`) carry the state of our retrieval in November 2026 at every reference
date. The themes zoning and location and heritage protection alone make up about 8% of the reasons (mean absolute SHAP values
over the leads). How much these features flatter the test was not measured.

The PV register reports late and has no reporting date, so the app's model is always a year older than it could be. By our
estimate, 1'000 to 2'100 of today's leads already have PV that is not yet reported: the register holds 3'636 first systems on
residential buildings for January to October 2025 but only 1'520 for the same months of 2026, and the range assumes a market
between roughly flat and 30% smaller. The roof data are older and miss new buildings. Buildings protected only by their
municipality are missing. Totals for small areas are uncertain: 41% of the areas under 300 buildings landed between 30% below
and 50% above their expected number in 2025, against 81% of those with 1'000 to 2'999 buildings.

Expected numbers rest on the adoption rates of the classes, weighted within each class by the model's probabilities. Where two
classes meet, a lead listed lower can show a slightly higher rate than one above it, by up to about 9% without new builds. The
app shows no range. The one we computed was narrower than the true uncertainty: in 2025 it held the actual number for 89% of
random lists of 500 buildings but for only 69% of the areas with 300 or more buildings, because the market fell below the years
the range spans. Heating, a recently added heat pump and solar panels on the same plot are not in the model. A filter on them
changes which buildings count, not their rates, although in the final test buildings with a recent heat pump got a first system
at 5.4 per 100 against 1.99 on average (project run). The app says so where it shows these numbers. The heat-pump signal is the
year the heat pump was entered in the building register, not the year it was installed, so a municipality's register update can
show as a batch: in Wettswil am Albis about a fifth of the leads carry the signal, against 2.7% in the canton.

The calculator on the building page gives the owner a first estimate, not an offer. Its payback is simple: the net investment
divided by the yearly saving, without discounting, degradation of the panels or a value over the system's lifetime. A payback
of 25 years or more is marked as longer than a system's life of 25 to 30 years, and a range whose middle reaches 25 years as one
that may exceed it. The user can change every default:

| Input | Default | Source |
|---|---|---|
| Price | the lower of CHF 1'628 × kWp + 5'278 and CHF 681 × kWp + 76'265 (the second from about 75 kWp), plus 8.1% VAT | price monitoring study 2025, EnergieSchweiz |
| Federal one-off payment | by power share: CHF 360 per kW up to 30 kW, CHF 300 from 30 to 100 kW and CHF 250 above; the help notes CHF 400 and 340 for the first two shares of systems commissioned from 1 April 2027 (above 100 kW unchanged) | Energy Promotion Ordinance, Annex 2.1; [Federal Council decision of 25 Nov 2026](https://www.admin.ch/de/newnsb/5aKhPwpNDa3M) and [SFOE explanatory report](https://pubdb.bfe.admin.ch/de/publication/download/12571); [Pronovo](https://pronovo.ch/de/foerderinstrumente/neuerungen-einmalverguetung-photovoltaik/) |
| Electricity price | the building's household tariff for 2027 (category H4) plus 8.1% VAT, because the owner pays the electricity they buy with VAT | ElCom |
| Feed-in remuneration | 8 Rp/kWh, our assumption between the two largest grid operators: EKZ pays the market price, at least 6 Rp/kWh for systems under 30 kW, plus up to 3 Rp for guarantees of origin; ewz pays 12.91 Rp on average; both without VAT | Energy Ordinance, Art. 12a; [EKZ feed-in tariffs 2027](https://www.ekz.ch/dam/ekz/angebote/strom/tarife/tarife-2027/ekz-rueckliefertarife-2027.pdf); [pv magazine, 19 Nov 2026](https://www.pv-magazine.de/2026/11/19/ewz-bietet-1291-rappen-pro-kilowattstunde-fuer-ueberschusseinspeisung-aus-photovoltaik-anlagen-ab-2027/) |
| Self-consumption | 35% for one or two dwellings, 47% for larger buildings, which assumes a self-consumption community (ZEV or LEG); lower when the system is larger than the suggested size | Swiss Federal Office of Energy |
| Tax deduction | 0, until the user enters the owner's marginal tax rate | Zurich tax manual |
| Running cost | 1% of the gross investment a year | our assumption |

Where we see potential: measuring the model on real predictions over the coming year, dated yearly copies of the sources,
municipal heritage inventories, roofs assigned to single buildings, and a stacking set up for the time structure of the data.
Signals outside the model, such as a recently added heat pump, could enter the expected numbers as measured factors, so that a
filter on them changes the rates too. Such a factor needs more than the one test year we have, so we left it for a later
version. The biggest gain, data on owners and their intentions, is beyond open data. And the model measures likelihood, not effect:
whether contacting an owner changes anything needs a field test with a control group. We took the control group out of
the campaign page in version 5.3, because it added little to planning a campaign. So the deals a campaign shows are the deals
among its recipients: a correlation, not what the campaign caused.

## Use of AI

The course asks that AI help be cited correctly. We used Claude by Anthropic throughout, mostly in Claude Code on a local Mac:
mostly the model Fable 5.2 until about 2 December 2026 and mostly Opus 5.5 from then on. For developing, evaluating and improving the models, and
for checking the app and building parts of it, we also used GPT-6.2 Codex by OpenAI. AI wrote most of the code of the notebooks,
the app and its tests, and first drafts of many texts, this document included. It ran the computations under our rule that every
number must come from code run in the same session. Separate AI agents without our session history reviewed code and tested the
app. Each notebook and app.py says this in its introduction. In app.py, a comment starting with "AI:" marks the passages that AI
generated; the notebooks, whose code AI took part in throughout, mark no single places.

The decisions are ours. For every entry in the decision log, one of us chose between options the AI laid out with their pros
and cons, and where we left the details to the AI, the log says so. We checked the results and tested the app ourselves. A log
records the tool, what the AI produced and what we decided or checked for every working session. The mini proposal and the
earlier prototype were also prepared with AI help.
