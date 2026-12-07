"""Overview: the problem, who the dashboard is for, the tasks, the data, and how to use it."""
import altair as alt
import streamlit as st

from app.data import BLUE, load_listings, load_matched_listings, load_specs

EXPLORE = "app/views/budget.py"
COMPARE = "app/views/compare_models.py"
VALUE = "app/views/compare_competition.py"
DEPRECIATION = "app/views/depreciation.py"


@st.cache_data
def data_facts():
    listings, specs, matched = load_listings(), load_specs(), load_matched_listings()
    by_year = listings[listings.year.between(1990, 2021)].year.value_counts().sort_index().rename_axis("year")
    return {
        "listings": len(listings),
        "makes": listings.manufacturer.nunique(),
        "states": listings.state.nunique(),
        "spec_models": len(specs[["manufacturer", "model"]].drop_duplicates()),
        "matched": len(matched),
        "matched_models": matched.car.nunique(),
        "no_condition": listings.condition.isna().mean(),
        "median_price": listings.price.median(),
        "by_year": by_year.reset_index(name="listings"),
    }


facts = data_facts()

st.title("Car Finder")
st.markdown(
    "#### See the whole used car market at once, so you can buy or sell with confidence."
)

# --- 1. The problem -------------------------------------------------------------------------------------------------
st.subheader("The problem")
st.markdown(
    "Buying or selling a used car means making a big decision from thousands of scattered listings. The same model "
    "can be listed for a few thousand dollars or for three times that, depending on its age, mileage, condition, and "
    "where it's sold. First-time buyers can't tell a good deal from a red flag, and sellers can't tell whether their "
    "asking price is fair or will scare buyers off.  \n"
    "Scrolling through listings one at a time hides the bigger picture. **Car Finder** turns "
    f"{facts['listings']:,} real listings into linked, interactive charts, so you can see what's typical, spot what "
    "stands out, and compare your options side by side."
)

# --- 2. Who it's for ------------------------------------------------------------------------------------------------
st.subheader("Who it's for")
buyer, seller = st.columns(2)
with buyer.container(border=True, height="stretch"):
    st.markdown("##### :material/person_search: First-time buyer")
    st.markdown(
        "A young adult (18–25) buying their first used car, often on a tight budget and new to cars.  \n"
        "**Wants to:** find a car their budget can buy, spot good deals, and narrow down a shortlist.  \n"
        "**Challenge:** too many options, and little experience telling a bargain from a problem car."
    )
    st.page_link(EXPLORE, label="Explore Market: what can my budget buy?", icon=":material/grid_view:")
    st.page_link(COMPARE, label="Compare Models: which car on my shortlist?", icon=":material/compare_arrows:")
with seller.container(border=True, height="stretch"):
    st.markdown("##### :material/sell: Seller")
    st.markdown(
        "Someone selling their car, with some car experience but little feel for the market.  \n"
        "**Wants to:** set a fair, competitive asking price and decide when to sell.  \n"
        "**Challenge:** a natural bias toward a higher price, and factors like mileage and condition that are easy "
        "to overlook."
    )
    st.page_link(VALUE, label="Value My Car: what is my car worth?", icon=":material/price_check:")
    st.page_link(DEPRECIATION, label="Depreciation: when should I sell?", icon=":material/trending_down:")

# --- 3. Tasks -------------------------------------------------------------------------------------------------------
st.subheader("What you can do")
with st.container(border=True):
    st.markdown(
        "| | Task | The question it answers | Where |\n"
        "|---|---|---|---|\n"
        "| 1.1 | Find a car within budget | *With $5,000, what model years and mileages can I get?* "
        "| **Explore Market**: heatmap of model year × mileage |\n"
        "| 1.2 | Find pricing outliers | *Which listings are cheap for what they are, and do they have red flags?* "
        "| **Explore Market**: price vs mileage scatter and possible deals table |\n"
        "| 1.3 | Compare models | *How do the cars on my shortlist compare on price, power, and fuel economy?* "
        "| **Compare Models**: at-a-glance bars, price spread, comparison table |\n"
        "| 2.1 | Estimate a fair price | *What do cars like mine list for?* "
        "| **Value My Car**: suggested price and typical range |\n"
        "| 2.2 | Compare the competition | *Is my car newer, lower-mileage, or in better shape than others?* "
        "| **Value My Car**: price vs mileage scatter, where you stand, similar listings |\n"
        "| 2.3 | Understand depreciation | *How fast does my car lose value with age and miles?* "
        "| **Depreciation**: retained value by age and by mileage |"
    )

# --- 4. The data ----------------------------------------------------------------------------------------------------
st.subheader("The data")
a, b, c, d = st.columns(4)
a.metric("Listings", f"{facts['listings']:,}", border=True,
         help="Craigslist used car listings after cleaning: reposts removed, and prices under $500 or over $250,000 "
              "and odometers under 100 or over 500,000 miles dropped as placeholders or typos.")
b.metric("Makes", facts["makes"], border=True)
c.metric("States", facts["states"], border=True, help="All 50 states and Washington, D.C.")
d.metric("Models with specs", f"{facts['matched_models']:,}", border=True,
         help=f"Models whose listings match the specs data, covering {facts['matched']:,} listings. Used for "
              "horsepower, MPG, and MSRP.")

sources, chart = st.columns([3, 2])
with sources.container(border=True, height="stretch"):
    st.markdown(
        "**[Used Cars Dataset](https://www.kaggle.com/datasets/austinreese/craigslist-carstrucks-data)** (Kaggle, "
        "public). Craigslist listings scraped in April–May 2021: price, model year, make, model, odometer, "
        "condition, and state.  \n"
        "**[Car Features and MSRP](https://www.kaggle.com/datasets/CooperUnion/cardataset)** (Kaggle, public). "
        f"Specs for {facts['spec_models']:,} models, model years 1990–2017: horsepower, highway and city MPG, and "
        "the original sticker price (MSRP).  \n\n"
        "**How they fit together:** listings are joined to specs by make, model, and model year. From them the "
        "dashboard derives:\n"
        "- **Similar listings:** the same make, model, and model year (or within 2 years on Value My Car), used "
        "for typical prices, deals, and suggested prices.\n"
        "- **Possible deals:** listings priced below the low end of similar listings (Q1 − 1.5 × IQR).\n"
        "- **Retained value:** price ÷ MSRP, so cars of different prices lose value on the same scale."
    )
with chart.container(border=True, height="stretch"):
    st.markdown("**Listings by model year**",
                help="Most listings are cars from the last 15 years. Hover a bar for the count.")
    st.altair_chart(
        alt.Chart(facts["by_year"]).mark_bar(color=BLUE).encode(
            x=alt.X("year:O", title="Model year", axis=alt.Axis(values=list(range(1990, 2022, 5)), labelAngle=0)),
            y=alt.Y("listings:Q", title="Listings", axis=alt.Axis(format="~s")),
            tooltip=[alt.Tooltip("year:O", title="Model year"), alt.Tooltip("listings:Q", title="Listings", format=",")],
        ).properties(height=240),
        width="stretch",
    )

with st.container(border=True):
    st.markdown("**Limitations to keep in mind**")
    st.markdown(
        "- **Asking prices, not sale prices.** Cars often sell for less than they're listed for.\n"
        "- **One snapshot.** All listings were posted in April–May 2021, during a period of unusually high used car "
        "prices.\n"
        f"- **Condition is often missing.** {facts['no_condition']:.0%} of listings don't state one, and sellers "
        "rate their own cars.\n"
        "- **Specs and MSRP stop at 2017,** so depreciation uses 2015–2017 models, and newer cars have no specs.\n"
        "- **Model names must match exactly** to join the two datasets, so listings with a trim in the name "
        "(\"civic lx\") are left out of the pages that use specs."
    )

# --- 5. How to use it -----------------------------------------------------------------------------------------------
st.subheader("How to use it")
TIPS = [
    (":material/filter_alt:", "Filter", "Set a budget, makes, and states, or enter your car's details, to focus "
                                        "every chart on the cars that matter to you."),
    (":material/highlight_alt:", "Drag a box", "On the Explore Market heatmap or the Value My Car scatter plot, "
                                               "drag a box to narrow the other charts and tables to those listings."),
    (":material/ads_click:", "Click to highlight", "On Compare Models, click a car to highlight it in every chart."),
    (":material/info:", "Hover for details", "Hover any dot, bar, or cell for its exact numbers."),
    (":material/check_box:", "Tick table rows", "Tick listings in a table to ring them in the scatter plot above."),
    (":material/help:", "Look for the ?", "Each chart's ? icon explains how to read it and what you can do with it. "
                                          "Your inputs are kept when you switch pages."),
]
for row in (TIPS[:3], TIPS[3:]):
    for column, (icon, title, text) in zip(st.columns(3), row):
        with column.container(border=True, height="stretch"):
            st.markdown(f"**{icon} {title}**  \n{text}")

st.caption("CS571 final project by Ryan Mechery, Skye Iley, and Nam Nguyen.")
