import json
import os
import re
import time
import unicodedata
from pathlib import Path

from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon import functions, utils

CATEGORIES_FILE = Path("categories.json")
OVERRIDES_FILE = Path("manual_overrides.json")
MAPPING_FILE = Path("folder_mapping.json")
REPORT_FILE = Path("folder_audit_report.json")

PROTECTED_FOLDERS = {"Anime", "OTS", "Unassigned"}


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
        return "Uncategorized"

    top_score = max(scores.values())
    winners = [cat for cat, score in scores.items() if score == top_score]
    if len(winners) > 1:
        return "Uncategorized"
    return winners[0]


def get_folder_name(folder):
    title = folder.title
    if isinstance(title, str):
        return title
    return getattr(title, "text", str(title))


def get_chat_type(dialog):
    if dialog.is_channel and not dialog.is_group:
        return "Channel"
    if dialog.is_group:
        return "Group"
    if getattr(dialog.entity, "bot", False):
        return "Bot"
    return "Private Chat"


def get_extra_text(client, dialog):
    """Read bio + latest 5 messages only for channels/supergroups."""
    is_super_or_channel = (
        getattr(dialog.entity, "broadcast", False)
        or getattr(dialog.entity, "megagroup", False)
    )
    if not is_super_or_channel:
        return ""

    parts = []
    try:
        full = client(functions.channels.GetFullChannelRequest(dialog.entity))
        bio = (full.full_chat.about or "").strip()
        if bio:
            parts.append(bio)

        for msg in client.iter_messages(dialog.entity, limit=5):
            if msg.text:
                parts.append(msg.text.strip())
    except Exception:
        return ""
    finally:
        time.sleep(0.5)

    return " ".join(parts)


# Step 1: Load config
load_dotenv()
api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

categories = load_json(CATEGORIES_FILE, {})
overrides = load_json(OVERRIDES_FILE, {})
folder_mapping = load_json(MAPPING_FILE, {})

category_to_folder = {}
for fname, cat_list in folder_mapping.items():
    for cat in cat_list:
        category_to_folder[cat] = fname

# Step 2: Connect & map all dialogs once (fast!)
client = TelegramClient("telegram_ai_organizer", api_id, api_hash)

mismatches = []
unclear = []
total_checked = 0

with client:
    print("\nLoading your Telegram chats...")
    dialog_map = {str(d.id): d for d in client.iter_dialogs()}

    result = client(functions.messages.GetDialogFiltersRequest())

    print("Auditing existing chats inside your 8 normal folders...\n")

    for folder in result.filters:
        if not hasattr(folder, "title"):
            continue

        current_folder = get_folder_name(folder)
        if current_folder in PROTECTED_FOLDERS:
            continue
        if type(folder).__name__ != "DialogFilter":
            continue

        # Combine included + pinned chats (no duplicates)
        seen_ids = set()
        for peer in (folder.include_peers or []) + (folder.pinned_peers or []):
            cid = str(utils.get_peer_id(peer))
            if cid in seen_ids:
                continue
            seen_ids.add(cid)

            dialog = dialog_map.get(cid)
            if dialog is None:
                continue

            total_checked += 1
            cname = dialog.name
            ctype = get_chat_type(dialog)

            # Skip checking Private Chats & Bots against channel keywords
            if ctype in {"Bot", "Private Chat"} and current_folder == "Bots":
                continue

            # Determine suggested category & folder
            if cid in overrides:
                category = overrides[cid]
                source = "manual_override"
            else:
                category = categorize_text(cname, categories)
                source = "name_keywords"
                if category == "Uncategorized":
                    extra = get_extra_text(client, dialog)
                    if extra:
                        category = categorize_text(f"{cname} {extra}", categories)
                        source = "bio_or_messages"

            suggested_folder = category_to_folder.get(category)

            # Compare current folder vs suggested folder
            if suggested_folder == current_folder:
                continue

            entry = {
                "channel_id": cid,
                "channel_name": cname,
                "chat_type": ctype,
                "current_folder": current_folder,
                "current_folder_id": folder.id,
                "suggested_category": category,
                "suggested_folder": suggested_folder or "Unassigned",
                "source": source,
            }

            if suggested_folder and suggested_folder != "Unassigned":
                mismatches.append(entry)
            else:
                unclear.append(entry)

# Step 3: Print summary
print("=" * 55)
print(f"AUDIT COMPLETE — Checked {total_checked} existing chats/groups")
print("=" * 55)

print(f"\n[POSSIBLE MISPLACED]: {len(mismatches)}")
for i, item in enumerate(mismatches, start=1):
    print(
        f"{i}. [{item['chat_type']}] {item['channel_name']}\n"
        f"   Now in: {item['current_folder']}  -->  Suggested: {item['suggested_folder']} ({item['suggested_category']})"
    )

print(f"\n[UNCLEAR / NO KEYWORD MATCH]: {len(unclear)}")
for i, item in enumerate(unclear, start=1):
    print(
        f"{i}. [{item['chat_type']}] {item['channel_name']}  (now in: {item['current_folder']})"
    )

# Step 4: Save full report locally
with REPORT_FILE.open("w", encoding="utf-8") as file:
    json.dump(
        {"mismatches": mismatches, "unclear": unclear},
        file,
        indent=4,
        ensure_ascii=False,
    )

print(f"\nSaved full report to {REPORT_FILE.name}")
print("(Read-only audit — nothing was changed in Telegram.)")