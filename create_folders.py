import json

# Load folder preview
with open("folder_preview.json", "r", encoding="utf-8") as file:
    folders = json.load(file)

print("\nPROPOSED TELEGRAM FOLDERS")
print("-" * 40)

for folder_name, channels in folders.items():
    print(f"\n{folder_name}: {len(channels)} channels")

print("\nPreview completed successfully.")
print("No Telegram folders have been created or modified.")