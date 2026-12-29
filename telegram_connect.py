import os
from dotenv import load_dotenv
from telethon.sync import TelegramClient

# Load credentials from .env
load_dotenv()

api_id = os.getenv("TELEGRAM_API_ID")
api_hash = os.getenv("TELEGRAM_API_HASH")

# Check credentials
if not api_id or not api_hash:
    raise SystemExit("Telegram API credentials are missing from .env")

# Create Telegram client
client = TelegramClient(
    "telegram_ai_organizer",
    int(api_id),
    api_hash
)

# Connect to Telegram
with client:
    me = client.get_me()

    print("Telegram connected successfully!")
    print("Account ID:", me.id)
    print("Username:", me.username)