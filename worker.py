"""Paper trading worker. Public MEXC data only. No API keys, no real orders."""
import json, os, urllib.request, urllib.parse
from datetime import datetime, timezone
import strategies as S

START_BALANCE, RISK_PCT, MAX_POSITIONS, MAX_NOTIONAL = 1000.0, 0.01, 5, 0.2
DIR = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(DIR, "data", "state.json")
BT_PATH = os.path.join(DIR, "data", "backtest.json")


def telegram(msg):
    tok, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        print("[no telegram]", msg); return
    data = urllib.parse.urlencode({"chat_id": chat, "text": msg}).encode()
    try:
        urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data, timeout=15)
    except Exception as e:
        print("telegram failed:", e)


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def run():
    s = load(STATE_PATH, dict(balance=START_BALANCE, realized_pnl=0.0, positions=[], history=[], markets=[], last_sig={}))
    s.setdefault("last_sig", {})
    bt = load(BT_PATH, None)
    enabled = bt["enabled"] if bt and bt.get("enabled") else None
    now = datetime.now(timezone.utc)
    now_ms, stamp = int(now.timestamp() * 1000), now.strftime("%Y-%m-%d %H:%M UTC")

    # 1) manage open positions
    still = []
    for p in s["positions"]:
        try:
            cs = [x for x in S.klines(p["symbol"], "15m", 100) if x["t"] >= p["opened_ms"]]
        except Exception as e:
            print("fetch failed", p["symbol"], e); still.append(p); continue
        d = 1 if p["side"] == "LONG" else -1
        exit_px = reason = None
        for x in cs:
            if (x["l"] <= p["stop"]) if d == 1 else (x["h"] >= p["stop"]):
                exit_px, reason = p["stop"], "Stop loss"; break
            if (x["h"] >= p["target"]) if d == 1 else (x["l"] <= p["target"]):
                exit_px, reason = p["target"], "Take profit"; break
        if exit_px is None and now_ms - p["opened_ms"] > 24 * 3600000:
            exit_px, reason = (cs[-1]["c"] if cs else p["entry"]), "Time exit (24h)"
        if exit_px is not None:
            pnl = (exit_px - p["entry"]) * p["qty"] * d - (p["entry"] + exit_px) * p["qty"] * S.FEE
            s["balance"] += pnl; s["realized_pnl"] += pnl
            s["history"].append(dict(closed_at=stamp, symbol=p["symbol"], side=p["side"], entry=p["entry"], exit=exit_px, pnl=pnl, reason=f"{reason} ({p.get('strategy','')})"))
            telegram(f"{'✅' if pnl >= 0 else '❌'} CLOSED {p['side']} {p['symbol']}\n{reason} @ {exit_px:g}\nPnL: {pnl:+.2f} USD | Balance: {s['balance']:.2f}")
        else:
            p["unrealized_pnl"] = ((cs[-1]["c"] if cs else p["entry"]) - p["entry"]) * p["qty"] * d
            still.append(p)
    s["positions"] = still

    # 2) scan coins
    symbols = list(enabled.keys()) if enabled else S.top_symbols(20)
    markets = []
    for sym in symbols:
        try:
            c = S.klines(sym, "15m", 500)[:-1]
            f = S.build(c)
        except Exception as e:
            print("scan failed", sym, e); continue
        i = len(c) - 1
        strats = enabled[sym] if enabled else ["pullback"]
        sig = strat = None
        for name in strats:
            sig = S.signal(name, i, c, f)
            if sig: strat = name; break
        markets.append(dict(symbol=sym, price=c[i]["c"], trend=f["trend"][i] or "—", rsi=round(f["rsi"][i], 1),
                            signal=f"{sig} ({strat})" if sig else "WAIT", updated=stamp))
        fresh = now_ms - (c[i]["t"] + 900000) < 20 * 60000
        if not sig or not fresh or s["last_sig"].get(sym) == c[i]["t"]:
            continue
        s["last_sig"][sym] = c[i]["t"]
        if len(s["positions"]) >= MAX_POSITIONS or any(p["symbol"] == sym for p in s["positions"]):
            continue
        stop, tp, dist = S.levels(sig, c[i]["c"], f["atr"][i])
        qty = min(s["balance"] * RISK_PCT / dist, s["balance"] * MAX_NOTIONAL / c[i]["c"])
        s["positions"].append(dict(symbol=sym, side=sig, strategy=strat, entry=c[i]["c"], stop=stop, target=tp,
                                   qty=qty, opened_ms=now_ms, unrealized_pnl=0.0))
        telegram(f"🔔 ENTRY SIGNAL (paper) {sig} {sym}\nStrategy: {strat}\nEntry: {c[i]['c']:g}\nStop: {stop:g}\nTarget: {tp:g}\n1H trend: {f['trend'][i]} | RSI: {f['rsi'][i]:.0f}")
    s["markets"], s["updated_at"] = markets, stamp
    s["mode"] = "PAPER ONLY · " + (f"backtest-filtered ({len(enabled)} coins)" if enabled else "no backtest yet")
    s["history"] = s["history"][-200:]
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w") as fh:
        json.dump(s, fh, indent=1)
    print("done", stamp, "coins", len(markets), "open", len(s["positions"]), "balance", round(s["balance"], 2))


if __name__ == "__main__":
    run()
