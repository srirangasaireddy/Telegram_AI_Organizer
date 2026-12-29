import os
import json
from datetime import datetime

from dotenv import load_dotenv
from telethon.sync import TelegramClient
from telethon import functions

load_dotenv()

api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

client = TelegramClient(
    "telegram_ai_organizer",
    api_id,
    api_hash
)

with client:
    result = client(
        functions.messages.GetDialogFiltersRequest()
    )

    # Preserve the complete API representation
    backup = {
        "backup_time": datetime.now().isoformat(),
        "folders": [
            folder.to_dict()
            for folder in result.filters
        ]
    }

    filename = "telegram_folders_backup.json"

    with open(filename, "w", encoding="utf-8") as file:
        json.dump(
            backup,
            file,
            indent=4,
            ensure_ascii=False,
            default=str
        )

    print("Telegram folder backup created!")
    print("File:", filename)
    print("Folder records:", len(result.filters))