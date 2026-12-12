Paper Trading Lab — setup (မြန်မာ)

1) GitHub မှာ repository အသစ်ဖွင့်ပါ (Public ဆိုရင် Pages အခမဲ့သုံးလို့ရ)။ ဒီ folder ထဲက file အားလုံး upload လုပ်ပါ
   (.github/workflows/paper.yml ပါအောင်)။
2) Telegram alert:
   - Telegram မှာ @BotFather ကို /newbot ပို့ပြီး bot လုပ်၊ token ရယူပါ
   - ကိုယ့် bot ကို Start နှိပ်ပြီး message တစ်ခုပို့ပါ
   - https://api.telegram.org/bot<TOKEN>/getUpdates ဖွင့်ပြီး "chat":{"id": ...} ကို ယူပါ
   - Repo > Settings > Secrets and variables > Actions မှာ secret ၂ ခုထည့်ပါ:
     TELEGRAM_TOKEN နဲ့ TELEGRAM_CHAT_ID
3) Repo > Actions tab ကို enable လုပ်ပါ။ ပထမဆုံး "backtest" ကို Run workflow နှိပ်ပါ (ခန့်မှန်း ၅-၁၅ မိနစ်)။
   ပြီးမှ "paper-trading" ကို Run workflow နှိပ်ပါ။ backtest က အပတ်စဉ် အလိုအလျောက် ထပ်ပြေးပါတယ်။
4) Dashboard: Settings > Pages > Branch main / root ကို ရွေးပါ။ ပေးတဲ့ link ကို ဖုန်းမှာ ဖွင့်ကြည့်ပါ။

ပြင်လို့ရတာတွေ (worker.py အပေါ်ပိုင်း): SYMBOLS, START_BALANCE, RISK_PCT, RSI_LONG/SHORT, ATR_MULT, RR

Strategy: 1H EMA20/EMA50 နဲ့ trend ကြည့် > 15m RSI က oversold/overbought ကနေ ပြန်လှည့်ရင် entry
(stop = 1.5xATR, target = 2R). Data: MEXC public API (key မလို).
သတိ: Paper simulation သာဖြစ်ပြီး အမြတ်ရမယ်ဆိုတဲ့ အာမခံချက် မရှိပါ။

Backtest အလုပ်လုပ်ပုံ: volume အများဆုံး USDT coin ၃၀ ကို စာရင်းဆွဲ > strategy ၄ မျိုး (pullback, breakout, meanrev, emacross)
ကို ရက် ၆၀ data နဲ့ စမ်း > data ရဲ့ ရှေ့ 2/3 (train) နဲ့ နောက် 1/3 (test) နှစ်ခုလုံးမှာ အမြတ်ပြတဲ့ coin+strategy
တွဲတွေကိုပဲ worker က သုံးပါတယ်။ ရလဒ်အပြည့်အစုံက data/backtest.json ထဲမှာ ရှိပါတယ်။
