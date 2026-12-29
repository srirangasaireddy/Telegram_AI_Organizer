import os
import requests
from dotenv import load_dotenv

# Load private configuration from .env
load_dotenv()

webhook_url = os.getenv("MAKE_WEBHOOK_URL")
api_key = os.getenv("MAKE_API_KEY")
relay_secret = os.getenv("MAKE_RELAY_SECRET")

# Check whether configuration is available
if not all([webhook_url, api_key, relay_secret]):
    raise SystemExit("Error: Missing configuration in .env file")

# Sample Telegram channel information
# This is test data, not a real Telegram channel
channel_data = {
    "relay_secret": relay_secret,
    "event": "channel_rule",
    "channel": {
        "id": "-1001234567890",
        "username": "example_channel",
        "title": "Python Tutorials"
    },
    "folder_name": "Programming",
    "rule_type": "channel_username",
    "active": True
}

# HTTP headers
headers = {
    "x-make-apikey": api_key,
    "Content-Type": "application/json"
}

try:
    # Send data to Make.com
    response = requests.post(
        webhook_url,
        json=channel_data,
        headers=headers,
        timeout=15
    )

    # Check for HTTP errors
    response.raise_for_status()

    print("Webhook request successful!")
    print("Status code:", response.status_code)

    # Display Make.com's response
    print("Make.com response:")
    print(response.text)

except requests.exceptions.RequestException as error:
    print("Webhook request failed:", type(error).__name__)
    if getattr(error, "response", None) is not None:
        print("HTTP status:", error.response.status_code)