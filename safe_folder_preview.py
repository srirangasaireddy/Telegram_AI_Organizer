import os
import json
import hashlib

from pathlib import Path
from datetime import datetime, timezone

from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon import functions, utils


# ==========================================
# STEP 1: LOAD TELEGRAM CREDENTIALS
# ==========================================

load_dotenv()

api_id = os.getenv("TELEGRAM_API_ID")
api_hash = os.getenv("TELEGRAM_API_HASH")

if not api_id or not api_hash:
    raise SystemExit(
        "Error: Telegram credentials missing from .env"
    )

try:
    api_id = int(api_id)
except ValueError:
    raise SystemExit(
        "Error: TELEGRAM_API_ID must be a number"
    )


# ==========================================
# STEP 2: CONFIGURATION
# ==========================================

TARGET_FOLDER = "Songs"
EXPECTED_FOLDER_ID = 5

PREVIEW_FILE = Path("folder_preview.json")

OUTPUT_FILE = Path("songs_update_preview.json")

APPROVAL_FILE = Path("songs_update_approval.json")

PROTECTED_FOLDERS = {"Anime", "OTS"}


# ==========================================
# STEP 3: HELPER FUNCTIONS
# ==========================================

def load_json(path):
    """Read a JSON file."""

    if not path.exists():
        raise SystemExit(
            f"Error: {path.name} does not exist"
        )

    try:
        with path.open(
            "r",
            encoding="utf-8"
        ) as file:
            return json.load(file)

    except json.JSONDecodeError:
        raise SystemExit(
            f"Error: Invalid JSON in {path.name}"
        )


def save_json(path, data):
    """Save JSON data locally."""

    with path.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False
        )


def get_peer_ids(peers):
    """Convert Telegram peers to comparable IDs."""

    return {
        str(utils.get_peer_id(peer))
        for peer in (peers or [])
    }


def get_folder_name(folder):
    """Return the readable Telegram folder name."""

    title = folder.title

    if isinstance(title, str):
        return title

    return getattr(
        title,
        "text",
        str(title)
    )


def get_timestamp():
    """Return the current UTC timestamp."""

    return datetime.now(timezone.utc).isoformat()


def calculate_fingerprint(folder):
    """
    Create a fingerprint of the live folder
    configuration for future verification.
    """

    folder_data = folder.to_dict()

    serialized = json.dumps(
        folder_data,
        sort_keys=True,
        ensure_ascii=False,
        default=str
    )

    return hashlib.sha256(
        serialized.encode("utf-8")
    ).hexdigest()


# ==========================================
# STEP 4: LOAD FOLDER PREVIEW
# ==========================================

folder_preview = load_json(PREVIEW_FILE)

if not isinstance(folder_preview, dict):
    raise SystemExit(
        "Error: Invalid folder preview structure"
    )

if TARGET_FOLDER not in folder_preview:
    raise SystemExit(
        "Error: Songs folder missing from preview"
    )

if TARGET_FOLDER in PROTECTED_FOLDERS:
    raise SystemExit(
        "Error: Protected folder cannot be updated"
    )

proposed_channels = folder_preview[TARGET_FOLDER]

if not isinstance(proposed_channels, list):
    raise SystemExit(
        "Error: Songs preview must contain a list"
    )


# ==========================================
# STEP 5: PREPARE APPROVAL STATE
# ==========================================

# A previous approval must not be reused
# without a fresh review.

if APPROVAL_FILE.exists():
    APPROVAL_FILE.unlink()


# ==========================================
# STEP 6: CONNECT TO TELEGRAM
# ==========================================

client = TelegramClient(
    "telegram_ai_organizer",
    api_id,
    api_hash
)

print("\nStarting Telegram folder inspection...")


with client:

    print("Connected to Telegram successfully!")

    # Read existing Telegram folders
    result = client(
        functions.messages.GetDialogFiltersRequest()
    )

    target_folder = None

    for folder in result.filters:

        if not hasattr(folder, "title"):
            continue

        folder_name = get_folder_name(folder)

        if folder_name == TARGET_FOLDER:
            target_folder = folder
            break

    if target_folder is None:
        raise SystemExit(
            "Error: Songs folder not found"
        )


    # ==========================================
    # STEP 7: VERIFY TARGET FOLDER
    # ==========================================

    if target_folder.id != EXPECTED_FOLDER_ID:
        raise SystemExit(
            "Error: Unexpected Songs folder ID"
        )

    if type(target_folder).__name__ != "DialogFilter":
        raise SystemExit(
            "Error: Unexpected folder type"
        )

    print("\nSongs folder verified successfully!")


    # ==========================================
    # STEP 8: READ CURRENT MEMBERS
    # ==========================================

    included_ids = get_peer_ids(
        target_folder.include_peers
    )

    pinned_ids = get_peer_ids(
        target_folder.pinned_peers
    )

    excluded_ids = get_peer_ids(
        target_folder.exclude_peers
    )

    existing_ids = included_ids | pinned_ids


    # ==========================================
    # STEP 9: VALIDATE PROPOSED CHANNELS
    # ==========================================

    proposed = {}

    for channel in proposed_channels:

        if not isinstance(channel, dict):
            raise SystemExit(
                "Error: Invalid channel entry"
            )

        channel_id = str(
            channel.get("channel_id", "")
        ).strip()

        channel_name = str(
            channel.get("channel_name", "")
        ).strip()

        if not channel_id or not channel_name:
            raise SystemExit(
                "Error: Channel ID or name missing"
            )

        if channel_id in proposed:
            raise SystemExit(
                "Error: Duplicate channel ID"
            )

        proposed[channel_id] = {
            "channel_id": channel_id,
            "channel_name": channel_name
        }

    proposed_ids = set(proposed.keys())


    # ==========================================
    # STEP 10: COMPARE CHANNELS
    # ==========================================

    already_present = proposed_ids & existing_ids

    excluded_matches = proposed_ids & excluded_ids

    missing_ids = (
        proposed_ids
        - existing_ids
        - excluded_ids
    )

    existing_only = existing_ids - proposed_ids

    missing_channels = [
        proposed[channel_id]
        for channel_id in sorted(missing_ids)
    ]


    # ==========================================
    # STEP 11: DISPLAY FOLDER PREVIEW
    # ==========================================

    print("\nSAFE TELEGRAM FOLDER UPDATE PREVIEW")
    print("=" * 50)

    print("Folder:", TARGET_FOLDER)
    print("Folder ID:", target_folder.id)
    print("Folder type:", type(target_folder).__name__)

    print("\nCURRENT FOLDER CONFIGURATION")
    print("-" * 50)

    print("Included chats:", len(included_ids))
    print("Pinned chats:", len(pinned_ids))
    print("Excluded chats:", len(excluded_ids))

    print("\nPROPOSED ORGANIZATION")
    print("-" * 50)

    print("Proposed channels:", len(proposed_ids))

    print(
        "Already present:",
        len(already_present)
    )

    print(
        "Potential additions:",
        len(missing_ids)
    )

    print(
        "Excluded matches:",
        len(excluded_matches)
    )

    print(
        "Existing members outside proposal:",
        len(existing_only)
    )


    # ==========================================
    # STEP 12: DISPLAY MISSING CHANNELS
    # ==========================================

    print("\nCHANNELS PROPOSED FOR ADDITION")
    print("-" * 50)

    if missing_channels:

        for index, channel in enumerate(
            missing_channels,
            start=1
        ):

            print(
                f"{index}. {channel['channel_name']}"
            )

    else:
        print("No additional channels required.")


    # ==========================================
    # STEP 13: SAVE PREVIEW
    # ==========================================

    folder_fingerprint = calculate_fingerprint(
        target_folder
    )

    preview_data = {
        "folder_name": TARGET_FOLDER,
        "folder_id": target_folder.id,
        "folder_type": type(target_folder).__name__,
        "preview_time": get_timestamp(),
        "folder_fingerprint": folder_fingerprint,
        "existing_included_count": len(included_ids),
        "existing_pinned_count": len(pinned_ids),
        "existing_excluded_count": len(excluded_ids),
        "already_present_count": len(already_present),
        "potential_additions": missing_channels,
        "excluded_matches_count": len(excluded_matches),
        "existing_only_count": len(existing_only),
        "telegram_modified": False
    }

    save_json(
        OUTPUT_FILE,
        preview_data
    )

    print("\nPreview saved successfully!")
    print("File:", OUTPUT_FILE.name)


    # ==========================================
    # STEP 14: SAFETY CHECK
    # ==========================================

    print("\nSAFETY CHECK")
    print("-" * 50)

    print("No existing chats will be removed.")
    print("Pinned chats will remain unchanged.")
    print("Excluded chats will remain unchanged.")
    print("Existing folder rules will remain unchanged.")

    print("\nThis program is READ-ONLY.")
    print("It will NOT modify Telegram.")


    # ==========================================
    # STEP 15: REQUIRE USER APPROVAL
    # ==========================================

    if missing_channels:

        print("\nDo you approve these proposed additions?")

        print("Type APPROVE to save your approval.")
        print("Type CANCEL to stop.")

        choice = input(
            "\nYour decision: "
        ).strip()

        if choice == "APPROVE":

            approval_data = {
                "folder_name": TARGET_FOLDER,
                "folder_id": target_folder.id,
                "folder_fingerprint": folder_fingerprint,
                "approved_channels": missing_channels,
                "approved_at": get_timestamp(),
                "telegram_modified": False
            }

            save_json(
                APPROVAL_FILE,
                approval_data
            )

            print("\nApproval saved successfully!")
            print("File:", APPROVAL_FILE.name)

            print(
                "Telegram has NOT been modified."
            )

        else:

            print("\nApproval cancelled.")
            print("No Telegram changes were made.")

    else:

        print("\nNo new channels need approval.")


# ==========================================
# STEP 16: FINAL MESSAGE
# ==========================================

print("\n" + "=" * 50)

print("Preview completed successfully!")

print("Telegram folders remain unchanged.")

print("=" * 50)