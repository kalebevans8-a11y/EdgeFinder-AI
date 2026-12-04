
import streamlit as st
import requests
import pandas as pd
from datetime import datetime

st.set_page_config(
    page_title="EdgeFinder AI",
    page_icon="🎯",
    layout="wide"
)

st.title("🎯 EdgeFinder AI")
st.caption("Sportsbook odds comparison and value scanner")

sport_ids = {
    "NFL": 2,
    "NBA": 4,
    "MLB": 3,
    "NHL": 5
}

st.sidebar.header("Scanner Settings")

sport = st.sidebar.selectbox(
    "Sport",
    list(sport_ids.keys())
)

minimum_edge = st.sidebar.slider(
    "Minimum estimated edge (%)",
    0.0, 15.0, 2.0
)

st.metric("Mode", "Paper Trading")
st.metric("Minimum estimated edge", f"{minimum_edge}%")

st.divider()
st.subheader("🏀 Live Odds Feed")

if st.button("Fetch Upcoming Games"):
    try:
        api_key = st.secrets["RUNDOWN_API_KEY"]

        now = datetime.now().astimezone()
        today = now.date().isoformat()
        offset = -int(now.utcoffset().total_seconds() // 60)

        url = (
            f"https://therundown.io/api/v2/sports/"
            f"{sport_ids[sport]}/events/{today}"
        )

        headers = {
            "X-TheRundown-Key": api_key
        }

        params = {
            "offset": offset,
            "market_ids": "1,2,3",
            "affiliate_ids": "19,22,23",
            "main_line": "true",
            "hide_closed": "true"
        }

        with st.spinner("Fetching games and sportsbook odds..."):
            response = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=25
            )

        if response.status_code != 200:
            st.error(f"API Error: {response.status_code}")
            st.code(response.text[:1500])

        else:
            data = response.json()
            events = data.get("events", [])

            st.success(
                f"Connection successful! Found {len(events)} events."
            )

            odds_rows = []

            for event in events:
                teams = event.get("teams", [])

                if len(teams) >= 2:
                    matchup = (
                        f"{teams[0].get('name', 'Away')} "
                        f"@ {teams[1].get('name', 'Home')}"
                    )
                else:
                    matchup = event.get("event_id", "Unknown event")

                st.markdown(f"### {matchup}")

                markets = event.get("markets", [])

                if not markets:
                    st.info("No open odds available for this game.")
                    continue

                for market in markets:
                    market_name = market.get("name", "Unknown")

                    for participant in market.get("participants", []):
                        participant_id = participant.get("id", "Unknown")

                        for line in participant.get("lines", []):
                            line_value = line.get("value", "Main line")
                            prices = line.get("prices", {})

                            for book_id, price_data in prices.items():
                                odds_rows.append({
                                    "Game": matchup,
                                    "Market": market_name,
                                    "Participant ID": participant_id,
                                    "Line": line_value,
                                    "Sportsbook ID": book_id,
                                    "American Odds": price_data.get("price")
                                })

            if odds_rows:
                st.subheader("📊 Sportsbook Odds")
                df = pd.DataFrame(odds_rows)
                st.dataframe(df, use_container_width=True)
            else:
                st.warning(
                    "Games were returned, but no open sportsbook "
                    "prices were found. Try again later or check "
                    "the API plan's coverage."
                )

            with st.expander("View raw API response"):
                st.json(data)

    except KeyError:
        st.error("API key missing. Check Streamlit Secrets.")

    except requests.RequestException as error:
        st.error(f"Connection problem: {error}")

    except Exception as error:
        st.error(f"Something went wrong: {error}")

st.divider()

st.subheader("🔥 Best Value Bets")
st.info("Value calculations will be added after we verify the odds feed.")

st.subheader("📈 Betting Performance")
st.info("Paper betting tracker coming next.")

st.caption(
    "Experimental tool. No bets are placed. "
    "Odds and estimated value do not guarantee profit."
)
