# Validator Comparison Dashboard

A Streamlit app to compare two Solana validators over a selectable date range,
showing **leader reward, commission, jito rewards, rakurai tips, and average stake**.

## Data

`dashboard_data.csv` — one row per `(validator, epoch)` for the last ~100 epochs
(903–1002) across 488 leaders. Columns:

| column | meaning |
| --- | --- |
| `leader` | validator identity pubkey |
| `name`, `client` | from the firedancer report |
| `voteAccount` | vote account (resolved via Solana RPC `getVoteAccounts`) |
| `epoch`, `date` | epoch number and its start date (`epoch_dates.json`) |
| `apy` | APY from the validators.svt.one history API |
| `commissionRewards`, `jitoReward`, `totalStake` | raw lamports |
| `rakuraiTips` | per-epoch sum of Rakurai tips in SOL (epochs 985–1001 only) |

## Run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run streamlit_app.py
```

Type a validator name or leader pubkey into each box (searchable). The comparison
renders once both are selected. Values display in SOL; **Leader Reward =
commission + jito + rakurai tips**. Tick *Show per-epoch breakdown* for per-epoch
charts and tables.
