import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon import functions, utils
from telethon.errors import FloodWaitError

PREVIEW_FILE = Path("folder_preview.json")
HISTORY_FILE = Path("update_history.json")

# Folders we never touch automatically
PROTECTED_FOLDERS = {"Anime", "OTS", "Unassigned"}


def get_folder_name(folder):
    """Get a folder's readable name."""
    title = folder.title
    if isinstance(title, str):
        return title
    return getattr(title, "text", str(title))


def get_peer_ids(peers):
    """Turn Telegram chats into simple text IDs."""
    return {
        str(utils.get_peer_id(peer))
        for peer in (peers or [])
    }


def calculate_fingerprint(folder):
    """Create a safety seal for the live folder."""
    serialized = json.dumps(
        folder.to_dict(),
        sort_keys=True,
        ensure_ascii=False,
        default=str
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def save_history(entry):
    """Save a record of what we updated."""
    history = []
    if HISTORY_FILE.exists():
        with HISTORY_FILE.open("r", encoding="utf-8") as file:
            history = json.load(file)

    history.append(entry)
    with HISTORY_FILE.open("w", encoding="utf-8") as file:
        json.dump(history, file, indent=4, ensure_ascii=False)


# Step 1: Load Telegram credentials
load_dotenv()
api_id = os.getenv("TELEGRAM_API_ID")
api_hash = os.getenv("TELEGRAM_API_HASH")

if not api_id or not api_hash:
    raise SystemExit("Error: Telegram credentials missing from .env")

api_id = int(api_id)

# Step 2: Load your proposed folders
if not PREVIEW_FILE.exists():
    raise SystemExit("Error: folder_preview.json not found")

with PREVIEW_FILE.open("r", encoding="utf-8") as file:
    folder_preview = json.load(file)

# Step 3: Let you pick ONE folder from a menu
choices = sorted(
    name for name in folder_preview.keys()
    if name not in PROTECTED_FOLDERS
)

print("\nCHOOSE A FOLDER TO REVIEW")
print("=" * 40)
for index, name in enumerate(choices, start=1):
    print(f"{index}. {name} ({len(folder_preview[name])} proposed)")

pick = input("\nEnter folder number (or Q to quit): ").strip()
if pick.lower() == "q":
    raise SystemExit("Cancelled.")

if not pick.isdigit() or not (1 <= int(pick) <= len(choices)):
    raise SystemExit("Invalid choice. Nothing changed.")

target_name = choices[int(pick) - 1]
proposed_channels = folder_preview[target_name]

# Step 4: Connect to Telegram
client = TelegramClient("telegram_ai_organizer", api_id, api_hash)

try:
    with client:
        # Load your chat list once (avoids extra API requests)
        client.get_dialogs()

        result = client(functions.messages.GetDialogFiltersRequest())
        target_folder = None

        for folder in result.filters:
            if hasattr(folder, "title") and get_folder_name(folder) == target_name:
                target_folder = folder
                break

        if target_folder is None:
            raise SystemExit(f"Error: Folder '{target_name}' not found in Telegram.")

        if type(target_folder).__name__ != "DialogFilter":
            raise SystemExit(f"Stopped: '{target_name}' is a shared/protected folder.")

        # Step 5: Find which channels are genuinely missing
        existing_ids = (
            get_peer_ids(target_folder.include_peers)
            | get_peer_ids(target_folder.pinned_peers)
        )
        excluded_ids = get_peer_ids(target_folder.exclude_peers)

        missing = []
        seen = set()

        for channel in proposed_channels:
            cid = str(channel["channel_id"]).strip()
            cname = str(channel["channel_name"]).strip()

            if cid in existing_ids or cid in excluded_ids or cid in seen:
                continue

            seen.add(cid)
            missing.append({"channel_id": cid, "channel_name": cname})

        # Step 6: Show preview
        old_count = len(target_folder.include_peers or [])

        print(f"\nPREVIEW FOR: {target_name} (ID {target_folder.id})")
        print("=" * 40)
        print(f"Current chats in folder: {old_count}")
        print(f"New channels to add: {len(missing)}")

        if not missing:
            raise SystemExit("\nNothing new to add! Folder is already up to date.")

        print("\nChannels that will be ADDED:")
        for i, ch in enumerate(missing, start=1):
            print(f"{i}. {ch['channel_name']}")
                # Step 6b: Let you skip channels that don't belong
        skip_input = input(
            "\nEnter numbers to SKIP separated by commas (e.g. 2,5), or press Enter to keep all: "
        ).strip()

        if skip_input:
            skip_numbers = set()
            for part in skip_input.split(","):
                part = part.strip()
                if part.isdigit():
                    num = int(part)
                    if 1 <= num <= len(missing):
                        skip_numbers.add(num)
                    else:
                        raise SystemExit(f"Invalid number to skip: {part}. Nothing changed.")
                elif part:
                    raise SystemExit(f"Invalid input: '{part}'. Nothing changed.")

            skipped = [
                ch for i, ch in enumerate(missing, start=1)
                if i in skip_numbers
            ]
            missing = [
                ch for i, ch in enumerate(missing, start=1)
                if i not in skip_numbers
            ]

            print("\nSkipped:")
            for ch in skipped:
                print("-", ch["channel_name"])

            if not missing:
                raise SystemExit("\nAll channels were skipped. Nothing changed.")

            print("\nFinal channels that will be ADDED:")
            for i, ch in enumerate(missing, start=1):
                print(f"{i}. {ch['channel_name']}")
        # Step 7: Save the safety seal and ask your permission
        seal = calculate_fingerprint(target_folder)

        confirm = input(
            f"\nType APPROVE to add these {len(missing)} channel(s) to '{target_name}': "
        ).strip()

        if confirm != "APPROVE":
            raise SystemExit("Cancelled. Nothing was changed in Telegram.")

        # Step 8: Re-check the safety seal right before updating
        fresh = client(functions.messages.GetDialogFiltersRequest())
        live_folder = None
        for folder in fresh.filters:
            if hasattr(folder, "title") and folder.id == target_folder.id:
                live_folder = folder
                break

        if live_folder is None or calculate_fingerprint(live_folder) != seal:
            raise SystemExit("Stopped: Folder changed while reviewing. Please re-run.")

        if live_folder.include_peers is None:
            live_folder.include_peers = []

        # Step 9: Add ONLY the new channels to the existing list
        for ch in missing:
            peer = client.get_input_entity(int(ch["channel_id"]))
            live_folder.include_peers.append(peer)

        # Step 10: Send ONE single update to Telegram
        client(
            functions.messages.UpdateDialogFilterRequest(
                id=live_folder.id,
                filter=live_folder
            )
        )

        # Step 11: Confirm the new count from Telegram
        after = client(functions.messages.GetDialogFiltersRequest())
        new_count = old_count
        for folder in after.filters:
            if hasattr(folder, "title") and folder.id == live_folder.id:
                new_count = len(folder.include_peers or [])
                break

        print(f"\nDone! '{target_name}' updated: {old_count} -> {new_count} chats.")

        # Step 12: Log the change locally
        save_history({
            "time": datetime.now(timezone.utc).isoformat(),
            "folder_name": target_name,
            "folder_id": live_folder.id,
            "added_count": len(missing),
            "old_count": old_count,
            "new_count": new_count,
            "added_channels": missing
        })
        print(f"Saved log to {HISTORY_FILE.name}")

except FloodWaitError as error:
    print(f"\nTelegram asked us to slow down. Please wait {error.seconds} seconds and try again.")