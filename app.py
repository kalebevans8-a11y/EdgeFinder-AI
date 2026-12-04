
import streamlit as st
import requests
import pandas as pd

st.set_page_config(page_title="EdgeFinder AI", page_icon="🎯", layout="wide")

st.title("🎯 EdgeFinder AI")
st.caption("Your all-in-one sports betting value scanner")

st.sidebar.header("Scanner Settings")
sport = st.sidebar.selectbox(
    "Sport",
    ["All Sports", "NFL", "NBA", "MLB", "NHL", "Soccer", "NCAA", "UFC"]
)
minimum_edge = st.sidebar.slider("Minimum estimated edge (%)", 0.0, 15.0, 2.0)

a, b, c = st.columns(3)
a.metric("Status", "Ready")
b.metric("Mode", "Paper Trading")
c.metric("Minimum Edge", f"{minimum_edge}%")

st.divider()

st.subheader("🔥 Best Value Bets")
st.info("Your live odds feed will appear here once connected.")

st.subheader("📊 Sportsbook Comparison")
st.info("We'll compare available odds across supported sportsbooks.")

st.subheader("🤖 AI Analysis")
st.info("Prediction models and value rankings will be added next.")

st.subheader("📈 Betting Performance")
st.info("Your paper-betting record will appear here.")

st.caption("Experimental tool. No bets are placed. Estimated value is not guaranteed profit.")
