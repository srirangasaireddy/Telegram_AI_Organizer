import json
import os
import re
import sys
import time
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon import functions, utils
from telethon.errors import FloodWaitError

CATEGORIES_FILE = Path("categories.json")
OVERRIDES_FILE = Path("manual_overrides.json")
MAPPING_FILE = Path("folder_mapping.json")
IGNORED_FILE = Path("ignored_channels.json")
BACKUP_FILE = Path("telegram_folders_backup.json")
HISTORY_FILE = Path("update_history.json")

# Folders automation will NEVER touch
PROTECTED_FOLDERS = {"Anime", "OTS", "Unassigned"}


def load_json(path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def normalize(text):
    """Turn fancy fonts/symbols into plain lowercase text."""
    text = unicodedata.normalize("NFKC", text).casefold()
    text = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def keyword_matches(name, keyword):
    name = normalize(name)
    keyword = normalize(keyword).strip()
    if not keyword:
        return False
    pattern = r"(?<!\w)" + re.escape(keyword) + r"(?!\w)"
    return re.search(pattern, name) is not None


def categorize_channel(channel_name, categories):
    """Match a channel name against keywords in categories.json."""
    scores = {}
    for category, keywords in categories.items():
        matched = [kw for kw in keywords if keyword_matches(channel_name, kw)]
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


def get_peer_ids(peers):
    return {str(utils.get_peer_id(peer)) for peer in (peers or [])}


def save_history(entry):
    """Append an update record to update_history.json."""
    history = load_json(HISTORY_FILE, [])
    history.append(entry)
    with HISTORY_FILE.open("w", encoding="utf-8") as file:
        json.dump(history, file, indent=4, ensure_ascii=False)


def save_backup(filters):
    """Save a fresh backup right before modifying Telegram."""
    backup = {
        "backup_time": datetime.now(timezone.utc).isoformat(),
        "folders": [folder.to_dict() for folder in filters]
    }
    with BACKUP_FILE.open("w", encoding="utf-8") as file:
        json.dump(backup, file, indent=4, ensure_ascii=False, default=str)


def get_extra_text(client, entity):
    """Read a channel's bio and latest 5 text messages as a fallback."""
    parts = []
    try:
        full = client(functions.channels.GetFullChannelRequest(entity))
        bio = (full.full_chat.about or "").strip()
        if bio:
            parts.append(bio)

        for msg in client.iter_messages(entity, limit=5):
            if msg.text:
                parts.append(msg.text.strip())
    except Exception:
        return ""
    finally:
        time.sleep(1)  # Gentle 1-second pause

    return " ".join(parts)


# Step 1: Read optional mode flags
auto_mode = "--auto" in sys.argv
dry_run = "--dry-run" in sys.argv

# Step 2: Load login details & rules
load_dotenv()
api_id = os.getenv("TELEGRAM_API_ID")
api_hash = os.getenv("TELEGRAM_API_HASH")
if not api_id or not api_hash:
    raise SystemExit("Error: Telegram credentials missing from .env")

categories = load_json(CATEGORIES_FILE, {})
overrides = load_json(OVERRIDES_FILE, {})
folder_mapping = load_json(MAPPING_FILE, {})
ignored_ids = set(load_json(IGNORED_FILE, []))

# Reverse map: Category -> Folder name
category_to_folder = {}
for folder_name, cat_list in folder_mapping.items():
    for cat in cat_list:
        category_to_folder[cat] = folder_name

# Step 2: Scan Telegram
client = TelegramClient("telegram_ai_organizer", int(api_id), api_hash)

try:
    with client:
        # 2a. Read all joined broadcast channels (one single scan)
        proposed_by_folder = defaultdict(list)
        unassigned = []
        total_channels = 0

        for dialog in client.iter_dialogs():
            if not (dialog.is_channel and not dialog.is_group):
                continue

            total_channels += 1
            cid = str(dialog.id)
            cname = dialog.name

            # Skip channels on your "do not add" list
            if cid in ignored_ids:
                continue

            if cid in overrides:
                category = overrides[cid]
            else:
                category = categorize_channel(cname, categories)
                # Only read bio/messages if the name alone didn't match
                if category == "Uncategorized":
                    extra_text = get_extra_text(client, dialog.entity)
                    if extra_text:
                        category = categorize_channel(f"{cname} {extra_text}", categories)

            folder_name = category_to_folder.get(category)
            if folder_name is None or folder_name == "Unassigned":
                unassigned.append({"channel_id": cid, "channel_name": cname, "category": category})
            elif folder_name not in PROTECTED_FOLDERS:
                proposed_by_folder[folder_name].append(
                    {"channel_id": cid, "channel_name": cname}
                )

        # 2b. Read live Telegram folders
        result = client(functions.messages.GetDialogFiltersRequest())
        live_folders = {}
        for folder in result.filters:
            if hasattr(folder, "title"):
                live_folders[get_folder_name(folder)] = folder

        # Step 3: Compare EVERY normal folder at once
        print(f"\nSYNC SCAN COMPLETE ({total_channels} joined channels)")
        print("=" * 50)

        updates_found = 0
        pending_updates = []

        for folder_name in sorted(proposed_by_folder.keys()):
            folder = live_folders.get(folder_name)
            if folder is None or type(folder).__name__ != "DialogFilter":
                continue

            existing_ids = (
                get_peer_ids(folder.include_peers)
                | get_peer_ids(folder.pinned_peers)
            )
            excluded_ids = get_peer_ids(folder.exclude_peers)

            missing = [
                ch for ch in proposed_by_folder[folder_name]
                if ch["channel_id"] not in existing_ids
                and ch["channel_id"] not in excluded_ids
            ]

            if not missing:
                print(f"[OK] {folder_name}: already up to date")
                continue

            updates_found += len(missing)
            pending_updates.append((folder_name, folder, missing))
            print(f"\n[NEW] {folder_name}: {len(missing)} channel(s) to add")
            for i, ch in enumerate(missing, start=1):
                print(f"   {i}. {ch['channel_name']}")

        print("\n" + "-" * 50)
        print(f"Total new channels ready for folders: {updates_found}")
        print(f"Left in Unassigned (backups/skipped/new): {len(unassigned)}")

        if not pending_updates:
            print("Everything is already up to date!")
            raise SystemExit(0)

        if dry_run:
            print("(Dry-run mode — no Telegram changes made.)")
            raise SystemExit(0)

        # Step 4: Ask permission (unless running with --auto)
        if not auto_mode:
            confirm = input(
                f"\nType APPROVE to update {len(pending_updates)} folder(s): "
            ).strip()
            if confirm != "APPROVE":
                print("Cancelled. No Telegram changes made.")
                raise SystemExit(0)

        # Step 5: Save a fresh safety backup before changing anything
        save_backup(result.filters)
        print(f"\nSafety backup saved to {BACKUP_FILE.name}")

        # Step 6: Update each folder gently, one at a time
        for index, (folder_name, folder, missing) in enumerate(pending_updates):
            old_count = len(folder.include_peers or [])
            if folder.include_peers is None:
                folder.include_peers = []

            for ch in missing:
                peer = client.get_input_entity(int(ch["channel_id"]))
                folder.include_peers.append(peer)

            client(
                functions.messages.UpdateDialogFilterRequest(
                    id=folder.id,
                    filter=folder
                )
            )

            new_count = len(folder.include_peers)
            print(f"Updated '{folder_name}': {old_count} -> {new_count} chats (+{len(missing)})")

            save_history({
                "time": datetime.now(timezone.utc).isoformat(),
                "mode": "auto" if auto_mode else "manual",
                "folder_name": folder_name,
                "folder_id": folder.id,
                "added_count": len(missing),
                "old_count": old_count,
                "new_count": new_count,
                "added_channels": missing
            })

            # Short pause between folders to keep Telegram happy
            if index < len(pending_updates) - 1:
                time.sleep(3)

        print(f"\nAll done! Logged to {HISTORY_FILE.name}")

except FloodWaitError as error:
    print(f"\nTelegram asked us to wait {error.seconds} seconds. Try again later.")
