import json

# Load categorized channels
with open("channel_categories.json", "r", encoding="utf-8") as file:
    channels = json.load(file)

# Find uncategorized channels
uncategorized = [
    channel
    for channel in channels
    if channel["category"] == "Uncategorized"
]

print("\nUNCATEGORIZED CHANNELS")
print("-" * 40)

for index, channel in enumerate(uncategorized, start=1):
    print(f"{index}. {channel['channel_name']}")

print("-" * 40)
print(f"Total Uncategorized: {len(uncategorized)}")