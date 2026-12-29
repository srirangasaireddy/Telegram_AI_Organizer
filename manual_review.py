import json
from pathlib import Path

# Project files
REVIEW_FILE = Path("needs_review.json")
CATEGORIES_FILE = Path("categories.json")
OVERRIDES_FILE = Path("manual_overrides.json")


def load_json(path, default):
    """Load JSON data from a file."""
    if not path.exists():
        return default

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_overrides(overrides):
    """Save manual category choices."""
    with OVERRIDES_FILE.open("w", encoding="utf-8") as file:
        json.dump(overrides, file, indent=4, ensure_ascii=False)


def main():
    # Load existing project data
    channels = load_json(REVIEW_FILE, [])
    categories = load_json(CATEGORIES_FILE, {})
    overrides = load_json(OVERRIDES_FILE, {})

    if not channels:
        print("No channels available for review.")
        return

    category_names = list(categories.keys())

    if not category_names:
        print("No categories found in categories.json.")
        return

    print("\nTELEGRAM MANUAL CHANNEL REVIEW")
    print("=" * 45)

    for channel in channels:
        channel_id = str(channel["channel_id"])
        channel_name = channel["channel_name"]

        # Skip channels already reviewed
        if channel_id in overrides:
            continue

        print(f"\nChannel: {channel_name}")
        print("-" * 45)

        # Display category choices
        for index, category in enumerate(category_names, start=1):
            print(f"{index}. {category}")

        print("0. Skip this channel")
        print("Q. Quit and save")

        choice = input("\nEnter your choice: ").strip()

        if choice.lower() == "q":
            print("\nReview stopped. Your choices are saved.")
            break

        if choice == "0":
            print("Channel skipped.")
            continue

        if not choice.isdigit():
            print("Invalid input. Channel skipped.")
            continue

        selected_index = int(choice) - 1

        if selected_index < 0 or selected_index >= len(category_names):
            print("Invalid category number. Channel skipped.")
            continue

        selected_category = category_names[selected_index]

        # Save manual choice using the channel ID
        overrides[channel_id] = selected_category
        save_overrides(overrides)

        print(f"Saved: {channel_name} -> {selected_category}")

    print("\nMANUAL REVIEW SUMMARY")
    print("-" * 45)
    print(f"Total channels needing review: {len(channels)}")
    print(
        "Reviewed channels:",
        sum(
            1
            for channel in channels
            if str(channel["channel_id"]) in overrides
        )
    )
    print("Saved preferences to manual_overrides.json")


if __name__ == "__main__":
    main()