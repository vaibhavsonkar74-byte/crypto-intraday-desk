import os, time, requests, pandas as pd, streamlit as st
from streamlit_autorefresh import st_autorefresh
from datetime import datetime, timezone

BASE="https://api.bybit.com"
st.set_page_config(page_title="Crypto Intraday Desk", page_icon="📈", layout="wide")
st.title("📈 Crypto Intraday Desk")
st.caption("Bybit USDT perpetuals · public market data · signal-only · manual execution")

def api(path, params):
    r=requests.get(BASE+path, params=params, timeout=12, headers={"User-Agent":"CryptoIntradayDesk/1.0"})
    r.raise_for_status()
    j=r.json()
    if j.get("retCode") != 0: raise RuntimeError(j.get("retMsg","Bybit API error"))
    return j["result"]

def candles(symbol, interval, limit=150):
    rows=api("/v5/market/kline", {"category":"linear","symbol":symbol,"interval":str(interval),"limit":str(limit)})["list"]
    rows=list(reversed(rows))
    df=pd.DataFrame([{"ts":int(x[0]),"open":float(x[1]),"high":float(x[2]),"low":float(x[3]),"close":float(x[4]),"volume":float(x[5])} for x in rows])
    # Exclude the currently-forming candle.
    return df.iloc[:-1].reset_index(drop=True)

def ema(s,n): return s.ewm(span=n, adjust=False).mean()
def rsi(s,n=14):
    d=s.diff(); gain=d.clip(lower=0).ewm(alpha=1/n,adjust=False).mean()
    loss=(-d.clip(upper=0)).ewm(alpha=1/n,adjust=False).mean()
    rs=gain/loss.replace(0, float("nan"))
    return 100-(100/(1+rs))
def atr(df,n=14):
    pc=df.close.shift(1)
    tr=pd.concat([df.high-df.low,(df.high-pc).abs(),(df.low-pc).abs()],axis=1).max(axis=1)
    return tr.rolling(n).mean()

def market_extras(symbol):
    ticker=api("/v5/market/tickers",{"category":"linear","symbol":symbol})["list"][0]
    oi=api("/v5/market/open-interest",{"category":"linear","symbol":symbol,"intervalTime":"15min","limit":2})["list"]
    ob=api("/v5/market/orderbook",{"category":"linear","symbol":symbol,"limit":50})
    bids=sum(float(x[1]) for x in ob["b"])
    asks=sum(float(x[1]) for x in ob["a"])
    imbalance=(bids-asks)/(bids+asks) if bids+asks else 0
    oi_now=float(oi[0]["openInterest"]) if oi else None
    oi_prev=float(oi[1]["openInterest"]) if len(oi)>1 else None
    oi_change=((oi_now/oi_prev)-1)*100 if oi_now and oi_prev else None
    return {"last":float(ticker["lastPrice"]),"funding":float(ticker["fundingRate"])*100,
            "oi":oi_now,"oi_change":oi_change,"imbalance":imbalance,
            "bid":float(ticker["bid1Price"]),"ask":float(ticker["ask1Price"])}

def scan(symbol):
    h=candles(symbol,60); m=candles(symbol,15)
    if len(h)<60 or len(m)<60: raise ValueError("Insufficient candles")
    h20,h50=ema(h.close,20).iloc[-1],ema(h.close,50).iloc[-1]
    m9,m21=ema(m.close,9).iloc[-1],ema(m.close,21).iloc[-1]
    rv=rsi(m.close).iloc[-1]; av=atr(m).iloc[-1]; last=m.iloc[-1]
    trend="BULLISH" if h20>h50 and h.close.iloc[-1]>h20 else "BEARISH" if h20<h50 and h.close.iloc[-1]<h20 else "NEUTRAL"
    sig="NO TRADE"
    if trend=="BULLISH" and m9>m21 and 52<=rv<=68 and last.close>m9: sig="LONG"
    if trend=="BEARISH" and m9<m21 and 32<=rv<=48 and last.close<m9: sig="SHORT"
    # Sweep: prior 20-bar extreme breached, then candle closes back inside.
    prior=m.iloc[-21:-1]
    swept_low=last.low<prior.low.min() and last.close>prior.low.min()
    swept_high=last.high>prior.high.max() and last.close<prior.high.max()
    sweep="LOW-SIDE SWEEP" if swept_low else "HIGH-SIDE SWEEP" if swept_high else "NONE"
    stop=target=None
    if sig!="NO TRADE" and pd.notna(av):
        dist=1.5*av
        stop=last.close-dist if sig=="LONG" else last.close+dist
        target=last.close+2*dist if sig=="LONG" else last.close-2*dist
    extras=market_extras(symbol)
    return {"Symbol":symbol,"Signal":sig,"1H trend":trend,"15m RSI":round(float(rv),1),
            "Last close":float(last.close),"Stop ref":stop,"2R target ref":target,
            "Sweep":sweep,"Funding %":extras["funding"],"OI change %":extras["oi_change"],
            "Book imbalance":extras["imbalance"],"Spread %":(extras["ask"]-extras["bid"])/extras["last"]*100,
            "OI":extras["oi"],"updated":datetime.fromtimestamp(last.ts/1000,timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}

def send_telegram(message):
    token=os.getenv("TELEGRAM_BOT_TOKEN"); chat=os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat: return False, "Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to enable alerts."
    r=requests.post(f"https://api.telegram.org/bot{token}/sendMessage", data={"chat_id":chat,"text":message},timeout=12)
    r.raise_for_status()
    if not r.json().get("ok"): raise RuntimeError("Telegram rejected the message")
    return True,"Telegram alert sent."

with st.sidebar:
    st.header("Scanner settings")
    symbols=st.text_input("Symbols (comma separated)","BTCUSDT,ETHUSDT,SOLUSDT")
    equity=st.number_input("Account equity (USDT)",min_value=1.0,value=320.0,step=10.0)
    risk_pct=st.slider("Risk per trade (%)",0.1,2.0,1.0,0.1)
    leverage_cap=st.slider("Notional / equity cap",1,10,3)
    refresh=st.selectbox("Refresh interval",["Manual","30 seconds","60 seconds","5 minutes"])
    run=st.button("🔄 Scan now",type="primary",use_container_width=True)
    st.caption("No exchange keys are used. No orders are placed.")

refresh_count = 0 if refresh=="Manual" else st_autorefresh(
    interval={"30 seconds":30000,"60 seconds":60000,"5 minutes":300000}[refresh],
    key="market_refresh"
)

if run or "results" not in st.session_state or st.session_state.get("last_refresh_count") != refresh_count:
    st.session_state.last_refresh_count = refresh_count
    syms=list(dict.fromkeys(x.strip().upper() for x in symbols.split(",") if x.strip()))
    results=[]; errors=[]
    for s in syms[:20]:
        try: results.append(scan(s))
        except Exception as e: errors.append(f"{s}: {e}")
    st.session_state.results=results; st.session_state.errors=errors

rows=st.session_state.get("results",[])
errs=st.session_state.get("errors",[])
if errs:
    for e in errs: st.warning(e)
if rows:
    df=pd.DataFrame(rows)
    a,b,c,d=st.columns(4)
    a.metric("Markets scanned",len(rows))
    b.metric("Long signals",int((df.Signal=="LONG").sum()))
    c.metric("Short signals",int((df.Signal=="SHORT").sum()))
    d.metric("Liquidity sweeps",int((df.Sweep!="NONE").sum()))
    st.subheader("Live market scan")
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.caption("Order-book imbalance = (bid size − ask size) / total displayed size. Positive is bid-heavy; negative is ask-heavy.")
    st.subheader("Signal details")
    chosen=st.selectbox("Select market",df.Symbol.tolist())
    item=next(x for x in rows if x["Symbol"]==chosen)
    st.json(item)
    if item["Signal"]!="NO TRADE":
        risk=equity*risk_pct/100
        st.info(f"Illustrative max loss budget: {risk:.2f} USDT. Position quantity is not calculated here; confirm contract size, tick/step size, fees, funding and slippage before any order.")
        if st.button("Send this signal to Telegram"):
            try:
                ok,msg=send_telegram(f'{chosen} {item["Signal"]}\nPrice ref: {item["Last close"]}\nStop ref: {item["Stop ref"]}\n2R target ref: {item["2R target ref"]}\n1H: {item["1H trend"]} | RSI: {item["15m RSI"]}\nFunding: {item["Funding %"]}% | OI change: {item["OI change %"]}% | Sweep: {item["Sweep"]}')
                st.success(msg) if ok else st.warning(msg)
            except Exception as e: st.error(str(e))
else:
    st.info("Enter symbols and press Scan now. The first scan needs an internet connection.")

st.divider()
st.subheader("How to interpret the extra data")
st.markdown("""
- **Funding:** positive means longs generally pay shorts; negative means shorts generally pay longs. Extreme readings are context, not an entry signal.
- **Open Interest change:** rising OI means open contracts increased; combine with price direction, never interpret alone.
- **Order-book imbalance:** snapshot of displayed top-50 levels; it can change or be spoofed and is not proof of support/resistance.
- **Liquidity sweep:** last closed 15m candle wicks beyond the prior 20-bar high/low and closes back inside. This is a simple heuristic, not institutional order-flow detection.
""")
st.warning("Research dashboard only. Public endpoints can rate-limit or be unavailable. No profitability is established. Paper trade first; never treat a signal as a guaranteed prediction.")
