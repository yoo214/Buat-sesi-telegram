#!/usr/bin/env python3
# star_v6.py – FINAL CLEAN (No SyntaxError, Fully Robust)

import asyncio
import re
import aiohttp
import os
import urllib.parse
import random
from datetime import datetime
from pyrogram import Client
from pyrogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup
from pyrogram.errors import FloodWait

# ================ CONFIG =================
VERBOSE = True
LOG_DIR = "logs"
JOIN_WAIT = 18
RETRY_WAIT = 20
RETRY_COUNT = 4
REFRESH_LIMIT = 50
MAX_CONCURRENT = 2
CALLBACK_TIMEOUT = 40
CALLBACK_RETRIES = 1
DELAY_AFTER_START_BOT = 8
JITTER_BEFORE_VERIFY_MIN = 1
JITTER_BEFORE_VERIFY_MAX = 5
SKIP_WAIT = 3
COOLDOWN_SECONDS = 20
# =========================================

os.makedirs(LOG_DIR, exist_ok=True)
SEMAPHORE = asyncio.Semaphore(MAX_CONCURRENT)


def now_ts():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log_write(session_name, text):
    line = f"{now_ts()} | {session_name}: {text}"
    if VERBOSE:
        print(line)
    try:
        with open(os.path.join(LOG_DIR, f"{session_name}.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def write_summary_file(success_list, fail_list):
    try:
        name = f"summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        path = os.path.join(LOG_DIR, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write("SUCCESS:\n")
            for i in success_list:
                f.write(f"- {i}\n")
            f.write("\nFAILED:\n")
            for i in fail_list:
                f.write(f"- {i}\n")
        print(f"{now_ts()} | Summary saved -> {path}")
    except:
        pass


# ======================================================
# Resolve redirect → join → start bot
# ======================================================
async def resolve_and_join(url, app, session_name):
    resolved = url

    # Resolve redirect if non-telegram link
    if "t.me/" not in url and "telegram.me" not in url and not url.startswith("tg:"):
        try:
            async with aiohttp.ClientSession() as sess:
                async with sess.get(url, allow_redirects=True, timeout=10) as resp:
                    resolved = str(resp.url)
                    log_write(session_name, f"🔎 Redirect resolved -> {resolved}")
        except Exception as e:
            log_write(session_name, f"⚠ Redirect error: {e}")

    try:
        parsed = urllib.parse.urlparse(resolved)
        username = parsed.path.lstrip("/")

        # BOT
        if username.lower().endswith("bot"):
            try:
                await app.send_message(username, "/start")
                log_write(session_name, f"✔ Started bot @{username}")
                await asyncio.sleep(DELAY_AFTER_START_BOT)
                return True
            except Exception as e:
                log_write(session_name, f"⚠ Cannot start bot: {e}")
                return False

        # Invite (+xxxx)
        if "+" in username:
            try:
                await app.import_chat_invite_link(f"https://t.me/+{username.split('+')[-1]}")
                log_write(session_name, "✔ Joined via invite")
                return True
            except Exception as e:
                log_write(session_name, f"⚠ Invite join error: {e}")

        # Normal join
        try:
            await app.join_chat(username)
            log_write(session_name, f"✔ Join {username}")
            return True
        except:
            pass

        # Fallback join
        try:
            await app.join_chat(resolved)
            log_write(session_name, f"✔ Join fallback {resolved}")
            return True
        except Exception as e2:
            log_write(session_name, f"⚠ Join fallback failed: {e2}")
            return False

    except Exception as e:
        log_write(session_name, f"⚠ Resolve/join error: {e}")
        return False


# ======================================================
# Callback safe
# ======================================================
async def safe_request_callback_answer(app, chat_id, msg_id, data, session_name):
    try:
        await asyncio.wait_for(
            app.request_callback_answer(chat_id=chat_id, message_id=msg_id, callback_data=data),
            timeout=CALLBACK_TIMEOUT
        )
        log_write(session_name, "✔ Callback OK")
        return True
    except Exception as e:
        log_write(session_name, f"⚠ Callback failed: {e}")
        return False


# ======================================================
# Inline / Reply keyboard clicker (FULL PROTECTION)
# ======================================================
async def click_button(app, msg, session_name):
    if not msg or not msg.reply_markup:
        return False

    # Inline keyboard
    if hasattr(msg.reply_markup, "inline_keyboard"):
        for row in msg.reply_markup.inline_keyboard:
            for btn in row:
                t = (btn.text or "").lower()

                # JOIN / OPEN
                if any(k in t for k in ("перейти", "вперёд", "забрать", "open", "join", "подпис")):
                    if btn.url:
                        log_write(session_name, f"🔗 Opening URL → {btn.url}")
                        await resolve_and_join(btn.url, app, session_name)
                        await asyncio.sleep(JOIN_WAIT)
                    elif getattr(btn, "callback_data", None):
                        await safe_request_callback_answer(app, msg.chat.id, msg.id, btn.callback_data, session_name)
                        await asyncio.sleep(JOIN_WAIT)

                # VERIFY
                if any(k in t for k in ("подтверд", "verify", "✓", "подтверж")):
                    await asyncio.sleep(random.uniform(JITTER_BEFORE_VERIFY_MIN, JITTER_BEFORE_VERIFY_MAX))
                    return await safe_request_callback_answer(app, msg.chat.id, msg.id, btn.callback_data, session_name)

        return False

    # Reply keyboard → simulate press by sending text
    if hasattr(msg.reply_markup, "keyboard"):
        try:
            btn = msg.reply_markup.keyboard[0][0]
            text = getattr(btn, "text", None) or str(btn)
            await app.send_message(msg.chat.id, text)
            log_write(session_name, f"⌨ Simulated reply-key press → {text}")
            await asyncio.sleep(2)
            return True
        except Exception as e:
            log_write(session_name, f"⚠ Reply-key error: {e}")
            return False

    return False


# ======================================================
# Skip button handler (inline + reply)
# ======================================================
async def click_skip_button(app, msg, session_name):
    if not msg or not msg.reply_markup:
        return False

    # Inline skip
    if hasattr(msg.reply_markup, "inline_keyboard"):
        for row in msg.reply_markup.inline_keyboard:
            for btn in row:
                t = (btn.text or "").lower()
                if any(k in t for k in ("пропуст", "skip")):
                    if btn.callback_data:
                        return await safe_request_callback_answer(app, msg.chat.id, msg.id, btn.callback_data, session_name)
        return False

    # Reply-key skip
    if hasattr(msg.reply_markup, "keyboard"):
        for row in msg.reply_markup.keyboard:
            for b in row:
                t = getattr(b, "text", "") or ""
                if "проп" in t.lower() or "skip" in t.lower():
                    await app.send_message(msg.chat.id, t)
                    await asyncio.sleep(SKIP_WAIT)
                    return True

    return False


# ======================================================
# Process mission
# ======================================================
async def process_mission(app, bot_username):
    S = app.name
    log_write(S, "▶ Mengambil misi...")

    try:
        await app.send_message(bot_username, "/start")
    except Exception as e:
        log_write(S, f"⚠ Error kirim /start: {e}")
        return False

    await asyncio.sleep(3)

    # find message with keyboard
    target = None
    try:
        async for m in app.get_chat_history(bot_username, limit=REFRESH_LIMIT):
            if getattr(m, "reply_markup", None):
                target = m
                break
    except:
        return False

    if not target:
        log_write(S, "❌ Tidak ada tombol misi")
        return False

    # first click attempt
    await asyncio.sleep(random.uniform(0.5, 2))
    await click_button(app, target, S)

    # Success check
    async for m in app.get_chat_history(bot_username, limit=REFRESH_LIMIT):
        if "задание выполнено" in (m.text or "").lower():
            log_write(S, "🎉 Misi selesai!")
            return True

    # Retries
    for i in range(RETRY_COUNT):
        log_write(S, f"🔁 Retry {i+1}/{RETRY_COUNT}")
        await asyncio.sleep(random.uniform(0.5, 2))
        await click_button(app, target, S)
        await asyncio.sleep(RETRY_WAIT)

        async for m in app.get_chat_history(bot_username, limit=REFRESH_LIMIT):
            if "задание выполнено" in (m.text or "").lower():
                log_write(S, f"🎉 Selesai di retry {i+1}")
                return True

    # Skip mission
    await click_skip_button(app, target, S)
    return False


# ======================================================
# Run single session (isolated)
# ======================================================
async def run_session(session_name, bot_username, results):
    await SEMAPHORE.acquire()
    try:
        try:
            async with Client(session_name, workdir=".") as app:
                app._name = session_name
                ok = await process_mission(app, bot_username)
                results[session_name] = ok
        except Exception as e:
            log_write(session_name, f"❌ run_session error: {e}")
            results[session_name] = False
    finally:
        SEMAPHORE.release()


# ======================================================
# MAIN LOOP
# ======================================================
async def main():
    bot_username = input("Masukkan username bot (tanpa @): ").strip()
    start_sess = int(input("Start session number: "))
    end_sess = int(input("End session number: "))

    sessions = [f"session_{i}" for i in range(start_sess, end_sess + 1)]

    while True:
        results = {}
        await asyncio.gather(*[
            run_session(s, bot_username, results)
            for s in sessions
        ])

        ok = [s for s, v in results.items() if v]
        fail = [s for s, v in results.items() if not v]

        log_write("main", f"✔ SUCCESS: {ok}")
        log_write("main", f"✖ FAIL   : {fail}")

        write_summary_file(ok, fail)

        log_write("main", f"⏳ Cooldown {COOLDOWN_SECONDS}s...")
        await asyncio.sleep(COOLDOWN_SECONDS)


if __name__ == "__main__":
    asyncio.run(main())
