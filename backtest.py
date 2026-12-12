"""Backtest all strategies on many coins, walk-forward (train 2/3, test 1/3).
Only (coin, strategy) pairs profitable in BOTH halves get enabled for the worker."""
import json, os, sys
from datetime import datetime, timezone
import strategies as S

DAYS = int(os.environ.get("DAYS", "60"))
NCOINS = int(os.environ.get("NCOINS", "30"))
OUT = os.path.join(os.path.dirname(__file__), "data", "backtest.json")
MAX_HOLD = 96  # candles (24h)


def simulate(c, f, name, a, b):
    rs, i = [], max(a, 60)
    while i < b - 1:
        side = S.signal(name, i, c, f)
        if not side:
            i += 1; continue
        entry = c[i]["c"]
        stop, tp, dist = S.levels(side, entry, f["atr"][i])
        d = 1 if side == "LONG" else -1
        exit_px, j = None, i + 1
        while j < min(b, i + 1 + MAX_HOLD):
            hs = c[j]["l"] <= stop if d == 1 else c[j]["h"] >= stop
            ht = c[j]["h"] >= tp if d == 1 else c[j]["l"] <= tp
            if hs: exit_px = stop; break
            if ht: exit_px = tp; break
            j += 1
        if exit_px is None:
            j = min(b, i + 1 + MAX_HOLD) - 1; exit_px = c[j]["c"]
        r = (exit_px - entry) * d / dist - 2 * S.FEE * entry / dist
        rs.append(r); i = j + 1
    return rs


def stats(rs):
    if not rs:
        return dict(n=0, exp=0.0, win=0.0, dd=0.0)
    eq = peak = dd = 0.0
    for r in rs:
        eq += r; peak = max(peak, eq); dd = max(dd, peak - eq)
    return dict(n=len(rs), exp=round(sum(rs) / len(rs), 3), win=round(100 * sum(r > 0 for r in rs) / len(rs), 1), dd=round(dd, 2))


def run(symbols=None, fetch=None):
    symbols = symbols or S.top_symbols(NCOINS)
    fetch = fetch or S.history
    results, enabled = [], {}
    for sym in symbols:
        try:
            c = fetch(sym, DAYS)
        except Exception as e:
            print("skip", sym, e); continue
        if len(c) < 1000:
            print("skip", sym, "not enough data"); continue
        f = S.build(c)
        cut = int(len(c) * 2 / 3)
        for name in S.STRATEGIES:
            tr, te = stats(simulate(c, f, name, 60, cut)), stats(simulate(c, f, name, cut, len(c)))
            ok = tr["n"] >= 5 and te["n"] >= 4 and tr["exp"] > 0.1 and te["exp"] > 0.1
            results.append(dict(symbol=sym, strategy=name, train=tr, test=te, enabled=ok))
            if ok:
                enabled.setdefault(sym, []).append(name)
        print(sym, "done", enabled.get(sym, []))
    summary = {}
    for name in S.STRATEGIES:
        te = [r["test"] for r in results if r["strategy"] == name and r["test"]["n"]]
        tot = sum(t["n"] for t in te)
        summary[name] = dict(trades=tot, avg_exp_R=round(sum(t["exp"] * t["n"] for t in te) / tot, 3) if tot else 0,
                             coins_enabled=sum(1 for v in enabled.values() if name in v))
    out = dict(generated=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), days=DAYS,
               enabled=enabled, summary=summary, results=results)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps(summary, indent=1)); print("enabled coins:", len(enabled))
    return out


if __name__ == "__main__":
    run()
