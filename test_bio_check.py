import json
import os
import re
import time
import unicodedata
from pathlib import Path

from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon import functions

REVIEW_FILE = Path("needs_review.json")
CATEGORIES_FILE = Path("categories.json")


def load_json(path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def keyword_matches(text, keyword):
    text = normalize(text)
    keyword = normalize(keyword).strip()
    if not keyword:
        return False
    pattern = r"(?<!\w)" + re.escape(keyword) + r"(?!\w)"
    return re.search(pattern, text) is not None


def categorize_text(text, categories):
    scores = {}
    for category, keywords in categories.items():
        matched = [kw for kw in keywords if keyword_matches(text, kw)]
        if matched:
            scores[category] = len(matched)

    if not scores:
        return "Uncategorized", []

    top_score = max(scores.values())
    winners = [cat for cat, score in scores.items() if score == top_score]
    if len(winners) > 1:
        return "Uncategorized (tie)", winners
    return winners[0], winners


# Step 1: Load login details & project files
load_dotenv()
api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

review_channels = load_json(REVIEW_FILE, [])
categories = load_json(CATEGORIES_FILE, {})

# Only check channels that are still "Uncategorized"
targets = [
    ch for ch in review_channels
    if ch.get("category") == "Uncategorized"
]

if not targets:
    raise SystemExit("No Uncategorized channels left to check!")

# Step 2: Connect and read each channel's bio
client = TelegramClient("telegram_ai_organizer", api_id, api_hash)

with client:
    print(f"\nChecking bios for {len(targets)} Uncategorized channel(s)...\n")

    for ch in targets:
        cid = int(ch["channel_id"])
        cname = ch["channel_name"]

        try:
            entity = client.get_entity(cid)
            full = client(functions.channels.GetFullChannelRequest(entity))
            bio = (full.full_chat.about or "").strip()
            messages = []
            for msg in client.iter_messages(entity, limit=5):
                if msg.text:
                    messages.append(msg.text.strip())
            sample_text = " ".join(messages)
        except Exception as error:
            print(f"Channel: {cname}")
            print(f"  Could not read bio: {type(error).__name__}\n")
            continue

        combined = f"{cname} {bio} {sample_text}"
        category, matches = categorize_text(combined, categories)

        print(f"Channel: {cname}")
        print(f"  Bio: {bio if bio else '(no bio)'}")
        print(f"  Recent text: {sample_text[:150] if sample_text else '(no text messages)'}")
        print(f"  Guess from keywords: {category}")
        if matches:
            print(f"  Matched: {matches}")
        print("-" * 50)

        time.sleep(1)  # Gentle 1-second pause between checks

print("\n(Read-only test — nothing was changed in Telegram.)")