import os
import asyncio
import aiohttp
import json
import random
import logging
from datetime import datetime
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')
logger = logging.getLogger(__name__)

# ── CONFIG (loaded from environment variables) ──────────────────────────────
BOT_TOKEN    = os.environ["BOT_TOKEN"]
CHAT_ID      = os.environ["CHAT_ID"]       # your personal ID
CHANNEL_ID   = os.environ["CHANNEL_ID"]    # your channel ID
HYDERABAD_PINCODE = os.environ.get("PINCODE", "500001")

TELEGRAM_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

# ── WATCHLIST (edit this to track any product) ───────────────────────────────
# Format: { "name": "...", "url": "...", "alert_below": price_in_rupees }
WATCHLIST = [
    {
        "name": "Samsung 43 inch Smart TV",
        "url": "https://www.amazon.in/s?k=samsung+43+inch+smart+tv",
        "alert_below": 30000,
        "category": "Electronics",
        "hyper_mode": False
    },
    {
        "name": "boAt Airdopes",
        "url": "https://www.amazon.in/s?k=boat+airdopes+earbuds",
        "alert_below": 1500,
        "category": "Electronics",
        "hyper_mode": False
    },
    {
        "name": "Redmi Note Series",
        "url": "https://www.amazon.in/s?k=redmi+note+13",
        "alert_below": 12000,
        "category": "Electronics",
        "hyper_mode": False
    },
]

# ── PRICE HISTORY (stored in memory + file) ──────────────────────────────────
PRICE_HISTORY_FILE = "price_history.json"

def load_price_history():
    try:
        with open(PRICE_HISTORY_FILE, "r") as f:
            return json.load(f)
    except:
        return {}

def save_price_history(history):
    with open(PRICE_HISTORY_FILE, "w") as f:
        json.dump(history, f, indent=2)

price_history = load_price_history()

# ── BROWSER HEADERS (rotated to avoid bans) ──────────────────────────────────
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
]

def get_headers():
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9,hi;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Cache-Control": "max-age=0",
        "DNT": "1",
    }

# ── SCRAPE AMAZON PRICE ───────────────────────────────────────────────────────
async def scrape_amazon(session, url):
    try:
        # Random delay to mimic human behavior
        await asyncio.sleep(random.uniform(1.5, 4.0))

        async with session.get(url, headers=get_headers(), timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status != 200:
                logger.warning(f"Amazon returned status {resp.status}")
                return None

            html = await resp.text()
            soup = BeautifulSoup(html, "html.parser")

            # Try multiple price selectors (Amazon changes these sometimes)
            price_selectors = [
                "span.a-price-whole",
                "span#priceblock_ourprice",
                "span#priceblock_dealprice",
                ".a-price .a-offscreen",
                "span.a-color-price",
            ]

            price = None
            for selector in price_selectors:
                el = soup.select_one(selector)
                if el:
                    raw = el.get_text().strip()
                    # Clean ₹, commas, spaces
                    clean = raw.replace("₹", "").replace(",", "").replace(" ", "").split(".")[0]
                    if clean.isdigit():
                        price = int(clean)
                        break

            # Get product title
            title_el = soup.select_one("span#productTitle, h1.a-size-large")
            title = title_el.get_text().strip()[:80] if title_el else None

            # Get original/MRP price
            mrp_el = soup.select_one("span.a-price.a-text-price .a-offscreen, span#listPrice")
            mrp = None
            if mrp_el:
                raw_mrp = mrp_el.get_text().replace("₹", "").replace(",", "").strip().split(".")[0]
                if raw_mrp.isdigit():
                    mrp = int(raw_mrp)

            # Get product image
            img_el = soup.select_one("img#landingImage, img#imgBlkFront")
            img_url = img_el.get("src") if img_el else None

            if price:
                return {
                    "price": price,
                    "mrp": mrp or price,
                    "title": title,
                    "img_url": img_url,
                    "url": url,
                    "platform": "Amazon"
                }

    except asyncio.TimeoutError:
        logger.warning(f"Timeout scraping: {url}")
    except Exception as e:
        logger.error(f"Error scraping Amazon: {e}")
    return None

# ── AI PRICE TAG (all-time low detection) ────────────────────────────────────
def get_price_tag(product_name, current_price, history_prices):
    if len(history_prices) < 3:
        return "📊 NEW TRACKING"

    all_time_low = min(history_prices)
    all_time_high = max(history_prices)
    avg = sum(history_prices) / len(history_prices)

    if current_price <= all_time_low:
        return "🏆 ALL-TIME LOW"
    elif current_price <= avg * 0.85:
        return "🔥 GREAT DEAL"
    elif current_price >= avg * 1.1:
        return "⏳ WAIT — Price is HIGH"
    else:
        return "✅ FAIR PRICE"

# ── FORMAT DROP PERCENTAGE ────────────────────────────────────────────────────
def format_drop(current, original):
    if not original or original <= current:
        return 0
    return round(((original - current) / original) * 100)

# ── SEND TELEGRAM MESSAGE ─────────────────────────────────────────────────────
async def send_telegram(session, chat_id, text, img_url=None):
    try:
        if img_url:
            payload = {
                "chat_id": chat_id,
                "photo": img_url,
                "caption": text,
                "parse_mode": "HTML"
            }
            endpoint = f"{TELEGRAM_API}/sendPhoto"
        else:
            payload = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "disable_web_page_preview": False
            }
            endpoint = f"{TELEGRAM_API}/sendMessage"

        async with session.post(endpoint, json=payload) as resp:
            result = await resp.json()
            if not result.get("ok"):
                logger.error(f"Telegram error: {result}")
            return result
    except Exception as e:
        logger.error(f"Error sending Telegram message: {e}")

# ── BUILD ALERT MESSAGE ───────────────────────────────────────────────────────
def build_alert_message(item, result, drop_pct, price_tag, history):
    name = result.get("title") or item["name"]
    current = result["price"]
    original = result["mrp"]
    url = item["url"]
    category = item["category"]
    platform = result["platform"]
    now = datetime.now().strftime("%d %b %Y, %I:%M %p")

    # Price history mini chart (text version)
    if len(history) >= 3:
        last5 = history[-5:]
        chart = " → ".join([f"₹{p:,}" for p in last5])
        history_line = f"📈 <b>Price History:</b> {chart}\n"
    else:
        history_line = ""

    if drop_pct >= 30:
        header = "🚨 PRICE CRASH ALERT 🚨"
        urgency = "⚡ <b>ACT FAST — These deals don't last!</b>"
    elif drop_pct >= 20:
        header = "🔥 HOT DEAL ALERT"
        urgency = "👀 <b>Good time to buy!</b>"
    else:
        header = "📉 PRICE DROP ALERT"
        urgency = "🛒 <b>Price has dropped!</b>"

    msg = f"""
{header}

🏷️ <b>{name[:70]}</b>

💰 <b>NOW: ₹{current:,}</b>
🏪 <s>MRP: ₹{original:,}</s>
📉 <b>You Save: ₹{original - current:,} ({drop_pct}% OFF)</b>

{price_tag}
{history_line}
🛍️ Platform: {platform}
📍 Pincode: {HYDERABAD_PINCODE} (Hyderabad)
🏷️ Category: #{category}

{urgency}

🔗 <a href="{url}">👉 CHECK DEAL ON {platform.upper()}</a>

⏰ {now}
━━━━━━━━━━━━━━━━━━
🤖 LootTracker Bot | Hyderabad
""".strip()

    return msg

# ── STARTUP MESSAGE ───────────────────────────────────────────────────────────
async def send_startup_message(session):
    items_list = "\n".join([f"  • {item['name']} (alert below ₹{item['alert_below']:,})" for item in WATCHLIST])
    msg = f"""
🚀 <b>LootTracker Bot is LIVE!</b>

Hey Sai Akash! Your deal tracker is now running 24/7.

📋 <b>Currently Tracking:</b>
{items_list}

⚙️ <b>Settings:</b>
• City: Hyderabad ({HYDERABAD_PINCODE})
• Check Interval: Every 2 minutes
• Categories: Electronics, Grocery, Appliances

I'll ping you the moment any price drops!
🔥 Waiting for deals...
""".strip()
    await send_telegram(session, CHAT_ID, msg)
    await send_telegram(session, CHANNEL_ID, msg)

# ── MAIN PRICE CHECK LOOP ─────────────────────────────────────────────────────
async def check_prices():
    logger.info("Starting LootTracker Bot...")

    async with aiohttp.ClientSession() as session:
        await send_startup_message(session)

        check_count = 0

        while True:
            check_count += 1
            logger.info(f"--- Price Check #{check_count} at {datetime.now().strftime('%H:%M:%S')} ---")

            for item in WATCHLIST:
                try:
                    result = await scrape_amazon(session, item["url"])

                    if not result or not result.get("price"):
                        logger.warning(f"Could not get price for: {item['name']}")
                        continue

                    current_price = result["price"]
                    product_key = item["name"]

                    # Update price history
                    if product_key not in price_history:
                        price_history[product_key] = []

                    history = price_history[product_key]

                    # Check for price drop
                    if history:
                        last_price = history[-1]
                        drop_pct = format_drop(current_price, last_price)
                        mrp_drop = format_drop(current_price, result["mrp"])

                        # Alert if: price dropped 5%+ OR below alert threshold
                        should_alert = (
                            drop_pct >= 5 or
                            current_price <= item["alert_below"] or
                            mrp_drop >= 20
                        )

                        if should_alert:
                            price_tag = get_price_tag(product_key, current_price, history)
                            effective_drop = max(drop_pct, mrp_drop)
                            msg = build_alert_message(item, result, effective_drop, price_tag, history)

                            logger.info(f"🚨 ALERT: {item['name']} dropped to ₹{current_price:,}")
                            await send_telegram(session, CHAT_ID, msg, result.get("img_url"))
                            await send_telegram(session, CHANNEL_ID, msg, result.get("img_url"))
                        else:
                            logger.info(f"✅ {item['name']}: ₹{current_price:,} (no significant change)")
                    else:
                        logger.info(f"📊 First reading for {item['name']}: ₹{current_price:,}")

                    # Save price to history
                    history.append(current_price)
                    if len(history) > 100:  # Keep last 100 readings
                        history.pop(0)
                    price_history[product_key] = history
                    save_price_history(price_history)

                except Exception as e:
                    logger.error(f"Error checking {item['name']}: {e}")

                # Random delay between products (anti-ban)
                await asyncio.sleep(random.uniform(3, 8))

            # Wait before next full cycle
            # Hyper mode items: 45 seconds, normal: 2 minutes
            has_hyper = any(item.get("hyper_mode") for item in WATCHLIST)
            wait_time = 45 if has_hyper else 120
            logger.info(f"Cycle complete. Next check in {wait_time} seconds...")
            await asyncio.sleep(wait_time)

# ── ENTRY POINT ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    asyncio.run(check_prices())
