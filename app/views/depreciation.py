"""Task 2.3: how does a model's retained value (price / MSRP) drop with age and mileage? Compare several models."""
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from app.data import SNAPSHOT_YEAR, load_matched_listings, load_specs
from app.state import default

MIN_PER_POINT = 10  # hide age or mileage groups with fewer listings than this
MIN_LISTINGS = 50  # a model needs this many listings to be offered
MILEAGE_BIN = 40_000
# One color per slot, given when a car is added, so a car keeps its color when others are hidden or removed.
# Blue first to match the app theme; the rest are color-blind-safe (Okabe-Ito).
PALETTE = ["#2171b5", "#e69f00", "#009e73", "#cc79a7", "#d55e00", "#56b4e9"]
MAX_CARS = len(PALETTE)
DEFAULT_CARS = ["Toyota Corolla", "Honda Civic", "Ford Focus"]
# The MSRP data reaches 2017, and for most models only 2015-2017 match listings, so the page uses those three
# model years (ages 4-6 in 2021) for every car. That keeps the comparison fair: same ages for every car.
MODEL_YEARS = (2015, 2017)


@st.cache_data
def load_retained_value():
    """Listings joined to MSRP by make, model, and model year (MSRP data covers 1990-2017)."""
    msrp = load_specs()[["manufacturer", "model", "year", "msrp"]]
    df = load_matched_listings().merge(msrp, on=["manufacturer", "model", "year"])
    df["retained"] = df.price / df.msrp
    df["age"] = SNAPSHOT_YEAR - df.year
    df["year"] = df.year.astype(int)
    df["mileage"] = (df.odometer // MILEAGE_BIN) * MILEAGE_BIN + MILEAGE_BIN / 2
    # Drop implausible ratios (typos, parts cars, MSRP mismatches).
    return df[df.retained.between(0.05, 1.5) & df.year.between(*MODEL_YEARS)]


def trend(df, column):
    """Median and middle 50% of retained value per car and age (or mileage bin)."""
    stats = df.groupby(["car", column]).retained.agg(
        median="median", q1=lambda s: s.quantile(0.25), q3=lambda s: s.quantile(0.75), n="size"
    )
    return stats[stats.n >= MIN_PER_POINT].reset_index()


def yearly_drop(df):
    """Share of MSRP lost per year of age: the slope of a straight line through each car's listings."""
    def slope(g):
        return -np.polyfit(g.age, g.retained, 1)[0] if g.age.nunique() > 1 else np.nan
    if df.empty:
        return pd.Series(dtype=float)
    return df.groupby("car")[["age", "retained"]].apply(slope)


def rank_text(rank, total, best, worst):
    """'highest of 3', '2nd highest of 3', 'lowest of 3' for a car's rank among the cars shown."""
    rank = int(rank)
    if rank == 1:
        return f"{best} of {total}"
    if rank == total:
        return f"{worst} of {total}"
    return f"{rank}{ {2: 'nd', 3: 'rd'}.get(rank, 'th') } {best} of {total}"


def chart(stats, column, title, axis_format, colors, y_max, show_band):
    """Retained value by age or mileage, one line per car. Hovering near a dot highlights that car."""
    hover = alt.selection_point(name="hover", fields=["car"], on="pointerover", clear="pointerout", nearest=True)
    base = alt.Chart(stats).encode(
        x=alt.X(f"{column}:Q", title=title, scale=alt.Scale(zero=False),
                axis=alt.Axis(format=axis_format, tickMinStep=1)),
        color=alt.Color("car:N", title=None, scale=alt.Scale(domain=list(colors), range=list(colors.values())),
                        legend=alt.Legend(orient="top", symbolSize=120, symbolOpacity=1)),
    )
    tooltip = [
        alt.Tooltip("car:N", title="Car"),
        alt.Tooltip(f"{column}:Q", title=title, format=axis_format),
        alt.Tooltip("median:Q", title="Median retained", format=".0%"),
        alt.Tooltip("q1:Q", title="25th percentile", format=".0%"),
        alt.Tooltip("q3:Q", title="75th percentile", format=".0%"),
        alt.Tooltip("n:Q", title="Listings", format=","),
    ]
    # Both charts get the same y range so they can be read against each other.
    y = alt.Y("median:Q", title="Retained value (price / MSRP)", scale=alt.Scale(domain=[0, y_max]),
              axis=alt.Axis(format=".0%"))
    faded = alt.condition(hover, alt.value(1), alt.value(0.15))
    line = base.mark_line(strokeWidth=2.5).encode(y=y, opacity=faded)
    points = base.mark_circle(size=70, stroke="white", strokeWidth=1).encode(
        y="median:Q", opacity=faded, tooltip=tooltip
    ).add_params(hover)
    layers = [line, points]
    if show_band:
        layers.insert(0, base.mark_area(opacity=0.12).encode(y="q1:Q", y2="q3:Q").transform_filter(hover))
    return alt.layer(*layers).properties(height=380)


st.title("Depreciation")
st.markdown(
    "See how fast a car loses value: the share of its original sticker price (MSRP) that sellers ask for as it "
    "gets older and racks up miles. Add several models to compare which ones hold their value best.  \n"
    f"Uses {MODEL_YEARS[0]}–{MODEL_YEARS[1]} models (4–6 years old in 2021): the MSRP data ends at {MODEL_YEARS[1]}, "
    "and for most models those are the only years with enough listings."
)

df = load_retained_value()
counts = df.car.value_counts()
all_cars = sorted(counts[counts >= MIN_LISTINGS].index)

# The compared cars: a list of {"car", "color"} in the order they were added. Not a widget, so it's kept as is.
if "dep_cars" not in st.session_state:
    starting = [car for car in DEFAULT_CARS if car in all_cars] or all_cars[:1]
    st.session_state.dep_cars = [{"car": car, "color": PALETTE[i]} for i, car in enumerate(starting)]
compared = st.session_state.dep_cars


def add_car():
    car = st.session_state.get("dep_add")
    if car and car not in [c["car"] for c in compared] and len(compared) < MAX_CARS:
        used = {c["color"] for c in compared}
        compared.append({"car": car, "color": next(p for p in PALETTE if p not in used)})
        st.session_state[f"keep_dep_show_{car}"] = True
    st.session_state.dep_add = None  # back to the placeholder, ready for the next car


def remove_car(car):
    st.session_state.dep_cars = [c for c in compared if c["car"] != car]
    st.session_state.pop(f"keep_dep_show_{car}", None)


with st.container(border=True):
    with st.container(horizontal=True, vertical_alignment="bottom", gap="large"):
        st.selectbox(
            "Cars to compare",
            [car for car in all_cars if car not in [c["car"] for c in compared]],
            index=None,
            key="dep_add",
            on_change=add_car,
            placeholder=f"Add a car (up to {MAX_CARS})" if len(compared) < MAX_CARS else f"Up to {MAX_CARS} cars",
            disabled=len(compared) >= MAX_CARS,
            help=f"Models with at least {MIN_LISTINGS} listings that match a known MSRP. Switch a car off to hide it "
                 "from the charts without losing it, or remove it with ✕.",
        )
        st.session_state.setdefault("keep_dep_band", True)
        # Sits beside the dropdown, bottom-aligned with it.
        with st.container(width="content"):
            show_band = st.toggle("Show middle 50% band", key="keep_dep_band",
                                  help="Shade the range covering the middle half of listings at each age or "
                                       "mileage. Hover a car to see only its band.")
    if not compared:
        st.caption("No cars yet. Pick one above.")
    # The chosen cars, three to a row.
    grid = st.columns(3, gap="medium")
    for i, entry in enumerate(compared):
        car, swatch = entry["car"], entry["color"]
        with grid[i % 3].container(horizontal=True, vertical_alignment="center", gap="small"):
            st.session_state.setdefault(f"keep_dep_show_{car}", True)
            st.toggle(car, key=f"keep_dep_show_{car}", label_visibility="collapsed", width="content")
            st.markdown(
                f"<span style='color:{swatch};font-size:1.2rem;line-height:1'>●</span>&nbsp; {car}"
                f"&nbsp;<span style='color:#8a8a8a;font-size:0.8rem'>{counts[car]:,} listings</span>",
                unsafe_allow_html=True, width="stretch",
            )
            st.button("", icon=":material/close:", key=f"dep_remove_{car}", type="tertiary",
                      on_click=remove_car, args=(car,), help=f"Remove {car}")

visible = [c for c in compared if st.session_state.get(f"keep_dep_show_{c['car']}", True)]
if not compared:
    st.info("Add a car above to see how it depreciates.")
    st.stop()
if not visible:
    st.info("All cars are switched off. Switch one on to see it in the charts.")
    st.stop()

colors = {c["car"]: c["color"] for c in visible}
shown = df[df.car.isin(colors)]
by_age, by_mileage = trend(shown, "age"), trend(shown, "mileage")
drops = yearly_drop(shown)

# Summary cards for one car, picked from the cars shown.
focus = st.segmented_control(
    "Summary for", list(colors), key=default("keep_dep_focus", next(iter(colors)), list(colors)), required=True,
    help="Pick one of the cars shown to see its numbers. The ranks compare it with the other cars shown.",
)
one = shown[shown.car == focus]
n_cars = len(colors)
retained = shown.groupby("car").retained.median().reindex(list(colors))
ranked = drops.reindex(list(colors)).dropna()
a, b, c, d = st.columns(4)
a.metric("Listings", f"{len(one):,}", border=True, height="stretch",
         help=f"Listings of {focus}, model years {MODEL_YEARS[0]}–{MODEL_YEARS[1]}, with a matching MSRP.")
b.metric("Median retained value", f"{one.retained.median():.0%}" if len(one) else "–",
         rank_text(retained.rank(ascending=False)[focus], n_cars, "highest", "lowest") if n_cars > 1 else None,
         delta_color="off", delta_arrow="off", border=True, height="stretch",
         help="Median asking price as a share of MSRP.")
c.metric("Value lost per year", f"{ranked[focus]:.1%}" if focus in ranked else "–",
         rank_text(ranked.rank()[focus], len(ranked), "slowest", "fastest") if len(ranked) > 1 and focus in ranked
         else None, delta_color="off", delta_arrow="off", border=True, height="stretch",
         help="Share of MSRP lost per year of age (a straight-line fit through its listings). Negative means older "
              "model years are listed for more.")
d.metric("Median price", f"${one.price.median():,.0f}" if len(one) else "–",
         f"MSRP ${one.msrp.median():,.0f}" if len(one) else None, delta_color="off", delta_arrow="off",
         border=True, height="stretch", help="Median asking price, and the median original MSRP of its listings.")

CHART_HELP = (
    "Each line is a car's median asking price as a share of its original MSRP; each dot is one {group}. "
    "A steeper drop marks where depreciation speeds up. The shaded band covers the middle half of listings.  \n"
    "Hover near a dot to highlight that car, show only its band, and see its numbers. Both charts share the same "
    "y axis. {note}Groups with fewer than " + str(MIN_PER_POINT) + " listings are hidden."
)
missing = sorted(set(colors) - set(by_age.car) - set(by_mileage.car))
if by_age.empty and by_mileage.empty:
    st.info("Not enough listings to plot these cars.")
else:
    y_max = min(1.5, max(by_age.q3.max() if len(by_age) else 0, by_mileage.q3.max() if len(by_mileage) else 0) + 0.05)
    left, right = st.columns(2)
    with left.container(border=True, height="stretch"):
        st.markdown("**Retained value by age**", help=CHART_HELP.format(group="age (2021 minus model year)", note=""))
        st.altair_chart(chart(by_age, "age", "Age (years)", "d", colors, y_max, show_band), width="stretch")
    with right.container(border=True, height="stretch"):
        st.markdown("**Retained value by mileage**", help=CHART_HELP.format(
            group="mileage group", note=f"Mileage is grouped into {MILEAGE_BIN:,}-mile bins. "))
        st.altair_chart(chart(by_mileage, "mileage", "Odometer (miles)", ",.0f", colors, y_max, show_band),
                        width="stretch")
    if missing:
        st.caption(f"Too few listings to plot: {', '.join(missing)}.")

with st.container(border=True):
    st.subheader("Summary by car", help="One row per car shown. "
                                        "Click a column header to sort.")
    summary = (
        shown.groupby("car")
        .agg(listings=("price", "size"), msrp=("msrp", "median"), price=("price", "median"),
             retained=("retained", "median"), mileage=("odometer", "median"))
        .assign(drop=drops * 100, retained=lambda t: t.retained * 100)
        .reindex(list(colors)).dropna(subset=["listings"])
        .round({"mileage": -2}).astype({"listings": int, "msrp": int, "price": int, "mileage": int})
        .reset_index()
    )
    st.dataframe(
        summary,
        hide_index=True,
        width="stretch",
        column_config={
            "car": "Car",
            "listings": st.column_config.NumberColumn("Listings", format="localized"),
            "msrp": st.column_config.NumberColumn("Median MSRP", format="dollar"),
            "price": st.column_config.NumberColumn("Median price", format="dollar"),
            "retained": st.column_config.ProgressColumn("Retained value", format="%.0f%%", min_value=0, max_value=100),
            "drop": st.column_config.NumberColumn("Lost per year", format="%.1f%%",
                                                  help="Share of MSRP lost per year of age (straight-line fit)."),
            "mileage": st.column_config.NumberColumn("Median mileage", format="localized"),
        },
    )
st.caption("Craigslist listings from April–May 2021 matched to MSRP by make, model, and model year, 2015–2017 models. "
           "Ratios below 5% or above 150% of MSRP are dropped as likely typos.")
