#!/usr/bin/env python3
"""Bybit public-data crypto intraday scanner. Signal-only; never places orders."""
import argparse, json, math, urllib.parse, urllib.request, sys
from datetime import datetime, timezone

BASE='https://api.bybit.com'

def get_klines(symbol, interval, limit=300):
    q=urllib.parse.urlencode({'category':'linear','symbol':symbol.upper(),'interval':str(interval),'limit':str(limit)})
    req=urllib.request.Request(BASE+'/v5/market/kline?'+q,headers={'User-Agent':'CryptoIntradayResearch/1.0'})
    with urllib.request.urlopen(req,timeout=15) as r: data=json.load(r)
    if data.get('retCode') != 0: raise RuntimeError(data.get('retMsg','Bybit API error'))
    rows=data['result']['list']
    # Bybit returns newest first; remove still-forming candle conservatively.
    rows=list(reversed(rows))
    return [{'time':int(x[0]),'open':float(x[1]),'high':float(x[2]),'low':float(x[3]),'close':float(x[4]),'volume':float(x[5])} for x in rows]

def ema(vals, period):
    if len(vals)<period: return None
    k=2/(period+1); v=sum(vals[:period])/period
    for x in vals[period:]: v=x*k+v*(1-k)
    return v

def rsi(vals, period=14):
    if len(vals)<period+1:return None
    dif=[vals[i]-vals[i-1] for i in range(1,len(vals))]
    gains=[max(x,0) for x in dif[-period:]]; losses=[max(-x,0) for x in dif[-period:]]
    ag=sum(gains)/period; al=sum(losses)/period
    if al==0:return 100.0
    return 100-100/(1+ag/al)

def atr(bars, period=14):
    if len(bars)<period+1:return None
    tr=[]
    for i in range(1,len(bars)):
        b,p=bars[i],bars[i-1]
        tr.append(max(b['high']-b['low'],abs(b['high']-p['close']),abs(b['low']-p['close'])))
    return sum(tr[-period:])/period

def analyze(symbol, risk_usd, risk_pct, equity, leverage_cap):
    h1=get_klines(symbol,60)[:-1]; m15=get_klines(symbol,15)[:-1]
    c1=[b['close'] for b in h1]; c=[b['close'] for b in m15]
    e20,e50=ema(c1,20),ema(c1,50); e9,e21=ema(c,9),ema(c,21)
    rv=rsi(c); a=atr(m15)
    last=m15[-1] # last fully closed candle
    price=last['close']
    if None in (e20,e50,e9,e21,rv,a): raise RuntimeError('Not enough candles')
    trend='bullish' if e20>e50 and c1[-2]>e20 else 'bearish' if e20<e50 and c1[-2]<e20 else 'neutral'
    direction=None; reason=[]
    # Momentum pullback continuation: trend alignment + fast/slow EMA + RSI confirmation.
    if trend=='bullish' and e9>e21 and 52<=rv<=68 and price>e9:
        direction='LONG'; reason=['1h EMA20 above EMA50','15m EMA9 above EMA21','15m RSI in bullish momentum band','15m close above EMA9']
    elif trend=='bearish' and e9<e21 and 32<=rv<=48 and price<e9:
        direction='SHORT'; reason=['1h EMA20 below EMA50','15m EMA9 below EMA21','15m RSI in bearish momentum band','15m close below EMA9']
    result={'symbol':symbol.upper(),'time_utc':datetime.fromtimestamp(last['time']/1000,timezone.utc).isoformat(),'price':price,'trend_1h':trend,'rsi_15m':round(rv,2),'atr_15m':a,'signal':direction or 'NO TRADE','checks':reason}
    if direction:
        # ATR-based stop; position quantity is linear contract base quantity approximation.
        stop_dist=1.5*a; stop=price-stop_dist if direction=='LONG' else price+stop_dist
        target=price+2*stop_dist if direction=='LONG' else price-2*stop_dist
        budget=min(risk_usd,equity*risk_pct/100)
        qty=budget/stop_dist
        notional=qty*price
        result.update({'entry_reference':price,'stop_loss':stop,'take_profit_2R':target,'risk_budget_usdt':budget,'quantity_base_approx':qty,'position_notional_usdt':notional,'leverage_needed_approx':notional/max(equity,1),'leverage_cap':leverage_cap,'risk_reward':'1:2 before fees/slippage','valid_size':notional<=equity*leverage_cap})
        if not result['valid_size']: result['warning']='Position exceeds configured leverage cap; reduce quantity or skip.'
    return result

def main():
    p=argparse.ArgumentParser(description='Bybit crypto 15m/1h signal scanner (signal-only)')
    p.add_argument('--symbols',default='BTCUSDT,ETHUSDT,SOLUSDT')
    p.add_argument('--equity',type=float,default=320,help='Account equity in USDT')
    p.add_argument('--risk-usdt',type=float,default=3.2)
    p.add_argument('--risk-pct',type=float,default=1.0)
    p.add_argument('--leverage-cap',type=float,default=3.0)
    args=p.parse_args()
    for s in args.symbols.split(','):
        try: print(json.dumps(analyze(s.strip(),args.risk_usdt,args.risk_pct,args.equity,args.leverage_cap),indent=2))
        except Exception as e: print(json.dumps({'symbol':s.strip(),'error':str(e),'signal':'NO TRADE'}))
if __name__=='__main__': main()
