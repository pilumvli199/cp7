# main.py - Phase 3 Binance Advanced Bot (Full Implementation)
import os
import asyncio
import aiohttp
import time
from datetime import datetime
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# Config
SYMBOLS = [
    "BTCUSDT","ETHUSDT","SOLUSDT","XRPUSDT","AAVEUSDT",
    "TRXUSDT","DOGEUSDT","BNBUSDT","ADAUSDT","LTCUSDT","LINKUSDT"
]
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", 1800))  # 30 mins default
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL","gpt-4o-mini")

client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

# Binance endpoints
TICKER_URL = "https://api.binance.com/api/v3/ticker/24hr?symbol={symbol}"
CANDLE_URL = "https://api.binance.com/api/v3/klines?symbol={symbol}&interval=30m&limit=50"
OI_URL = "https://fapi.binance.com/fapi/v1/openInterest?symbol={symbol}"

# Telegram
async def send_telegram(session, text):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("[ERROR] Telegram vars missing")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode":"Markdown"}
    async with session.post(url,json=payload) as resp:
        if resp.status != 200:
            print("[ERROR] Telegram send failed", await resp.text())

# Fetch helpers
async def fetch_json(session, url):
    async with session.get(url, timeout=15) as r:
        if r.status != 200:
            return None
        return await r.json()

async def fetch_data(session, symbol):
    ticker = await fetch_json(session, TICKER_URL.format(symbol=symbol))
    candles = await fetch_json(session, CANDLE_URL.format(symbol=symbol))
    oi = await fetch_json(session, OI_URL.format(symbol=symbol))
    d = {}
    if ticker:
        d["price"] = float(ticker.get("lastPrice",0))
        d["volume"] = float(ticker.get("volume",0))
    if candles:
        d["candles"] = [[float(x[1]),float(x[2]),float(x[3]),float(x[4])] for x in candles]
    if oi:
        d["oi"] = float(oi.get("openInterest",0))
    return d

# OpenAI analysis
async def analyze_openai(market_map):
    if not client:
        return None
    try:
        lines = []
        for s,d in market_map.items():
            lines.append(f"{s}: price={d.get('price')} vol={d.get('volume')} OI={d.get('oi')}")
            if d.get("candles"):
                c = d["candles"][-10:]
                ctext = [f"[{o},{h},{l},{c}]" for o,h,l,c in c]
                lines.append(f"{s} last 10 candles: " + ", ".join(ctext))
        prompt = "You are a crypto analyst. From data give BUY/SELL/NEUTRAL per coin with chart/candlestick patterns.\n" + "\n".join(lines)
        resp = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[{"role":"user","content":prompt}],
                max_tokens=600,
                temperature=0.2
            )
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print("[ERROR] OpenAI", e)
        return None

# Task
async def task_loop():
    async with aiohttp.ClientSession() as session:
        await send_telegram(session, "*Bot online — Phase 3 Binance Advanced*")
        while True:
            market_map = {}
            for s in SYMBOLS:
                try:
                    market_map[s] = await fetch_data(session,s)
                except Exception as e:
                    print("[WARN] fetch fail", s, e)
            analysis = await analyze_openai(market_map)
            # Build message
            header = [f"*{s}*: {d.get('price')} (Vol={d.get('volume')}, OI={d.get('oi')})" for s,d in market_map.items()]
            msg = f"*Snapshot (UTC {datetime.utcnow().strftime('%H:%M')})*\n" + "\n".join(header)
            if analysis:
                msg += "\n\n🧠 Analysis:\n" + analysis[:1500]
            await send_telegram(session,msg)
            await asyncio.sleep(POLL_INTERVAL)

def main():
    print("[INFO] Starting Phase 3 bot...")
    asyncio.run(task_loop())

if __name__=="__main__":
    main()
