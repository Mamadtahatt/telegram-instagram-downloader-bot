[Read in Persian (فارسی)](README-fa.md)

# IGDL Bot

A Telegram bot that downloads Instagram reels, posts and carousels and sends them back to you in chat. Built with aiogram 3 (async).

## What it does

- Send an Instagram link, get the media back. Reels, photo posts, video posts and carousels all work.
- A multi-slide post comes back as one album instead of a flood of separate messages. The caption goes on the first slide.
- For reels you pick a quality first (Best, 1080p, 720p, 480p). Photo posts download straight at best quality, no questions asked.
- The post's caption is attached to the file.
- Every video has a "Search music" button. It recognizes the song with Shazam, shows up to 5 similar tracks, and downloads the one you pick as an MP3 from YouTube.
- Speaks 4 languages: Persian, Arabic, English, Russian. Each user picks theirs on first `/start` and can change it later from the welcome message.
- Download cache: if a post was already downloaded once, the bot just re-sends it instead of downloading and uploading it again. Same for songs — a song you already got comes back instantly.
- Per-user cooldown between downloads (10 seconds by default) so one person can't hammer the bot. You can change it or turn it off from the admin panel.
- Optional forced join: make users join your channel(s) before the bot works for them. Leave the channel list empty and there is no forced join.
- Admin panel (`/admin` + password): user list, broadcast message, block/unblock users, per-user download history, today's report, manage forced-join channels, and set the cooldown.

## Requirements

- Python 3.10 or newer
- ffmpeg (needed for music recognition)
- A Telegram bot token from [@BotFather](https://t.me/BotFather)

## Install

```bash
git clone https://github.com/Mamadtahatt/telegram-instagram-downloader-bot.git
cd telegram-instagram-downloader-bot
pip install aiogram yt-dlp instaloader ShazamIo
```

`yt-dlp` handles videos and reels. `instaloader` handles photo posts (yt-dlp only does video). `ShazamIo` is only needed for the music search; if you don't install it, the bot still runs, the music button just won't work.

## Setup

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy the token.
2. Put the token in the `TELEGRAM_BOT_TOKEN` environment variable, or paste it into the `BOT_TOKEN` line at the top of `igdl_bot.py`.
3. Set an admin password. The bot only stores a SHA-256 hash, never the password itself. Generate the hash and paste it into `ADMIN_PASSWORD_HASH`:

```bash
python -c "import hashlib; print(hashlib.sha256('YOUR_PASSWORD'.encode()).hexdigest())"
```

4. Run it:

```bash
python igdl_bot.py
```

That's it. The database (`bot.db`) is created on first run. Only run one instance at a time — two bots polling the same token will fight each other and Telegram will return conflicts.

## Admin panel

Send `/admin` to the bot, enter the password, and you get the panel:

- **Users** — list of everyone who started the bot
- **Broadcast** — send a message to all users (except blocked ones)
- **Block / unblock** — block a user by their numeric Telegram id
- **User files** — see what a user downloaded
- **Today's report** — new users and download count for today
- **Channels** — add, remove and list forced-join channels. After adding a channel the bot tells you whether it's an admin there or not
- **Cooldown** — set the wait between downloads in seconds (`0` turns it off)

Send `/cancel` any time to leave an admin step.

## Private posts and cookies

Public posts work with no login. If Instagram asks for a login (private accounts, or when it temporarily limits anonymous downloads), the bot can't get the media. To fix that, download as a logged-in user:

1. In your desktop browser, log in to instagram.com.
2. Install the "Get cookies.txt LOCALLY" extension and export the cookies for instagram.com.
3. Save the file as `cookies.txt` next to `igdl_bot.py` and restart the bot.

The bot will then download with your account. Note that a private account still has to be one you follow — cookies don't open accounts you don't have access to. Treat `cookies.txt` like a password: don't share it, and if it ever leaks, log out of Instagram everywhere to invalidate it.

## How it works

- Downloads go through `yt-dlp` (videos/reels) and `instaloader` (photo posts). Each download is retried up to 3 times with a few seconds in between, because Instagram sometimes returns an empty response for a minute or two.
- After a successful download the Telegram `file_id` is saved in `bot.db`. A repeat link is re-sent from that id: no download, no re-upload. If the id ever stops working, the cache entry is dropped and the post is downloaded fresh.
- Downloaded files are archived under `downloads/<user_id>/`, so the music button keeps working on videos you got earlier.
- Music search extracts the first 12 seconds of audio with ffmpeg, recognizes it with Shazam, and searches for similar tracks. Picking one downloads it as MP3 from YouTube.

## Limitations

- Telegram doesn't accept files over 50 MB, so very long videos are refused with a message.
- An album holds at most 10 files, so a carousel with more slides is split into several albums.
- Instagram rate-limits anonymous downloads. If you hit "temporary limit" errors often, use `cookies.txt` (above) and don't hammer it.
- Music recognition needs a video with audible music; it won't find anything on silent clips.

## Files

- `igdl_bot.py` — the whole bot, one file
- `bot.db` — SQLite database (users, channels, admins, downloads, settings, caches), created on first run
- `downloads/` — archived downloads, one folder per user

## Credits

Music recognition runs on [ShazamIO](https://github.com/shazamio/ShazamIO) — thanks to its developer, dotX12.

## License

MIT
