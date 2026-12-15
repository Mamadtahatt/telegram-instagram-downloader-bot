#!/usr/bin/env python3
import asyncio
import glob
import hashlib
import json
import lzma
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    InputMediaVideo,
)

# ---------------------------------------------------------------------------
# Settings — provide the bot token one of these two ways:
#   1. The TELEGRAM_BOT_TOKEN environment variable
#   2. Or directly on the line below
# (Get the token from BotFather on Telegram)
# ---------------------------------------------------------------------------
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN") or "REPLACE_WITH_YOUR_BOT_TOKEN"

# Finds Instagram links in a message's text
INSTAGRAM_RE = re.compile(r"https?://(?:www\.)?instagram\.com/\S+")

# Extracts a post id from a link (used by the download cache)
INSTAGRAM_POST_RE = re.compile(
    r"instagram\.com/(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)"
    r"|instagram\.com/stories/[^/]+/(\d+)"
)


def extract_post_id(url):
    """Return a post's shortcode from its Instagram link, or None."""
    m = INSTAGRAM_POST_RE.search(url or "")
    if not m:
        return None
    return m.group(1) or m.group(2)


def is_post_link(url):
    """True for an Instagram post link (/p/). No quality is asked for posts."""
    return "/p/" in (url or "") and "instagram.com" in (url or "")

VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

# Telegram allows bots at most 50 MB per file
MAX_FILE_BYTES = 50 * 1024 * 1024

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# SQLite database next to the script
DB_PATH = os.path.join(BASE_DIR, "bot.db")

# Downloaded files are archived in this folder
ARCHIVE_DIR = os.path.join(BASE_DIR, "downloads")

# Default forced-join channels (changeable from the admin panel)
DEFAULT_CHANNELS = []

# Command that opens the admin panel
ADMIN_COMMAND = "admin"

# SHA-256 hash of the admin panel password; the password itself is never
# stored in this file. To set it, run:
#   python -c "import hashlib; print(hashlib.sha256('YOUR_PASSWORD'.encode()).hexdigest())"
# and paste the resulting hash below.
ADMIN_PASSWORD_HASH = ""

# The bot's own numeric id; filled in main() via getMe
BOT_ID = None

# ---------------------------------------------------------------------------
# Languages
# ---------------------------------------------------------------------------
# (flag, English name, language code) — buttons are shown in this order
LANGUAGES = [
    ("🇮🇷", "Persian", "fa"),
    ("🇸🇦", "Arabic", "ar"),
    ("🇬🇧", "English", "en"),
    ("🇷🇺", "Russian", "ru"),
]

# The welcome message is always in English; we don't know the user's language yet
WELCOME_TEXT = "⚡ {name}, welcome!\n\nPlease select your language to continue:"

# All other messages use the user's chosen language
TEXTS = {
    "fa": {
        "selected": "✅ زبان فارسی انتخاب شد!\n\nحالا لینک پست یا ریل اینستاگرام را بفرست تا دانلودش کنم.",
        "welcome_back": "سلام دوباره! 👋 زبان شما فارسی است.\n\nبرای دانلود، لینک پست یا ریل اینستاگرام را بفرست.",
        "downloading": "⏳ در حال دانلود...",
        "no_link": "لینک اینستاگرامی پیدا نکردم! یک لینک instagram.com بفرست. 🙂",
        "failed": "😕 دانلود نشد: {error}",
        "too_big": "😕 فایل بزرگ‌تر از ۵۰ مگابایت است و تلگرام اجازه ارسالش را نمی‌دهد.",
        "blocked": "⛔ شما توسط ادمین مسدود شده‌اید.",
        "join_prompt": "⚡ برای استفاده از ربات، اول در کانال ما عضو شو، بعد روی «✅ عضو شدم» بزن.",
        "join_prompt_plural": "⚡ برای استفاده از ربات، اول در کانال‌های ما عضو شو، بعد روی «✅ عضو شدم» بزن.",
        "join_button": "📢 عضویت در کانال",
        "joined_button": "✅ عضو شدم",
        "not_joined_yet": "❌ هنوز عضو نشدی!",
        "change_language": "🌐 تغییر زبان",
        "choose_quality": "🎬 کیفیت دانلود را انتخاب کن:",
        "quality_best": "✨ بهترین کیفیت",
        "cancel": "❌ لغو",
        "cancelled": "❌ لغو شد.",
        "cooldown": "⏳ لطفاً {seconds} ثانیه دیگر برگرد و دوباره لینک را بفرست.",
        "failed_blocked": "😕 اینستاگرام فعلاً اجازه دانلود نمی‌دهد (محدودیت موقت). چند دقیقه دیگر دوباره تلاش کن.",
        "music_button": "🎵 جستجو موسیقی",
        "music_searching": "🎵 در حال شناسایی موسیقی...",
        "music_not_found": "😕 موسیقی این ویدیو پیدا نشد.",
        "music_choose": "🎵 این‌ها را پیدا کردم؛ یکی را انتخاب کن:",
        "music_sending": "🎵 در حال دانلود موسیقی...",
        "music_file_gone": "😕 فایل این ویدیو دیگر در دسترس نیست؛ دوباره دانلودش کن.",
        "music_album": "🎵 این پست ویدیو هم دارد؛ برای پیدا کردن موسیقی‌اش دکمه زیر را بزن:",
        "cancel_search": "❌ لغو جستجو",
    },
    "ar": {
        "selected": "✅ تم اختيار اللغة العربية!\n\nالآن أرسل رابط منشور أو ريل إنستغرام وسأقوم بتنزيله لك.",
        "welcome_back": "مرحباً بعودتك! 👋 لغتك هي العربية.\n\nللتنزيل، أرسل رابط منشور أو ريل إنستغرام.",
        "downloading": "⏳ جارٍ التنزيل...",
        "no_link": "لم أجد رابط إنستغرام! أرسل رابط instagram.com. 🙂",
        "failed": "😕 تعذّر التنزيل: {error}",
        "too_big": "😕 الملف أكبر من 50 ميغابايت ولا يسمح تيليغرام بإرساله.",
        "blocked": "⛔ تم حظرك من قبل المسؤول.",
        "join_prompt": "⚡ لاستخدام البوت، انضم إلى قناتنا أولاً، ثم اضغط على «✅ لقد انضممت».",
        "join_prompt_plural": "⚡ لاستخدام البوت، انضم إلى قنواتنا أولاً، ثم اضغط على «✅ لقد انضممت».",
        "join_button": "📢 الانضمام إلى القناة",
        "joined_button": "✅ لقد انضممت",
        "not_joined_yet": "❌ لم تنضم بعد!",
        "change_language": "🌐 تغيير اللغة",
        "choose_quality": "🎬 اختر جودة التنزيل:",
        "quality_best": "✨ أفضل جودة",
        "cancel": "❌ إلغاء",
        "cancelled": "❌ تم الإلغاء.",
        "cooldown": "⏳ يرجى الانتظار {seconds} ثانية ثم إرسال الرابط مجددًا.",
        "failed_blocked": "😕 إنستغرام لا يسمح بالتنزيل حاليًا (قيود مؤقتة). حاول مجددًا بعد بضع دقائق.",
        "music_button": "🎵 البحث عن الموسيقى",
        "music_searching": "🎵 جارٍ التعرّف على الموسيقى...",
        "music_not_found": "😕 لم يتم العثور على موسيقى هذا الفيديو.",
        "music_choose": "🎵 وجدت هذه النتائج؛ اختر واحدة:",
        "music_sending": "🎵 جارٍ تنزيل الموسيقى...",
        "music_file_gone": "😕 ملف هذا الفيديو لم يعد متاحًا؛ نزّله مجددًا.",
        "music_album": "🎵 يحتوي هذا المنشور على فيديو أيضًا؛ اضغط الزر أدناه للعثور على موسيقاه:",
        "cancel_search": "❌ إلغاء البحث",
    },
    "en": {
        "selected": "✅ English selected!\n\nNow send me an Instagram post or reel link and I'll download it for you.",
        "welcome_back": "Welcome back! 👋 Your language is English.\n\nTo download, send me an Instagram post or reel link.",
        "downloading": "⏳ Downloading...",
        "no_link": "I couldn't find an Instagram link! Send an instagram.com link. 🙂",
        "failed": "😕 Download failed: {error}",
        "too_big": "😕 The file is larger than 50 MB and Telegram won't let me send it.",
        "blocked": "⛔ You have been blocked by the admin.",
        "join_prompt": "⚡ To use this bot, please join our channel first, then tap «✅ I've joined».",
        "join_prompt_plural": "⚡ To use this bot, please join our channels first, then tap «✅ I've joined».",
        "join_button": "📢 Join",
        "joined_button": "✅ I've joined",
        "not_joined_yet": "❌ You haven't joined yet!",
        "change_language": "🌐 Change language",
        "choose_quality": "🎬 Choose download quality:",
        "quality_best": "✨ Best quality",
        "cancel": "❌ Cancel",
        "cancelled": "❌ Cancelled.",
        "cooldown": "⏳ Please come back in {seconds} seconds and send the link again.",
        "failed_blocked": "😕 Instagram isn't allowing downloads right now (temporary limit). Try again in a few minutes.",
        "music_button": "🎵 Search music",
        "music_searching": "🎵 Identifying the music...",
        "music_not_found": "😕 Couldn't identify the music in this video.",
        "music_choose": "🎵 I found these; pick one:",
        "music_sending": "🎵 Downloading the music...",
        "music_file_gone": "😕 This video's file is no longer available; download it again.",
        "music_album": "🎵 This post also has a video; tap the button below to find its music:",
        "cancel_search": "❌ Cancel search",
    },
    "ru": {
        "selected": "✅ Выбран русский язык!\n\nТеперь отправьте ссылку на пост или Reels в Instagram, и я скачаю его для вас.",
        "welcome_back": "С возвращением! 👋 Ваш язык — русский.\n\nЧтобы скачать, отправьте ссылку на пост или Reels в Instagram.",
        "downloading": "⏳ Скачивание...",
        "no_link": "Я не нашёл ссылку Instagram! Отправьте ссылку instagram.com. 🙂",
        "failed": "😕 Не удалось скачать: {error}",
        "too_big": "😕 Файл больше 50 МБ, и Telegram не позволяет его отправить.",
        "blocked": "⛔ Администратор заблокировал вас.",
        "join_prompt": "⚡ Чтобы использовать бота, сначала вступите в наш канал, затем нажмите «✅ Я вступил».",
        "join_prompt_plural": "⚡ Чтобы использовать бота, сначала вступите в наши каналы, затем нажмите «✅ Я вступил».",
        "join_button": "📢 Вступить в канал",
        "joined_button": "✅ Я вступил",
        "not_joined_yet": "❌ Вы ещё не вступили!",
        "change_language": "🌐 Сменить язык",
        "choose_quality": "🎬 Выберите качество загрузки:",
        "quality_best": "✨ Наилучшее качество",
        "cancel": "❌ Отмена",
        "cancelled": "❌ Отменено.",
        "cooldown": "⏳ Пожалуйста, вернитесь через {seconds} сек. и отправьте ссылку ещё раз.",
        "failed_blocked": "😕 Instagram сейчас не разрешает скачивание (временное ограничение). Попробуйте через несколько минут.",
        "music_button": "🎵 Найти музыку",
        "music_searching": "🎵 Определяю музыку...",
        "music_not_found": "😕 Не удалось распознать музыку в этом видео.",
        "music_choose": "🎵 Нашёл вот что; выберите:",
        "music_sending": "🎵 Скачиваю музыку...",
        "music_file_gone": "😕 Файл этого видео больше недоступен; скачайте его ещё раз.",
        "music_album": "🎵 В этом посте есть видео; нажмите кнопку ниже, чтобы найти его музыку:",
        "cancel_search": "❌ Отменить поиск",
    },
}


def t(lang, key, **values):
    """Return a message text in the user's language (English if the language is unknown)."""
    text = TEXTS.get(lang, TEXTS["en"])[key]
    return text.format(**values) if values else text


# Users who haven't picked a language or sent /start yet get English guidance
NEED_START_TEXT = "Please send /start first to choose your language. 🙂"

# Admin panel texts (Persian; the admin is the bot owner)
ADMIN_MENU_TEXT = "🛠 پنل ادمین\n\nیک گزینه را انتخاب کن:"
ASK_PASSWORD_TEXT = "🔐 برای ورود به پنل ادمین، رمز عبور را بفرست:"
WRONG_PASSWORD_TEXT = "❌ رمز اشتباه است."
ADMIN_WELCOME_TEXT = "✅ وارد پنل ادمین شدی!"
CANCEL_HINT = "\n\n(برای لغو /cancel را بفرست)"


def today_str():
    return datetime.now().strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# Admin conversation states (FSM)
# Replaces the old WAITING dict; each step is a state:
#   password | broadcast | block | userfiles | add_channel
# ---------------------------------------------------------------------------
class AdminStates(StatesGroup):
    password = State()
    broadcast = State()
    block = State()
    userfiles = State()
    add_channel = State()
    cooldown = State()


# aiogram dispatcher; FSM state lives in memory and is lost when the bot stops
dp = Dispatcher(storage=MemoryStorage())


# ---------------------------------------------------------------------------
# SQLite database
# ---------------------------------------------------------------------------
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create the tables if they don't exist yet."""
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                lang TEXT,
                name TEXT,
                first_seen TEXT
            );
            CREATE TABLE IF NOT EXISTS channels (
                channel TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS blocked (
                user_id TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS admins (
                user_id TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                url TEXT,
                file TEXT,
                date TEXT,
                time TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_downloads_user ON downloads(user_id);
            CREATE INDEX IF NOT EXISTS idx_downloads_date ON downloads(date);
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE IF NOT EXISTS media_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                post_id TEXT,
                file_id TEXT,
                media_type TEXT,
                caption TEXT,
                archive_path TEXT,
                url TEXT,
                date TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_cache_post ON media_cache(post_id);
            CREATE TABLE IF NOT EXISTS music_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                artist TEXT,
                file_id TEXT,
                date TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_music_cache ON music_cache(title, artist);
            """
        )


# --- Users
def load_users():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT user_id, lang, name, first_seen FROM users"
        ).fetchall()
    return {
        r["user_id"]: {
            "lang": r["lang"],
            "name": r["name"] or "",
            "first_seen": r["first_seen"],
        }
        for r in rows
    }


def get_lang(user_id):
    with get_db() as conn:
        row = conn.execute(
            "SELECT lang FROM users WHERE user_id = ?", (str(user_id),)
        ).fetchone()
    return row["lang"] if row else None


def set_lang(user_id, lang):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO users (user_id, lang) VALUES (?, ?)"
            " ON CONFLICT(user_id) DO UPDATE SET lang = excluded.lang",
            (str(user_id), lang),
        )


def ensure_user(user_id, name):
    """Register a user on their first message: name and first-seen date."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT name, first_seen FROM users WHERE user_id = ?",
            (str(user_id),),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO users (user_id, lang, name, first_seen)"
                " VALUES (?, NULL, ?, ?)",
                (str(user_id), name or "", today_str()),
            )
        else:
            if name and not row["name"]:
                conn.execute(
                    "UPDATE users SET name = ? WHERE user_id = ?",
                    (name, str(user_id)),
                )
            if not row["first_seen"]:
                conn.execute(
                    "UPDATE users SET first_seen = ? WHERE user_id = ?",
                    (today_str(), str(user_id)),
                )


# --- Forced-join channels
def load_channels():
    with get_db() as conn:
        rows = conn.execute("SELECT channel FROM channels").fetchall()
    channels = [r["channel"] for r in rows]
    return channels if channels else list(DEFAULT_CHANNELS)


def save_channels(channels):
    with get_db() as conn:
        conn.execute("DELETE FROM channels")
        conn.executemany(
            "INSERT INTO channels VALUES (?)", [(ch,) for ch in channels]
        )


# --- Blocked users
def is_blocked(user_id):
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM blocked WHERE user_id = ?", (str(user_id),)
        ).fetchone()
    return row is not None


def set_blocked(user_id, blocked):
    with get_db() as conn:
        if blocked:
            conn.execute(
                "INSERT OR IGNORE INTO blocked VALUES (?)", (str(user_id),)
            )
        else:
            conn.execute(
                "DELETE FROM blocked WHERE user_id = ?", (str(user_id),)
            )


def load_blocked_ids():
    with get_db() as conn:
        rows = conn.execute("SELECT user_id FROM blocked").fetchall()
    return [r["user_id"] for r in rows]


# --- Admins
def is_admin(user_id):
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM admins WHERE user_id = ?", (str(user_id),)
        ).fetchone()
    return row is not None


def add_admin(user_id):
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO admins VALUES (?)", (str(user_id),)
        )


# --- Download log
def load_downloads():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT user_id, url, file, date, time FROM downloads ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


def record_download(user_id, url, src_path):
    """Keep a copy of the file in the archive folder, log the download,
    and return the archived file's path."""
    user_dir = os.path.join(ARCHIVE_DIR, str(user_id))
    os.makedirs(user_dir, exist_ok=True)
    dst = os.path.join(user_dir, os.path.basename(src_path))
    shutil.copy2(src_path, dst)
    with get_db() as conn:
        conn.execute(
            "INSERT INTO downloads (user_id, url, file, date, time)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                str(user_id),
                url,
                os.path.basename(src_path),
                today_str(),
                datetime.now().strftime("%H:%M"),
            ),
        )
    return dst


def check_password(text):
    digest = hashlib.sha256(text.strip().encode("utf-8")).hexdigest()
    return digest == ADMIN_PASSWORD_HASH


# --- Cache of downloaded files (re-send without downloading or uploading again)
def get_cached_media(post_id):
    """Return all stored files of a post (a list, possibly empty)."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT post_id, file_id, media_type, caption, archive_path, url"
            " FROM media_cache WHERE post_id = ? ORDER BY id",
            (post_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def save_cached_media(post_id, file_id, media_type, caption, archive_path, url):
    """Store a sent file's file_id for a post."""
    with get_db() as conn:
        conn.execute(
            "DELETE FROM media_cache WHERE post_id = ? AND file_id = ?",
            (post_id, file_id),
        )
        conn.execute(
            "INSERT INTO media_cache"
            " (post_id, file_id, media_type, caption, archive_path, url, date)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                post_id,
                file_id,
                media_type,
                caption,
                archive_path,
                url,
                today_str(),
            ),
        )


def clear_cached_media(post_id):
    """Clear one post's cache (e.g. when its file_id stops working)."""
    with get_db() as conn:
        conn.execute("DELETE FROM media_cache WHERE post_id = ?", (post_id,))


# --- Cache of downloaded songs (key: song title + artist)
def get_cached_song(title, artist):
    """Return a stored song's file_id, or None."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT file_id FROM music_cache"
            " WHERE lower(title) = lower(?) AND lower(artist) = lower(?)"
            " ORDER BY id DESC LIMIT 1",
            (title, artist),
        ).fetchone()
    return row["file_id"] if row else None


def save_cached_song(title, artist, file_id):
    """Store a sent song's file_id."""
    with get_db() as conn:
        conn.execute(
            "DELETE FROM music_cache"
            " WHERE lower(title) = lower(?) AND lower(artist) = lower(?)",
            (title, artist),
        )
        conn.execute(
            "INSERT INTO music_cache (title, artist, file_id, date)"
            " VALUES (?, ?, ?, ?)",
            (title, artist, file_id, today_str()),
        )


def clear_cached_song(title, artist):
    """Clear one song's cache (e.g. when its file_id stops working)."""
    with get_db() as conn:
        conn.execute(
            "DELETE FROM music_cache"
            " WHERE lower(title) = lower(?) AND lower(artist) = lower(?)",
            (title, artist),
        )


# --- Settings (key/value; stored in the database so they survive restarts)
def get_setting(key, default=None):
    with get_db() as conn:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?", (key,)
        ).fetchone()
    return row["value"] if row else default


def set_setting(key, value):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )


# Default delay between downloads (seconds); the admin can change it from the panel
COOLDOWN_DEFAULT = 10


def get_cooldown_seconds():
    """Current delay between downloads (seconds); 0 means the delay is off."""
    try:
        return int(get_setting("cooldown_seconds", COOLDOWN_DEFAULT))
    except (TypeError, ValueError):
        return COOLDOWN_DEFAULT


# ---------------------------------------------------------------------------
# Inline keyboards (aiogram)
# ---------------------------------------------------------------------------
def language_keyboard():
    """Language picker buttons; one row per language."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"{flag} {name}", callback_data=f"lang:{code}")]
            for flag, name, code in LANGUAGES
        ]
    )


def join_keyboard(lang):
    """Forced-join buttons in the user's language: channel links + an "I've joined" button."""
    rows = [
        [
            InlineKeyboardButton(
                text=f"{t(lang, 'join_button')} {channel}",
                url=f"https://t.me/{channel.lstrip('@')}",
            )
        ]
        for channel in load_channels()
    ]
    rows.append(
        [InlineKeyboardButton(text=t(lang, "joined_button"), callback_data="check_join")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_keyboard():
    """Admin panel buttons."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👥 کاربران", callback_data="admin:users"),
                InlineKeyboardButton(text="📊 گزارش امروز", callback_data="admin:report"),
            ],
            [
                InlineKeyboardButton(text="📣 پیام همگانی", callback_data="admin:broadcast"),
                InlineKeyboardButton(text="🚫 بلاک کاربر", callback_data="admin:block"),
            ],
            [InlineKeyboardButton(text="📁 فایل‌های کاربر", callback_data="admin:userfiles")],
            [
                InlineKeyboardButton(text="➕ افزودن کانال", callback_data="admin:add_channel"),
                InlineKeyboardButton(text="➖ حذف کانال", callback_data="admin:remove_channel"),
            ],
            [InlineKeyboardButton(text="📋 لیست کانال‌ها", callback_data="admin:list_channels")],
            [
                InlineKeyboardButton(
                    text=f"⏱ تنظیم وقفه ({get_cooldown_seconds()} ثانیه)",
                    callback_data="admin:set_cooldown",
                )
            ],
        ]
    )


def back_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔙 بازگشت به پنل", callback_data="admin:menu")]
        ]
    )


def welcome_back_keyboard(lang):
    """The "change language" button on the welcome message, in the user's own language."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "change_language"), callback_data="change_lang")]
        ]
    )


def quality_keyboard(lang):
    """Quality picker buttons."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "quality_best"), callback_data="q:best")],
            [
                InlineKeyboardButton(text="1080p", callback_data="q:1080"),
                InlineKeyboardButton(text="720p", callback_data="q:720"),
            ],
            [
                InlineKeyboardButton(text="480p", callback_data="q:480"),
                InlineKeyboardButton(text=t(lang, "cancel"), callback_data="q:cancel"),
            ],
        ]
    )


def music_button(lang):
    """The "search music" button under a video."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "music_button"), callback_data="music")]
        ]
    )


# ---------------------------------------------------------------------------
# Talking to Telegram (via aiogram)
# ---------------------------------------------------------------------------
async def send_message(bot, chat_id, text, reply_markup=None):
    """Send a message and return the Message object (for its message_id)."""
    return await bot.send_message(chat_id, text, reply_markup=reply_markup)


async def edit_message(bot, chat_id, message_id, text, reply_markup=None):
    try:
        await bot.edit_message_text(
            text, chat_id=chat_id, message_id=message_id, reply_markup=reply_markup
        )
        return True
    except Exception:
        return False


async def delete_message(bot, chat_id, message_id):
    try:
        await bot.delete_message(chat_id, message_id)
    except Exception:
        pass  # Deleting the message is not critical if it fails


async def send_file(bot, chat_id, path, caption=None, reply_markup=None):
    """Send a file the right way: video, photo, or document (with a caption if given)."""
    ext = os.path.splitext(path)[1].lower()
    file = FSInputFile(path)
    if ext in VIDEO_EXTS:
        return await bot.send_video(chat_id, file, caption=caption, reply_markup=reply_markup)
    if ext in IMAGE_EXTS:
        return await bot.send_photo(chat_id, file, caption=caption, reply_markup=reply_markup)
    return await bot.send_document(chat_id, file, caption=caption, reply_markup=reply_markup)


async def send_audio(bot, chat_id, path, title="", artist=""):
    """Send an audio file with its title and performer."""
    return await bot.send_audio(
        chat_id, FSInputFile(path), title=title or None, performer=artist or None
    )


def extract_file_id(sent, ext):
    """Get a file_id and media type from a sent message (for re-sending)."""
    try:
        if ext in VIDEO_EXTS and sent.video is not None:
            return sent.video.file_id, "video"
        if ext in IMAGE_EXTS and sent.photo:
            return sent.photo[-1].file_id, "photo"
        if sent.document is not None:
            return sent.document.file_id, "document"
    except Exception:
        pass
    return None, None


async def send_cached_file(bot, chat_id, row, caption=None, reply_markup=None):
    """Re-send a stored file by file_id (without uploading again)."""
    file_id = row["file_id"]
    if row["media_type"] == "video":
        return await bot.send_video(chat_id, file_id, caption=caption, reply_markup=reply_markup)
    if row["media_type"] == "photo":
        return await bot.send_photo(chat_id, file_id, caption=caption, reply_markup=reply_markup)
    return await bot.send_document(chat_id, file_id, caption=caption, reply_markup=reply_markup)


async def send_album(bot, chat_id, media_list):
    """Send an InputMedia list as an album (one message).
    A Telegram album holds at most 10 files; longer lists are split
    into several albums of 10. Returns the sent messages (in order)."""
    sent_all = []
    for i in range(0, len(media_list), 10):
        chunk = media_list[i:i + 10]
        sent = await bot.send_media_group(chat_id, chunk)
        sent_all.extend(sent)
    return sent_all


async def send_music_button_message(bot, chat_id, lang, video_archive):
    """After an album that contains a video, send a separate message with
    the music search button (albums can't have buttons themselves).
    The button is linked to the album's first video."""
    sent = await send_message(
        bot, chat_id, t(lang, "music_album"), reply_markup=music_button(lang)
    )
    if sent is not None and video_archive:
        MUSIC_FILES[(chat_id, sent.message_id)] = video_archive
    return sent


async def send_cached_post(bot, chat_id, lang, cached):
    """Re-send a post's stored files by file_id.
    Multiple files go as an album (one message) so the chat doesn't
    get flooded; the caption goes on the first file only.
    Returns False if sending fails, so the post can be downloaded again."""
    try:
        first_video_idx = next(
            (i for i, r in enumerate(cached) if r["media_type"] == "video"),
            None,
        )
        # The music button only works while the archived video file still exists
        video_archive = None
        if first_video_idx is not None:
            video_archive = cached[first_video_idx].get("archive_path")
        has_archive = bool(video_archive and os.path.isfile(video_archive))
        if len(cached) == 1:
            row = cached[0]
            markup = (
                music_button(lang)
                if first_video_idx == 0 and has_archive
                else None
            )
            sent = await send_cached_file(bot, chat_id, row, row["caption"], markup)
            if first_video_idx == 0 and has_archive and sent is not None:
                MUSIC_FILES[(chat_id, sent.message_id)] = video_archive
            return True
        # Multiple files: album (only photos and videos can go in an album)
        if all(r["media_type"] in ("photo", "video") for r in cached):
            media_list = []
            for i, row in enumerate(cached):
                caption = row["caption"] if i == 0 else None
                if row["media_type"] == "video":
                    media_list.append(InputMediaVideo(media=row["file_id"], caption=caption))
                else:
                    media_list.append(InputMediaPhoto(media=row["file_id"], caption=caption))
            await send_album(bot, chat_id, media_list)
            if first_video_idx is not None and has_archive:
                await send_music_button_message(bot, chat_id, lang, video_archive)
            return True
        # If another type (document, ...) is present, send files one by one as before
        for i, row in enumerate(cached):
            caption = row["caption"] if i == 0 else None
            markup = (
                music_button(lang)
                if i == first_video_idx and has_archive
                else None
            )
            sent = await send_cached_file(bot, chat_id, row, caption, markup)
            if i == first_video_idx and has_archive and sent is not None:
                MUSIC_FILES[(chat_id, sent.message_id)] = video_archive
        return True
    except Exception as exc:
        print("Failed to send from cache:", exc)
        return False


async def send_welcome(bot, chat_id, name):
    """English welcome message + language buttons."""
    text = WELCOME_TEXT.format(name=name or "friend")
    await send_message(bot, chat_id, text, reply_markup=language_keyboard())


# ---------------------------------------------------------------------------
# Forced join
# ---------------------------------------------------------------------------
def join_prompt_text(lang):
    """Forced-join text in the user's chosen language."""
    channels = load_channels()
    key = "join_prompt_plural" if len(channels) > 1 else "join_prompt"
    return t(lang, key)


async def is_channel_member(bot, user_id, channel):
    """Check whether a user is a member of a channel.
    If the check fails (e.g. the bot is not a channel admin), log a
    warning and assume the user is a member so the bot doesn't lock up."""
    try:
        member = await bot.get_chat_member(channel, user_id)
    except Exception as exc:
        print(f"FORCE JOIN CHECK FAILED for {channel}: {exc}")
        return True
    return member.status in ("member", "administrator", "creator", "restricted")


async def check_bot_admin(bot, channel):
    """After adding a channel, check the bot's own status in that channel.
    'admin' means the bot is an admin; 'not_admin' means it is a member
    but not an admin; 'not_found' means the channel wasn't found or the
    bot was never added to it; 'unknown' means the check failed
    because of a network error."""
    global BOT_ID
    if not BOT_ID:
        try:
            me = await bot.get_me()
            BOT_ID = me.id
        except Exception as exc:
            print("getMe failed:", exc)
    if not BOT_ID:
        return "unknown"
    try:
        member = await bot.get_chat_member(channel, BOT_ID)
    except Exception as exc:
        print(f"BOT ADMIN CHECK FAILED for {channel}: {exc}")
        text = str(exc).lower()
        if "chat not found" in text:
            return "not_found"
        return "not_admin"
    if member.status in ("administrator", "creator"):
        return "admin"
    return "not_admin"


MEMBERSHIP_CACHE = {}
MEMBERSHIP_CACHE_TTL = 120  # seconds


async def has_joined_all(bot, user_id, force=False):
    """اگر هیچ کانالی در جوین اجباری نباشد، جوین اجباری هم نیست.

    کانال‌ها موازی بررسی می‌شوند و نتیجه دو دقیقه کش می‌شود. با
    force=True کش نادیده گرفته می‌شود (برای دکمه «عضو شدم»)."""
    channels = load_channels()
    if not channels:
        return True
    key = (user_id, tuple(channels))
    now = time.monotonic()
    cached = MEMBERSHIP_CACHE.get(key)
    if not force and cached is not None and cached[0] > now:
        return cached[1]
    results = await asyncio.gather(
        *(is_channel_member(bot, user_id, ch) for ch in channels)
    )
    joined = all(results)
    MEMBERSHIP_CACHE[key] = (now + MEMBERSHIP_CACHE_TTL, joined)
    return joined


async def send_join_prompt(bot, chat_id, lang):
    await send_message(
        bot, chat_id, join_prompt_text(lang), reply_markup=join_keyboard(lang)
    )


# ---------------------------------------------------------------------------
# Downloading from Instagram
# ---------------------------------------------------------------------------
def find_ytdlp():
    """Find the yt-dlp executable: prefer a copy installed in the home
    directory, then fall back to PATH."""
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(home, "workspace", "bin", "yt-dlp"),
        os.path.join(home, ".local", "bin", "yt-dlp"),
    ]
    for path in candidates:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return shutil.which("yt-dlp") or "yt-dlp"


YTDLP = find_ytdlp()


def find_instaloader():
    """Find the instaloader executable (for downloading photo posts;
    yt-dlp only handles video and rejects photo posts).
    Falls back to the instaloader on PATH."""
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(home, "workspace", "bin", "instaloader"),
        os.path.join(home, ".local", "bin", "instaloader"),
    ]
    for path in candidates:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return shutil.which("instaloader") or "instaloader"


INSTALOADER = find_instaloader()

# If a cookies.txt file sits next to the script, downloads use the
# logged-in Instagram account (for when Instagram limits anonymous
# downloads). Export the cookies from your browser and put them here.
COOKIES_FILE = os.path.join(BASE_DIR, "cookies.txt")

# Retry downloads a few times (Instagram sometimes returns an empty response)
DOWNLOAD_ATTEMPTS = 3
DOWNLOAD_RETRY_DELAY = 5

# Fast mode: Telegram can fetch a direct URL up to 20 MB.
FAST_DIRECT_MAX_BYTES = 20 * 1024 * 1024
BACKGROUND_TASKS = set()


def spawn_background(coro):
    """Run a background task and keep a reference to it so it is not
    garbage-collected halfway through."""
    task = asyncio.create_task(coro)
    BACKGROUND_TASKS.add(task)
    task.add_done_callback(BACKGROUND_TASKS.discard)
    return task

async def prefetch_instagram(url):
    """اطلاعات ریل را پیشاپیش می‌گیرد تا هنگام انتخاب کیفیت آماده باشد.

    خروجی yt-dlp هم به‌صورت فایل نگه داشته می‌شود؛ اگر ارسال مستقیم
    ممکن نبود، دانلود با --load-info-json از همان اطلاعات استفاده
    می‌کند و مرحله استخراج از اینستاگرام دوباره انجام نمی‌شود.
    اگر پیش‌بارگذاری نشد None برمی‌گرداند و مسیر عادی ادامه پیدا می‌کند."""
    started = time.monotonic()
    folder = tempfile.mkdtemp(prefix="igdl_prefetch_")
    info_path = os.path.join(folder, "prefetch.info.json")
    command = [
        YTDLP,
        "--no-playlist",
        "--no-warnings",
        "--dump-single-json",
        "-f",
        "best",
    ]
    if os.path.isfile(COOKIES_FILE):
        command += ["--cookies", COOKIES_FILE]
    command.append(url)
    try:
        result = await asyncio.to_thread(
            subprocess.run, command, capture_output=True, text=True, timeout=90
        )
        if result.returncode != 0 or not result.stdout.strip():
            raise RuntimeError("prefetch failed")
        info = json.loads(result.stdout)
        with open(info_path, "w", encoding="utf-8") as fh:
            fh.write(result.stdout)
        print(
            "FAST prefetch ready in "
            f"{time.monotonic() - started:.1f}s: {extract_post_id(url) or url}"
        )
        return {"info": info, "info_path": info_path, "folder": folder}
    except Exception as exc:
        print("FAST prefetch failed; using the normal path:", exc)
        shutil.rmtree(folder, ignore_errors=True)
        return None

def cleanup_prefetch(prefetch):
    if prefetch and prefetch.get("folder"):
        shutil.rmtree(prefetch["folder"], ignore_errors=True)

def discard_prefetch_task(task):
    """Discard a prefetch that is no longer needed and clean its folder."""
    if task is None:
        return
    if task.done():
        if not task.cancelled() and task.exception() is None:
            cleanup_prefetch(task.result())
        return
    task.cancel()

    def _cleanup(done_task):
        if not done_task.cancelled() and done_task.exception() is None:
            cleanup_prefetch(done_task.result())

    task.add_done_callback(_cleanup)


async def download_photo_post(url, folder):
    """Download an Instagram photo post with instaloader.
    yt-dlp rejects posts without video ("There is no video in this post")
    because it never lists photos as formats; instaloader downloads the
    photo (and photo carousels) in full. The caption is stored in the
    {shortcode}.json.xz file next to the photo."""
    post_id = extract_post_id(url) or ""
    command = [
        INSTALOADER,
        "--no-profile-pic", "--no-captions", "--no-video-thumbnails",
        "--dirname-pattern", folder,
        "--filename-pattern", "{shortcode}",
        "--", "-" + post_id,
    ]
    result = await asyncio.to_thread(
        subprocess.run, command, capture_output=True, text=True, timeout=600
    )
    if result.returncode != 0:
        last = (result.stderr or result.stdout).strip().splitlines()
        raise RuntimeError(last[-1][:300] if last else "instaloader ناموفق بود")
    files = [
        os.path.join(folder, name)
        for name in sorted(os.listdir(folder))
        if os.path.isfile(os.path.join(folder, name))
        and os.path.splitext(name)[1].lower() in IMAGE_EXTS | VIDEO_EXTS
    ]
    if not files:
        raise RuntimeError("instaloader did not download any file")
    return files


async def download_instagram(url, folder, quality="best", info_path=None):
    """Download a link with yt-dlp at the requested quality.

    If prefetched metadata is available, the first attempt loads it
    with --load-info-json and skips a second Instagram extraction.
    Downloads use four concurrent fragments. Failures are retried a
    few times with a delay. Photo posts fall back to instaloader
    because yt-dlp only handles video.
    """
    template = os.path.join(folder, "%(id)s.%(ext)s")

    def build_command(use_prefetch):
        if use_prefetch:
            return [
                YTDLP,
                "--load-info-json",
                info_path,
                "--write-info-json",
                "--concurrent-fragments",
                "4",
                "-f",
                quality,
                "-o",
                template,
            ]
        command = [
            YTDLP,
            "--no-playlist",
            "--write-info-json",
            "--concurrent-fragments",
            "4",
            "-f",
            quality,
            "-o",
            template,
        ]
        if os.path.isfile(COOKIES_FILE):
            command += ["--cookies", COOKIES_FILE]
        command.append(url)
        return command

    use_prefetch = bool(info_path and os.path.isfile(info_path))
    last_error = None
    attempts = DOWNLOAD_ATTEMPTS + (1 if use_prefetch else 0)
    for attempt in range(1, attempts + 1):
        result = await asyncio.to_thread(
            subprocess.run,
            build_command(use_prefetch),
            capture_output=True,
            text=True,
            timeout=600,
        )
        if result.returncode == 0:
            break
        last_line = (result.stderr or result.stdout).strip().splitlines()
        last_error = last_line[-1][:300] if last_line else "download failed"
        if use_prefetch:
            # The direct CDN links in prefetched metadata can expire.
            # Extract the post again immediately instead of retrying
            # the same stale metadata.
            print("FAST prefetched info did not work; extracting again")
            use_prefetch = False
            continue
        # Photo post: yt-dlp has no photos; download it with instaloader
        # directly ("no video in this post" comes from single photos,
        # "no video formats found" from photo carousels).
        if (
            "no video in this post" in last_error.lower()
            or "no video formats found" in last_error.lower()
        ):
            print("Photo post; downloading with instaloader")
            return await download_photo_post(url, folder)
        print(f"Download failed (attempt {attempt} of {attempts}): {last_error}")
        if attempt < attempts:
            await asyncio.sleep(DOWNLOAD_RETRY_DELAY)
    else:
        # If it was a post and yt-dlp produced no file (e.g. a photo
        # carousel), try instaloader as a last resort.
        if is_post_link(url):
            try:
                return await download_photo_post(url, folder)
            except Exception as exc:
                print("Downloading the post with instaloader failed too:", exc)
        raise RuntimeError(last_error or "download failed")
    files = [
        os.path.join(folder, name)
        for name in sorted(os.listdir(folder))
        if os.path.isfile(os.path.join(folder, name))
        and not name.endswith((".info.json", ".json"))
    ]
    if not files:
        if is_post_link(url):
            try:
                return await download_photo_post(url, folder)
            except Exception as exc:
                print("Downloading the post with instaloader failed too:", exc)
        raise RuntimeError("yt-dlp finished but produced no file")
    return files


# Telegram allows at most 1024 characters in a caption
MAX_CAPTION_LEN = 1000


def get_media_caption(folder, media_path):
    """Read a post's caption from the info.json file next to the media file.
    For photo posts (downloaded with instaloader) the caption comes
    from the {shortcode}.json.xz metadata file. Returns None if there
    is no caption."""
    stem = os.path.splitext(os.path.basename(media_path))[0]
    info_path = os.path.join(folder, stem + ".info.json")
    caption = ""
    try:
        with open(info_path, "r", encoding="utf-8") as fh:
            info = json.load(fh)
        caption = (info.get("description") or info.get("title") or "").strip()
    except (OSError, ValueError):
        caption = ""
    if not caption:
        # instaloader metadata (photo post)
        for meta_path in sorted(glob.glob(os.path.join(folder, "*.json.xz"))):
            try:
                with lzma.open(meta_path, "rt", encoding="utf-8") as fh:
                    meta = json.load(fh)
                node = meta.get("node") or {}
                edges = (node.get("edge_media_to_caption") or {}).get("edges") or []
                if edges:
                    caption = (edges[0].get("node", {}).get("text") or "").strip()
                    if caption:
                        break
            except (OSError, ValueError, lzma.LZMAError):
                continue
    if not caption:
        return None
    if len(caption) > MAX_CAPTION_LEN:
        caption = caption[: MAX_CAPTION_LEN - 1].rstrip() + "…"
    return caption


def caption_from_info(info):
    caption = ((info or {}).get("description") or (info or {}).get("title") or "").strip()
    if not caption:
        return None
    if len(caption) > MAX_CAPTION_LEN:
        caption = caption[: MAX_CAPTION_LEN - 1].rstrip() + "…"
    return caption


def direct_media_from_prefetch(prefetch, choice):
    """لینک مستقیم CDN را برای ارسال بدون دانلود/آپلود پیدا می‌کند.

    فقط وقتی کیفیت انتخابی دقیقاً با یک فایل آماده صدا+تصویر جور است:
    «بهترین» از خروجی خود yt-dlp و 720p فقط وقتی ارتفاع فایل معلوم و
    حداکثر ۷۲۰ باشد. برای 1080p و 480p مسیر دانلود عادی استفاده می‌شود
    تا کیفیت درخواستی کاربر عوض نشود."""
    if not prefetch or choice not in ("best", "720"):
        return None
    info = prefetch.get("info") or {}
    candidate = None
    if choice == "best" and info.get("url"):
        candidate = info
    else:
        candidates = []
        for fmt in info.get("formats") or []:
            if not fmt.get("url"):
                continue
            if (fmt.get("ext") or "").lower() not in ("mp4", "mov", "webm"):
                continue
            if fmt.get("vcodec") == "none" or fmt.get("acodec") == "none":
                continue
            height = fmt.get("height")
            if choice == "720" and (not height or height > 720):
                continue
            candidates.append(fmt)
        if candidates:
            candidate = max(
                candidates,
                key=lambda f: (
                    f.get("height") or 0,
                    f.get("tbr") or 0,
                    f.get("filesize") or f.get("filesize_approx") or 0,
                ),
            )
    if not candidate or not candidate.get("url"):
        return None
    size = candidate.get("filesize") or candidate.get("filesize_approx")
    if not size and candidate.get("tbr") and info.get("duration"):
        size = candidate["tbr"] * 1000 / 8 * info["duration"]
    if size and size > FAST_DIRECT_MAX_BYTES:
        return None
    return {
        "url": candidate["url"],
        "caption": caption_from_info(info),
        "size": size,
    }


async def archive_downloads_background(user_id, url, jobs, folder, chat_id, post_id):
    """Archive downloads and record them after the user has the file."""
    try:
        for job in jobs:
            archived = await asyncio.to_thread(
                record_download, user_id, url, job["path"]
            )
            if post_id and job.get("file_id"):
                save_cached_media(
                    post_id,
                    job["file_id"],
                    job["media_type"],
                    job.get("caption"),
                    archived,
                    url,
                )
            if job.get("is_video") and job.get("sent_id"):
                MUSIC_FILES[(chat_id, job["sent_id"])] = archived
    except Exception as exc:
        print("FAST background archiving failed:", exc)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


async def archive_direct_background(
    chat_id, user_id, url, quality, prefetch, sent_id, post_id, caption, file_id
):
    """After a direct send, download a local copy in the background for
    the archive and music search. The user does not wait for this."""
    folder = tempfile.mkdtemp(prefix="igdl_archive_")
    try:
        files = await download_instagram(
            url,
            folder,
            quality,
            info_path=(prefetch or {}).get("info_path"),
        )
        video = next(
            (
                path
                for path in files
                if os.path.splitext(path)[1].lower() in VIDEO_EXTS
            ),
            files[0] if files else None,
        )
        if not video:
            return
        archived = await asyncio.to_thread(record_download, user_id, url, video)
        if post_id and file_id:
            save_cached_media(post_id, file_id, "video", caption, archived, url)
        if sent_id:
            MUSIC_FILES[(chat_id, sent_id)] = archived
    except Exception as exc:
        print("FAST direct-send archiving failed:", exc)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        cleanup_prefetch(prefetch)


async def try_direct_send(
    bot, chat_id, user_id, url, lang, choice, quality, prefetch, status_id=None
):
    """اگر شد، فایل را با لینک مستقیم CDN می‌فرستد.

    در این مسیر فایل روی سرور ربات دانلود و دوباره آپلود نمی‌شود؛
    تلگرام خودش آن را از CDN اینستاگرام می‌گیرد. اگر تلگرام لینک را
    قبول نکرد False برمی‌گرداند تا مسیر دانلود عادی اجرا شود."""
    direct = direct_media_from_prefetch(prefetch, choice)
    if not direct:
        return False
    started = time.monotonic()
    try:
        sent = await bot.send_video(
            chat_id,
            direct["url"],
            caption=direct["caption"],
            reply_markup=music_button(lang),
        )
    except Exception as exc:
        print("FAST direct send failed; using normal download:", exc)
        return False
    LAST_DOWNLOAD[user_id] = time.time()
    post_id = extract_post_id(url)
    file_id = sent.video.file_id if sent is not None and sent.video else None
    if post_id and file_id:
        save_cached_media(
            post_id, file_id, "video", direct["caption"], None, url
        )
    spawn_background(
        archive_direct_background(
            chat_id,
            user_id,
            url,
            quality,
            prefetch,
            sent.message_id if sent is not None else None,
            post_id,
            direct["caption"],
            file_id,
        )
    )
    if status_id:
        await delete_message(bot, chat_id, status_id)
    print(
        "FAST direct send finished in "
        f"{time.monotonic() - started:.1f}s: {post_id or url}"
    )
    return True


async def download_and_send(
    bot, chat_id, user_id, url, lang, quality="best", status_id=None, prefetch=None
):
    """Download a link at the requested quality and send its file.

    If a status_id is given, that "downloading..." message is reused
    instead of sending a new one. If the post was already downloaded,
    it is re-sent by Telegram file_id instead of downloading again.
    Archiving happens in the background after sending.
    """
    if status_id is None:
        status = await send_message(bot, chat_id, t(lang, "downloading"))
        status_id = status.message_id if status else None
    # Cache: re-send a repeated post without downloading
    post_id = extract_post_id(url)
    if post_id:
        cached = get_cached_media(post_id)
        if cached:
            if await send_cached_post(bot, chat_id, lang, cached):
                await delete_message(bot, chat_id, status_id)
                cleanup_prefetch(prefetch)
                return
            clear_cached_media(post_id)
    folder = tempfile.mkdtemp(prefix="igdl_")
    archive_jobs = []
    archive_in_background = False
    started = time.monotonic()
    try:
        files = await download_instagram(
            url,
            folder,
            quality,
            info_path=(prefetch or {}).get("info_path"),
        )
        print(
            "FAST download ready in "
            f"{time.monotonic() - started:.1f}s: {post_id or url}"
        )
        ok_files = []
        for path in files:
            if os.path.getsize(path) > MAX_FILE_BYTES:
                await send_message(bot, chat_id, t(lang, "too_big"))
                continue
            ok_files.append(path)
        if not ok_files:
            await delete_message(bot, chat_id, status_id)
            return
        caption = get_media_caption(folder, ok_files[0])
        albumable = len(ok_files) > 1 and all(
            os.path.splitext(p)[1].lower() in VIDEO_EXTS | IMAGE_EXTS
            for p in ok_files
        )
        if not albumable:
            # Single file, or files that cannot go in an album: send one by one
            for path in ok_files:
                ext = os.path.splitext(path)[1].lower()
                is_video = ext in VIDEO_EXTS
                file_caption = get_media_caption(folder, path)
                sent = await send_file(
                    bot, chat_id, path, caption=file_caption,
                    reply_markup=music_button(lang) if is_video else None,
                )
                # After each successful file, this user's cooldown restarts
                LAST_DOWNLOAD[user_id] = time.time()
                file_id, media_type = (None, None)
                if sent is not None:
                    file_id, media_type = extract_file_id(sent, ext)
                # Save the file_id immediately so a repeated link is
                # instant; the archive path is added in the background.
                if post_id and file_id:
                    save_cached_media(
                        post_id, file_id, media_type, file_caption, None, url
                    )
                if is_video and sent is not None:
                    # Until archiving finishes, music search uses the
                    # temporary file.
                    MUSIC_FILES[(chat_id, sent.message_id)] = path
                archive_jobs.append(
                    {
                        "path": path,
                        "sent_id": sent.message_id if sent is not None else None,
                        "file_id": file_id,
                        "media_type": media_type,
                        "caption": file_caption,
                        "is_video": is_video,
                    }
                )
        else:
            # Multiple slides: album (one message); caption only on the first file
            media_list = []
            for i, path in enumerate(ok_files):
                ext = os.path.splitext(path)[1].lower()
                media = FSInputFile(path)
                item_caption = caption if i == 0 else None
                if ext in VIDEO_EXTS:
                    media_list.append(InputMediaVideo(media=media, caption=item_caption))
                else:
                    media_list.append(InputMediaPhoto(media=media, caption=item_caption))
            sent_messages = await send_album(bot, chat_id, media_list)
            first_video_job = None
            for i, path in enumerate(ok_files):
                # After each successful file, this user's cooldown restarts
                LAST_DOWNLOAD[user_id] = time.time()
                ext = os.path.splitext(path)[1].lower()
                is_video = ext in VIDEO_EXTS
                sent = sent_messages[i] if i < len(sent_messages) else None
                file_id, media_type = (None, None)
                if sent is not None:
                    file_id, media_type = extract_file_id(sent, ext)
                item_caption = caption if i == 0 else None
                if post_id and file_id:
                    save_cached_media(
                        post_id, file_id, media_type, item_caption, None, url
                    )
                job = {
                    "path": path,
                    "sent_id": sent.message_id if sent is not None else None,
                    "file_id": file_id,
                    "media_type": media_type,
                    "caption": item_caption,
                    "is_video": is_video,
                }
                archive_jobs.append(job)
                if first_video_job is None and is_video:
                    first_video_job = job
            if first_video_job:
                music_sent = await send_music_button_message(
                    bot, chat_id, lang, first_video_job["path"]
                )
                if music_sent is not None:
                    first_video_job["sent_id"] = music_sent.message_id
        if archive_jobs:
            archive_in_background = True
            spawn_background(
                archive_downloads_background(
                    user_id, url, archive_jobs, folder, chat_id, post_id
                )
            )
        await delete_message(bot, chat_id, status_id)
    except Exception as exc:
        if archive_jobs and not archive_in_background:
            archive_in_background = True
            spawn_background(
                archive_downloads_background(
                    user_id, url, archive_jobs, folder, chat_id, post_id
                )
            )
        await delete_message(bot, chat_id, status_id)
        error = str(exc)
        # If Instagram blocked the anonymous download, send a plain message
        if (
            "empty media response" in error
            or "cookies" in error.lower()
            or "log in" in error.lower()
            or "login" in error.lower()
        ):
            await send_message(bot, chat_id, t(lang, "failed_blocked"))
        else:
            await send_message(bot, chat_id, t(lang, "failed", error=exc))
    finally:
        cleanup_prefetch(prefetch)
        if not archive_in_background:
            shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------------------
# Delay between downloads (per user)
# ---------------------------------------------------------------------------
COOLDOWN_SECONDS = 10  # Kept for compatibility; get_cooldown_seconds() gives the real value
# user_id -> time of the last successfully sent file (seconds)
LAST_DOWNLOAD = {}


def cooldown_remaining(user_id):
    """Seconds left until the cooldown ends; 0 means it ended or is off."""
    secs = get_cooldown_seconds()
    if secs <= 0:
        return 0
    last = LAST_DOWNLOAD.get(user_id)
    if last is None:
        return 0
    left = secs - (time.time() - last)
    return math.ceil(left) if left > 0 else 0


# ---------------------------------------------------------------------------
# Quality selection
# ---------------------------------------------------------------------------
# yt-dlp format for each quality; falls back to the best available if missing
QUALITY_FORMATS = {
    "best": "best",
    "1080": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
    "720": "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
    "480": "bestvideo[height<=480]+bestaudio/best[height<=480]/best",
}

# Links the user sent that are waiting for a quality choice:
# keyed by (user_id, message_id) so each quality message belongs to its own request
QUALITY_PENDING = {}


# ---------------------------------------------------------------------------
# Music search for videos with Shazam
# ---------------------------------------------------------------------------
# (chat_id, message_id of the video) -> path of the archived video file
MUSIC_FILES = {}
# (chat_id, message_id of the results message) -> [(title, artist)] list
MUSIC_RESULTS = {}


def _shazam_proxy():
    """Proxy from the environment (ShazamIo doesn't read proxy variables by itself).
    Never print it; it contains a credential."""
    return (
        os.environ.get("https_proxy")
        or os.environ.get("HTTPS_PROXY")
        or os.environ.get("http_proxy")
        or os.environ.get("HTTP_PROXY")
    )


async def recognize_track(video_path):
    """Extract a video's audio and identify it with Shazam.
    Returns (title, artist) or None."""
    tmpdir = tempfile.mkdtemp(prefix="shazam_")
    audio = os.path.join(tmpdir, "audio.mp3")
    try:
        await asyncio.to_thread(
            subprocess.run,
            ["ffmpeg", "-y", "-v", "error", "-i", video_path,
             "-t", "12", "-vn", "-ac", "1", "-ar", "16000", "-f", "mp3", audio],
            capture_output=True, timeout=120,
        )
        if not os.path.isfile(audio) or os.path.getsize(audio) == 0:
            return None
        from shazamio import Shazam

        shazam = Shazam()
        try:
            out = await shazam.recognize(audio, proxy=_shazam_proxy())
        finally:
            try:
                await shazam.close()
            except Exception:
                pass
        track = (out or {}).get("track") or {}
        title = track.get("title")
        artist = track.get("subtitle") or ""
        if not title:
            return None
        return (title, artist)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


async def search_similar(title, artist):
    """Get similar tracks from Shazam; a list of (title, artist)."""
    query = f"{title} {artist}".strip()
    from shazamio import Shazam

    shazam = Shazam()
    try:
        out = await shazam.search_tracks_via_itunes(
            query, limit=5, proxy=_shazam_proxy()
        )
    finally:
        try:
            await shazam.close()
        except Exception:
            pass
    results = []
    for item in out or []:
        t0 = item.get("title")
        a0 = item.get("subtitle") or ""
        if t0 and (t0, a0) not in results:
            results.append((t0, a0))
    return results[:5]


async def download_song(title, artist, folder):
    """Download a song from YouTube with yt-dlp (an mp3 file) and return its path."""
    query = f"ytsearch1:{title} {artist}".strip()
    template = os.path.join(folder, "%(title)s.%(ext)s")
    command = [YTDLP, "--no-playlist", "-x", "--audio-format", "mp3",
               "--audio-quality", "0", "-o", template, query]
    result = await asyncio.to_thread(
        subprocess.run, command, capture_output=True, text=True, timeout=600
    )
    if result.returncode != 0:
        last_line = (result.stderr or result.stdout).strip().splitlines()
        raise RuntimeError(last_line[-1][:300] if last_line else "دانلود موسیقی ناموفق بود")
    files = [
        os.path.join(folder, name)
        for name in sorted(os.listdir(folder))
        if os.path.isfile(os.path.join(folder, name))
    ]
    if not files:
        raise RuntimeError("No song was downloaded")
    return files[0]


# ---------------------------------------------------------------------------
# Admin panel
# ---------------------------------------------------------------------------
async def show_admin_menu(bot, chat_id):
    await send_message(bot, chat_id, ADMIN_MENU_TEXT, reply_markup=admin_keyboard())


def users_list_text():
    users = load_users()
    blocked = {str(x) for x in load_blocked_ids()}
    lines = [f"👥 کاربران ({len(users)} نفر):", ""]
    shown = 0
    for uid, rec in users.items():
        if shown >= 30:
            lines.append(f"... و {len(users) - 30} نفر دیگر")
            break
        mark = " 🚫" if uid in blocked else ""
        name = rec.get("name") or "—"
        lang = rec.get("lang") or "؟"
        first = rec.get("first_seen") or "؟"
        lines.append(f"• {name} | {lang} | `{uid}` | {first}{mark}")
        shown += 1
    if not users:
        lines.append("هنوز کاربری نیست.")
    return "\n".join(lines)


def channels_list_text():
    """Text of the forced-join channel list."""
    channels = load_channels()
    if not channels:
        return "📋 هیچ کانالی در جوین اجباری نیست."
    lines = [f"📋 کانال‌های جوین اجباری ({len(channels)} کانال):", ""]
    for i, ch in enumerate(channels, 1):
        lines.append(f"{i}. {ch}")
    return "\n".join(lines)


def report_text():
    today = today_str()
    users = load_users()
    new_today = [
        rec for rec in users.values() if rec.get("first_seen") == today
    ]
    downloads_today = [r for r in load_downloads() if r.get("date") == today]
    lines = [
        f"📊 گزارش امروز ({today}):",
        "",
        f"🆕 کاربران جدید: {len(new_today)} نفر",
    ]
    for rec in new_today[:20]:
        lines.append(f"• {rec.get('name') or '—'}")
    lines.append("")
    lines.append(f"⬇️ تعداد دانلودها: {len(downloads_today)}")
    return "\n".join(lines)


async def do_broadcast(bot, admin_id, text):
    """Send a broadcast message to all users (except the admin and blocked users)."""
    users = load_users()
    sent, failed = 0, 0
    for uid in users:
        if str(uid) == str(admin_id) or is_blocked(uid):
            continue
        try:
            await send_message(bot, int(uid), text)
            sent += 1
        except Exception:
            failed += 1
    return sent, failed


async def handle_admin_input(bot, chat_id, user_id, action, text, state):
    """Handle the admin's text input in one of the panel steps.
    If the input is invalid, the state stays so they can send it again."""
    if action == "broadcast":
        await state.clear()
        sent, failed = await do_broadcast(bot, user_id, text)
        await send_message(
            bot,
            chat_id,
            f"📣 پیام همگانی ارسال شد.\n✅ موفق: {sent} نفر\n❌ ناموفق: {failed} نفر",
            reply_markup=admin_keyboard(),
        )
        return

    if action == "block":
        try:
            target = int(text.strip())
        except ValueError:
            await send_message(
                bot, chat_id, "آیدی باید عدد باشد. دوباره بفرست:" + CANCEL_HINT
            )
            return
        await state.clear()
        if is_blocked(target):
            set_blocked(target, False)
            result = f"✅ کاربر `{target}` آنبلاک شد."
        else:
            set_blocked(target, True)
            result = f"🚫 کاربر `{target}` بلاک شد."
        await send_message(bot, chat_id, result, reply_markup=admin_keyboard())
        return

    if action == "userfiles":
        try:
            target = int(text.strip())
        except ValueError:
            await send_message(
                bot, chat_id, "آیدی باید عدد باشد. دوباره بفرست:" + CANCEL_HINT
            )
            return
        await state.clear()
        records = [r for r in load_downloads() if str(r.get("user_id")) == str(target)]
        if not records:
            await send_message(
                bot,
                chat_id,
                f"📁 کاربر `{target}` هنوز چیزی دانلود نکرده.",
                reply_markup=admin_keyboard(),
            )
            return
        lines = [f"📁 دانلودهای کاربر `{target}` ({len(records)} مورد):", ""]
        for rec in records[-10:]:
            lines.append(f"• {rec.get('file')} | {rec.get('date')} {rec.get('time')}")
            lines.append(f"  {rec.get('url')}")
        await send_message(bot, chat_id, "\n".join(lines))
        # Also send the last 5 files
        sent_files = 0
        for rec in records[-5:]:
            path = os.path.join(ARCHIVE_DIR, str(target), rec.get("file", ""))
            if os.path.isfile(path):
                try:
                    await send_file(bot, chat_id, path)
                    sent_files += 1
                except Exception:
                    pass
        await send_message(
            bot,
            chat_id,
            f"📎 {sent_files} فایل آخر ارسال شد.",
            reply_markup=admin_keyboard(),
        )
        return

    if action == "cooldown":
        try:
            seconds = int(text.strip())
            if seconds < 0:
                raise ValueError
        except ValueError:
            await send_message(
                bot,
                chat_id,
                "وقفه باید یک عدد به ثانیه باشد (0 یعنی خاموش). دوباره بفرست:"
                + CANCEL_HINT,
            )
            return
        await state.clear()
        set_setting("cooldown_seconds", seconds)
        if seconds == 0:
            result = "✅ وقفه دانلود خاموش شد."
        else:
            result = f"✅ وقفه دانلود {seconds} ثانیه شد."
        await send_message(bot, chat_id, result, reply_markup=admin_keyboard())
        return

    if action == "add_channel":
        channel = text.strip()
        if not channel.startswith("@") or len(channel) < 2:
            await send_message(
                bot,
                chat_id,
                "یوزرنیم کانال باید با @ شروع شود. مثال: @your_channel" + CANCEL_HINT,
            )
            return
        await state.clear()
        channels = load_channels()
        if channel in channels:
            await send_message(
                bot,
                chat_id,
                f"ℹ️ کانال {channel} از قبل در جوین اجباری بود.",
                reply_markup=admin_keyboard(),
            )
            return
        channels.append(channel)
        save_channels(channels)
        await send_message(
            bot,
            chat_id,
            f"✅ کانال {channel} به جوین اجباری اضافه شد.",
            reply_markup=admin_keyboard(),
        )
        # After adding a channel, check whether the bot is an admin of it
        admin_status = await check_bot_admin(bot, channel)
        if admin_status == "admin":
            await send_message(
                bot,
                chat_id,
                f"✅ ربات در کانال {channel} ادمین است؛ جوین اجباری کار می‌کند.",
            )
        elif admin_status == "not_admin":
            await send_message(
                bot,
                chat_id,
                f"❌ ربات در کانال {channel} ادمین نیست!\n\n"
                "برای اینکه جوین اجباری کار کند، ربات را در کانال ادمین کن.",
            )
        elif admin_status == "not_found":
            await send_message(
                bot,
                chat_id,
                f"❌ کانال {channel} پیدا نشد یا ربات به آن اضافه نشده!\n\n"
                "یوزرنیم را چک کن و ربات را به کانال اضافه کن.",
            )
        else:
            await send_message(
                bot,
                chat_id,
                f"⚠️ نتوانستم وضعیت ربات در کانال {channel} را چک کنم.\n\n"
                "بعداً دوباره امتحان کن.",
            )
        return


@dp.callback_query(F.data.startswith("admin:"))
async def handle_admin_callback(callback: types.CallbackQuery, state: FSMContext):
    """Handle admin panel buttons. Admins only."""
    data = callback.data
    user_id = callback.from_user.id
    chat_id = callback.message.chat.id if callback.message else None
    message_id = callback.message.message_id if callback.message else None

    if not is_admin(user_id):
        await callback.answer("⛔ دسترسی نداری!", show_alert=True)
        return
    await callback.answer()

    if data == "admin:menu":
        await edit_message(callback.bot, chat_id, message_id, ADMIN_MENU_TEXT, admin_keyboard())
        return

    if data == "admin:users":
        await edit_message(callback.bot, chat_id, message_id, users_list_text(), back_keyboard())
        return

    if data == "admin:report":
        await edit_message(callback.bot, chat_id, message_id, report_text(), back_keyboard())
        return

    if data == "admin:broadcast":
        await state.set_state(AdminStates.broadcast)
        await edit_message(
            callback.bot, chat_id, message_id, "📣 متن پیام همگانی را بفرست:" + CANCEL_HINT
        )
        return

    if data == "admin:block":
        await state.set_state(AdminStates.block)
        await edit_message(
            callback.bot,
            chat_id,
            message_id,
            "🚫 آیدی عددی کاربر را بفرست (اگر بلاک باشد آنبلاک می‌شود):" + CANCEL_HINT,
        )
        return

    if data == "admin:userfiles":
        await state.set_state(AdminStates.userfiles)
        await edit_message(
            callback.bot, chat_id, message_id, "📁 آیدی عددی کاربر را بفرست:" + CANCEL_HINT
        )
        return

    if data == "admin:list_channels":
        await edit_message(callback.bot, chat_id, message_id, channels_list_text(), back_keyboard())
        return

    if data == "admin:set_cooldown":
        await state.set_state(AdminStates.cooldown)
        await edit_message(
            callback.bot,
            chat_id,
            message_id,
            f"⏱ وقفه فعلی {get_cooldown_seconds()} ثانیه است.\n\n"
            "وقفه جدید را به ثانیه بفرست (مثلاً 10). برای خاموش کردن وقفه 0 را بفرست:"
            + CANCEL_HINT,
        )
        return

    if data == "admin:add_channel":
        await state.set_state(AdminStates.add_channel)
        await edit_message(
            callback.bot,
            chat_id,
            message_id,
            "➕ یوزرنیم کانال را با @ بفرست:\nمثال: @your_channel" + CANCEL_HINT,
        )
        return

    if data == "admin:remove_channel":
        channels = load_channels()
        if not channels:
            await edit_message(
                callback.bot,
                chat_id,
                message_id,
                "ℹ️ هیچ کانالی در جوین اجباری نیست.",
                back_keyboard(),
            )
            return
        rows = [
            [InlineKeyboardButton(text=f"❌ {ch}", callback_data=f"admin:del_channel:{ch}")]
            for ch in channels
        ]
        rows.append([InlineKeyboardButton(text="🔙 بازگشت به پنل", callback_data="admin:menu")])
        await edit_message(
            callback.bot,
            chat_id,
            message_id,
            "➖ برای حذف، روی کانال بزن:",
            InlineKeyboardMarkup(inline_keyboard=rows),
        )
        return

    if data.startswith("admin:del_channel:"):
        channel = data.split(":", 2)[2]
        channels = load_channels()
        if channel in channels:
            channels.remove(channel)
            save_channels(channels)
            text = f"✅ کانال {channel} از جوین اجباری حذف شد."
            if not channels:
                text += "\n\nℹ️ دیگر هیچ کانالی نیست؛ جوین اجباری خاموش شد."
        else:
            text = "ℹ️ این کانال در لیست نبود."
        await edit_message(callback.bot, chat_id, message_id, text, back_keyboard())
        return


# ---------------------------------------------------------------------------
# Admin commands and steps (FSM)
# ---------------------------------------------------------------------------
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    """/start: if no language is chosen yet, show the welcome message and
    language buttons; if the user hasn't joined the channel, forced join;
    otherwise a greeting + the change-language button."""
    bot = message.bot
    user_id = message.from_user.id
    first_name = message.from_user.first_name or ""
    ensure_user(user_id, first_name)

    lang = get_lang(user_id)
    if is_blocked(user_id):
        await send_message(bot, message.chat.id, t(lang or "en", "blocked"))
        return
    if lang is None:
        await send_welcome(bot, message.chat.id, first_name)
        return
    if not await has_joined_all(bot, user_id):
        await send_join_prompt(bot, message.chat.id, lang)
        return
    await send_message(
        bot,
        message.chat.id,
        t(lang, "welcome_back"),
        reply_markup=welcome_back_keyboard(lang),
    )


@dp.message(Command("cancel"))
async def cmd_cancel(message: types.Message, state: FSMContext):
    """Cancel the admin step and go back to the panel."""
    if not is_admin(message.from_user.id):
        return
    await state.clear()
    await show_admin_menu(message.bot, message.chat.id)


@dp.message(Command(ADMIN_COMMAND))
async def cmd_admin(message: types.Message, state: FSMContext):
    """Command that opens the admin panel."""
    if is_admin(message.from_user.id):
        await show_admin_menu(message.bot, message.chat.id)
    else:
        await state.set_state(AdminStates.password)
        await send_message(message.bot, message.chat.id, ASK_PASSWORD_TEXT)


@dp.message(AdminStates.password)
async def admin_password(message: types.Message, state: FSMContext):
    """Read the admin panel password; the password message is deleted after reading."""
    await state.clear()
    try:
        await message.delete()  # Don't leave the password in the chat
    except Exception:
        pass
    if check_password(message.text or ""):
        add_admin(message.from_user.id)
        await send_message(
            message.bot, message.chat.id, ADMIN_WELCOME_TEXT, reply_markup=admin_keyboard()
        )
    else:
        await send_message(message.bot, message.chat.id, WRONG_PASSWORD_TEXT)


@dp.message(AdminStates.broadcast)
async def admin_broadcast(message: types.Message, state: FSMContext):
    await handle_admin_input(
        message.bot, message.chat.id, message.from_user.id,
        "broadcast", message.text or "", state,
    )


@dp.message(AdminStates.block)
async def admin_block(message: types.Message, state: FSMContext):
    await handle_admin_input(
        message.bot, message.chat.id, message.from_user.id,
        "block", message.text or "", state,
    )


@dp.message(AdminStates.userfiles)
async def admin_userfiles(message: types.Message, state: FSMContext):
    await handle_admin_input(
        message.bot, message.chat.id, message.from_user.id,
        "userfiles", message.text or "", state,
    )


@dp.message(AdminStates.add_channel)
async def admin_add_channel(message: types.Message, state: FSMContext):
    await handle_admin_input(
        message.bot, message.chat.id, message.from_user.id,
        "add_channel", message.text or "", state,
    )


@dp.message(AdminStates.cooldown)
async def admin_cooldown(message: types.Message, state: FSMContext):
    await handle_admin_input(
        message.bot, message.chat.id, message.from_user.id,
        "cooldown", message.text or "", state,
    )


# ---------------------------------------------------------------------------
# Handling text messages (Instagram links)
# ---------------------------------------------------------------------------
@dp.message(F.text)
async def handle_message(message: types.Message):
    bot = message.bot
    chat_id = message.chat.id
    user_id = message.from_user.id
    first_name = message.from_user.first_name or ""
    text = (message.text or "").strip()
    if not text:
        return

    ensure_user(user_id, first_name)

    # Blocked user
    lang = get_lang(user_id)
    if is_blocked(user_id):
        await send_message(bot, chat_id, t(lang or "en", "blocked"))
        return

    # No language yet: it can only be chosen with /start
    # (a link sent before choosing is not downloaded; resend it later)
    if lang is None:
        await send_message(bot, chat_id, NEED_START_TEXT)
        return

    # Forced join: after choosing a language, join the channel first
    if not await has_joined_all(bot, user_id):
        await send_join_prompt(bot, chat_id, lang)
        return

    links = INSTAGRAM_RE.findall(text)
    if not links:
        await send_message(bot, chat_id, t(lang, "no_link"))
        return

    # Cooldown after this user's last download
    remaining = cooldown_remaining(user_id)
    if remaining > 0:
        await send_message(bot, chat_id, t(lang, "cooldown", seconds=remaining))
        return

    # If a link was already downloaded, re-send the cached file
    # (no download, no quality picker); only new links ask quality
    uncached = []
    for link in links:
        post_id = extract_post_id(link)
        cached = get_cached_media(post_id) if post_id else []
        if cached:
            if not await send_cached_post(bot, chat_id, lang, cached):
                clear_cached_media(post_id)
                uncached.append(link)
        else:
            uncached.append(link)
    if not uncached:
        return

    # Posts (/p/ links) download directly at the best quality; no
    # quality is asked for posts. Only reels reach the quality picker.
    post_links = [link for link in uncached if is_post_link(link)]
    reel_links = [link for link in uncached if not is_post_link(link)]
    for link in post_links:
        await download_and_send(bot, chat_id, user_id, link, lang, quality="best")
    if not reel_links:
        return

    # Fast mode: fetch reel metadata in the background while the
    # quality buttons are shown, so extraction is already done when
    # the user taps a quality.
    prefetch_tasks = [
        asyncio.create_task(prefetch_instagram(link)) for link in reel_links
    ]
    sent = await send_message(
        bot, chat_id, t(lang, "choose_quality"), reply_markup=quality_keyboard(lang)
    )
    if sent is not None:
        QUALITY_PENDING[(user_id, sent.message_id)] = {
            "urls": reel_links,
            "prefetches": prefetch_tasks,
        }
    else:
        for task in prefetch_tasks:
            discard_prefetch_task(task)


# ---------------------------------------------------------------------------
# Inline buttons
# ---------------------------------------------------------------------------
@dp.callback_query(F.data == "check_join")
async def cb_check_join(callback: types.CallbackQuery):
    """The user says they joined the channel; check again."""
    user_id = callback.from_user.id
    chat_id = callback.message.chat.id if callback.message else None
    message_id = callback.message.message_id if callback.message else None

    if await has_joined_all(callback.bot, user_id, force=True):
        await callback.answer()
        lang = get_lang(user_id)
        if chat_id and message_id:
            if lang is None:
                # No language chosen yet; now it is time to choose one
                await edit_message(
                    callback.bot,
                    chat_id,
                    message_id,
                    WELCOME_TEXT.format(
                        name=callback.from_user.first_name or "friend"
                    ),
                    language_keyboard(),
                )
            else:
                await edit_message(
                    callback.bot,
                    chat_id,
                    message_id,
                    t(lang, "welcome_back"),
                    welcome_back_keyboard(lang),
                )
    else:
        # Not joined yet; show the warning in their own language
        lang = get_lang(user_id) or "en"
        await callback.answer(t(lang, "not_joined_yet"), show_alert=True)


@dp.callback_query(F.data == "change_lang")
async def cb_change_lang(callback: types.CallbackQuery):
    """The "change language" button on the welcome message: show language selection again."""
    await callback.answer()
    if callback.message:
        await edit_message(
            callback.bot,
            callback.message.chat.id,
            callback.message.message_id,
            WELCOME_TEXT.format(name=callback.from_user.first_name or "friend"),
            language_keyboard(),
        )


@dp.callback_query(F.data.startswith("q:"))
async def cb_quality(callback: types.CallbackQuery):
    """Download quality choice."""
    await callback.answer()
    user_id = callback.from_user.id
    chat_id = callback.message.chat.id if callback.message else None
    message_id = callback.message.message_id if callback.message else None
    choice = callback.data.split(":", 1)[1]
    lang = get_lang(user_id) or "en"

    pending = QUALITY_PENDING.pop((user_id, message_id), None)
    # Compatibility with the old in-memory shape if the bot was
    # updated while a quality choice was pending.
    if isinstance(pending, list):
        pending = {"urls": pending, "prefetches": []}
    urls = (pending or {}).get("urls") or []
    prefetch_tasks = (pending or {}).get("prefetches") or []

    if choice == "cancel":
        for task in prefetch_tasks:
            discard_prefetch_task(task)
        if chat_id and message_id:
            await edit_message(callback.bot, chat_id, message_id, t(lang, "cancelled"))
        return

    fmt = QUALITY_FORMATS.get(choice)
    if fmt is None or not urls:
        for task in prefetch_tasks:
            discard_prefetch_task(task)
        return  # This quality choice is no longer valid (e.g. already picked)
    # If a cooldown started between sending the link and picking a quality
    remaining = cooldown_remaining(user_id)
    if remaining > 0:
        for task in prefetch_tasks:
            discard_prefetch_task(task)
        if chat_id and message_id:
            await edit_message(
                callback.bot, chat_id, message_id, t(lang, "cooldown", seconds=remaining)
            )
        return
    if chat_id and message_id:
        await edit_message(callback.bot, chat_id, message_id, t(lang, "downloading"))
    for i, url in enumerate(urls):
        prefetch = None
        if i < len(prefetch_tasks):
            try:
                prefetch = await prefetch_tasks[i]
            except Exception:
                prefetch = None
        status_id = message_id if i == 0 else None
        sent_direct = await try_direct_send(
            callback.bot,
            chat_id,
            user_id,
            url,
            lang,
            choice,
            fmt,
            prefetch,
            status_id=status_id,
        )
        if not sent_direct:
            await download_and_send(
                callback.bot,
                chat_id,
                user_id,
                url,
                lang,
                quality=fmt,
                status_id=status_id,
                prefetch=prefetch,
            )


@dp.callback_query(F.data == "music")
async def cb_music(callback: types.CallbackQuery):
    """The "search music" button under a video."""
    await callback.answer()
    user_id = callback.from_user.id
    chat_id = callback.message.chat.id if callback.message else None
    message_id = callback.message.message_id if callback.message else None
    lang = get_lang(user_id) or "en"

    video_path = MUSIC_FILES.get((chat_id, message_id))
    if not video_path or not os.path.isfile(video_path):
        await send_message(callback.bot, chat_id, t(lang, "music_file_gone"))
        return
    status = await send_message(callback.bot, chat_id, t(lang, "music_searching"))
    status_id = status.message_id if status else None
    try:
        found = await recognize_track(video_path)
    except Exception as exc:
        print("Music recognition failed:", exc)
        found = None
    if found is None:
        if status_id:
            await edit_message(callback.bot, chat_id, status_id, t(lang, "music_not_found"))
        return
    title, artist = found
    try:
        results = await search_similar(title, artist)
    except Exception as exc:
        print("Similar-track search failed:", exc)
        results = []
    if (title, artist) not in results:
        results.insert(0, (title, artist))
    results = results[:5]
    if not results:
        if status_id:
            await edit_message(callback.bot, chat_id, status_id, t(lang, "music_not_found"))
        return
    if status_id:
        MUSIC_RESULTS[(chat_id, status_id)] = results
        rows = [
            [
                InlineKeyboardButton(
                    text=f"🎵 {t0} — {a0}"[:60],
                    callback_data=f"ms:{i}",
                )
            ]
            for i, (t0, a0) in enumerate(results)
        ]
        rows.append(
            [InlineKeyboardButton(text=t(lang, "cancel_search"), callback_data="ms:cancel")]
        )
        await edit_message(
            callback.bot,
            chat_id,
            status_id,
            t(lang, "music_choose"),
            InlineKeyboardMarkup(inline_keyboard=rows),
        )


@dp.callback_query(F.data.startswith("ms:"))
async def cb_music_choice(callback: types.CallbackQuery):
    """Cancel the music search or pick one of the songs found."""
    await callback.answer()
    user_id = callback.from_user.id
    chat_id = callback.message.chat.id if callback.message else None
    message_id = callback.message.message_id if callback.message else None
    lang = get_lang(user_id) or "en"

    # Cancel the music search
    if callback.data == "ms:cancel":
        MUSIC_RESULTS.pop((chat_id, message_id), None)
        if chat_id and message_id:
            await edit_message(callback.bot, chat_id, message_id, t(lang, "cancelled"))
        return

    # Pick one of the songs found; send the music
    try:
        idx = int(callback.data.split(":", 1)[1])
    except ValueError:
        return
    results = MUSIC_RESULTS.pop((chat_id, message_id), None)
    if not results or idx < 0 or idx >= len(results):
        return
    title, artist = results[idx]
    # Music cache: if this song was already downloaded, send it by file_id
    if chat_id:
        cached_file_id = get_cached_song(title, artist)
        if cached_file_id:
            try:
                await callback.bot.send_audio(
                    chat_id, cached_file_id,
                    title=title or None, performer=artist or None,
                )
                await delete_message(callback.bot, chat_id, message_id)
                return
            except Exception as exc:
                print("Failed to send music from cache:", exc)
                clear_cached_song(title, artist)
    if chat_id and message_id:
        await edit_message(callback.bot, chat_id, message_id, t(lang, "music_sending"))
    folder = tempfile.mkdtemp(prefix="song_")
    try:
        path = await download_song(title, artist, folder)
        sent = await send_audio(callback.bot, chat_id, path, title, artist)
        if sent is not None and sent.audio is not None:
            save_cached_song(title, artist, sent.audio.file_id)
        await delete_message(callback.bot, chat_id, message_id)
    except Exception as exc:
        await delete_message(callback.bot, chat_id, message_id)
        await send_message(callback.bot, chat_id, t(lang, "failed", error=exc))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@dp.callback_query(F.data.startswith("lang:"))
async def cb_language(callback: types.CallbackQuery):
    """Language choice: first time with /start, later with the "change language" button."""
    await callback.answer()
    user_id = callback.from_user.id
    lang = callback.data.split(":", 1)[1]
    if lang not in TEXTS:
        return
    set_lang(user_id, lang)

    # After choosing a language comes the forced join (in their own language)
    # There is no automatic download of an earlier link; the "send the link"
    # message is enough, and the user re-sends the link once ready.
    if callback.message:
        chat_id = callback.message.chat.id
        message_id = callback.message.message_id
        if await has_joined_all(callback.bot, user_id):
            await edit_message(callback.bot, chat_id, message_id, t(lang, "selected"))
        else:
            await edit_message(
                callback.bot, chat_id, message_id,
                join_prompt_text(lang), join_keyboard(lang),
            )


# ---------------------------------------------------------------------------
# Main loop: aiogram fetches updates itself (long polling)
# ---------------------------------------------------------------------------
async def main():
    global BOT_ID
    if not BOT_TOKEN or BOT_TOKEN == "REPLACE_WITH_YOUR_BOT_TOKEN":
        print("Set your bot token in the BOT_TOKEN line first, then run again.")
        sys.exit(1)

    init_db()

    bot = Bot(token=BOT_TOKEN)
    try:
        me = await bot.get_me()
        BOT_ID = me.id
    except Exception as exc:
        print("getMe failed:", exc)
    print("Bot is running; waiting for an Instagram link... (Ctrl+C to stop)")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
