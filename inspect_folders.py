import os
import json

from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon import functions

# Load Telegram API credentials
load_dotenv()

api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

# Connect using your existing Telegram session
client = TelegramClient(
    "telegram_ai_organizer",
    api_id,
    api_hash
)

folder_details = []

with client:

    # Read existing Telegram folders
    result = client(
        functions.messages.GetDialogFiltersRequest()
    )

    print("\nEXISTING TELEGRAM FOLDER DETAILS")
    print("=" * 45)

    for folder in result.filters:

        # Ignore the default All Chats tab
        if not hasattr(folder, "title"):
            continue

        title = folder.title

        if not isinstance(title, str):
            title = getattr(title, "text", str(title))

        # Read folder properties without modifying them
        included = getattr(folder, "include_peers", [])
        excluded = getattr(folder, "exclude_peers", [])
        pinned = getattr(folder, "pinned_peers", [])

        details = {
            "folder_id": folder.id,
            "folder_name": title,
            "folder_type": type(folder).__name__,
            "included_chats": len(included),
            "excluded_chats": len(excluded),
            "pinned_chats": len(pinned),
            "include_contacts": getattr(folder, "contacts", False),
            "include_non_contacts": getattr(
                folder, "non_contacts", False
            ),
            "include_groups": getattr(folder, "groups", False),
            "include_channels": getattr(
                folder, "broadcasts", False
            ),
            "include_bots": getattr(folder, "bots", False),
            "exclude_muted": getattr(
                folder, "exclude_muted", False
            ),
            "exclude_read": getattr(
                folder, "exclude_read", False
            ),
            "exclude_archived": getattr(
                folder, "exclude_archived", False
            )
        }

        folder_details.append(details)

        print(f"\nFolder: {title}")
        print(f"Folder ID: {folder.id}")
        print(f"Type: {details['folder_type']}")
        print(f"Included chats: {len(included)}")
        print(f"Excluded chats: {len(excluded)}")
        print(f"Pinned chats: {len(pinned)}")
        print(
            "Automatically include channels:",
            details["include_channels"]
        )

        print("-" * 45)

# Save inspection results locally
with open(
    "existing_folders_report.json",
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        folder_details,
        file,
        indent=4,
        ensure_ascii=False
    )

print("\nInspection completed!")
print("Saved to existing_folders_report.json")