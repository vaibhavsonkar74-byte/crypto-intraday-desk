# Crypto Intraday Desk — Bybit public-data dashboard

## What it does
- Scans up to 20 Bybit USDT linear perpetual symbols.
- Uses closed 1h/15m candles.
- 1h regime: EMA20/EMA50 and price relative to EMA20.
- 15m trigger: EMA9/EMA21 + RSI(14) momentum band.
- Displays Bybit funding rate, recent open-interest change, top-50 order-book size imbalance and spread.
- Flags a simple 20-candle high/low wick-and-reclaim liquidity-sweep heuristic.
- Shows ATR-based stop and 2R target references.
- Optional Telegram alerts for manually reviewed signals.

## Run locally (Windows / Mac / Linux)
1. Install Python 3.10+.
2. Extract this ZIP.
3. In a terminal in the extracted folder run:
   ```bash
   python -m pip install -r requirements.txt
   streamlit run app.py
   ```
4. Open the local URL Streamlit prints (usually http://localhost:8501).

## Run in Google Colab
Upload `app.py` and `requirements.txt` to a Colab notebook, then run:
```python
!pip -q install -r requirements.txt
!streamlit run app.py --server.port 8501 --server.headless true &
```
Colab needs a tunnel to expose the Streamlit port; easiest reliable use is local desktop or Streamlit Community Cloud (deploy this folder from a GitHub repository).

## Optional Telegram alerts
Create a Telegram bot with BotFather, start a chat with it, and set environment variables:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Windows PowerShell:
```powershell
$env:TELEGRAM_BOT_TOKEN="your-token"
$env:TELEGRAM_CHAT_ID="your-chat-id"
streamlit run app.py
```
Do not paste bot tokens into public repositories or chats.

## Strategy and safety
The signal logic is a research baseline, not a validated edge:
- LONG: 1h bullish regime + 15m EMA9>EMA21 + RSI 52–68 + close above EMA9.
- SHORT: 1h bearish regime + 15m EMA9<EMA21 + RSI 32–48 + close below EMA9.
- Stop reference = 1.5 × 15m ATR(14); target reference = 2R.
- Risk-per-trade input is an illustrative budget display only. This dashboard does not calculate a safe order quantity.
- Funding, OI, order-book imbalance and sweep flags are contextual signals, not automatic trade confirmations.

## Limitations
- No Bybit API key, private account access, balances, positions, or order placement.
- No WebSocket tick stream; data refreshes on demand or at selected page refresh interval.
- OI change is based on the latest two 15m OI records returned by Bybit.
- Order-book imbalance is a single snapshot and can change instantly.
- The sweep detector is a candle heuristic, not full liquidation/stop-order flow analysis.
- Telegram alert is user-triggered from the dashboard; it is not an always-on background alert service.
- No historical backtest or proof of profitability.

Paper trade first. Verify contract metadata, fees, funding, slippage and exchange rules independently.
