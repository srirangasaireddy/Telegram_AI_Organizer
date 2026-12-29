import os
from dotenv import load_dotenv
from telethon.sync import TelegramClient

load_dotenv()

api_id = int(os.getenv("TELEGRAM_API_ID"))
api_hash = os.getenv("TELEGRAM_API_HASH")

client = TelegramClient(
    "telegram_ai_organizer",
    api_id,
    api_hash
)

with client:
    print("Connected to Telegram!")
    print("\nYour Joined Channels:\n")

    count = 0

    for dialog in client.iter_dialogs():
        if dialog.is_channel and not dialog.is_group:
            count += 1
            print(f"{count}. {dialog.name}")

    print(f"\nTotal Channels: {count}")