import os
import json
import re
import unicodedata
from collections import Counter

from dotenv import load_dotenv
from telethon.sync import TelegramClient

# Load Telegram credentials
load_dotenv()

api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

# Load your category rules
with open("categories.json", "r", encoding="utf-8") as file:
    categories = json.load(file)
# Load manual category overrides
if os.path.exists("manual_overrides.json"):
    with open("manual_overrides.json", "r", encoding="utf-8") as file:
        manual_overrides = json.load(file)
else:
    manual_overrides = {}


def normalize(text):
    """Normalize text for better keyword matching."""

    text = unicodedata.normalize("NFKC", text)

    text = text.casefold()

    text = unicodedata.normalize("NFKD", text)

    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )

    return text


def keyword_matches(name, keyword):
    """Check whether a keyword appears in a channel name."""
    name = normalize(name)
    keyword = normalize(keyword).strip()

    if not keyword:
        return False

    # Avoid matching short words inside unrelated words.
    pattern = r"(?<!\w)" + re.escape(keyword) + r"(?!\w)"
    return re.search(pattern, name) is not None


def categorize_channel(channel_name):
    """Find matching categories for a channel."""
    scores = {}

    for category, keywords in categories.items():
        matched = [
            keyword
            for keyword in keywords
            if keyword_matches(channel_name, keyword)
        ]

        if matched:
            scores[category] = len(matched)

    if not scores:
        return "Uncategorized", "Review", []

    highest_score = max(scores.values())

    winners = [
        category
        for category, score in scores.items()
        if score == highest_score
    ]

    if len(winners) > 1:
        return "Uncategorized", "Multiple matches", winners

    return winners[0], "Suggested", winners


# Connect to Telegram
client = TelegramClient(
    "telegram_ai_organizer",
    api_id,
    api_hash
)

results = []
counts = Counter()

with client:
    print("Connected to Telegram.")
    print("Categorizing your joined channels...\n")

    for dialog in client.iter_dialogs():
          if dialog.is_channel and not dialog.is_group:

            channel_id = str(dialog.id)

            if channel_id in manual_overrides:
                category = manual_overrides[channel_id]
                status = "Manual Override"
                matches = [category]
            else:
                category, status, matches = categorize_channel(dialog.name)

            results.append({
                "channel_id": str(dialog.id),
                "channel_name": dialog.name,
                "category": category,
                "status": status,
                "matching_categories": matches
            })

            counts[category] += 1

# Save results locally
with open("channel_categories.json", "w", encoding="utf-8") as file:
    json.dump(results, file, indent=4, ensure_ascii=False)

# Display summary
print("CATEGORY SUMMARY")
print("------------------------------")

for category, count in counts.most_common():
    print(f"{category}: {count}")

print("------------------------------")
print(f"Total channels: {len(results)}")
print("\nSaved results to channel_categories.json")