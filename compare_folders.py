import os
import json
from pathlib import Path

from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon import functions, utils


# =====================================
# STEP 1: LOAD CONFIGURATION
# =====================================

load_dotenv()

api_id = os.getenv("TELEGRAM_API_ID")
api_hash = os.getenv("TELEGRAM_API_HASH")

if not api_id or not api_hash:
    raise SystemExit(
        "Error: Telegram credentials missing from .env"
    )

api_id = int(api_id)


# =====================================
# STEP 2: DEFINE PROJECT FILES
# =====================================

PREVIEW_FILE = Path("folder_preview.json")
REPORT_FILE = Path("folder_comparison.json")

# These folders will not be changed automatically
PROTECTED_FOLDERS = {"Anime", "OTS"}

# This is not a real Telegram folder
SKIP_FOLDERS = {"Unassigned"}


# =====================================
# STEP 3: LOAD FOLDER PREVIEW
# =====================================

if not PREVIEW_FILE.exists():
    raise SystemExit(
        "Error: folder_preview.json not found"
    )

with PREVIEW_FILE.open(
    "r",
    encoding="utf-8"
) as file:
    folder_preview = json.load(file)


# =====================================
# STEP 4: HELPER FUNCTIONS
# =====================================

def get_peer_ids(peers):
    """
    Convert Telegram peer objects into
    comparable channel/chat/user IDs.
    """

    ids = set()

    for peer in peers or []:
        ids.add(str(utils.get_peer_id(peer)))

    return ids


def get_folder_name(folder):
    """
    Extract a readable Telegram folder name.
    """

    title = folder.title

    if isinstance(title, str):
        return title

    return getattr(title, "text", str(title))


# =====================================
# STEP 5: CONNECT TO TELEGRAM
# =====================================

client = TelegramClient(
    "telegram_ai_organizer",
    api_id,
    api_hash
)

comparison_report = {}

with client:

    print("\nConnected to Telegram!")

    # Read existing folder configurations
    result = client(
        functions.messages.GetDialogFiltersRequest()
    )

    existing_folders = {}

    for folder in result.filters:

        if not hasattr(folder, "title"):
            continue

        name = get_folder_name(folder)

        existing_folders[name] = folder


    # =====================================
    # STEP 6: COMPARE FOLDERS
    # =====================================

    print("\nTELEGRAM FOLDER COMPARISON")
    print("=" * 50)

    for folder_name, proposed_channels in folder_preview.items():

        if folder_name in SKIP_FOLDERS:
            continue

        print(f"\nFolder: {folder_name}")

        if folder_name not in existing_folders:

            print("Status: Folder not found in Telegram")

            comparison_report[folder_name] = {
                "status": "folder_not_found",
                "proposed_count": len(proposed_channels)
            }

            continue

        folder = existing_folders[folder_name]

        # Existing Telegram folder members
        included_ids = get_peer_ids(
            getattr(folder, "include_peers", [])
        )

        pinned_ids = get_peer_ids(
            getattr(folder, "pinned_peers", [])
        )

        excluded_ids = get_peer_ids(
            getattr(folder, "exclude_peers", [])
        )

        # Pinned chats are also treated as existing members
        existing_ids = included_ids | pinned_ids

        # Proposed channel IDs
        proposed = {
            str(channel["channel_id"]): channel
            for channel in proposed_channels
        }

        proposed_ids = set(proposed.keys())

        # Compare memberships
        already_present = proposed_ids & existing_ids

        missing_ids = (
            proposed_ids
            - existing_ids
            - excluded_ids
        )

        excluded_matches = proposed_ids & excluded_ids

        # Existing members outside the new proposal
        existing_only = existing_ids - proposed_ids

        # Create readable addition suggestions
        missing_channels = [
            {
                "channel_id": channel_id,
                "channel_name": proposed[channel_id]["channel_name"]
            }
            for channel_id in sorted(missing_ids)
        ]

        # Identify protected folders
        is_protected = (
            folder_name in PROTECTED_FOLDERS
            or type(folder).__name__ == "DialogFilterChatlist"
        )

        status = (
            "protected_review_only"
            if is_protected
            else "review_required"
        )

        # Save comparison information
        comparison_report[folder_name] = {

            "status":  status,

            "folder_id": folder.id,

            "folder_type": type(folder).__name__,

            "proposed_count": len(proposed_ids),

            "existing_included_count": len(included_ids),

            "existing_pinned_count": len(pinned_ids),

            "existing_excluded_count": len(excluded_ids),

            "already_present_count": len(already_present),

            "missing_count": len(missing_ids),

            "excluded_matches_count": len(excluded_matches),

            "existing_only_count": len(existing_only),

            "missing_channels": missing_channels
        }

        # Display summary
        print("Folder ID:", folder.id)

        print("Folder type:", type(folder).__name__)

        print("Proposed channels:", len(proposed_ids))

        print("Existing included:", len(included_ids))

        print("Existing pinned:", len(pinned_ids))

        print("Already present:", len(already_present))

        print("Potential additions:", len(missing_ids))

        print("Excluded matches:", len(excluded_matches))

        print("Existing members outside proposal:", len(existing_only))

        if is_protected:
            print("Status: PROTECTED - REVIEW ONLY")
        else:
            print("Status: REVIEW REQUIRED")

        print("-" * 50)


# =====================================
# STEP 7: SAVE COMPARISON REPORT
# =====================================

with REPORT_FILE.open(
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        comparison_report,
        file,
        indent=4,
        ensure_ascii=False
    )


print("\nComparison completed successfully!")

print("Report saved to folder_comparison.json")

print("No Telegram folders were modified.")