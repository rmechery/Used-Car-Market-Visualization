"""Task 1.3: compare a few models side by side on price and specs.

Coordinated views:
- At a glance: one small bar chart per measure, all visible at once. Click a bar to highlight that car everywhere.
- Price spread: box plots of each car's listing prices, with the listings behind them.
- Comparison table with inline bars and what each car does best.
"""
import altair as alt
import pandas as pd
import streamlit as st

from app.car_picker import car_picker
from app.data import load_matched_listings, load_specs

MIN_LISTINGS = 100
DEFAULT_CARS = ["Honda Civic", "Hyundai Elantra", "Toyota Corolla"]
SPREAD_POINTS = 300  # listings drawn behind each box plot (a random sample)
# Measure: (title, lower is better, value label, axis format)
MEASURES = {
    "price": ("Price", True, lambda v: f"${v:,.0f}", "$,.0f"),
    "hp": ("Horsepower", False, lambda v: f"{v:.0f} hp", "d"),
    "highway_mpg": ("Highway MPG", False, lambda v: f"{v:.0f} mpg", "d"),
    "city_mpg": ("City MPG", False, lambda v: f"{v:.0f} mpg", "d"),
}


@st.cache_data
def load_model_listings():
    return load_matched_listings()[["car", "price", "odometer", "year"]]


@st.cache_data
def load_model_summary():
    """One row per model: median listing values joined to median specs across model years."""
    listings = load_model_listings()
    specs = load_matched_listings()[["car", "manufacturer", "model"]].drop_duplicates("car").merge(
        load_specs().groupby(["manufacturer", "model"], as_index=False)[["hp", "highway_mpg", "city_mpg"]].median(),
        on=["manufacturer", "model"],
    ).set_index("car")[["hp", "highway_mpg", "city_mpg"]]
    summary = listings.groupby("car").agg(
        listings=("price", "size"), price=("price", "median")
    ).join(specs)
    return summary[summary.listings >= MIN_LISTINGS]


def best_cars(stats):
    """For each measure, the car(s) with the best value among the cars shown."""
    best = {}
    for measure, (_, lower_better, _, _) in MEASURES.items():
        column = stats[measure].dropna()
        if len(column) > 1:
            target = column.min() if lower_better else column.max()
            best[measure] = set(column[column == target].index)
    return best


def glance_panel(stats, measure, colors, focus, best):
    """Horizontal bars, one per car, for one measure. The best car's label says so."""
    title, _, label, axis_format = MEASURES[measure]
    data = stats[[measure]].reset_index().dropna()
    data["label"] = [label(v) + ("  ★" if car in best.get(measure, ()) else "")
                     for car, v in zip(data.car, data[measure])]
    pick = alt.selection_point(name="pick", fields=["car"], on="click")
    order = list(colors)
    base = alt.Chart(data).encode(
        y=alt.Y("car:N", sort=order, axis=None),
        x=alt.X(f"{measure}:Q", title=None, scale=alt.Scale(domain=[0, data[measure].max() * 1.35], nice=False),
                axis=alt.Axis(format=axis_format, tickCount=3, labelColor="#8a8a8a")),
        tooltip=[alt.Tooltip("car:N", title="Car"), alt.Tooltip("label:N", title=title)],
    )
    faded = (alt.condition(f"datum.car == {focus!r}", alt.value(1), alt.value(0.25)) if focus in colors
             else alt.value(1))
    bars = base.mark_bar(cornerRadiusEnd=3, size=16).encode(
        color=alt.Color("car:N", scale=alt.Scale(domain=order, range=list(colors.values())), legend=None),
        opacity=faded,
    ).add_params(pick)
    text = base.mark_text(align="left", dx=5, fontSize=12, color="#262626").encode(text="label:N", opacity=faded)
    return (bars + text).properties(height=alt.Step(26))


def spread_chart(listings, colors, focus, x_max):
    """Box plot of listing prices per car, over a jittered sample of the listings."""
    order = list(colors)
    color = alt.Color("car:N", scale=alt.Scale(domain=order, range=list(colors.values())), legend=None)
    faded = (alt.condition(f"datum.car == {focus!r}", alt.value(1), alt.value(0.2)) if focus in colors
             else alt.value(1))
    pick = alt.selection_point(name="pick", fields=["car"], on="click")
    y = alt.Y("car:N", sort=order, title=None, axis=alt.Axis(labelFontSize=12, labelLimit=200))
    x = alt.X("price:Q", title="Listing price ($)", scale=alt.Scale(domain=[0, x_max], nice=False),
              axis=alt.Axis(format="$,.0f"))
    shuffled = listings.sample(frac=1, random_state=0)
    sample = shuffled[shuffled.groupby("car").cumcount() < SPREAD_POINTS]  # up to SPREAD_POINTS per car
    sample = sample.astype({"car": object})  # plain strings: the chart reads pandas' newer string type as undefined
    dots = alt.Chart(sample).transform_calculate(jitter="random()").mark_circle(size=14, clip=True).encode(
        x=x, y=y, yOffset=alt.YOffset("jitter:Q", scale=alt.Scale(domain=[0, 1])), color=color,
        opacity=alt.condition(f"datum.car == {focus!r}", alt.value(0.35), alt.value(0.06)) if focus in colors
        else alt.value(0.22),
        tooltip=[alt.Tooltip("car:N", title="Car"), alt.Tooltip("year:Q", title="Model year", format="d"),
                 alt.Tooltip("price:Q", title="Price", format="$,.0f"),
                 alt.Tooltip("odometer:Q", title="Mileage", format=",.0f")],
    )
    # Boxes drawn from quartiles worked out here (Altair's box plot can't take a click selection).
    prices = listings.groupby("car").price
    box = prices.quantile([0.25, 0.5, 0.75]).unstack().set_axis(["q1", "median", "q3"], axis=1)
    box["n"] = prices.size()
    iqr = box.q3 - box.q1
    low_fence, high_fence = (box.q1 - 1.5 * iqr).clip(lower=0), box.q3 + 1.5 * iqr
    within = listings.join(pd.DataFrame({"lo": low_fence, "hi": high_fence}), on="car")
    within = within[within.price.between(within.lo, within.hi)].groupby("car").price
    box["low"], box["high"] = within.min(), within.max()
    box = box.reset_index()
    box_tooltip = [alt.Tooltip("car:N", title="Car"), alt.Tooltip("median:Q", title="Median", format="$,.0f"),
                   alt.Tooltip("q1:Q", title="25th percentile", format="$,.0f"),
                   alt.Tooltip("q3:Q", title="75th percentile", format="$,.0f"),
                   alt.Tooltip("low:Q", title="Typical low", format="$,.0f"),
                   alt.Tooltip("high:Q", title="Typical high", format="$,.0f"),
                   alt.Tooltip("n:Q", title="Listings", format=",")]
    base = alt.Chart(box).encode(y=y, tooltip=box_tooltip)
    whiskers = base.mark_rule(strokeWidth=1.5, clip=True).encode(x=x, x2="high:Q", color=color, opacity=faded
                                                                 ).transform_calculate(price="datum.low")
    boxes = base.mark_bar(size=20, cornerRadius=2, clip=True).encode(
        x=alt.X("q1:Q", scale=alt.Scale(domain=[0, x_max], nice=False)), x2="q3:Q", color=color, opacity=faded,
    ).add_params(pick)
    medians = base.mark_tick(color="white", thickness=2.5, size=20, clip=True).encode(
        x=alt.X("median:Q", scale=alt.Scale(domain=[0, x_max], nice=False)))
    return (dots + whiskers + boxes + medians).properties(height=len(order) * 58 + 10)


st.title("Compare Models")
st.markdown(
    "Shortlist a few models and compare them side by side: what they typically cost on the used market "
    "and how powerful and efficient they are. Then check how widely each model's "
    "prices vary before you set a budget."
)

summary = load_model_summary()
colors, compared = car_picker(
    "cm", sorted(summary.index), summary.listings, DEFAULT_CARS,
    help=f"Models with at least {MIN_LISTINGS} listings that match the specs data.",
)
if not compared:
    st.info("Add a car above to compare it.")
    st.stop()
if not colors:
    st.info("All cars are switched off. Switch one on to see it in the charts.")
    st.stop()

stats = summary.loc[list(colors)]
best = best_cars(stats)

# A car clicked in any chart is highlighted in all of them, until Clear highlight is pressed.
focus = st.session_state.get("cm_focus")
if focus not in colors:
    focus = None
chart_keys = []


def save_focus(key):
    picked = st.session_state[key].selection.get("pick") or []
    st.session_state.cm_focus = picked[0]["car"] if picked else None


def clickable(chart, key):
    key = f"cm-{key}-{focus}-{'-'.join(colors)}"
    st.altair_chart(chart, key=key, on_select=lambda: save_focus(key), selection_mode="pick", width="stretch")


GLANCE_HELP = (
    "One chart per measure, each bar a car in its color. ★ marks the best of the cars shown: the lowest price and "
    "the highest horsepower and MPG.  \n"
    "Click a bar to highlight that car in every chart on the page; press Clear highlight to undo it. Price is the "
    "median of 2021 listings; specs are medians across model years 1990–2017."
)
with st.container(border=True):
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.markdown("**At a glance**", help=GLANCE_HELP)
        st.markdown(
            "&nbsp;&nbsp;".join(f"<span style='color:{c};font-size:1.1rem'>●</span>&nbsp;{car}"
                                for car, c in colors.items()),
            unsafe_allow_html=True, width="content",
        )
    st.caption("★ marks the best of the cars shown on each measure. Click a bar to highlight that car on the page.")
    for row in (list(MEASURES)[:2], list(MEASURES)[2:]):  # a 2 x 2 grid
        for column, measure in zip(st.columns(2, gap="large"), row):
            title, lower_better, _, _ = MEASURES[measure]
            with column:
                st.markdown(f"**{title}** <span style='color:#8a8a8a;font-size:0.8rem'>"
                            f"{'lower' if lower_better else 'higher'} is better</span>", unsafe_allow_html=True)
                clickable(glance_panel(stats, measure, colors, focus, best), measure)
    if focus:
        # Clicking empty space can't clear it: each chart is redrawn after a click, so it has no selection to clear.
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.caption(f"Highlighting {focus}.", width="content")
            st.button("Clear highlight", key="cm_clear_focus", type="tertiary", icon=":material/close:",
                      on_click=lambda: st.session_state.update(cm_focus=None))

listings = load_model_listings()
listings = listings[listings.car.isin(colors) & (listings.price > 0)]
x_max = float(listings.price.quantile(0.98)) * 1.05
SPREAD_HELP = (
    "Each box covers the middle half of a car's listing prices; the white line is the median and the whiskers "
    "reach the typical low and high ends. Faint dots are individual listings (up to "
    f"{SPREAD_POINTS} per car). Hover a dot for its details. Click a box to highlight that car on the page. "
    "A wide box means prices vary a lot, so shop around."
)
with st.container(border=True):
    st.markdown("**Price spread**", help=SPREAD_HELP)
    st.caption("How to read it: each box spans the middle half of a car's listing prices, the white line is the "
               "median, and the whiskers reach the typical low and high. Faint dots are single listings. "
               "A wider box means prices vary more.")
    clickable(spread_chart(listings, colors, focus, x_max), "spread")

with st.container(border=True):
    st.subheader("Comparison table", help="Bars are scaled to the largest value among the cars shown. "
                                          "Click a column header to sort.")
    table = stats.copy()
    table["best_at"] = [", ".join(MEASURES[m][0] for m, cars in best.items() if car in cars) or "–"
                        for car in table.index]
    table = table.reset_index().rename(columns={"index": "car"})
    whole = ["listings", "price", "hp", "highway_mpg", "city_mpg"]
    table[whole] = table[whole].round().astype("Int64")

    def bar(label, column, fmt):
        return st.column_config.ProgressColumn(label, format=fmt, min_value=0,
                                               max_value=int(table[column].max() or 1))

    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config={
            "car": "Car",
            "listings": st.column_config.NumberColumn("Listings", format="localized"),
            "price": bar("Median price", "price", "dollar"),
            "hp": bar("Horsepower", "hp", "%d"),
            "highway_mpg": bar("Highway MPG", "highway_mpg", "%d"),
            "city_mpg": bar("City MPG", "city_mpg", "%d"),
            "best_at": st.column_config.TextColumn("Best at", help="Measures where this car beats the others shown."),
        },
    )
st.caption("Price: median of Craigslist listings from April–May 2021. Specs (horsepower, MPG): "
           "medians across model years 1990–2017 from the car features dataset.")
