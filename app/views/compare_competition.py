"""Tasks 2.1 and 2.2: what is the seller's car worth, and how does it compare with similar listings?

Coordinated views:
- Suggested price cards from a price model fitted to similar listings.
- Price vs mileage scatter of similar listings with the seller's car. Drag a box to focus the other views.
- "Where you stand": the share of similar listings the car beats on price, mileage, model year, and condition.
- Table of the most similar listings. Tick rows to ring them in the scatter.
"""
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from app.data import ACCENT, BLUE, CONDITIONS, load_matched_listings
from app.state import default

YEAR_WINDOW = 2  # similar listings are the same model within +/- this many model years
MIN_COMPARABLES = 20
MIN_SAME_CONDITION = 5  # listings in the seller's condition needed to adjust the price for condition
TABLE_ROWS = 100
CONDITION_RANK = {c: i for i, c in enumerate(CONDITIONS)}


@st.cache_data
def market_condition_effect():
    """For each condition, how its listings are priced against others of the same model and model year (log scale)."""
    df = load_matched_listings()
    df = df[df.price.between(500, 200_000)]
    log_price = np.log(df.price.astype(float))
    relative = log_price - log_price.groupby([df.car, df.year]).transform("median")
    effect = relative.groupby(df.condition.astype(object)).median()
    return {c: float(effect.get(c, 0.0)) for c in CONDITIONS}


def price_model(comps, year, condition):
    """Fit log(price) on mileage and model year over similar listings.

    Returns a function giving the typical price and the middle-50% range at a mileage and model year (the seller's
    by default), for the seller's condition. Condition is handled by shifting with how listings in that condition sit against the fit.
    """
    low, high = comps.price.quantile([0.02, 0.98])
    fit = comps[comps.price.between(low, high)]
    X = np.column_stack([np.ones(len(fit)), fit.odometer / 10_000, fit.year - year])
    y = np.log(fit.price.to_numpy(float))
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    residuals = pd.Series(y - X @ coef, index=fit.index)
    center = np.median(residuals)
    q1, q3 = np.quantile(residuals - center, [0.25, 0.75])  # the typical range around the typical price
    # Condition: how listings of this model in that condition sit against the fit, or if there are too few of them,
    # how that condition is priced across the whole market.
    same = residuals[fit.condition.astype(object) == condition]
    own = len(same) >= MIN_SAME_CONDITION
    mid = np.median(same) if own else center + market_condition_effect()[condition]

    def predict(miles, years=year):
        base = coef[0] + coef[1] * np.asarray(miles, float) / 10_000 + coef[2] * (np.asarray(years, float) - year)
        return np.exp(base + mid), np.exp(base + mid + q1), np.exp(base + mid + q3)

    return predict, own


def beats(values, mine, lower_is_better):
    """Share of listings the seller's car beats on one measure; ties count half."""
    values = values.dropna()
    if values.empty or mine is None:
        return None
    better = (values > mine) if lower_is_better else (values < mine)
    return 100 * (better.mean() + 0.5 * (values == mine).mean())


def in_box(df, box):
    if not box:
        return df
    (x0, x1), (y0, y1) = box["odometer"], box["price"]
    return df[df.odometer.between(x0, x1) & df.price.between(y0, y1)]


def scatter(comps, you, curve, box, ringed, x_max, y_max):
    """Similar listings (colored by model year), the typical-price curve with its range, and the seller's car."""
    years = sorted(comps.year.unique())
    points = comps.assign(ringed=comps.index.isin(ringed), condition=comps.condition.astype(object).fillna("—"))
    start = {"odometer": box["odometer"], "price": box["price"]} if box else alt.Undefined
    brush = alt.selection_interval(name="box", encodings=["x", "y"], value=start)
    x = alt.X("odometer:Q", title="Odometer (miles)", scale=alt.Scale(domain=[0, x_max], nice=False),
              axis=alt.Axis(format=",.0f"))
    y = alt.Y("price:Q", title="Price ($)", scale=alt.Scale(domain=[0, y_max], nice=False), axis=alt.Axis(format="$,.0f"))
    dots = alt.Chart(points).mark_circle(size=40, opacity=0.75, clip=True).encode(
        x=x, y=y,
        color=alt.Color("year:O", title="Model year", scale=alt.Scale(scheme={"name": "blues", "extent": [0.35, 1]}, domain=years),
                        legend=alt.Legend(orient="top")),
        tooltip=[
            alt.Tooltip("year:Q", title="Model year", format="d"),
            alt.Tooltip("price:Q", title="Price", format="$,.0f"),
            alt.Tooltip("odometer:Q", title="Mileage", format=",.0f"),
            alt.Tooltip("condition:N", title="Condition"),
            alt.Tooltip("state:N", title="State"),
        ],
    ).add_params(brush)
    rings = alt.Chart(points).transform_filter("datum.ringed").mark_point(
        shape="circle", size=220, stroke="black", strokeWidth=2.5, filled=False, clip=True
    ).encode(x=x, y=y)
    band = alt.Chart(curve).mark_area(color=ACCENT, opacity=0.12, clip=True).encode(x="odometer:Q", y="low:Q", y2="high:Q")
    line = alt.Chart(curve).mark_line(color=ACCENT, strokeDash=[6, 4], strokeWidth=2, clip=True).encode(
        x="odometer:Q", y="typical:Q",
        tooltip=[alt.Tooltip("odometer:Q", title="Mileage", format=",.0f"),
                 alt.Tooltip("typical:Q", title="Typical price", format="$,.0f"),
                 alt.Tooltip("low:Q", title="Range from", format="$,.0f"),
                 alt.Tooltip("high:Q", title="Range to", format="$,.0f")],
    )
    you_tooltip = [alt.Tooltip("label:N", title="Your car"), alt.Tooltip("price:Q", title="Price", format="$,.0f"),
                   alt.Tooltip("odometer:Q", title="Mileage", format=",.0f")]
    marker = alt.Chart(you).mark_point(shape="diamond", size=320, filled=True, color=ACCENT, stroke="white",
                                       strokeWidth=1.5, opacity=1).encode(x="odometer:Q", y="price:Q",
                                                                         tooltip=you_tooltip)
    # The label is drawn twice, white and thick underneath, so it stays readable over the dots.
    text = dict(align="left", dx=12, fontWeight="bold", fontSize=12)
    halo = alt.Chart(you).mark_text(**text, color="white", stroke="white", strokeWidth=4).encode(
        x="odometer:Q", y="price:Q", text="label:N")
    label = alt.Chart(you).mark_text(**text, color=ACCENT).encode(x="odometer:Q", y="price:Q", text="label:N")
    return (band + dots + line + rings + marker + halo + label).properties(height=420)


def standing_chart(rows):
    """One bar per measure: the share of similar listings the seller's car beats."""
    data = pd.DataFrame(rows, columns=["measure", "pct", "text"])
    data["label"] = data.measure + "|" + data.text  # two-line axis label
    order = data.label.tolist()  # keep the rows in the order given
    data["shown"] = data.pct.fillna(0)
    data["pct_text"] = data.pct.map(lambda p: "–" if pd.isna(p) else f"{p:.0f}%")
    y = alt.Y("label:N", sort=order, title=None,
              axis=alt.Axis(labelExpr="split(datum.value, '|')", labelLimit=260, labelFontSize=12, labelPadding=10,
                            ticks=False, domain=False))
    x = alt.X("shown:Q", title="Share of similar listings your car beats", scale=alt.Scale(domain=[0, 100]),
              axis=alt.Axis(values=[0, 25, 50, 75, 100], labelExpr="datum.value + '%'", grid=False))
    base = alt.Chart(data).encode(y=y)
    track = base.mark_bar(color="#ececec", size=22, cornerRadius=3).encode(x=alt.X("full:Q", scale=alt.Scale(domain=[0, 100])),
                                                                           ).transform_calculate(full="100")
    fill = base.mark_bar(color=BLUE, size=22, cornerRadius=3).encode(
        x=x, tooltip=[alt.Tooltip("measure:N", title="Measure"), alt.Tooltip("text:N", title="Your car")])
    text = base.mark_text(align="left", dx=6, fontWeight="bold", color="#262626").encode(x="shown:Q", text="pct_text:N")
    middle = alt.Chart(pd.DataFrame({"x": [50]})).mark_rule(color="#8a8a8a", strokeDash=[3, 3]).encode(x="x:Q")
    return (track + fill + middle + text).properties(height=alt.Step(64))


st.title("Value My Car")
st.markdown(
    "Enter your car's details to see how it stacks up against similar listings: the same make and model, "
    f"within {YEAR_WINDOW} model years of yours. Find out whether your asking price, mileage, and condition "
    "make your car stand out, and what price buyers are likely to expect."
)

listings = load_matched_listings()
counts = listings.car.value_counts()
cars = counts[counts >= MIN_COMPARABLES].index
listings = listings[listings.car.isin(cars)]
STATES = sorted(listings.state.astype(str).str.upper().unique())
ANY_STATE = "Any state"

# --- Car details form ---------------------------------------------------------------------------------------------
# The inputs are live (the model list follows the make, the years follow the model), but the results below only
# change when the user presses the button. The submitted details are saved in `vc_submitted`.
makes = sorted(listings.make.unique())
with st.container(border=True):
    st.markdown("**Your car**", help="Pick the make first, then the model and model year. Only models with at "
                                     f"least {MIN_COMPARABLES} listings are offered. Asking price is optional: "
                                     "leave it empty to see what similar cars are listed for.")
    c1, c2, c3, c4 = st.columns(4)
    make = c1.selectbox("Make", makes, key=default("keep_vc_make", "Honda" if "Honda" in makes else makes[0], makes))
    of_make = listings[listings.make == make]
    models = sorted(of_make.model_name.unique())
    model = c2.selectbox("Model", models,
                         key=default("keep_vc_model", "Civic" if "Civic" in models else models[0], models))
    of_model = of_make[of_make.model_name == model]
    year_counts = of_model.year.value_counts()
    years = sorted((int(y) for y in year_counts.index), reverse=True)  # plain ints: widget state compares cleanly
    year = c3.selectbox("Model year", years, key=default("keep_vc_year", 2012 if 2012 in years else years[0], years),
                        format_func=lambda y: f"{y}  ·  {year_counts[y]:,} listed")
    mileage = c4.number_input("Mileage", 0, 500_000, step=1_000, key=default("keep_vc_mileage", 89_320),
                              placeholder="e.g. 85,000")

    c5, c6, c7 = st.columns([2, 1, 1])
    condition = c5.segmented_control(
        "Condition", CONDITIONS, key=default("keep_vc_condition", "excellent", CONDITIONS), required=True,
        format_func=str.capitalize, width="stretch",
        help="As you'd describe it in a listing. Salvage usually means a salvage or rebuilt title.",
    )
    state = c6.selectbox("State", [ANY_STATE, *STATES], key=default("keep_vc_state", ANY_STATE, [ANY_STATE, *STATES]),
                         help="Optional. Where you're selling, to compare with listings nearby.")
    st.session_state.setdefault("keep_vc_price", None)  # empty until the seller types a price
    price = c7.number_input("Asking price ($)", 0, 250_000, step=500, key="keep_vc_price",
                            placeholder="Optional", help="Optional. Leave empty to see what similar cars ask.")

    details = {"car": f"{make} {model}", "make": make, "model": model, "year": year, "mileage": mileage,
               "condition": condition, "state": None if state == ANY_STATE else state, "price": price}
    comparable = of_model.year.between(year - YEAR_WINDOW, year + YEAR_WINDOW).sum()
    submitted = st.session_state.get("vc_submitted")
    changed = submitted is not None and submitted != details
    # Status on the left, button on the right.
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        if mileage is None:
            st.caption("Enter your car's mileage to continue.")
        elif changed:
            st.caption(":material/info: Details changed since the results below. Press **Update results** to refresh "
                       "them.")
        else:
            st.caption(f"{comparable:,} similar listings: {model} from {year - YEAR_WINDOW} to {year + YEAR_WINDOW}.")
        if st.button("Update results" if changed else "Value my car", type="primary", disabled=mileage is None,
                     icon=":material/refresh:" if changed else ":material/search:"):
            st.session_state.vc_submitted = submitted = details
            st.rerun()  # redraw the status line for the new results

if submitted is None:
    st.info("Enter your car's details above and press **Value my car** to compare it with similar listings.")
    st.stop()


car, year, condition = submitted["car"], submitted["year"], submitted["condition"]
price, mileage, state = submitted["price"], submitted["mileage"], submitted["state"]
model_listings = listings[listings.car == car]
comps = model_listings[model_listings.year.between(year - YEAR_WINDOW, year + YEAR_WINDOW)].copy()
comps["state"] = comps.state.astype(str).str.upper()
if len(comps) < MIN_COMPARABLES:
    st.info(f"Only {len(comps)} similar listings for a {year} {car}. Try a more common model or model year.")
    st.stop()

# --- Suggested price -----------------------------------------------------------------------------------------------
predict, condition_used = price_model(comps, year, condition)
typical, low, high = (float(v) for v in predict(mileage))
round_to = lambda v: int(round(v / 100) * 100)
typical, low, high = round_to(typical), round_to(low), round_to(high)

a, b, c, d = st.columns(4)
a.metric("Similar listings", f"{len(comps):,}", border=True, height="stretch",
         help=f"{car} listings from model years {year - YEAR_WINDOW}–{year + YEAR_WINDOW}, posted on Craigslist in 2021.")
b.metric("Suggested price", f"${typical:,}", f"typical range ${low:,} – ${high:,}", delta_color="off",
         delta_arrow="off", border=True, height="stretch",
         help="What similar listings ask for a car like yours: a fit of price against mileage and model year over "
              "the similar listings, " + (f"adjusted for {condition} condition using similar listings in that condition. " if condition_used else
                 f"adjusted for {condition} condition using how that condition is priced across all cars (fewer than "
                 f"{MIN_SAME_CONDITION} similar listings are in {condition} condition). ")
              + "The typical range is the middle half of similar listings once mileage and model year are accounted for.")
if price is None:
    c.metric("Your asking price", "Not entered", border=True, height="stretch",
             help="Enter an asking price above to see how it compares.")
    d.metric("Verdict", "–", border=True, height="stretch", help="Enter an asking price above to get a verdict.")
else:
    verdict = "high" if price > high else "low" if price < low else "fair"
    c.metric("Your asking price", f"${price:,}",
             f"${abs(price - typical):,} {'above' if price >= typical else 'below'} suggested",
             delta_color="off", delta_arrow="off", border=True, height="stretch")
    d.metric("Verdict", {"high": "Priced high", "low": "Priced low", "fair": "Fair price"}[verdict],
             {"high": "may sell slowly", "low": "room to ask more", "fair": "within the typical range"}[verdict],
             delta_color="inverse" if verdict == "high" else "off",  # red only for a price likely to put buyers off
             delta_arrow="off", border=True, height="stretch",
             help="Priced high: above the typical range for a car like yours, so it may sell slowly. Priced low: "
                  "below it, so there may be room to ask more.")

# --- Linked views --------------------------------------------------------------------------------------------------
details_key = "-".join(str(v) for v in submitted.values())
chart_key = f"vc-scatter-{details_key}"
saved_box = st.session_state.get("vc_box", {})
box = saved_box.get("details") == details_key and saved_box.get("box") or None
if chart_key not in st.session_state:  # draw the saved box when the chart first appears (see Explore Market)
    st.session_state.vc_box_start = box
start_box = st.session_state.get("vc_box_start")


def save_box():
    st.session_state.vc_box = {"details": details_key, "box": st.session_state[chart_key].selection.get("box") or None}


selected = in_box(comps, box)

# Listings most like the seller's car first: close in model year, mileage, and condition, and in the same state.
closeness = (
    (selected.year - year).abs() / YEAR_WINDOW
    + (selected.odometer - mileage).abs() / 30_000
    + (selected.condition.astype(object).map(CONDITION_RANK) - CONDITION_RANK[condition]).abs().fillna(2) / 2
    + (0.5 * (selected.state != state) if state else 0)
)
similar = selected.assign(closeness=closeness).sort_values("closeness").head(TABLE_ROWS)
similar["vs_expected"] = (similar.price - predict(similar.odometer, similar.year)[0]).round(-1).astype(int)

ticked = set(st.session_state.get("vc_ticked", []))
table_rows = [i for i, listing in enumerate(similar.index) if listing in ticked]
ringed = similar.index[table_rows]
box_key = "-".join(f"{v:.0f}" for extent in (box or {}).values() for v in extent)
table_key = f"vc-table-{details_key}-{box_key}"


def save_rows():
    st.session_state.vc_ticked = similar.index[st.session_state[table_key].selection.rows].tolist()


x_max = float(max(comps.odometer.quantile(0.99), mileage) * 1.05)
y_max = float(max(comps.price.quantile(0.99), price or 0, high) * 1.08)
grid = np.linspace(0, x_max, 60)
typical_c, low_c, high_c = predict(grid)
curve = pd.DataFrame({"odometer": grid, "typical": typical_c, "low": low_c, "high": high_c})
you = pd.DataFrame({"odometer": [mileage], "price": [price if price is not None else typical],
                    "label": ["Your car" if price is not None else "Your car (suggested price)"]})

SCATTER_HELP = (
    f"Each dot is a similar listing, darker for newer model years. The orange diamond is your car; the dashed line "
    f"is the typical price for a {year} at each mileage, and the shaded band is the typical range.  \n"
    "Drag a box to focus the comparison bars and the table on those listings. Click an empty spot to clear it. "
    "Listings ticked in the table are ringed in black."
)
STANDING_HELP = (
    "How many similar listings your car beats on each measure: a lower price, fewer miles, a newer model year, or a "
    "better condition. Ties count half. 50% (the dashed line) is average. Condition only counts listings that state "
    "one. Follows the box drawn on the scatter."
)

left, right = st.columns([3, 2])
with left.container(border=True, height="stretch"):
    st.markdown("**Price vs mileage of similar listings**", help=SCATTER_HELP)
    st.altair_chart(scatter(comps, you, curve, start_box, ringed, x_max, y_max), key=chart_key, on_select=save_box,
                    selection_mode="box", width="stretch")
    # Always-visible key: the chart's own legend only covers model year.
    st.markdown(
        "<div style='font-size:0.875rem;line-height:1.6'>"
        f"<span style='color:{ACCENT};font-size:1.1rem'>◆</span>&nbsp;Your car&emsp;"
        f"<span style='color:{ACCENT};font-weight:bold'>- - -</span>&nbsp;Typical price for a {year} at each mileage"
        f"&emsp;<span style='display:inline-block;width:1.4rem;height:0.7rem;vertical-align:middle;"
        f"background:{ACCENT};opacity:0.18'></span>&nbsp;Typical range (middle half of similar listings)"
        "</div>",
        unsafe_allow_html=True,
    )
    if box:
        st.caption(f"Box: {len(selected):,} listings, {box['odometer'][0]:,.0f}–{box['odometer'][1]:,.0f} miles, "
                   f"${box['price'][0]:,.0f}–${box['price'][1]:,.0f}.")

with right.container(border=True, height="stretch"):
    st.markdown("**Where you stand**", help=STANDING_HELP)
    if selected.empty:
        st.info("No listings in the box.")
    else:
        rated = selected.condition.astype(object).map(CONDITION_RANK)
        p_price = beats(selected.price, price, lower_is_better=True)
        p_miles = beats(selected.odometer, mileage, lower_is_better=True)
        p_year = beats(selected.year, year, lower_is_better=False)
        p_cond = beats(rated, CONDITION_RANK[condition], lower_is_better=False)
        rows = [
            ("Price", p_price, "no asking price entered" if p_price is None else f"cheaper than {p_price:.0f}%"),
            ("Mileage", p_miles, f"fewer miles than {p_miles:.0f}%"),
            ("Model year", p_year, f"newer than {p_year:.0f}%"),
            ("Condition", p_cond, "no listings state one" if p_cond is None else f"better than {p_cond:.0f}%"),
        ]
        st.altair_chart(standing_chart(rows), width="stretch")
        st.caption(f"Compared with {len(selected):,} {'listings in the box' if box else 'similar listings'}.")

with st.container(border=True):
    st.subheader("Most similar listings", help="Closest in model year, mileage, and condition first"
                 + (f", then listings in {state}" if state else "") + ". Click a column header to re-sort. "
                 "Tick rows to ring those listings in the scatter.")
    st.caption(f"Up to {TABLE_ROWS} listings{' in the box' if box else ''}. “Vs typical” compares a listing's price "
               "with the typical price for its model year and mileage.")
    table = similar[["year", "price", "odometer", "condition", "state", "vs_expected"]].assign(
        condition=lambda t: t.condition.astype(object).fillna("").str.capitalize(),
    )
    st.dataframe(
        table.reset_index(drop=True),
        key=table_key,
        on_select=save_rows,
        selection_default={"selection": {"rows": table_rows, "columns": [], "cells": []}},
        selection_mode="multi-row",
        hide_index=True,
        width="stretch",
        column_config={
            "year": st.column_config.NumberColumn("Model year", format="%d"),
            "price": st.column_config.NumberColumn("Price", format="dollar"),
            "odometer": st.column_config.NumberColumn("Mileage", format="localized"),
            "condition": "Condition",
            "state": "State",
            "vs_expected": st.column_config.NumberColumn(
                "Vs typical", format="dollar",
                help="Price minus the typical price for that model year and mileage, in your car's condition. "
                     "Positive: asking more than typical."),
        },
    )
st.caption("Similar listings: Craigslist listings from April–May 2021 for the same make and model within "
           f"±{YEAR_WINDOW} model years. Prices are what sellers asked, not what cars sold for.")
