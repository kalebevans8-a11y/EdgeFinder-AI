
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

st.title("🎯 EdgeFinder AI")
st.caption("Sportsbook comparison and research dashboard")

SPORTS = {
    "NFL": 2,
    "NBA": 4,
    "MLB": 3,
    "NHL": 6,
    "College Football": 1,
    "College Basketball": 5,
    "UFC": 7,
    "WNBA": 8,
    "MLS Soccer": 10,
    "Premier League": 11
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

TZ = ZoneInfo("America/Los_Angeles")

def decimal_odds(price):
    if price > 0:
        return 1 + price / 100
    return 1 + 100 / abs(price)

def implied_probability(price):
    return 100 / decimal_odds(price)

def format_odds(price):
    return f"{price:+.0f}"

@st.cache_data(ttl=300, show_spinner=False)
def fetch_events(sport_id, date_string, offset):
    url = (
        f"https://therundown.io/api/v2/sports/"
        f"{sport_id}/events/{date_string}"
    )

    headers = {
        "X-TheRundown-Key": st.secrets["RUNDOWN_API_KEY"]
    }

    params = {
        "offset": offset,
        "market_ids": "1,2,3",
        "affiliate_ids": "19,22,23",
        "main_line": "true",
        "hide_closed": "true"
    }

    response = requests.get(
        url,
        headers=headers,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    return (
        response.json().get("events", []),
        response.headers.get("X-Datapoints", "Unavailable")
    )

st.sidebar.header("Scanner Settings")

selected_sports = st.sidebar.multiselect(
    "Select sports",
    list(SPORTS.keys()),
    default=["NBA"]
)

search_date = st.sidebar.date_input(
    "Game date",
    value=datetime.now(TZ).date(),
    min_value=datetime.now(TZ).date(),
    max_value=datetime.now(TZ).date() + timedelta(days=7)
)

selected_markets = st.sidebar.multiselect(
    "Markets",
    list(MARKETS.values()),
    default=list(MARKETS.values())
)

selected_books = st.sidebar.multiselect(
    "Sportsbooks",
    list(BOOKS.values()),
    default=list(BOOKS.values())
)

a, b, c = st.columns(3)

a.metric("Monthly Cost", "$0")
b.metric("Sports Supported", len(SPORTS))
c.metric("Mode", "Paper Trading")

st.divider()

if "odds_data" not in st.session_state:
    st.session_state.odds_data = []

if "scan_info" not in st.session_state:
    st.session_state.scan_info = []

if st.button("Scan Selected Sports", type="primary"):

    rows = []
    scan_info = []

    target = datetime.combine(
        search_date,
        datetime.min.time(),
        tzinfo=TZ
    )

    offset = -int(
        target.utcoffset().total_seconds() / 60
    )

    with st.spinner("Retrieving sportsbook prices..."):

        for sport in selected_sports:

            try:
                events, points = fetch_events(
                    SPORTS[sport],
                    search_date.isoformat(),
                    offset
                )

                scan_info.append({
                    "Sport": sport,
                    "Events": len(events),
                    "Data Points": points
                })

                for event in events:

                    status = (
                        event.get("score") or {}
                    ).get("event_status")

                    if status != "STATUS_SCHEDULED":
                        continue

                    event_id = event.get("event_id")

                    try:
                        game_time = datetime.fromisoformat(
                            event["event_date"].replace(
                                "Z", "+00:00"
                            )
                        ).astimezone(TZ)
                    except (KeyError, ValueError, TypeError):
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

                        market_id = market.get("market_id")

                        try:
                            market_id = int(market_id)
                        except (ValueError, TypeError):
                            continue

                        if market_id not in MARKETS:
                            continue

                        market_name = MARKETS[market_id]

                        if str(market.get("period_id", 0)) != "0":
                            continue

                        for participant in (
                            market.get("participants") or []
                        ):

                            name = participant.get("name")
                            participant_id = participant.get("id")

                            if not name:
                                continue

                            for line in (
                                participant.get("lines") or []
                            ):

                                line_value = line.get("value")

                                if market_id == 1:
                                    line_value = "ML"
                                else:
                                    try:
                                        line_value = str(
                                            float(line_value)
                                        )
                                    except (ValueError, TypeError):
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
                                        "Game Time": game_time.strftime(
                                            "%b %d, %I:%M %p"
                                        ),
                                        "Market": market_name,
                                        "Participant ID": str(
                                            participant_id or name
                                        ),
                                        "Selection": name,
                                        "Line": line_value,
                                        "Sportsbook": book,
                                        "Odds": price,
                                        "Decimal": decimal_odds(price),
                                        "Implied Probability (%)": round(
                                            implied_probability(price), 2
                                        )
                                    })

            except requests.HTTPError as error:
                status_code = error.response.status_code

                st.error(
                    f"{sport}: API returned {status_code}"
                )

            except requests.RequestException:
                st.error(f"{sport}: Connection failed.")

            except Exception as error:
                st.error(
                    f"{sport}: {type(error).__name__}"
                )

    st.session_state.odds_data = rows
    st.session_state.scan_info = scan_info
    st.session_state.scanned_at = datetime.now(TZ)

if st.session_state.scan_info:

    with st.expander("Scan Diagnostics"):
        st.dataframe(
            pd.DataFrame(st.session_state.scan_info),
            hide_index=True
        )

if st.session_state.odds_data:

    df = pd.DataFrame(st.session_state.odds_data)

    df = df[
        df["Sport"].isin(selected_sports)
        & df["Market"].isin(selected_markets)
        & df["Sportsbook"].isin(selected_books)
    ].copy()

    keys = [
        "Event ID",
        "Market",
        "Participant ID",
        "Line"
    ]

    df = df.drop_duplicates(
        subset=keys + ["Sportsbook"],
        keep=False
    )

    if df.empty:
        st.warning("No prices match your selected filters.")

    else:

        st.caption(
            "Last scan: " +
            st.session_state.scanned_at.strftime(
                "%b %d, %I:%M %p Pacific"
            )
        )

        a, b, c = st.columns(3)

        a.metric("Upcoming Games", df["Event ID"].nunique())
        b.metric("Valid Prices", len(df))
        c.metric("Sportsbooks Found", df["Sportsbook"].nunique())

        st.divider()
        st.subheader("📊 Sportsbook Comparison")

        comparison = df.pivot_table(
            index=keys + [
                "Sport",
                "Game",
                "Selection"
            ],
            columns="Sportsbook",
            values="Odds",
            aggfunc="first"
        ).reset_index()

        book_columns = [
            book for book in selected_books
            if book in comparison.columns
        ]

        comparison["Books Available"] = comparison[
            book_columns
        ].notna().sum(axis=1)

        comparison["Best Sportsbook"] = comparison[
            book_columns
        ].idxmax(axis=1)

        comparison["Best Odds"] = comparison[
            book_columns
        ].max(axis=1)

        display_columns = [
            "Sport",
            "Game",
            "Market",
            "Selection",
            "Line"
        ] + book_columns + [
            "Best Sportsbook",
            "Best Odds",
            "Books Available"
        ]

        display = comparison[display_columns].copy()

        for col in book_columns + ["Best Odds"]:
            display[col] = display[col].apply(
                lambda x: format_odds(x)
                if pd.notna(x) else "—"
            )

        st.dataframe(
            display,
            hide_index=True,
            use_container_width=True
        )

        st.divider()
        st.subheader("🔍 Individual Odds and Probabilities")

        individual = df[[
            "Sport",
            "Game",
            "Game Time",
            "Market",
            "Selection",
            "Line",
            "Sportsbook",
            "Odds",
            "Implied Probability (%)"
        ]].copy()

        individual["Odds"] = individual["Odds"].apply(
            format_odds
        )

        st.dataframe(
            individual,
            hide_index=True,
            use_container_width=True
        )

        st.download_button(
            "Export Odds to CSV",
            data=df.to_csv(index=False),
            file_name="edgefinder_odds.csv",
            mime="text/csv"
        )

else:
    st.info(
        "Select your sports and click Scan Selected Sports. "
        "If no prices appear, try another date."
    )

st.divider()

st.subheader("🤖 Prediction Engine")

st.info(
    "Not yet connected. Best available odds do not establish "
    "positive expected value."
)

st.subheader("📈 Performance Tracker")

st.info("Paper-trading history will be added in a future version.")

st.caption(
    "Personal research dashboard. "
    "Free API prices are delayed by five minutes. "
    "No bets are placed automatically."
)
