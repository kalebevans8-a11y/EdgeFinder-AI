
import streamlit as st
import requests
import pandas as pd
import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

st.set_page_config(
    page_title="EdgeFinder AI",
    page_icon="🎯",
    layout="wide"
)

TZ = ZoneInfo("America/Los_Angeles")

SPORTS = {
    "NFL": 2,
    "NBA": 4,
    "MLB": 3,
    "NHL": 6,
    "College Football": 1,
    "College Basketball": 5,
    "WNBA": 8
}

BOOKS = {
    "19": "DraftKings",
    "22": "BetMGM",
    "23": "FanDuel"
}

MARKETS = {
    1: "Moneyline",
    2: "Spread",
    3: "Total"
}

st.markdown("""
<style>
.block-container {
    max-width: 1100px;
    padding-top: 2rem;
}
.play-card {
    border: 1px solid #343943;
    border-radius: 16px;
    padding: 22px;
    margin-bottom: 16px;
}
.ev-positive {
    color: #22c55e;
    font-size: 25px;
    font-weight: bold;
}
</style>
""", unsafe_allow_html=True)

st.title("🎯 EdgeFinder AI")
st.caption("Daily market EV scanner | Paper trading")

def decimal_odds(price):
    if price > 0:
        return 1 + price / 100
    return 1 + 100 / abs(price)

def implied_probability(price):
    return 1 / decimal_odds(price)

def format_odds(price):
    return f"{price:+.0f}"

@st.cache_data(ttl=300, show_spinner=False)
def fetch_events(sport_id, date_string, offset):

    url = (
        f"https://therundown.io/api/v2/sports/"
        f"{sport_id}/events/{date_string}"
    )

    response = requests.get(
        url,
        headers={
            "X-TheRundown-Key":
            st.secrets["RUNDOWN_API_KEY"]
        },
        params={
            "offset": offset,
            "market_ids": "1,2,3",
            "affiliate_ids": "19,22,23",
            "main_line": "true",
            "hide_closed": "true"
        },
        timeout=25
    )

    response.raise_for_status()

    return response.json().get("events", [])

st.sidebar.header("Scanner Settings")

selected_sports = st.sidebar.multiselect(
    "Sports",
    list(SPORTS.keys()),
    default=["NFL", "NBA"]
)

search_date = st.sidebar.date_input(
    "Game date",
    datetime.now(TZ).date(),
    min_value=datetime.now(TZ).date(),
    max_value=datetime.now(TZ).date()
    + timedelta(days=7)
)

stake = st.sidebar.number_input(
    "Hypothetical stake ($)",
    min_value=1.0,
    max_value=10000.0,
    value=100.0,
    step=25.0
)

minimum_ev = st.sidebar.slider(
    "Minimum estimated EV (%)",
    0.0, 15.0, 1.0, 0.5
)

selected_markets = st.sidebar.multiselect(
    "Markets",
    list(MARKETS.values()),
    default=list(MARKETS.values())
)

if "rows" not in st.session_state:
    st.session_state.rows = []

if "scanned" not in st.session_state:
    st.session_state.scanned = False

if "errors" not in st.session_state:
    st.session_state.errors = []

if st.button(
    "🔍 Scan Today's Markets",
    type="primary",
    use_container_width=True
):

    rows = []
    errors = []

    target = datetime.combine(
        search_date,
        datetime.min.time(),
        tzinfo=TZ
    )

    offset = -int(
        target.utcoffset().total_seconds() / 60
    )

    progress = st.progress(0)

    for index, sport in enumerate(selected_sports):

        try:
            events = fetch_events(
                SPORTS[sport],
                search_date.isoformat(),
                offset
            )

            for event in events:

                status = (
                    event.get("score") or {}
                ).get("event_status")

                if status != "STATUS_SCHEDULED":
                    continue

                event_id = event.get("event_id")

                if not event_id:
                    continue

                try:
                    game_time = datetime.fromisoformat(
                        event["event_date"].replace(
                            "Z", "+00:00"
                        )
                    ).astimezone(TZ)
                except (ValueError, KeyError, TypeError):
                    continue

                if game_time <= datetime.now(TZ):
                    continue

                teams = event.get("teams") or []

                away = next(
                    (t for t in teams if t.get("is_away")),
                    {}
                )

                home = next(
                    (t for t in teams if t.get("is_home")),
                    {}
                )

                away_name = (
                    away.get("name", "Away") + " " +
                    away.get("mascot", "")
                ).strip()

                home_name = (
                    home.get("name", "Home") + " " +
                    home.get("mascot", "")
                ).strip()

                matchup = f"{away_name} @ {home_name}"

                for market in event.get("markets") or []:

                    try:
                        market_id = int(
                            market.get("market_id")
                        )
                    except (ValueError, TypeError):
                        continue

                    if market_id not in MARKETS:
                        continue

                    if str(market.get("period_id", 0)) != "0":
                        continue

                    market_name = MARKETS[market_id]

                    for participant in (
                        market.get("participants") or []
                    ):

                        name = participant.get("name")

                        if not name:
                            continue

                        for line in (
                            participant.get("lines") or []
                        ):

                            if market_id == 1:
                                value = 0.0
                            else:
                                try:
                                    value = float(
                                        line.get("value")
                                    )
                                except (ValueError, TypeError):
                                    continue

                                if not math.isfinite(value):
                                    continue

                            prices = line.get("prices") or {}

                            if not isinstance(prices, dict):
                                continue

                            for book_id, item in prices.items():

                                book = BOOKS.get(str(book_id))

                                if not book:
                                    continue

                                if isinstance(item, dict):

                                    if item.get("closed_at"):
                                        continue

                                    if item.get("is_main_line") is False:
                                        continue

                                    price = item.get("price")

                                else:
                                    price = item

                                try:
                                    price = float(price)
                                except (ValueError, TypeError):
                                    continue

                                if not math.isfinite(price):
                                    continue

                                if abs(price) < 100:
                                    continue

                                rows.append({
                                    "Event ID": event_id,
                                    "Sport": sport,
                                    "Game": matchup,
                                    "Time": game_time.strftime(
                                        "%b %d, %I:%M %p"
                                    ),
                                    "Start": game_time.isoformat(),
                                    "Market": market_name,
                                    "Selection": name,
                                    "Line": value,
                                    "Sportsbook": book,
                                    "Odds": price,
                                    "Decimal": decimal_odds(price),
                                    "Implied": implied_probability(price)
                                })

        except requests.HTTPError as error:

            errors.append(
                f"{sport}: HTTP {error.response.status_code}"
            )

        except Exception as error:

            errors.append(
                f"{sport}: {type(error).__name__}"
            )

        progress.progress(
            (index + 1) / max(1, len(selected_sports))
        )

    progress.empty()

    st.session_state.rows = rows
    st.session_state.errors = errors
    st.session_state.scanned = True
    st.session_state.scan_date = search_date.isoformat()
    st.session_state.scanned_at = datetime.now(TZ)

def calculate_ev(df):

    results = []

    for _, row in df.iterrows():

        same_market = df[
            (df["Event ID"] == row["Event ID"])
            & (df["Market"] == row["Market"])
        ]

        # Exclude whole-number spreads and totals
        # because pushes require a separate model.
        if row["Market"] != "Moneyline":
            if abs(row["Line"] % 1 - 0.5) > 0.000001:
                continue

        # Exclude soccer and other three-way markets.
        if row["Market"] == "Moneyline":
            if same_market["Selection"].nunique() != 2:
                continue

        same_selection = same_market[
            (same_market["Selection"] == row["Selection"])
            & (same_market["Line"] == row["Line"])
        ]

        fair_probabilities = []

        for book in BOOKS.values():

            # Do not use the offered sportsbook
            # to estimate its own fair probability.
            if book == row["Sportsbook"]:
                continue

            own_side = same_selection[
                same_selection["Sportsbook"] == book
            ]

            opposite = same_market[
                (same_market["Sportsbook"] == book)
                & (
                    same_market["Selection"]
                    != row["Selection"]
                )
            ]

            if row["Market"] == "Spread":

                opposite = opposite[
                    opposite["Line"] == -row["Line"]
                ]

            elif row["Market"] == "Total":

                opposite = opposite[
                    opposite["Line"] == row["Line"]
                ]

                if row["Selection"].lower() == "over":
                    opposite = opposite[
                        opposite["Selection"].str.lower()
                        == "under"
                    ]

                elif row["Selection"].lower() == "under":
                    opposite = opposite[
                        opposite["Selection"].str.lower()
                        == "over"
                    ]

                else:
                    continue

            if len(own_side) != 1 or len(opposite) != 1:
                continue

            p1 = own_side.iloc[0]["Implied"]
            p2 = opposite.iloc[0]["Implied"]

            # Remove sportsbook margin.
            fair_probability = p1 / (p1 + p2)

            fair_probabilities.append(
                fair_probability
            )

        # Require both other sportsbooks.
        if len(fair_probabilities) < 2:
            continue

        fair_probability = (
            sum(fair_probabilities)
            / len(fair_probabilities)
        )

        ev = (
            fair_probability * row["Decimal"] - 1
        ) * 100

        result = row.to_dict()

        result["Fair Probability"] = fair_probability
        result["EV"] = ev
        result["Reference Books"] = len(
            fair_probabilities
        )

        results.append(result)

    return pd.DataFrame(results)

if st.session_state.errors:

    with st.expander("Scan warnings"):
        for error in st.session_state.errors:
            st.write(error)

if st.session_state.rows:

    df = pd.DataFrame(st.session_state.rows)

    keys = [
        "Event ID",
        "Market",
        "Selection",
        "Line",
        "Sportsbook"
    ]

    # Remove identical duplicates.
    df = df.drop_duplicates(
        subset=keys + ["Odds"]
    )

    # Exclude conflicting prices for the same selection.
    df = df.drop_duplicates(
        subset=keys,
        keep=False
    )

    df = df[
        df["Sport"].isin(selected_sports)
        & df["Market"].isin(selected_markets)
    ].copy()

    df = df[
        pd.to_datetime(df["Start"], utc=True)
        > pd.Timestamp.now(tz="UTC")
    ]

    if (
        st.session_state.scan_date
        != search_date.isoformat()
    ):
        st.warning(
            "Date changed. Run a new scan."
        )
        st.stop()

    ev_df = calculate_ev(df)

    if not ev_df.empty:

        ev_df = ev_df.sort_values(
            "EV",
            ascending=False
        )

        ev_df = ev_df.drop_duplicates(
            subset=[
                "Event ID",
                "Market",
                "Selection",
                "Line"
            ]
        )

        positive = ev_df[
            ev_df["EV"] > 0
        ]

        top_five = positive[
            positive["EV"] >= minimum_ev
        ].head(5)

    else:

        positive = pd.DataFrame()
        top_five = pd.DataFrame()

    a, b, c = st.columns(3)

    a.metric(
        "Games Scanned",
        df["Event ID"].nunique()
    )

    b.metric(
        "Estimated +EV",
        len(positive)
    )

    c.metric(
        "Sportsbooks",
        df["Sportsbook"].nunique()
    )

    st.caption(
        "Last scan: " +
        st.session_state.scanned_at.strftime(
            "%b %d, %I:%M %p Pacific"
        )
    )

    st.divider()

    st.subheader("🔥 Top 5 Estimated EV Selections")

    st.caption(
        "Experimental market-consensus estimates. "
        "Not validated predictions."
    )

    if top_five.empty:

        st.info(
            "No selections meet your EV threshold "
            "with enough matching sportsbook data."
        )

    else:

        for rank, (_, play) in enumerate(
            top_five.iterrows(), 1
        ):

            if play["Market"] == "Moneyline":

                selection = (
                    f"{play['Selection']} ML"
                )

            elif play["Market"] == "Spread":

                selection = (
                    f"{play['Selection']} "
                    f"{play['Line']:+g}"
                )

            else:

                selection = (
                    f"{play['Selection']} "
                    f"{play['Line']:g}"
                )

            total_return = (
                stake * play["Decimal"]
            )

            profit = total_return - stake

            expected_profit = (
                stake * play["EV"] / 100
            )

            with st.container(border=True):

                left, right = st.columns([3, 1])

                left.caption(
                    f"#{rank} | {play['Sport']} | "
                    f"{play['Time']} Pacific"
                )

                left.subheader(selection)

                left.write(play["Game"])

                left.caption(
                    f"{play['Sportsbook']} | "
                    f"{play['Market']}"
                )

                right.markdown(
                    f"<div class='ev-positive'>"
                    f"+{play['EV']:.2f}% EV"
                    f"</div>",
                    unsafe_allow_html=True
                )

                right.caption("Estimated")

                a, b, c, d = st.columns(4)

                a.metric(
                    "Odds",
                    format_odds(play["Odds"])
                )

                b.metric(
                    f"${stake:,.0f} Returns",
                    f"${total_return:,.2f}"
                )

                c.metric(
                    "Profit if Won",
                    f"${profit:,.2f}"
                )

                d.metric(
                    "Fair Probability",
                    f"{play['Fair Probability']:.1%}"
                )

                st.caption(
                    f"Estimated EV on ${stake:,.2f}: "
                    f"${expected_profit:,.2f} | "
                    f"Reference sportsbooks: "
                    f"{play['Reference Books']}"
                )

    with st.expander("📊 All Market Comparisons"):

        if not ev_df.empty:

            display = ev_df[[
                "Sport",
                "Game",
                "Market",
                "Selection",
                "Line",
                "Sportsbook",
                "Odds",
                "Fair Probability",
                "EV"
            ]].copy()

            display["Odds"] = display["Odds"].apply(
                format_odds
            )

            display["Fair Probability"] = (
                display["Fair Probability"] * 100
            ).round(2)

            display["EV"] = display["EV"].round(2)

            st.dataframe(
                display,
                hide_index=True,
                use_container_width=True
            )

        else:
            st.info("Insufficient matching odds.")

    with st.expander("🔍 Raw Sportsbook Odds"):

        st.dataframe(
            df[[
                "Sport",
                "Game",
                "Market",
                "Selection",
                "Line",
                "Sportsbook",
                "Odds"
            ]],
            hide_index=True,
            use_container_width=True
        )

        st.download_button(
            "Export Scan",
            df.to_csv(index=False),
            "edgefinder_scan.csv",
            "text/csv"
        )

elif st.session_state.scanned:

    st.warning(
        "No valid upcoming odds found. "
        "Try another sport or date."
    )

else:

    st.info(
        "Select your sports and click Scan Today's Markets."
    )

st.divider()

st.caption(
    "Paper trading only. Five-minute delayed odds. "
    "Returns include the original stake. "
    "A losing selection loses the hypothetical stake. "
    "Estimated EV is not guaranteed profit. "
    "Free API limits apply."
)
