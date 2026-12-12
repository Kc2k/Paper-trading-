"""Shared indicators + strategies (used by both backtest.py and worker.py)."""
import json, urllib.request, urllib.parse

BASE = "https://api.mexc.com/api/v3"
STABLES = ("USDC", "FDUSD", "TUSD", "USDE", "DAI", "EUR", "USDP", "PYUSD", "USD1", "XUSD")
FALLBACK = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "ADAUSDT", "AVAXUSDT",
            "LINKUSDT", "TRXUSDT", "DOTUSDT", "LTCUSDT", "SUIUSDT", "NEARUSDT", "APTUSDT", "ARBUSDT"]
STRATEGIES = ["pullback", "breakout", "meanrev", "emacross"]
FEE, ATR_MULT, RR = 0.001, 1.5, 2.0


def http(path, params=None):
    url = f"{BASE}/{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": "paper-lab"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def top_symbols(n=30):
    try:
        rows = http("ticker/24hr")
        ok = []
        for r in rows:
            s = r["symbol"]
            if not s.endswith("USDT"):
                continue
            base = s[:-4]
            if base in STABLES or any(t in base for t in ("3L", "3S", "5L", "5S")) or base.endswith(("UP", "DOWN")):
                continue
            ok.append((float(r.get("quoteVolume") or 0), s))
        ok.sort(reverse=True)
        return [s for _, s in ok[:n]] or FALLBACK
    except Exception as e:
        print("top_symbols failed, using fallback:", e)
        return FALLBACK


def parse(rows):
    return [dict(t=int(x[0]), o=float(x[1]), h=float(x[2]), l=float(x[3]), c=float(x[4])) for x in rows]


def klines(symbol, interval="15m", limit=500, **kw):
    return parse(http("klines", dict(symbol=symbol, interval=interval, limit=limit, **kw)))


def history(symbol, days):
    """15m candles for `days` days (paginated)."""
    import time
    end = int(time.time() * 1000)
    start = end - days * 86400000
    out, cur = [], start
    while cur < end:
        rows = klines(symbol, "15m", 500, startTime=cur, endTime=end)
        if not rows:
            break
        out += rows
        cur = rows[-1]["t"] + 900000
        time.sleep(0.12)
        if len(rows) < 2:
            break
    seen, uniq = set(), []
    for r in out:
        if r["t"] not in seen:
            seen.add(r["t"]); uniq.append(r)
    return uniq[:-1]  # drop still-forming candle


def ema(vals, n):
    k, out = 2 / (n + 1), [vals[0]]
    for v in vals[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi_series(closes, n=14):
    out, ag, al = [50.0] * len(closes), 0.0, 0.0
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        g, l = max(d, 0), max(-d, 0)
        if i <= n:
            ag += g; al += l
            if i < n:
                continue
            ag /= n; al /= n
        else:
            ag = (ag * (n - 1) + g) / n; al = (al * (n - 1) + l) / n
        out[i] = 100 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def build(c):
    """Pre-compute features for every candle index. Only uses data up to index i."""
    closes = [x["c"] for x in c]
    n = len(c)
    f = dict(rsi=rsi_series(closes), e9=ema(closes, 9), e21=ema(closes, 21))
    tr = [0.0] + [max(c[i]["h"] - c[i]["l"], abs(c[i]["h"] - c[i - 1]["c"]), abs(c[i]["l"] - c[i - 1]["c"])) for i in range(1, n)]
    f["atr"] = [sum(tr[max(1, i - 13):i + 1]) / max(1, min(i, 14)) for i in range(n)]
    # 1H trend from completed hours only
    hours, cur_b = [], None
    for i, x in enumerate(c):
        b = x["t"] // 3600000
        if cur_b is not None and b != cur_b:
            hours.append(((cur_b + 1) * 3600000, c[i - 1]["c"]))
        cur_b = b
    if c and c[-1]["t"] + 900000 == (cur_b + 1) * 3600000:
        hours.append(((cur_b + 1) * 3600000, c[-1]["c"]))
    hc = [h[1] for h in hours]
    h20, h50 = (ema(hc, 20), ema(hc, 50)) if hc else ([], [])
    trend, j = [None] * n, 0
    for i in range(n):
        while j < len(hours) and hours[j][0] <= c[i]["t"] + 900000:
            j += 1
        k = j - 1
        if k >= 50:
            trend[i] = "UP" if h20[k] > h50[k] and hc[k] > h50[k] else "DOWN" if h20[k] < h50[k] and hc[k] < h50[k] else "SIDEWAYS"
    f["trend"] = trend
    return f


def signal(name, i, c, f):
    if i < 60 or f["trend"][i] is None:
        return None
    r, tr, px = f["rsi"], f["trend"][i], c[i]["c"]
    if name == "pullback":
        if tr == "UP" and r[i - 1] < 35 <= r[i]: return "LONG"
        if tr == "DOWN" and r[i - 1] > 65 >= r[i]: return "SHORT"
    elif name == "breakout":
        hi = max(x["h"] for x in c[i - 20:i]); lo = min(x["l"] for x in c[i - 20:i])
        if tr == "UP" and px > hi: return "LONG"
        if tr == "DOWN" and px < lo: return "SHORT"
    elif name == "meanrev":
        w = [x["c"] for x in c[i - 19:i + 1]]
        m = sum(w) / 20; sd = (sum((v - m) ** 2 for v in w) / 20) ** 0.5
        if px < m - 2 * sd and r[i] < 30: return "LONG"
        if px > m + 2 * sd and r[i] > 70: return "SHORT"
    elif name == "emacross":
        e9, e21 = f["e9"], f["e21"]
        if tr == "UP" and e9[i - 1] <= e21[i - 1] and e9[i] > e21[i]: return "LONG"
        if tr == "DOWN" and e9[i - 1] >= e21[i - 1] and e9[i] < e21[i]: return "SHORT"
    return None


def levels(side, entry, atr):
    d = 1 if side == "LONG" else -1
    dist = atr * ATR_MULT
    return entry - d * dist, entry + d * dist * RR, dist
