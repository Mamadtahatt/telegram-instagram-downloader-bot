<div align="center">

# 📥 IGDL Bot

### Download Instagram media directly inside Telegram

Send an Instagram link and get the reel, post, photo, video, or carousel back in chat — with its caption, an optional music search, and no separate downloader website.

<img src="assets/igdl-demo.png" alt="IGDL FastRobot demo: send an Instagram link, choose quality, get the media and find its music" width="100%">

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![aiogram 3](https://img.shields.io/badge/aiogram-3-2CA5E0?style=for-the-badge&logo=telegram&logoColor=white)](https://docs.aiogram.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)
[![Read in Persian](https://img.shields.io/badge/Read_in-Persian_%D9%81%D8%A7%D8%B1%D8%B3%DB%8C-00A651?style=for-the-badge)](README-fa.md)

[Features](#-features) · [Quick start](#-quick-start) · [Admin panel](#-admin-panel) · [Private posts](#-private-posts-and-cookies) · [Limitations](#-limitations)

</div>

> [!NOTE]
> IGDL Bot is self-hosted. You run it with your own Telegram bot token, so your users, database, downloads, and settings stay on your machine or server.

## ✨ Features

| Feature | What it does |
| --- | --- |
| 🎬 **Reels & videos** | Download Instagram reels and video posts, with a quality picker: Best, 1080p, 720p, or 480p. |
| 🖼️ **Photos & carousels** | Download photo posts directly at the best available quality. Multi-slide posts are sent as Telegram albums instead of flooding the chat. |
| 📝 **Original captions** | The Instagram caption is attached to the downloaded media. |
| 🎵 **Music search** | Tap **Search music** under a video to identify its song with Shazam and download a matching MP3 from YouTube. |
| ⚡ **Fast mode** | Reel metadata is prefetched while the quality buttons are shown. Best quality can be sent directly from Instagram's CDN, so Telegram fetches the file without a bot-side download and re-upload; other qualities reuse the prefetched metadata and download with four concurrent fragments. |
| 🗂️ **Download cache** | Repeated posts and songs are re-sent from Telegram's `file_id` cache — no second download and no second upload. |
| 🌍 **4 languages** | Persian, Arabic, English, and Russian. Users choose on first `/start` and can change later. |
| 👥 **Forced join** | Optionally require users to join one or more Telegram channels before using the bot. |
| 🛡️ **Admin panel** | Manage users, broadcasts, blocks, channels, download history, daily reports, and cooldowns from Telegram. |
| ⏱️ **Per-user cooldown** | Prevent one user from hammering the bot. The default wait is 10 seconds and can be changed or disabled. |
| 🗄️ **SQLite included** | Users, settings, admins, channels, and caches are stored locally in `bot.db`; no separate database server is needed. |

## 🎯 What happens when you send a link?

```text
Instagram link
      │
      ▼
Language + forced-join check
      │
      ├── Already cached? ──► Re-send instantly by Telegram file_id
      │
      ▼
Reel/video ──► Prefetch metadata + choose quality
                    ├── Direct CDN send when possible
                    └── Fast yt-dlp download otherwise
Photo/carousel ─────────────────► Download with instaloader
      │
      ▼
Media + original caption in Telegram
      │
      └── Video? ──► 🎵 Search music with Shazam
```

## 🚀 Quick start

### Requirements

- Python 3.10 or newer
- [ffmpeg](https://ffmpeg.org/) — required for music recognition
- A Telegram bot token from [@BotFather](https://t.me/BotFather)

### 1. Clone and install

```bash
git clone https://github.com/Mamadtahatt/telegram-instagram-downloader-bot.git
cd telegram-instagram-downloader-bot
pip install aiogram yt-dlp instaloader ShazamIo
```

- `yt-dlp` downloads reels and videos.
- `instaloader` downloads photo posts and carousels.
- `ShazamIo` powers music search. The bot still runs without it, but the music button will not work.

### 2. Add your bot token

Set the token as an environment variable:

```bash
export TELEGRAM_BOT_TOKEN="YOUR_BOT_TOKEN"
```

Or paste it into the `BOT_TOKEN` line near the top of `igdl_bot.py`.

### 3. Set the admin password

The bot stores only a SHA-256 hash, never the password itself. Generate the hash:

```bash
python -c "import hashlib; print(hashlib.sha256('YOUR_PASSWORD'.encode()).hexdigest())"
```

Paste the result into `ADMIN_PASSWORD_HASH` in `igdl_bot.py`.

### 4. Run the bot

```bash
python igdl_bot.py
```

That's it. The SQLite database is created automatically on the first run.

> [!IMPORTANT]
> Run only one instance with the same bot token. Two polling instances will conflict with each other on Telegram.

## ⚙️ Configuration

| Setting | Where | Purpose |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | Environment variable | Your Telegram bot token. |
| `BOT_TOKEN` | Top of `igdl_bot.py` | Alternative place for the token if you do not use an environment variable. |
| `ADMIN_PASSWORD_HASH` | Top of `igdl_bot.py` | SHA-256 hash of the admin-panel password. |
| `DEFAULT_CHANNELS` | Top of `igdl_bot.py` | Optional forced-join channels used before channels are managed from the admin panel. |
| `cookies.txt` | Next to `igdl_bot.py` | Optional Instagram login cookies for private or login-limited posts. |
| Cooldown | Admin panel | Seconds each user must wait between successful downloads; `0` disables it. |

## 🛠️ Admin panel

Send `/admin` to the bot and enter your password.

| Tool | Description |
| --- | --- |
| **Users** | List everyone who has started the bot. |
| **Broadcast** | Send a message to all non-blocked users. |
| **Block / unblock** | Control access by numeric Telegram user ID. |
| **User files** | Review a user's recent downloads and resend recent files. |
| **Today's report** | See new users and today's download count. |
| **Channels** | Add, remove, and list forced-join channels. The bot also reports whether it is an admin in each channel. |
| **Cooldown** | Change the per-user wait between downloads. |

Send `/cancel` at any time to leave an admin step.

> The user-facing bot supports Persian, Arabic, English, and Russian. The admin panel is currently in Persian.

## 🎵 Music search

Every downloaded video can include a **Search music** button:

1. The bot extracts the first 12 seconds of audio with ffmpeg.
2. Shazam identifies the track.
3. Up to five similar results are shown as buttons.
4. Pick one and the bot downloads it as an MP3 from YouTube.
5. The song is cached, so the same track can be re-sent instantly next time.

## 🍪 Private posts and cookies

Public Instagram posts work without logging in. Private posts, and posts Instagram temporarily limits for anonymous downloads, may require a logged-in session.

To download as a logged-in Instagram user:

1. Log in to [instagram.com](https://www.instagram.com/) in your desktop browser.
2. Install the **Get cookies.txt LOCALLY** browser extension.
3. Export the cookies for `instagram.com`.
4. Save the exported file as `cookies.txt` next to `igdl_bot.py`.
5. Restart the bot.

Cookies do not unlock private accounts you do not follow. Your Instagram account still needs access to the post.

> [!WARNING]
> Treat `cookies.txt` like a password. Do not commit it to GitHub or share it. If it leaks, log out of Instagram everywhere to invalidate the session.

## 🧠 How it works

- **Videos and reels** use fast mode: metadata is prefetched in the background while the quality picker is open. Best quality (and 720p when a matching combined file is available) can be sent directly from Instagram's CDN, letting Telegram fetch it without a bot-side download and re-upload. If direct sending is not possible, the prefetched metadata is reused and `yt-dlp` downloads with four concurrent fragments.
- Forced-join membership checks run in parallel and are cached for two minutes; tapping **I've joined** always forces a fresh check.
- Archiving and database recording happen in the background after the file reaches the user, while the Telegram `file_id` cache and music button stay available.
- **Photo posts and carousels** are downloaded with `instaloader`, because yt-dlp only handles video formats.
- Failed Instagram downloads are retried up to three times, since Instagram sometimes returns an empty response for a short period.
- After a successful send, Telegram's `file_id` is saved in SQLite. A repeated link is re-sent from cache without downloading or uploading the file again.
- Downloaded media is archived under `downloads/<user_id>/`, which also keeps music search available for previously downloaded videos.
- If a cached `file_id` stops working, the cache entry is removed and the post is downloaded again automatically.

## 📁 Project files

| File | Purpose |
| --- | --- |
| `igdl_bot.py` | The complete bot in one Python file. |
| `bot.db` | SQLite database for users, channels, admins, downloads, settings, and caches. Created on first run. |
| `downloads/` | Archived downloads, separated by Telegram user ID. |
| `cookies.txt` | Optional Instagram session cookies. Never share or commit this file. |

## ⚠️ Limitations

- Telegram bots cannot send files larger than **50 MB**, so very long or high-bitrate videos may be refused.
- A Telegram album contains at most **10 files**; larger carousels are split into multiple albums.
- Instagram may rate-limit anonymous downloads. If temporary-limit errors happen often, use `cookies.txt` and avoid excessive requests.
- Music recognition needs audible music in the video. Silent clips will not produce a result.
- Private content is available only when the logged-in Instagram account can already view it.

## 🤝 Contributing

Bug reports, feature ideas, and pull requests are welcome. If you find a problem, open an issue with the Instagram link type, the error message, and the steps needed to reproduce it — but never include your bot token or `cookies.txt`.

## ⭐ Support the project

If IGDL Bot saves you time, consider giving the repository a star. It helps other people discover the project.

## 🙏 Credits

Music recognition runs on [ShazamIO](https://github.com/shazamio/ShazamIO) — thanks to its developer, dotX12.

## 📄 License

Released under the [MIT License](LICENSE).
