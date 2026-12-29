import os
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

    print("\nEXISTING TELEGRAM FOLDERS")
    print("-" * 40)

    count = 0

    for folder in result.filters:
        if hasattr(folder, "title"):
            count += 1
            title = folder.title
            if not isinstance(title, str):
                title = getattr(title, "text", str(title))
            print(f"{count}. {title}")

    print("-" * 40)
    print(f"Total custom folders: {count}")
    