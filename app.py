
import streamlit as st
import requests
import pandas as pd
from datetime import datetime, timezone

st.set_page_config(
    page_title="EdgeFinder AI",
    page_icon="🎯",
    layout="wide"
)

st.title("🎯 EdgeFinder AI")
st.caption("Sports betting value scanner")

st.sidebar.header("Scanner Settings")
sport = st.sidebar.selectbox(
    "Sport",
    ["NFL", "NBA", "MLB", "NHL"]
)

sport_ids = {
    "NFL": 2,
    "NBA": 4,
    "MLB": 3,
    "NHL": 6
}

minimum_edge = st.sidebar.slider(
    "Minimum estimated edge (%)", 0.0, 15.0, 2.0
)

st.metric("Mode", "Paper Trading")
st.divider()

st.subheader("Live Odds Connection")

try:
    api_key = st.secrets["RUNDOWN_API_KEY"]

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    url = (
        f"https://therundown.io/api/v2/sports/"
        f"{sport_ids[sport]}/events/{today}"
    )

    headers = {"X-TheRundown-Key": api_key}

    params = {
        "market_ids": "1,2,3",
        "affiliate_ids": "3,19,23",
        "main_line": "true",
        "hide_closed": "true"
    }

    if st.button("Fetch Today's Odds"):
        with st.spinner("Connecting to TheRundown..."):
            response = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=20
            )

            if response.status_code == 200:
                data = response.json()
                events = data.get("events", [])

                st.success("API connection successful!")
                st.write(f"Sport: {sport}")
                st.write(f"Events returned: {len(events)}")

                with st.expander("View raw API response"):
                    st.json(data)

            else:
                st.error(
                    f"API returned status {response.status_code}"
                )
                st.write(response.text[:1500])

except KeyError:
    st.error("API key not found. Check Streamlit Secrets.")

except requests.RequestException as error:
    st.error(f"Connection error: {error}")

st.divider()
st.subheader("📊 Betting Performance")
st.info("Paper betting tracker coming next.")

st.caption(
    "Experimental tool. No bets are placed. "
    "Estimated value is not guaranteed profit."
)
