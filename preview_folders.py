import json
from collections import defaultdict

# Load categorized channel information
with open("channel_categories.json", "r", encoding="utf-8") as file:
    channels = json.load(file)

# Load folder mapping
with open("folder_mapping.json", "r", encoding="utf-8") as file:
    folder_mapping = json.load(file)

# Create reverse mapping: Category -> Folder
category_to_folder = {}

for folder_name, categories in folder_mapping.items():
    for category in categories:
        category_to_folder[category] = folder_name

# Group channels into folders
folders = defaultdict(list)

# Channels that need manual review
needs_review = []

for channel in channels:
    category = channel["category"]

    folder_name = category_to_folder.get(category)

    # Unassigned is only for manual review
    if folder_name is None or folder_name == "Unassigned":
        needs_review.append(channel)
        continue

    # Add channel to its proposed Telegram folder
    folders[folder_name].append(channel)

# Display folder summary
print("\nTELEGRAM FOLDER PREVIEW")
print("-" * 45)

for folder_name in folder_mapping:
    count = len(folders[folder_name])
    print(f"{folder_name}: {count} channels")

print("-" * 45)
print(f"Total channels: {len(channels)}")

# Save preview
with open("folder_preview.json", "w", encoding="utf-8") as file:
    json.dump(dict(folders), file, indent=4, ensure_ascii=False)

print("\nFolder preview saved to folder_preview.json")

# Save channels requiring manual review
with open("needs_review.json", "w", encoding="utf-8") as file:
    json.dump(needs_review, file, indent=4, ensure_ascii=False)

print(f"Channels needing review: {len(needs_review)}")