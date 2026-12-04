
import streamlit as st
import requests
import pandas as pd
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

st.set_page_config(
    page_title="EdgeFinder AI",
    page_icon="🎯",
    layout="wide"
)

st.title("🎯 EdgeFinder AI")
st.caption("Sportsbook comparison and value scanner")

sport_ids = {
    "NFL": 2,
    "NBA": 4,
    "MLB": 3,
    "NHL": 6
}

st.sidebar.header("Scanner Settings")

sport = st.sidebar.selectbox(
    "Sport",
    list(sport_ids.keys())
)

days_ahead = st.sidebar.selectbox(
    "Search date",
    ["Today", "Tomorrow", "Two days ahead"]
)

minimum_edge = st.sidebar.slider(
    "Minimum estimated edge (%)",
    0.0, 15.0, 2.0, 0.5
)

a, b, c = st.columns(3)

a.metric("Mode", "Paper Trading")
b.metric("Minimum Edge", f"{minimum_edge}%")
c.metric("Monthly Cost", "$0")

st.divider()
st.subheader("🏀 Sportsbook Odds Feed")

if st.button("Fetch Upcoming Games", type="primary"):

    try:
        api_key = st.secrets["RUNDOWN_API_KEY"]

        now = datetime.now(
            ZoneInfo("America/Los_Angeles")
        )

        day_offsets = {
            "Today": 0,
            "Tomorrow": 1,
            "Two days ahead": 2
        }

        target_date = now + timedelta(
            days=day_offsets[days_ahead]
        )

        date_string = target_date.date().isoformat()

        offset = -int(
            target_date.utcoffset().total_seconds() // 60
        )

        url = (
            f"https://therundown.io/api/v2/sports/"
            f"{sport_ids[sport]}/events/{date_string}"
        )

        headers = {
            "X-TheRundown-Key": api_key
        }

        params = {
            "offset": offset,
            "market_ids": "1,2,3"
        }

        with st.spinner("Searching sportsbook data..."):
            response = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=30
            )

        if response.status_code != 200:
            st.error(
                f"API error: {response.status_code}"
            )

        else:
            data = response.json()
            events = data.get("events", [])

            st.success("API connection successful!")

            st.write(f"Search date: {date_string}")
            st.write(f"Events found: {len(events)}")

            odds_rows = []
            upcoming_count = 0
            completed_count = 0

            for event in events:

                score = event.get("score") or {}
                status = score.get(
                    "event_status", "Unknown"
                )

                if status == "STATUS_FINAL":
                    completed_count += 1
                    continue

                upcoming_count += 1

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

                st.markdown(f"### {matchup}")
                st.caption(f"Game status: {status}")

                event_date = event.get("event_date")

                if event_date:
                    try:
                        game_time = datetime.fromisoformat(
                            event_date.replace("Z", "+00:00")
                        ).astimezone(
                            ZoneInfo("America/Los_Angeles")
                        )

                        st.write(
                            game_time.strftime(
                                "%B %d, %I:%M %p Pacific"
                            )
                        )
                    except ValueError:
                        st.write(event_date)

                markets = event.get("markets") or []

                if not markets:
                    st.info(
                        "No market data returned for this game."
                    )
                    continue

                for market in markets:

                    if not isinstance(market, dict):
                        continue

                    market_name = market.get(
                        "name",
                        market.get("market_id", "Unknown")
                    )

                    for participant in (
                        market.get("participants") or []
                    ):

                        participant_name = participant.get(
                            "name",
                            participant.get(
                                "id", "Unknown"
                            )
                        )

                        for line in (
                            participant.get("lines") or []
                        ):

                            line_value = line.get(
                                "value", "Main"
                            )

                            prices = line.get("prices") or {}

                            if isinstance(prices, dict):
                                for book_id, price_data in prices.items():

                                    if isinstance(price_data, dict):
                                        price = price_data.get("price")
                                    else:
                                        price = price_data

                                    odds_rows.append({
                                        "Game": matchup,
                                        "Market": market_name,
                                        "Participant": participant_name,
                                        "Line": line_value,
                                        "Sportsbook ID": book_id,
                                        "Odds": price
                                    })

                st.divider()

            st.write(
                f"Non-final events: {upcoming_count}"
            )

            st.write(
                f"Completed games skipped: {completed_count}"
            )

            if odds_rows:

                st.subheader("📊 Sportsbook Odds")

                df = pd.DataFrame(odds_rows)

                st.dataframe(
                    df,
                    use_container_width=True,
                    hide_index=True
                )

                st.metric(
                    "Sportsbook Prices Found",
                    len(df)
                )

            else:
                st.warning(
                    "No sportsbook prices extracted. "
                    "Try selecting Tomorrow."
                )

            with st.expander("API Diagnostics"):
                st.write("Requested date:", date_string)
                st.write("Timezone offset:", offset)
                st.write("HTTP status:", response.status_code)

                if events:
                    st.write(
                        "Available event fields:",
                        list(events[0].keys())
                    )

            with st.expander("View raw API response"):
                st.json({
                    "events": events
                })

    except KeyError:
        st.error(
            "API key missing. Check Streamlit Secrets."
        )

    except requests.RequestException:
        st.error("Unable to connect to the odds provider.")

    except Exception as error:
        st.error(
            f"Something went wrong: {error}"
        )

st.divider()

st.subheader("🔥 Best Value Bets")
st.info("Value calculations coming after odds verification.")

st.subheader("🤖 Prediction Engine")
st.info("Prediction model not yet connected.")

st.subheader("📈 Betting Performance")
st.info("Paper betting tracker coming soon.")

st.caption(
    "Experimental research tool. "
    "No bets are placed automatically. "
    "Estimated value does not guarantee profit."
)
