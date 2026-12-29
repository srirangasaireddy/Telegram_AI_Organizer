import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon import functions, utils
from telethon.errors import FloodWaitError

REPORT_FILE = Path("folder_audit_report.json")
OVERRIDES_FILE = Path("manual_overrides.json")
IGNORED_FILE = Path("ignored_channels.json")
BACKUP_FILE = Path("telegram_folders_backup.json")

PROTECTED_FOLDERS = {"Anime", "OTS", "Unassigned"}


def load_json(path, default):
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_json(path, data):
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False, default=str)


def get_folder_name(folder):
    title = folder.title
    if isinstance(title, str):
        return title
    return getattr(title, "text", str(title))


def get_peer_ids(peers):
    return {str(utils.get_peer_id(peer)) for peer in (peers or [])}


# Step 1: Load report & config
load_dotenv()
api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

report = load_json(REPORT_FILE, {})
raw_mismatches = report.get("mismatches", [])
overrides = load_json(OVERRIDES_FILE, {})
ignored_ids = set(load_json(IGNORED_FILE, []))

# Auto-skip protected targets & ignored channels
moves = []
auto_skipped = []

for item in raw_mismatches:
    cid = str(item["channel_id"])
    new_name = item["suggested_folder"]

    if new_name in PROTECTED_FOLDERS:
        auto_skipped.append(f"{item['channel_name']} (target '{new_name}' is protected)")
    elif cid in ignored_ids:
        auto_skipped.append(f"{item['channel_name']} (in ignored_channels.json)")
    else:
        moves.append(item)

if not moves:
    raise SystemExit("No movable mismatches left!")

# Step 2: Show ALL movable mismatches at once
print("\nPROPOSED MOVES (ONE-SHOT CLEANUP)")
print("=" * 55)
for i, item in enumerate(moves, start=1):
    print(
        f"{i}. [{item['chat_type']}] {item['channel_name']}\n"
        f"   {item['current_folder']}  -->  {item['suggested_folder']} ({item['suggested_category']})"
    )

if auto_skipped:
    print(f"\nAuto-skipped ({len(auto_skipped)}):")
    for line in auto_skipped:
        print(f"  - {line}")

# Step 3: Optional skip numbers (press Enter to move ALL)
skip_input = input(
    "\nEnter numbers to SKIP separated by commas (e.g. 2,5), or press Enter to move ALL: "
).strip()

if skip_input:
    skip_numbers = set()
    for part in skip_input.split(","):
        part = part.strip()
        if part.isdigit() and 1 <= int(part) <= len(moves):
            skip_numbers.add(int(part))
        elif part:
            raise SystemExit(f"Invalid skip number: '{part}'. Nothing changed.")
    moves = [m for i, m in enumerate(moves, start=1) if i not in skip_numbers]

if not moves:
    raise SystemExit("All moves were skipped. Nothing changed.")

# Step 4: ONE single APPROVE
confirm = input(
    f"\nType APPROVE to move/dedupe all {len(moves)} chat(s) now: "
).strip()
if confirm != "APPROVE":
    raise SystemExit("Cancelled. Nothing changed in Telegram.")

# Step 5: Connect, backup, and apply ALL moves in one go
client = TelegramClient("telegram_ai_organizer", api_id, api_hash)

try:
    with client:
        client.iter_dialogs()
        result = client(functions.messages.GetDialogFiltersRequest())
        live_folders = {
            get_folder_name(f): f
            for f in result.filters
            if hasattr(f, "title")
        }

        # Fresh backup before editing
        save_json(BACKUP_FILE, {
            "backup_time": datetime.now(timezone.utc).isoformat(),
            "folders": [f.to_dict() for f in result.filters],
        })
        print(f"\nSafety backup saved to {BACKUP_FILE.name}")

        dirty_folders = set()

        for item in moves:
            cid = str(item["channel_id"])
            old_name = item["current_folder"]
            new_name = item["suggested_folder"]

            old_folder = live_folders.get(old_name)
            new_folder = live_folders.get(new_name)

            if (
                old_folder is None or type(old_folder).__name__ != "DialogFilter"
                or new_folder is None or type(new_folder).__name__ != "DialogFilter"
            ):
                print(f"  Skipped '{item['channel_name']}' (folder missing or protected)")
                continue

            # Remove from old folder include_peers
            before_old = len(old_folder.include_peers or [])
            old_folder.include_peers = [
                p for p in (old_folder.include_peers or [])
                if str(utils.get_peer_id(p)) != cid
            ]
            if len(old_folder.include_peers) < before_old:
                dirty_folders.add(old_name)

            # Add to new folder only if not already present
            existing_new_ids = (
                get_peer_ids(new_folder.include_peers)
                | get_peer_ids(new_folder.pinned_peers)
            )
            if cid not in existing_new_ids:
                if new_folder.include_peers is None:
                    new_folder.include_peers = []
                new_folder.include_peers.append(client.get_input_entity(int(cid)))
                dirty_folders.add(new_name)
                print(f"  Moved: {item['channel_name']} ({old_name} -> {new_name})")
            else:
                print(f"  Removed duplicate: {item['channel_name']} (kept in {new_name})")

            if cid in get_peer_ids(old_folder.pinned_peers):
                print(f"    (Note: still PINNED in '{old_name}' — unpin in Telegram if desired.)")

            overrides[cid] = item["suggested_category"]

        # Save manual overrides so daily sync respects all moves
        save_json(OVERRIDES_FILE, overrides)

        # Send ONE update per changed folder
        for index, fname in enumerate(sorted(dirty_folders)):
            folder = live_folders[fname]
            client(functions.messages.UpdateDialogFilterRequest(
                id=folder.id,
                filter=folder,
            ))
            print(f"  Saved folder '{fname}'")
            if index < len(dirty_folders) - 1:
                time.sleep(2)

        print(f"\nAll done! Updated {len(dirty_folders)} folder(s) in one shot.")

except FloodWaitError as error:
    print(f"\nTelegram asked us to wait {error.seconds} seconds. Try again later.")