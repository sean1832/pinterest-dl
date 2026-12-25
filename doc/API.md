# Python API Guide

You can use the `PinterestDL` class directly in your Python code to scrape and download images programmatically.

> **💡 Prefer examples?** Check out the [examples/](../examples/) directory for runnable examples covering all use cases.

> **📦 Optional Dependencies:** Some features require additional packages:
> - **Browser automation** (`PinterestDL.with_browser()`, the `login` command): Requires `playwright`. Install with `pip install pinterest-dl[browser]`, then `playwright install chromium`
> - **Image operations** (resolution detection, pruning with `min_resolution`): Requires `pillow`. Install with `pip install pinterest-dl[image]`
> - **Metadata embedding** (`caption="metadata"`): Requires `pyexiv2`. Install with `pip install pinterest-dl[metadata]`
> - **All features**: Install with `pip install pinterest-dl[all]`
>
> Without these optional dependencies, you can still scrape and download images with the API client, but features requiring browser automation or image analysis will raise an informative `ImportError`.

## Table of Contents
- [Python API Guide](#python-api-guide)
  - [Table of Contents](#table-of-contents)
  - [1. High-level Scrape and Download](#1-high-level-scrape-and-download)
    - [Scrape from URL](#scrape-from-url)
    - [Search and Download](#search-and-download)
    - [1a. Scrape with Cookies for Private Boards](#1a-scrape-with-cookies-for-private-boards)
  - [2. Detailed Scraping with Lower-Level Control](#2-detailed-scraping-with-lower-level-control)
    - [2a. With API](#2a-with-api)
      - [Scrape Media](#scrape-media)
      - [Search Media](#search-media)
    - [2b. With Browser (Playwright)](#2b-with-browser-playwright)

---

> **Note:** Browser automation uses **Playwright**, which is fast, reliable, and manages browser binaries automatically via `playwright install`.

## 1. High-level Scrape and Download

### Scrape from URL

This example shows how to **scrape** and download media from a Pinterest URL in one step.

```python
from pinterest_dl import PinterestDL

# Initialize and run the Pinterest image downloader with specified settings
images = PinterestDL.with_api(
    timeout=3,  # Timeout in seconds for each request (default: 3)
    verbose=False,  # Enable detailed logging for debugging (default: False)
    ensure_alt=True,  # Ensure every image has alt text (default: False)
    dump=None,  # Dump API requests/responses to directory (default: None/disabled)
).scrape_and_download(
    url="https://www.pinterest.com/username/board-name/",  # Board, section, or pin URL to scrape
    output_dir="images/art",  # Directory to save downloaded images
    num=30,  # Max number of images to download 
    download_streams=True,  # Download video streams if available (default: False)
    min_resolution=(512, 512),  # Minimum resolution for images (width, height) (default: None) - requires pillow
    cache_path="art.json",  #  Path to cache scraped data as json (default: None)
    caption="txt",  # Caption format for downloaded images: 'txt' for alt text in separate files, 'json' for full image data in separate file, 'metadata' embeds in image files (requires pyexiv2), 'none' for no captions
    delay=0.4,  # Delay between requests (default: 0.2)
)
```

### Search and Download

This example shows how to **search** with query and download images from a Pinterest URL in one step.

```python
from pinterest_dl import PinterestDL

# Initialize and run the Pinterest image downloader with specified settings
# `search_and_download` is only available in API mode
images = PinterestDL.with_api( 
    timeout=3,  # Timeout in seconds for each request (default: 3)
    verbose=False,  # Enable detailed logging for debugging (default: False)
    ensure_alt=True,  # Ensure every image has alt text (default: False)
    dump=None,  # Dump API requests/responses to directory (default: None/disabled)
).search_and_download(
    query="art",  # Pinterest search query
    output_dir="images/art",  # Directory to save downloaded images
    num=30,  # Max number of images to download 
    download_streams=True,  # Download video stream if available (default: False)
    min_resolution=(512, 512),  # Minimum resolution for images (width, height) (default: None) - requires pillow
    cache_path="art.json",  #  Path to cache scraped data as json (default: None)
    caption="txt",  # Caption format for downloaded images: 'txt' for alt text in separate files, 'json' for full image data in separate file, 'metadata' embeds in image files (requires pyexiv2), 'none' for no captions
    delay=0.4,  # Delay between requests (default: 0.2)
)
```

### 1a. Scrape with Cookies for Private Boards

**Step 1: Obtain cookies**

You need to first log in to Pinterest to obtain browser cookies for scraping private boards and pins.

```python
import os
import json

from pinterest_dl import PinterestDL

# Make sure you don't expose your password in the code.
email = input("Enter Pinterest email: ")
password = os.getenv("PINTEREST_PASSWORD")

# Initialize browser and login to Pinterest (uses Playwright by default)
cookies = PinterestDL.with_browser(
    browser_type="chromium",  # 'chromium' or 'firefox'
    headless=True,
).login(email, password).get_cookies(
    after_sec=7,  # Time to wait before capturing cookies. Login may take time.
)

# Save cookies to a file
with open("cookies.json", "w") as f:
    json.dump(cookies, f, indent=4)
```

**Step 2: Scrape with cookies**

After obtaining cookies, you can use them to scrape private boards and pins.

```python
import json
from pinterest_dl import PinterestDL

# Load cookies from a file
with open("cookies.json", "r") as f:
    cookies = json.load(f)

# Initialize and run the Pinterest image downloader with specified settings
images = (
    PinterestDL.with_api()
    .with_cookies(
        cookies,  # list of cookie dicts
    )
    .scrape_and_download(
        url="https://www.pinterest.com/username/private-board/",  # Private board or pin URL
        output_dir="images/art",  # Directory to save downloaded images
        num=30,  # Max number of images to download
    )
)
```

---

## 2. Detailed Scraping with Lower-Level Control

Use these examples if you need more granular control over scraping and downloading images.

### 2a. With API

#### Scrape Media

```python
import json

from pinterest_dl import PinterestDL
from pinterest_dl.scrapers import operations

# 1. Initialize PinterestDL with API and scrape media
# Pin URLs return the pin itself, then fill the rest of `num` with related pins.
# Use `.related(...)` for recommendations only (excluding the pin itself).
scraped_medias = PinterestDL.with_api().scrape(
    url="https://www.pinterest.com/username/board-name/",  # URL of the Pinterest page
    num=30,  # Maximum number of images to scrape
    min_resolution=(512, 512),  # <- Only available to set in the API. Browser mode will have to pruned after download.
)

# 2. Download Media
# Download media to a specified directory
output_dir = "images/art"
downloaded_items = operations.download_media(
    media=scraped_medias, 
    output_dir=output_dir, 
    download_streams=True # Download video streams if available; otherwise download images only.
)


# 3. Save Scraped Data to JSON (Optional)
# Convert scraped data into a dictionary and save it to a JSON file for future access
media_data = [media.to_dict() for media in scraped_medias]
with open("art.json", "w") as f:
    json.dump(media_data, f, indent=4)

# 4. Add Alt Text as Metadata (Optional)
# Extract `alt` text from media and set it as metadata in the downloaded files
operations.add_captions_to_meta(images=downloaded_items)

# 5. Add Alt Text as text file (Optional)
# Extract `alt` text from media and save it as a text file in the downloaded directory
operations.add_captions_to_file(downloaded_items, output_dir, extension="txt")
```

> [!NOTE]
> `download_media` skips files already in `output_dir`, and `add_captions_to_file` keeps existing caption files. Pass `overwrite=True` to either function to replace them. `scrape_and_download`, `related_and_download` and `search_and_download` accept it too, and apply it to both.
>
> For videos with separate audio, a run with `skip_remux=True` can leave a silent `<id>.mp4` next to `<id>_audio.mp4`. A later run without `skip_remux` still skips that video. Pass `overwrite=True` to `download_media` to get the merged file.

#### Search Media

```python
import json
from pinterest_dl import PinterestDL

# 1. Initialize PinterestDL with API.
scraped_medias = PinterestDL.with_api().search(
    query="art",  # Search query for Pinterest
    num=30,  # Maximum number of images to scrape
    min_resolution=(512, 512),  # Minimum resolution for images
    delay=0.4, # Delay between requests (default: 0.2)
)

# 2-5. Same steps as "Scrape Media" above
# Download, save to JSON, add captions, etc.
```

### 2b. With Browser (Playwright)

Playwright is the default browser automation backend, offering faster and more reliable scraping.

```python
import json

from pinterest_dl import PinterestDL
from pinterest_dl.scrapers import operations

# 1. Initialize PinterestDL with Browser (Playwright - default)
scraped_medias = PinterestDL.with_browser(
    browser_type="chromium",  # Browser type to use ('chromium' or 'firefox')
    headless=True,  # Run browser in headless mode
    ensure_alt=True,  # Ensure every image has alt text (default: False)
).scrape(
    url="https://www.pinterest.com/pin/1234567",  # URL of the Pinterest page
    num=30,  # Maximum number of images to scrape
)

# 2. Save Scraped Data to JSON
# Convert scraped data into a dictionary and save it to a JSON file for future access
media_data = [media.to_dict() for media in scraped_medias]
with open("art.json", "w") as f:
    json.dump(media_data, f, indent=4)

# 3. Download Media
# Download media to a specified directory
output_dir = "images/art"
downloaded_media = operations.download_media(
    media=scraped_medias,
    output_dir=output_dir,
    download_streams=False,  # <- browser mode does not support video streams yet
)

# 4. Prune Media by Resolution (Optional)
# Remove media that do not meet the minimum resolution criteria
kept_media = operations.prune_images(images=downloaded_media, min_resolution=(200, 200))

# 5. Add Alt Text as Metadata (Optional)
# Extract `alt` text from media and set it as metadata in the downloaded files
operations.add_captions_to_meta(images=kept_media)

# 6. Add Alt Text as text file (Optional)
# Extract `alt` text from media and save it as a text file in the downloaded directory
operations.add_captions_to_file(kept_media, output_dir, extension="txt")
```
