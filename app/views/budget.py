"""Tasks 1.1 and 1.2: what can a first-time buyer get for their budget, and which listings look like deals?

Coordinated views:
- Heatmap (model year x mileage) of listings in budget. Drag a box on it to narrow the other views.
- Scatter of price vs mileage for the selected listings, with possible deals highlighted.
- Table of possible deals. Select rows to highlight those listings in the scatter.
"""
import altair as alt
import pandas as pd
import streamlit as st

from app.data import GRAY, GREEN, SNAPSHOT_YEAR, load_listings

FIRST_YEAR = 1990
MAX_MILES = 300_000
MILE_BIN = 10_000
MIN_COHORT = 10  # a listing needs this many similar listings before we call it a deal
CONTEXT_POINTS = 3_000  # non-deal listings drawn in the scatter for context (a random sample)
RED_FLAG_CONDITIONS = {"salvage", "fair"}
PALE_AMBER = "#f2c98a"  # flagged deals in the scatter: still amber, but quieter than the good deals
OTHER, FLAGGED_DEAL, CLEAN_DEAL = "Other listing", "Deal with red flags", "Good deal"
TOO_CHEAP = 0.25  # under a quarter of the typical price is more likely a scam, parts car, or placeholder


@st.cache_data
def load_market():
    """Cleaned listings with each one's cohort stats (same make, model, and model year).

    A possible deal is priced below Q1 - 1.5 x IQR of its cohort, the same outlier rule used on Value My Car.
    """
    df = load_listings()
    df = df[df.year.between(FIRST_YEAR, SNAPSHOT_YEAR) & (df.odometer < MAX_MILES)].copy()
    df["manufacturer"] = df.manufacturer.astype(str)
    df["model"] = df.model.astype(str)
    df["condition"] = df.condition.astype(object).fillna("").astype(str)
    df["state"] = df.state.astype(str).str.upper()
    df["make"] = df.manufacturer.str.title().replace({"Bmw": "BMW", "Gmc": "GMC", "Ram": "RAM", "Mini": "MINI"})
    df["car"] = df.make + " " + df.model.str.title()

    keys = ["manufacturer", "model", "year"]
    grouped = df.groupby(keys)
    cohort = grouped.price.quantile([0.25, 0.5, 0.75]).unstack()
    cohort.columns = ["price_q1", "typical_price", "price_q3"]
    cohort["cohort_size"] = grouped.size()
    cohort["typical_miles"] = grouped.odometer.median()
    cohort["miles_q3"] = grouped.odometer.quantile(0.75)
    df = df.merge(cohort.reset_index(), on=keys, how="left")

    fence = df.price_q1 - 1.5 * (df.price_q3 - df.price_q1)
    df["deal"] = (df.cohort_size >= MIN_COHORT) & (df.price < fence)
    df["pct_below"] = 1 - df.price / df.typical_price

    checks = {
        "too cheap to be true": df.price < TOO_CHEAP * df.typical_price,
        "salvage or fair condition": df.condition.isin(RED_FLAG_CONDITIONS),
        "no condition listed": df.condition == "",
        "high mileage for its year": df.odometer > df.miles_q3,
    }
    flags = pd.DataFrame(checks)
    df["flag_count"] = flags.sum(axis=1)
    red_flags = pd.Series("", index=df.index)
    for name, hit in checks.items():
        red_flags = red_flags + hit.map({True: name + ", ", False: ""})
    df["red_flags"] = red_flags.str.removesuffix(", ")
    df["typical_price"] = df.typical_price.round()
    df["mile_bin"] = df.odometer // MILE_BIN * MILE_BIN
    return df.drop(columns=["price_q1", "price_q3", "miles_q3"])


def in_brush(df, brush):
    """Listings whose heatmap cell overlaps the dragged box."""
    if not brush:
        return df
    (y0, y1), (m0, m1) = brush["year_lo"], brush["mile_bin"]
    return df[(df.year + 0.5 > y0) & (df.year - 0.5 < y1) & (df.mile_bin + MILE_BIN > m0) & (df.mile_bin < m1)]


def heatmap(cars, brush=None):
    cells = (
        cars.groupby(["year", "mile_bin"])
        .agg(listings=("price", "size"), deals=("deal", "sum"), median_price=("price", "median"))
        .reset_index()
    )
    cells["year_lo"], cells["year_hi"] = cells.year - 0.5, cells.year + 0.5
    cells["mile_hi"] = cells.mile_bin + MILE_BIN
    # Start with the saved box drawn, so it's still there after switching pages.
    start = {"x": brush["year_lo"], "y": brush["mile_bin"]} if brush else alt.Undefined
    brush = alt.selection_interval(name="brush", encodings=["x", "y"], value=start)
    return (
        alt.Chart(cells)
        .mark_rect()
        .encode(
            x=alt.X("year_lo:Q", title="Model year", scale=alt.Scale(domain=[FIRST_YEAR - 0.5, SNAPSHOT_YEAR + 0.5]),
                    axis=alt.Axis(format="d", tickMinStep=1)),
            x2="year_hi:Q",
            y=alt.Y("mile_bin:Q", title="Odometer (miles)", scale=alt.Scale(domain=[0, MAX_MILES]),
                    axis=alt.Axis(format=",.0f")),
            y2="mile_hi:Q",
            color=alt.Color("listings:Q", title="Listings", scale=alt.Scale(scheme="blues", type="sqrt")),
            tooltip=[
                alt.Tooltip("year:Q", title="Model year", format="d"),
                alt.Tooltip("mile_bin:Q", title="Miles from", format=",.0f"),
                alt.Tooltip("mile_hi:Q", title="Miles to", format=",.0f"),
                alt.Tooltip("listings:Q", title="Listings", format=","),
                alt.Tooltip("median_price:Q", title="Median price", format="$,.0f"),
                alt.Tooltip("deals:Q", title="Possible deals"),
            ],
        )
        .add_params(brush)
        .properties(height=420)
    )


def scatter(selected, highlight_ids, hide_flagged=False):
    deals = selected[selected.deal]
    others = selected[~selected.deal]
    others = others.sample(min(len(others), CONTEXT_POINTS), random_state=0)
    points = pd.concat([others, deals]).assign(
        kind=lambda d: d.deal.map({True: FLAGGED_DEAL, False: OTHER}).where(~d.deal | (d.flag_count > 0), CLEAN_DEAL),
        highlighted=lambda d: d.index.isin(highlight_ids),
        rank=lambda d: d.deal.astype(int) + (d.deal & (d.flag_count == 0)),  # draw clean deals on top
    )
    tooltip = [
        alt.Tooltip("car:N", title="Car"),
        alt.Tooltip("year:Q", title="Model year", format="d"),
        alt.Tooltip("price:Q", title="Price", format="$,.0f"),
        alt.Tooltip("typical_price:Q", title="Typical price (same model & year)", format="$,.0f"),
        alt.Tooltip("pct_below:Q", title="Below typical", format=".0%"),
        alt.Tooltip("odometer:Q", title="Mileage", format=",.0f"),
        alt.Tooltip("condition:N", title="Condition"),
        alt.Tooltip("state:N", title="State"),
        alt.Tooltip("red_flags:N", title="Red flags"),
    ]
    # Visual order: good deals first (big, solid, outlined), flagged deals second (pale, small), the rest faint.
    style = {  # kind: (color, size, opacity)
        OTHER: (GRAY, 12, 0.3),
        FLAGGED_DEAL: (PALE_AMBER, 18, 0.6),
        CLEAN_DEAL: (GREEN, 70, 1.0),
    }
    if hide_flagged:
        del style[FLAGGED_DEAL]
    kinds, colors = list(style), [color for color, _, _ in style.values()]
    points["dot_size"] = points.kind.map({kind: size for kind, (_, size, _) in style.items()})
    points["dot_opacity"] = points.kind.map({kind: opacity for kind, (_, _, opacity) in style.items()})
    base = alt.Chart(points).encode(
        x=alt.X("odometer:Q", title="Odometer (miles)", scale=alt.Scale(zero=False), axis=alt.Axis(format=",.0f")),
        y=alt.Y("price:Q", title="Price ($)", axis=alt.Axis(format="$,.0f")),
        tooltip=tooltip,
    )
    dots = base.mark_circle(stroke="white").encode(
        color=alt.Color("kind:N", title=None, scale=alt.Scale(domain=kinds, range=colors),
                        legend=alt.Legend(orient="top", symbolOpacity=1, symbolSize=80)),
        size=alt.Size("dot_size:Q", scale=None),
        opacity=alt.Opacity("dot_opacity:Q", scale=None),
        strokeWidth=alt.condition(f"datum.kind == '{CLEAN_DEAL}'", alt.value(1), alt.value(0)),
        order=alt.Order("rank:Q"),
    )
    rings = base.transform_filter("datum.highlighted").mark_point(
        shape="circle", size=260, stroke="black", strokeWidth=2.5, filled=False
    )
    return (dots + rings).interactive().properties(height=420)


PRICE_MIN, PRICE_MAX, PRICE_STEP = 500, 50_000, 500
DEFAULT_RANGE = (500, 5_000)


def init_price_state():
    st.session_state.setdefault("keep_price_lo", DEFAULT_RANGE[0])
    st.session_state.setdefault("keep_price_hi", DEFAULT_RANGE[1])
    st.session_state.setdefault("keep_price_range", DEFAULT_RANGE)


def boxes_changed():
    """Typed a number: keep min <= max and move the slider to match."""
    lo, hi = sorted((st.session_state["keep_price_lo"], st.session_state["keep_price_hi"]))
    st.session_state["keep_price_lo"], st.session_state["keep_price_hi"] = lo, hi
    st.session_state["keep_price_range"] = (max(lo, PRICE_MIN), min(hi, PRICE_MAX))


def slider_changed():
    """Dragged the slider: copy its ends into the number boxes."""
    st.session_state["keep_price_lo"], st.session_state["keep_price_hi"] = st.session_state["keep_price_range"]


def checklist_filter(label, options, counts, key):
    """A dropdown with a search box and one checkbox per option. Returns the checked options.

    Checked options live in session state, so they stay checked while the search hides them.
    """
    chosen_key = f"{key}_chosen"
    chosen = st.session_state.setdefault(chosen_key, [])

    def flip(option):
        now = st.session_state[chosen_key]
        st.session_state[chosen_key] = [o for o in now if o != option] if option in now else now + [option]

    def clear():
        st.session_state[chosen_key] = []
        for option in options:
            if f"keep_{key}_{option}" in st.session_state:
                st.session_state[f"keep_{key}_{option}"] = False

    if not chosen:
        summary = f"All {label.lower()}"
    elif len(chosen) <= 2:
        summary = ", ".join(chosen)
    else:
        summary = f"{', '.join(chosen[:2])} +{len(chosen) - 2} more"
    # The label carries the CSS that makes the dropdown button read like a select box:
    # selection on the left, arrow on the right.
    button = f".st-key-{key}_popover [data-testid='stPopoverButton']"
    st.markdown(
        f"<style>{button} > div {{ width: 100%; justify-content: space-between; }}"
        f"{button} > div > div:first-child {{ flex: 1; justify-content: flex-start; text-align: left; }}</style>"
        f"<p style='font-size:0.875rem;margin-bottom:0.25rem'>{label}</p>",
        unsafe_allow_html=True,
    )
    with st.popover(summary, width="stretch", key=f"{key}_popover"):
        search = st.text_input(f"Search {label.lower()}", key=f"keep_{key}_search", icon=":material/search:",
                               placeholder=f"Search {label.lower()}", label_visibility="collapsed")
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.caption(f"{len(chosen)} selected" if chosen else "Showing all", width="content")
            st.button("Clear", key=f"{key}_clear", on_click=clear, disabled=not chosen, type="tertiary")
        matches = [o for o in options if search.strip().lower() in o.lower()]
        with st.container(height=280, border=False):
            if not matches:
                st.caption("No matches.")
            for option in matches:
                # A box hidden by the search loses its widget state; restore it from the chosen list.
                st.session_state.setdefault(f"keep_{key}_{option}", option in chosen)
                st.checkbox(f"{option}  ·  {counts.get(option, 0):,}", key=f"keep_{key}_{option}",
                            on_change=flip, args=(option,))
    return list(chosen)


st.title("Explore Market")
st.markdown(
    "See what a used car budget buys: which model years and mileages fall in your price range, and which "
    "listings are priced well below similar cars. Check those deals for red flags before reaching out to a seller."
)

market = load_market()
init_price_state()
with st.container(border=True):
    price_col, other_col = st.columns([2, 2], gap="large")
    with price_col:
        lo_col, to_col, hi_col = st.columns([5, 1, 5], vertical_alignment="bottom")
        lo_col.number_input("Vehicle price ($)", 0, 250_000, step=PRICE_STEP, key="keep_price_lo", on_change=boxes_changed)
        # Same height as a number box so "to" sits on the boxes' center line.
        to_col.html("<div style='height:2.5rem;line-height:2.5rem;text-align:center'>to</div>")
        hi_col.number_input("Max price ($)", 0, 250_000, step=PRICE_STEP, key="keep_price_hi", on_change=boxes_changed,
                            label_visibility="hidden")
        st.slider("Vehicle price range", PRICE_MIN, PRICE_MAX, step=PRICE_STEP, format="$%d", key="keep_price_range",
                  on_change=slider_changed, label_visibility="collapsed")
    with other_col:
        make_col, state_col = st.columns(2)
        # Counts next to each option are listings in the current price range.
        in_price = market[market.price.between(st.session_state["keep_price_lo"], st.session_state["keep_price_hi"])]
        with make_col:
            makes = checklist_filter("Makes", sorted(market.make.unique()), in_price.make.value_counts(), "makes")
        with state_col:
            states = checklist_filter("States", sorted(market.state.unique()), in_price.state.value_counts(), "states")
        hide_flagged = st.toggle(
            "Hide deals with red flags",
            key="keep_hide_flagged",
            help="Hides possible deals that are too cheap to be true (under 25% of the typical price), in salvage or "
                 "fair condition, list no condition, or have high mileage for their model year.",
        )

price_lo, price_hi = st.session_state["keep_price_lo"], st.session_state["keep_price_hi"]
cars = market[market.price.between(price_lo, price_hi)]
if makes:
    cars = cars[cars.make.isin(makes)]
if states:
    cars = cars[cars.state.isin(states)]
if cars.empty:
    st.info("No listings match. Try a wider price range or more makes or states.")
    st.stop()

# Keys include the filters, so a stale box or row selection is dropped when the filters change.
filter_key = f"{price_lo}-{price_hi}-{'-'.join(sorted(makes))}-{'-'.join(sorted(states))}"
heat_key, table_key = f"heatmap-{filter_key}", f"deals-{filter_key}-{hide_flagged}"

# The heatmap box and the table rows are saved on every change (callbacks below), because chart and table
# selections can't be kept like other inputs. A saved one only counts while the filters are the same.
saved_box = st.session_state.get("explore_box", {})
brush = saved_box.get("brush") if saved_box.get("filters") == filter_key else None
# The heatmap starts with the box it had when it was first drawn on this visit. Changing the chart's spec on
# every drag would make the browser rebuild it and drop the live box, so later drags don't change it.
if heat_key not in st.session_state:
    st.session_state.explore_box_start = brush
start_box = st.session_state.get("explore_box_start")


def save_box():
    box = st.session_state[heat_key].selection.get("brush") or None
    st.session_state.explore_box = {"filters": filter_key, "brush": box}


def save_rows():
    # Save which listings are ticked, not row positions: rows shift whenever the box or filters change.
    # `deals` here is the table the user just clicked, from the run that drew it.
    rows = st.session_state[table_key].selection.rows
    st.session_state.explore_ticked = deals.index[rows].tolist()


selected = in_brush(cars, brush)
if hide_flagged:  # drop flagged deals from the scatter and the table; other listings stay
    selected_view = selected[~(selected.deal & (selected.flag_count > 0))]
else:
    selected_view = selected
# Fewest red flags first, then the biggest discount.
deals = selected_view[selected_view.deal].sort_values(["flag_count", "pct_below"], ascending=[True, False])

a, b, c, d = st.columns(4)
a.metric("Listings", f"{len(selected):,}", border=True,
         help="In the price range, makes, and states chosen, and inside the heatmap box if any.")
b.metric("Median model year", f"{selected.year.median():.0f}" if len(selected) else "–", border=True)
c.metric("Median mileage", f"{selected.odometer.median():,.0f} mi" if len(selected) else "–", border=True)
d.metric("Possible deals", f"{len(deals):,}", border=True,
         help="Priced below Q1 − 1.5 × IQR of the same make, model, and model year"
              + (", with no red flags." if hide_flagged else "."))

# Rows picked in the table (from the previous run) are ringed in the scatter.
# Ticked listings that are in the table right now, and where they sit in it.
ticked = set(st.session_state.get("explore_ticked", []))
table_rows = [position for position, listing in enumerate(deals.index) if listing in ticked]
highlight_ids = deals.index[table_rows]
# A new table key whenever the rows change, so the table re-applies the ticks from the saved listings.
box_key = "-".join(f"{v:.0f}" for extent in (brush or {}).values() for v in extent)
table_key = f"{table_key}-{box_key}"

# Always-visible key for the deal colors and red flags, which the scatter, table, and metrics all use.
st.markdown(
    "<div style='font-size:0.875rem;line-height:1.7'>"
    "<b>Possible deals</b> are listings priced well below the typical price (the median for the same make, model, "
    "and model year).<br>"
    f"<span style='color:{GREEN};font-size:1.1rem'>●</span>&nbsp;<b>Good deal</b>: no red flags.&emsp;"
    f"<span style='color:{PALE_AMBER};font-size:1.1rem'>●</span>&nbsp;<b>Deal with red flags</b>: at least one "
    f"warning sign: under {TOO_CHEAP:.0%} of the typical price (too cheap to be true), salvage or fair condition, "
    "no condition listed, or more miles than most of the same model and year. Check these closely before contacting a seller."
    "</div>",
    unsafe_allow_html=True,
)

HEATMAP_HELP = (
    "Darker cells hold more listings. Hover a cell for its listing count, median price, and number of deals.  \n"
    "Drag a box to focus the metrics, the scatter, and the deals table on those model years and mileages. "
    "Click an empty spot on the heatmap to clear the box."
)
SCATTER_HELP = (
    "Hover a dot for the listing's details. Scroll to zoom, drag to pan, and double-click to reset the view.  \n"
    "Green dots are good deals (possible deals with no red flags); amber dots are deals with red flags. Rows selected in the "
    f"deals table are ringed in black. Shows every possible deal plus a random sample of up to {CONTEXT_POINTS:,} "
    "other listings for context."
)

# height="stretch" makes the two cards in this row the same height.
left, right = st.columns(2)
with left.container(border=True, height="stretch"):
    st.markdown("**Listings by model year and mileage**", help=HEATMAP_HELP)
    st.altair_chart(heatmap(cars, start_box), key=heat_key, on_select=save_box, selection_mode="brush", width="stretch")
    if brush and len(selected):
        st.caption(f"Selected: model years {selected.year.min()}–{selected.year.max()}, "
                   f"{selected.mile_bin.min():,}–{selected.mile_bin.max() + MILE_BIN:,} miles.")
with right.container(border=True, height="stretch"):
    st.markdown("**Price vs mileage**", help=SCATTER_HELP)
    if selected.empty:
        st.info("No listings in the selected box.")
    else:
        st.altair_chart(scatter(selected_view, highlight_ids, hide_flagged), width="stretch")

with st.container(border=True):
    st.subheader(f"Possible deals ({len(deals):,})",
                 help="Sorted with the fewest red flags first. Click a column header to re-sort. "
                      "Tick rows to ring those listings in the scatter.")
    st.caption("Listings priced well below others of the same make, model, and model year.")
    table = deals[["car", "year", "price", "typical_price", "pct_below", "odometer", "condition", "state", "red_flags"]]
    table = table.assign(pct_below=table.pct_below * 100, typical_price=table.typical_price.astype(int))
    st.dataframe(
        table.reset_index(drop=True),
        key=table_key,
        on_select=save_rows,
        selection_default={"selection": {"rows": table_rows, "columns": [], "cells": []}},
        selection_mode="multi-row",
        hide_index=True,
        width="stretch",
        column_config={
            "car": "Car",
            "year": st.column_config.NumberColumn("Model year", format="%d"),
            "price": st.column_config.NumberColumn("Price", format="dollar"),
            "typical_price": st.column_config.NumberColumn("Typical price", format="dollar"),
            "pct_below": st.column_config.ProgressColumn("Below typical", format="%.0f%%", min_value=0, max_value=100),
            "odometer": st.column_config.NumberColumn("Mileage", format="localized"),
            "condition": "Condition",
            "state": "State",
            "red_flags": "Red flags",
        },
    )
st.caption(f"Craigslist listings from April–May 2021, reposts removed. Deals are only checked for models with at least "
           f"{MIN_COHORT} listings in the same model year.")
