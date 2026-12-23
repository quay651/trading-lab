import yfinance as yf,numpy as np,pandas as pd,options as op
from spy import table
for s in ["SPY","NVDA"]:
    h=table(yf.download(s,period="729d",interval="1h",auto_adjust=False,progress=False)); d=table(yf.download(s,period="1y",interval="1d",auto_adjust=False,progress=False)).Close.dropna()
    r=op.past_moves(h,None,1); print(s,"hourly-based last 32 %:",np.round(r[-32:]*100,2).tolist())
    print("  daily-based  last 32 %:",np.round(d.pct_change().tail(32)*100,2).tolist())
    x=h.dropna(); x.index=x.index.tz_convert("America/New_York"); g=x.groupby(x.index.date); n=g.size(); print("  bars/day",n.value_counts().to_dict(),"last",{str(k)[5:]:int(v) for k,v in n.tail(8).items()}); print(x.tail(8).round(2).to_string())
    m=r-r.mean(); print("  std last30",m[-30:].std(),"median rolling",np.median([m[i-30:i].std() for i in range(30,len(m))]),"mean abs like_now",np.abs(op.like_now(r)).mean(),"max",np.abs(op.like_now(r)).max())
