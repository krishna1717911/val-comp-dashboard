"""
Validator comparison dashboard.

Compare two Solana validators (by name or leader pubkey) over a selectable
date range, showing leader reward, commission, jito rewards, rakurai tips and
average stake. Shows averages by default; tick the box for a per-epoch breakdown.

Run:  streamlit run streamlit_app.py
"""
import os
from dateutil.relativedelta import relativedelta
import numpy as np
import pandas as pd
import streamlit as st

MAX_RANGE = relativedelta(months=2)  # date range is capped at 2 months

DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard_data.csv")
LAMPORTS_PER_SOL = 1_000_000_000

# Metric columns (all normalised to SOL for comparability)
METRICS = ["leader_reward", "commission", "jito_rewards", "rakurai_tips", "avg_stake"]
METRIC_LABELS = {
    "leader_reward": "Leader Reward (SOL)",
    "commission": "Commission (SOL)",
    "jito_rewards": "Jito Rewards (SOL)",
    "rakurai_tips": "Rakurai Tips (SOL)",
    "avg_stake": "Avg Stake (SOL)",
}


@st.cache_data
def load_data(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"leader": str, "name": str, "client": str, "voteAccount": str})
    df["date"] = pd.to_datetime(df["date"], utc=True, errors="coerce")

    # Numeric columns -> SOL
    for col in ["commissionRewards", "jitoReward", "totalStake"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["rakuraiTips"] = pd.to_numeric(df["rakuraiTips"], errors="coerce")  # blank -> NaN (no data)

    df["commission"] = df["commissionRewards"] / LAMPORTS_PER_SOL
    df["jito_rewards"] = df["jitoReward"] / LAMPORTS_PER_SOL
    df["avg_stake"] = df["totalStake"] / LAMPORTS_PER_SOL
    df["rakurai_tips"] = df["rakuraiTips"]  # already SOL
    # Leader reward = commission + jito + rakurai (rakurai NaN treated as 0 for the total)
    df["leader_reward"] = df["commission"] + df["jito_rewards"] + df["rakurai_tips"].fillna(0)

    df["display"] = df.apply(
        lambda r: f"{r['name']}  ({r['leader'][:8]}…)" if isinstance(r["name"], str) and r["name"].strip()
        else f"{r['leader'][:8]}…  ({r['leader']})",
        axis=1,
    )
    return df


def build_lookup(df: pd.DataFrame) -> dict:
    """{leader_pubkey: name} for every validator."""
    uniq = df.drop_duplicates("leader")[["leader", "name"]]
    return dict(zip(uniq["leader"], uniq["name"]))


def display_name(leader: str, by_pubkey: dict) -> str:
    n = by_pubkey.get(leader)
    return n if isinstance(n, str) and n.strip() else f"{leader[:8]}…"


def resolve_validator(query: str, by_pubkey: dict):
    """Resolve a free-text query (pubkey or name) -> (leader_pubkey, error_msg)."""
    q = (query or "").strip()
    if not q:
        return None, "Enter a name or leader pubkey."
    if q in by_pubkey:  # exact pubkey
        return q, None
    ql = q.lower()
    exact = [l for l, n in by_pubkey.items() if isinstance(n, str) and n.strip().lower() == ql]
    if len(exact) == 1:
        return exact[0], None
    if len(exact) > 1:
        return None, f"“{q}” matches {len(exact)} validators by name — paste the pubkey instead."
    # substring on name or pubkey
    cands = [l for l, n in by_pubkey.items() if isinstance(n, str) and ql in n.lower()]
    cands += [l for l in by_pubkey if ql in l.lower() and l not in cands]
    if len(cands) == 1:
        return cands[0], None
    if len(cands) > 1:
        preview = ", ".join(display_name(l, by_pubkey) for l in cands[:5])
        more = " …" if len(cands) > 5 else ""
        return None, f"“{q}” matches {len(cands)}: {preview}{more}. Be more specific or paste the pubkey."
    return None, f"No validator matches “{q}”."


def slice_validator(df: pd.DataFrame, leader: str, start_ts, end_ts) -> pd.DataFrame:
    # end_ts is exclusive (already advanced to the day after the chosen end date)
    mask = (df["leader"] == leader) & (df["date"] >= start_ts) & (df["date"] < end_ts)
    return df.loc[mask].sort_values("epoch")


def averages(sub: pd.DataFrame) -> dict:
    out = {}
    for m in METRICS:
        # rakurai averages only over epochs that actually have data
        series = sub[m].dropna() if m == "rakurai_tips" else sub[m]
        out[m] = float(series.mean()) if len(series) else float("nan")
    return out


def fmt(x, decimals=4):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "—"
    return f"{x:,.{decimals}f}"


def epoch_table(sub: pd.DataFrame) -> pd.DataFrame:
    cols = ["epoch", "date"] + METRICS
    t = sub[cols].copy()
    t["date"] = t["date"].dt.strftime("%Y-%m-%d")
    t = t.rename(columns={**METRIC_LABELS, "epoch": "Epoch", "date": "Date"})
    return t.set_index("Epoch")


# ---------------------------------------------------------------- UI
st.set_page_config(page_title="Validator Comparison", layout="wide")
st.title("Validator Comparison Dashboard")

df = load_data(DATA_PATH)
by_pubkey = build_lookup(df)

st.subheader("Selection")

# Searchable options: "name — pubkey". Typing filters on either the name or
# the pubkey, so the box shows matching suggestions as you type.
opt_pairs = []
for leader, name in by_pubkey.items():
    nm = name if isinstance(name, str) and name.strip() else "(unnamed)"
    opt_pairs.append((f"{nm} — {leader}", leader))
opt_pairs.sort(key=lambda x: x[0].lower())
labels = [p[0] for p in opt_pairs]
label_to_leader = dict(opt_pairs)

c1, c2 = st.columns(2)
sel_a = c1.selectbox("Validator A — name or leader pubkey", labels, index=None,
                     placeholder="Type a name or pubkey…")
sel_b = c2.selectbox("Validator B — name or leader pubkey", labels, index=None,
                     placeholder="Type a name or pubkey…")
leader_a = label_to_leader.get(sel_a)
leader_b = label_to_leader.get(sel_b)

dmin_d = df["date"].min().date()
dmax_d = df["date"].max().date()
default_start = max(dmin_d, dmax_d - MAX_RANGE)  # start with a 2-month window
c3, c4 = st.columns([2, 1])
date_sel = c3.date_input(
    "Date range (max 2 months)",
    value=(default_start, dmax_d),
    min_value=dmin_d,
    max_value=dmax_d,
    format="YYYY-MM-DD",
)
# date_input returns a single date until both ends are picked
if isinstance(date_sel, (list, tuple)):
    start_d, end_d = (date_sel + (date_sel[-1],))[:2] if len(date_sel) < 2 else date_sel[:2]
else:
    start_d = end_d = date_sel

with c4:
    st.write("")  # spacer to align with the date input
    per_epoch = st.checkbox("Show per-epoch breakdown", value=False)

range_too_long = end_d > start_d + MAX_RANGE
if range_too_long:
    c3.warning("Date range is limited to 2 months — please pick a shorter window.")

st.divider()

st.caption(
    f"Range: **{start_d:%Y-%m-%d}** → **{end_d:%Y-%m-%d}**  ·  "
    "All reward/stake values shown in **SOL**. "
    "Leader Reward = commission + jito + rakurai tips. "
    "Rakurai tips exist only for epochs 985–1001; averages use available epochs."
)

if leader_a is None or leader_b is None:
    st.info("Enter two valid validators (name or leader pubkey) above to see the comparison.")
    st.stop()

if range_too_long:
    st.stop()

start_ts = pd.Timestamp(start_d, tz="UTC")
end_ts = pd.Timestamp(end_d, tz="UTC") + pd.Timedelta(days=1)  # inclusive of end date
sub_a = slice_validator(df, leader_a, start_ts, end_ts)
sub_b = slice_validator(df, leader_b, start_ts, end_ts)
avg_a, avg_b = averages(sub_a), averages(sub_b)

disp_a = display_name(leader_a, by_pubkey)
disp_b = display_name(leader_b, by_pubkey)
col_a_name = disp_a
col_b_name = disp_b if disp_b != disp_a else f"{disp_b} (B)"

# ---- Averages (always shown)
st.subheader("Averages over selected range")
if leader_a == leader_b:
    st.warning("Validator A and B are the same — enter two different validators to compare.")

col_a, col_b = st.columns(2)
for col, disp, leader, sub, avg in [
    (col_a, disp_a, leader_a, sub_a, avg_a),
    (col_b, disp_b, leader_b, sub_b, avg_b),
]:
    with col:
        st.markdown(f"**{disp}**")
        st.caption(f"`{leader}` · {len(sub)} epochs in range")
        for m in METRICS:
            st.metric(METRIC_LABELS[m], fmt(avg[m]))

# ---- Side-by-side comparison table
st.subheader("Average comparison")
comp = pd.DataFrame(
    {
        "Metric": [METRIC_LABELS[m] for m in METRICS],
        col_a_name: [avg_a[m] for m in METRICS],
        col_b_name: [avg_b[m] for m in METRICS],
    }
).set_index("Metric")
comp["Difference (A−B)"] = comp.iloc[:, 0] - comp.iloc[:, 1]
st.dataframe(comp.style.format("{:,.4f}"), width='stretch')

# ---- Per-epoch breakdown (on demand)
if per_epoch:
    st.divider()
    st.subheader("Per-epoch breakdown")

    for disp, sub in [(disp_a, sub_a), (disp_b, sub_b)]:
        st.markdown(f"### {disp}")
        if sub.empty:
            st.info("No epochs in the selected range for this validator.")
            continue
        chart_df = sub.set_index("epoch")[METRICS]
        st.line_chart(chart_df)
        st.dataframe(
            epoch_table(sub).style.format({METRIC_LABELS[m]: "{:,.4f}" for m in METRICS}),
            width='stretch',
        )
