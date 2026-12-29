import hashlib
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon import functions, utils

APPROVAL_FILE = Path("songs_update_approval.json")


def get_folder_name(folder):
    """Get the folder's readable name."""
    title = folder.title
    if isinstance(title, str):
        return title
    return getattr(title, "text", str(title))


def calculate_fingerprint(folder):
    """Create a unique safety code for the live folder."""
    folder_data = folder.to_dict()
    serialized = json.dumps(
        folder_data,
        sort_keys=True,
        ensure_ascii=False,
        default=str
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


# Step 1: Load Telegram login details from .env
load_dotenv()
api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

# Step 2: Read your approval file
if not APPROVAL_FILE.exists():
    raise SystemExit("Error: songs_update_approval.json not found")

with APPROVAL_FILE.open("r", encoding="utf-8") as file:
    approval = json.load(file)

if approval["telegram_modified"]:
    raise SystemExit("This approval was already applied!")

# Step 3: Connect to Telegram and find the Songs folder
client = TelegramClient("telegram_ai_organizer", api_id, api_hash)

with client:
    result = client(functions.messages.GetDialogFiltersRequest())

    target_folder = None
    for folder in result.filters:
        if hasattr(folder, "title") and folder.id == approval["folder_id"]:
            target_folder = folder
            break

    if target_folder is None:
        raise SystemExit("Error: Songs folder not found in Telegram")

    # Step 4: Safety checks
    if get_folder_name(target_folder) != approval["folder_name"]:
        raise SystemExit("Error: Folder name does not match!")

    if type(target_folder).__name__ != "DialogFilter":
        raise SystemExit("Error: Not a normal folder!")

    live_fingerprint = calculate_fingerprint(target_folder)
    if live_fingerprint != approval["folder_fingerprint"]:
        raise SystemExit("Error: Folder changed since approval! Stopping.")

    print("Connected to Telegram!")
    print("Safety check passed for folder:", get_folder_name(target_folder))
    print("Current chats in folder:", len(target_folder.include_peers))
    print("Ready to add:", len(approval["approved_channels"]), "channel(s)")
        # Step 5: Final human confirmation
    confirm = input("\nType YES to add the channel(s) to Telegram: ").strip()
    if confirm != "YES":
        raise SystemExit("Cancelled. Nothing was changed in Telegram.")

    # Step 6: Build list of IDs already in the folder or excluded
    existing_ids = {
        str(utils.get_peer_id(peer))
        for peer in (target_folder.include_peers or [])
    } | {
        str(utils.get_peer_id(peer))
        for peer in (target_folder.pinned_peers or [])
    }
    excluded_ids = {
        str(utils.get_peer_id(peer))
        for peer in (target_folder.exclude_peers or [])
    }

    if target_folder.include_peers is None:
        target_folder.include_peers = []

    # Step 7: Append ONLY the approved new channel(s)
    added_count = 0
    for channel in approval["approved_channels"]:
        channel_id = str(channel["channel_id"])

        if channel_id in existing_ids or channel_id in excluded_ids:
            print("Skipping (already present or excluded):", channel["channel_name"])
            continue

        peer = client.get_input_entity(int(channel_id))
        target_folder.include_peers.append(peer)
        existing_ids.add(channel_id)
        added_count += 1
        print("Added to list:", channel["channel_name"])

    if added_count == 0:
        raise SystemExit("Nothing new to add. Telegram was not changed.")

    # Step 8: Save the updated folder back to Telegram
    client(
        functions.messages.UpdateDialogFilterRequest(
            id=target_folder.id,
            filter=target_folder
        )
    )
    print("\nUpdate sent to Telegram!")

    # Step 9: Check Telegram again to confirm it worked
    updated = client(functions.messages.GetDialogFiltersRequest())
    for folder in updated.filters:
        if hasattr(folder, "title") and folder.id == target_folder.id:
            print("New chat count in Songs folder:", len(folder.include_peers))
            break

    # Step 10: Mark this approval as already used
    approval["telegram_modified"] = True
    with APPROVAL_FILE.open("w", encoding="utf-8") as file:
        json.dump(approval, file, indent=4, ensure_ascii=False)

    print("Done! Approval file marked as applied.")