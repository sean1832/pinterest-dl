# Python API 使用指南

您可以在 Python 代码中直接使用 `PinterestDL` 类来编程式地抓取和下载图片。

> **💡 更喜欢示例？** 查看 [examples/](../examples/) 目录获取涵盖所有用例的可运行示例。

> **📦 可选依赖：** 某些功能需要额外的包：
> - **浏览器自动化**（`PinterestDL.with_browser()`、`login` 命令）：需要 `playwright`。安装：`pip install pinterest-dl[browser]`，然后运行 `playwright install chromium`
> - **图像操作**（分辨率检测、使用 `min_resolution` 修剪）：需要 `pillow`。安装：`pip install pinterest-dl[image]`
> - **元数据嵌入**（`caption="metadata"`）：需要 `pyexiv2`。安装：`pip install pinterest-dl[metadata]`
> - **所有功能**：安装：`pip install pinterest-dl[all]`
>
> 没有这些可选依赖时，您仍然可以使用 API 客户端抓取和下载图像，但需要浏览器自动化或图像分析的功能将会抛出友好的 `ImportError` 提示。

## 目录
- [Python API 使用指南](#python-api-使用指南)
  - [目录](#目录)
  - [1. 高级整合方法](#1-高级整合方法)
    - [抓取并下载](#抓取并下载)
    - [搜索并下载](#搜索并下载)
    - [1a. 使用 Cookies 抓取私密内容](#1a-使用-cookies-抓取私密内容)
  - [2. 底层控制方法](#2-底层控制方法)
    - [2a. 使用 API 模式](#2a-使用-api-模式)
      - [抓取媒体](#抓取媒体)
      - [搜索媒体](#搜索媒体)
    - [2b. 使用浏览器模式 (Playwright)](#2b-使用浏览器模式-playwright)

---

> **注意：** 浏览器自动化使用 **Playwright**，快速、可靠，并通过 `playwright install` 自动管理浏览器二进制文件。

## 1. 高级整合方法

### 抓取并下载

此示例展示如何一步完成从 Pinterest URL **抓取**和下载图片。

```python
from pinterest_dl import PinterestDL

# 初始化并运行 Pinterest 图片下载器
images = PinterestDL.with_api(
    timeout=3,        # 每个请求的超时时间（秒）（默认：3）
    verbose=False,    # 启用详细日志用于调试（默认：False）
    ensure_alt=True,  # 确保每张图片都有 alt 文本（默认：False）
    dump=None,        # 将 API 请求/响应导出到目录（默认：None/禁用）
).scrape_and_download(
    url="https://www.pinterest.com/pin/1234567",  # 要抓取的 Pinterest URL
    output_dir="images/art",                       # 保存下载图片的目录
    num=30,                                        # 最大下载数量
    download_streams=True,                         # 下载视频流（如可用）（默认：False）
    min_resolution=(512, 512),                     # 最低分辨率（宽，高）（默认：None）- 需要 pillow
    cache_path="art.json",                         # 缓存抓取数据为 JSON 的路径（默认：None）
    caption="txt",                                 # 标题格式：'txt' 为独立文件中的 alt 文本，
                                                   # 'json' 为独立文件中的完整图片数据，
                                                   # 'metadata' 嵌入图片文件（需要 pyexiv2），'none' 无标题
    delay=0.4,                                     # 请求之间的延迟（默认：0.2）
)
```

### 搜索并下载

此示例展示如何一步完成通过关键词**搜索**和下载图片。

```python
from pinterest_dl import PinterestDL

# 初始化并运行 Pinterest 图片下载器
# `search_and_download` 仅在 API 模式下可用
images = PinterestDL.with_api( 
    timeout=3,        # 每个请求的超时时间（秒）（默认：3）
    verbose=False,    # 启用详细日志用于调试（默认：False）
    ensure_alt=True,  # 确保每张图片都有 alt 文本（默认：False）
    dump=None,        # 将 API 请求/响应导出到目录（默认：None/禁用）
).search_and_download(
    query="艺术",                       # Pinterest 搜索关键词
    output_dir="images/art",            # 保存下载图片的目录
    num=30,                             # 最大下载数量
    download_streams=True,              # 下载视频流（如可用）（默认：False）
    min_resolution=(512, 512),          # 最低分辨率（宽，高）（默认：None）- 需要 pillow
    cache_path="art.json",              # 缓存抓取数据为 JSON 的路径（默认：None）
    caption="txt",                      # 标题格式：'txt' 为独立文件中的 alt 文本，
                                        # 'json' 为独立文件中的完整图片数据，
                                        # 'metadata' 嵌入图片文件（需要 pyexiv2），'none' 无标题
    delay=0.4,                          # 请求之间的延迟（默认：0.2）
)
```

---

### 1a. 使用 Cookies 抓取私密内容

**步骤 1：获取 Cookies**

您需要先登录 Pinterest 以获取用于抓取私密画板和图钉的浏览器 cookies。

```python
import os
import json
from pinterest_dl import PinterestDL

# 确保不要在代码中暴露密码
email = input("输入 Pinterest 邮箱: ")
password = os.getenv("PINTEREST_PASSWORD")

# 初始化浏览器并登录 Pinterest（默认使用 Playwright）
cookies = PinterestDL.with_browser(
    browser_type="chromium",  # 'chromium' 或 'firefox'
    headless=True,
).login(email, password).get_cookies(
    after_sec=7,  # 捕获 cookies 前等待的时间。登录可能需要时间。
)

# 将 cookies 保存到文件
with open("cookies.json", "w") as f:
    json.dump(cookies, f, indent=4)
```

**步骤 2：使用 Cookies 抓取**

获取 cookies 后，可以用它们抓取私密画板和图钉。

```python
import json
from pinterest_dl import PinterestDL

# 从文件加载 cookies
with open("cookies.json", "r") as f:
    cookies = json.load(f)

# 使用指定设置初始化并运行 Pinterest 图片下载器
images = (
    PinterestDL.with_api()
    .with_cookies(
        cookies,  # cookie 字典列表
    )
    .scrape_and_download(
        url="https://www.pinterest.com/pin/1234567",  # 假设这是私密画板 URL
        output_dir="images/art",                       # 保存下载图片的目录
        num=30,                                        # 最大下载数量
    )
)
```

---

## 2. 底层控制方法

如果您需要对抓取和下载图片进行更精细的控制，请使用这些示例。

### 2a. 使用 API 模式

#### 抓取媒体

```python
import json
from pinterest_dl import PinterestDL
from pinterest_dl.scrapers import operations

# 1. 使用 API 初始化 PinterestDL 并抓取媒体
scraped_medias = PinterestDL.with_api().scrape(
    url="https://www.pinterest.com/pin/1234567",  # Pinterest 页面的 URL
    num=30,                                        # 最大抓取图片数量
    min_resolution=(512, 512),                     # 仅 API 模式可设置。浏览器模式需下载后修剪。
)

# 2. 下载媒体
# 将媒体下载到指定目录
output_dir = "images/art"
downloaded_items = operations.download_media(
    media=scraped_medias, 
    output_dir=output_dir, 
    download_streams=True  # 下载视频流（如可用）；否则仅下载图片
)

# 3. 将抓取的数据保存到 JSON（可选）
# 将抓取的数据转换为字典并保存到 JSON 文件以供将来访问
media_data = [media.to_dict() for media in scraped_medias]
with open("art.json", "w") as f:
    json.dump(media_data, f, indent=4)

# 4. 将 Alt 文本添加为元数据（可选）
# 从媒体中提取 `alt` 文本并将其设置为下载文件中的元数据
operations.add_captions_to_meta(images=downloaded_items)

# 5. 将 Alt 文本添加为文本文件（可选）
# 从媒体中提取 `alt` 文本并将其保存为下载目录中的文本文件
operations.add_captions_to_file(downloaded_items, output_dir, extension="txt")
```

> [!NOTE]
> `download_media` 会跳过 `output_dir` 中已有的文件，`add_captions_to_file` 会保留已有的标题文件。向相应函数传入 `overwrite=True` 可替换它们。`scrape_and_download`、`related_and_download` 和 `search_and_download` 也支持该参数，并同时作用于文件和标题。
>
> 对于音轨独立的视频，使用 `skip_remux=True` 下载后，`<id>.mp4` 可能没有声音，音频另存于 `<id>_audio.mp4`。之后不使用 `skip_remux` 再次运行时，该视频仍会被跳过。向 `download_media` 传入 `overwrite=True` 可获得合并后的文件。

#### 搜索媒体

```python
import json
from pinterest_dl import PinterestDL

# 1. 使用 API 初始化 PinterestDL
scraped_medias = PinterestDL.with_api().search(
    query="艺术",                 # Pinterest 搜索关键词
    num=30,                       # 最大抓取图片数量
    min_resolution=(512, 512),    # 最低分辨率
    delay=0.4,                    # 请求之间的延迟（默认：0.2）
)

# 2-5. 后续步骤与上面相同
# （下载、保存 JSON、添加标题等）
```

---

### 2b. 使用浏览器模式 (Playwright)

Playwright 是默认的浏览器自动化后端，提供更快速、更可靠的抓取。

```python
import json
from pinterest_dl import PinterestDL
from pinterest_dl.scrapers import operations

# 1. 使用浏览器初始化 PinterestDL（Playwright - 默认）
scraped_medias = PinterestDL.with_browser(
    browser_type="chromium",  # 要使用的浏览器类型（'chromium' 或 'firefox'）
    headless=True,          # 在无头模式下运行浏览器
    ensure_alt=True,        # 确保每张图片都有 alt 文本（默认：False）
).scrape(
    url="https://www.pinterest.com/pin/1234567",  # Pinterest 页面的 URL
    num=30,                                        # 最大抓取图片数量
)

# 2. 将抓取的数据保存到 JSON
# 将抓取的数据转换为字典并保存到 JSON 文件以供将来访问
media_data = [media.to_dict() for media in scraped_medias]
with open("art.json", "w") as f:
    json.dump(media_data, f, indent=4)

# 3. 下载媒体
# 将媒体下载到指定目录
output_dir = "images/art"
downloaded_media = operations.download_media(
    media=scraped_medias,
    output_dir=output_dir,
    download_streams=False,  # 浏览器模式暂不支持视频流
)

# 4. 按分辨率修剪媒体（可选）
# 移除不符合最低分辨率标准的媒体
kept_media = operations.prune_images(images=downloaded_media, min_resolution=(200, 200))

# 5. 将 Alt 文本添加为元数据（可选）
# 从媒体中提取 `alt` 文本并将其设置为下载文件中的元数据
operations.add_captions_to_meta(images=kept_media)

# 6. 将 Alt 文本添加为文本文件（可选）
# 从媒体中提取 `alt` 文本并将其保存为下载目录中的文本文件
operations.add_captions_to_file(kept_media, output_dir, extension="txt")
```
