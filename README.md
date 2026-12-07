# Car Finder: Used Car Market Visualization

An interactive dashboard of 2021 Craigslist used car listings that helps **first-time buyers** find a car
within their budget and spot good deals, and helps **sellers** price their car and decide when to sell.

CS571 final project by Ryan Mechery, Skye Iley, and Nam Nguyen.

## Run the dashboard

Needs Python 3.11 or newer.

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    streamlit run streamlit_app.py

Then open the local URL Streamlit prints (usually http://localhost:8501).

## Pages

The sidebar groups the pages by user. Each page's inputs are kept when you switch to another page.

| Page | User | Tasks | What it shows |
|---|---|---|---|
| Overview | Both | – | The problem, the users, the tasks, the data and its limitations, and how to use the dashboard |
| Explore Market | First-time buyer | 1.1, 1.2 | Heatmap of model year × mileage for a budget; drag a box to focus a price vs mileage scatter and a table of possible deals with red flags |
| Compare Models | First-time buyer | 1.3 | Price, horsepower, and MPG for up to six models side by side; price spread box plots; comparison table. Click a car to highlight it in every chart |
| Value My Car | Seller | 2.1, 2.2 | Enter your car's details for a suggested price and typical range, a price vs mileage scatter of similar listings, how your car ranks against them, and the most similar listings |
| Depreciation | Seller | 2.3 | Retained value (price ÷ MSRP) by age and by mileage for up to six models |

### Tasks

| Task | Question |
|---|---|
| 1.1 Find a car within budget | With $5,000, what model years and mileages can I get? |
| 1.2 Find pricing outliers | Which listings are priced below similar ones, and do they have red flags? |
| 1.3 Compare models | How do a few models compare on price, power, and fuel economy? |
| 2.1 Estimate a fair price | What do cars like mine list for? |
| 2.2 Compare the competition | Is my car newer, lower-mileage, or in better condition than similar listings? |
| 2.3 Understand depreciation | How does a model's value drop with age and mileage? |

## Interactions

- **Filters:** price range (number boxes or slider), searchable make and state checklists, a toggle to hide
  deals with red flags, and a car details form.
- **Brushing and linking:** drag a box on the Explore Market heatmap or the Value My Car scatter to narrow the
  other views on the page.
- **Selection and highlighting:** click a car on Compare Models to highlight it in every chart; tick table rows
  to ring those listings in a scatter plot.
- **Details on demand:** hover any mark for its numbers; each chart's **?** icon explains how to read it.
- **Zooming and sorting:** scroll to zoom the Explore Market scatter; click table headers to sort.
- **Comparing alternatives:** add, hide, or remove cars on Compare Models and Depreciation.

## Data

Two public Kaggle datasets:

- [Used Cars Dataset](https://www.kaggle.com/datasets/austinreese/craigslist-carstrucks-data): Craigslist
  listings scraped in April–May 2021 (price, model year, make, model, odometer, condition, state).
- [Car Features and MSRP](https://www.kaggle.com/datasets/CooperUnion/cardataset): specs for about 900 models,
  model years 1990–2017 (horsepower, highway and city MPG, MSRP).

`scripts/prepare_data.py` cleans them into the small parquet files in `data/` that the app reads:

- Listings: drop reposts and rows missing price, year, make, model, or odometer; keep prices from $500 to
  $250,000 and odometers from 100 to 500,000 miles. 205,865 listings remain.
- Specs: one row per make, model, and model year, with the median across trims.

The two are joined by make, model, and model year. Derived values: similar listings (same make, model, and
model year), possible deals (priced below Q1 − 1.5 × IQR of similar listings), and retained value (price ÷ MSRP).

**Limitations:** prices are asking prices, not sale prices; all listings come from one 2021 snapshot; about 38%
of listings state no condition; specs and MSRP stop at 2017; and model names must match exactly to join, so
listings with a trim in the model name ("civic lx") are left out of the pages that use specs.

### Rebuilding the data

The app only needs the files in `data/`, which are committed. To rebuild them, download the raw datasets from
Kaggle into the repo root (they are not tracked in git), saved as `craigslist.csv` and
`car_features_and_msrp.csv`, then run:

    python scripts/prepare_data.py

## Project layout

    streamlit_app.py           entry point: page navigation and sidebar
    app/data.py                cached data loaders and shared colors
    app/state.py               keeps each page's inputs across page switches
    app/car_picker.py          the "Cars to compare" card used by Compare Models and Depreciation
    app/views/home.py          Overview
    app/views/budget.py        Explore Market
    app/views/compare_models.py
    app/views/compare_competition.py   Value My Car
    app/views/depreciation.py
    .streamlit/config.toml     app theme
    data/                      preprocessed parquet files the app reads
    scripts/prepare_data.py    builds data/ from the raw Kaggle CSVs
    docs/                      deliverable write-ups, rubric, and figures

## Deploy (Streamlit Community Cloud)

Push to GitHub, then at [share.streamlit.io](https://share.streamlit.io) create an app from this repo with
branch `main` and main file `streamlit_app.py`. Choose Python 3.11 or newer.
