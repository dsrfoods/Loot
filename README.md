# 🎯 LootTracker Bot — Setup Guide for Sai Akash

## What This Does
- Tracks prices on Amazon every 2 minutes
- Sends Telegram alerts when prices drop
- Runs 24/7 on Railway (free server)
- Covers: Electronics, Grocery, Appliances

## Your Values
- Chat ID: 824968295
- Channel ID: -1003773009626
- Pincode: 500001 (Hyderabad)

## Files In This Project
- `bot.py` — The main bot (all logic here)
- `requirements.txt` — Python packages needed
- `railway.toml` — Server configuration
- `Procfile` — Tells Railway how to start the bot

## Environment Variables (set in Railway dashboard)
```
BOT_TOKEN=your_bot_token_here
CHAT_ID=824968295
CHANNEL_ID=-1003773009626
PINCODE=500001
```

## How To Add More Products To Track
Open bot.py and find the WATCHLIST section.
Add a new item like this:
```python
{
    "name": "iPhone 15",
    "url": "https://www.amazon.in/s?k=iphone+15",
    "alert_below": 60000,
    "category": "Electronics",
    "hyper_mode": False
},
```

## How To Enable HYPER MODE (check every 45 seconds)
Change `"hyper_mode": False` to `"hyper_mode": True` for any product.

## Check Intervals
- Normal mode: Every 2 minutes
- Hyper mode: Every 45 seconds
- Anti-ban: Random delays between requests
