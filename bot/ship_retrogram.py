#!/usr/bin/env python3
"""Verified BradarGram release delivery and private Telegram command handler."""
import base64
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

API = "https://api.github.com"
TG = "https://api.telegram.org/bot" + os.environ["BOT_TOKEN"]
REPO = os.environ.get("RETROGRAM_REPOSITORY", "Toska-0/BradarGram")
REPO_FALLBACKS = [REPO, "Toska-0/RetroGram-Another"]
CHAT_ID = str(os.environ.get("CHAT_ID", ""))
STATE_PATH = "apk_delivery_state.json"


def request(url, data=None, headers=None, method="GET", attempts=4):
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            req = urllib.request.Request(url, data=data, method=method)
            for key, value in (headers or {}).items():
                req.add_header(key, value)
            with urllib.request.urlopen(req, timeout=120) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            if error.code < 500 and error.code != 429:
                raise
            last_error = error
        except Exception as error:
            last_error = error
        if attempt < attempts:
            print("Request to " + url.split("?")[0] + " failed (" + str(last_error) + "), retry " + str(attempt) + "/" + str(attempts - 1))
            time.sleep(min(2 ** attempt, 10))
    raise last_error


def gh_headers():
    return {"Accept": "application/vnd.github+json", "Authorization": "Bearer " + os.environ.get("GITHUB_TOKEN", "")}


def telegram(method, fields=None, document=None):
    if document is None:
        _, body = request(TG + "/" + method, json.dumps(fields or {}).encode(), {"Content-Type": "application/json"}, "POST")
    else:
        boundary = "----BradarGram" + os.urandom(12).hex()
        chunks = []
        for key, value in fields.items():
            chunks.extend([("--" + boundary + "\r\n").encode(), ('Content-Disposition: form-data; name="%s"\r\n\r\n' % key).encode(), str(value).encode(), b"\r\n"])
        name, filename, data = document
        chunks.extend([("--" + boundary + "\r\n").encode(), ('Content-Disposition: form-data; name="%s"; filename="%s"\r\n' % (name, filename)).encode(), b"Content-Type: application/vnd.android.package-archive\r\n\r\n", data, b"\r\n", ("--" + boundary + "--\r\n").encode()])
        _, body = request(TG + "/" + method, b"".join(chunks), {"Content-Type": "multipart/form-data; boundary=" + boundary}, "POST")
    result = json.loads(body)
    if not result.get("ok"):
        raise RuntimeError("Telegram API rejected " + method + ": " + str(result))
    return result.get("result")


def send_message(chat_id, text):
    telegram("sendMessage", {"chat_id": str(chat_id), "text": text[:4000], "disable_web_page_preview": True})


def latest_release():
    release = None
    for repo in REPO_FALLBACKS:
        try:
            _, body = request(API + "/repos/" + repo + "/releases/latest", headers=gh_headers())
            release = json.loads(body)
            break
        except urllib.error.HTTPError as error:
            if error.code == 404:
                continue
            raise
    if release is None:
        raise RuntimeError("BradarGram repository has no published releases yet")
    if release.get("draft") or release.get("prerelease"):
        raise RuntimeError("latest release is not a stable published release")
    assets = {asset["name"]: asset for asset in release.get("assets", [])}
    apk, checksum = assets.get("BradarGram-release.apk"), assets.get("BradarGram-release.apk.sha256")
    if not apk or not checksum:
        apk, checksum = assets.get("app-release.apk"), assets.get("app-release.apk.sha256")
    if not apk or not checksum:
        raise RuntimeError("release is missing the signed APK or SHA-256 asset")
    return release, apk, checksum



def deliver(chat_id, release, apk, checksum):
    _, expected_text = request(checksum["browser_download_url"], headers=gh_headers())
    match = re.search(rb"\b([0-9a-fA-F]{64})\b", expected_text)
    if not match:
        raise RuntimeError("release checksum asset is malformed")
    tag = release.get("tag_name", "unknown")
    sha = match.group(1).decode().lower()
    apk_url = apk["browser_download_url"]
    caption = (
        "⬇️ BradarGram " + tag + " готов к скачиванию\n\n"
        "📎 Прямая ссылка на APK:\n" + apk_url + "\n\n"
        "🔐 SHA-256:\n" + sha + "\n\n"
        + (release.get("body") or "")
    )[:3800]
    telegram("sendMessage", {
        "chat_id": str(chat_id),
        "text": caption,
        "disable_web_page_preview": True,
        "reply_markup": json.dumps({
            "inline_keyboard": [[
                {"text": "⬇️ Скачать BradarGram", "url": apk_url},
                {"text": "📦 Все сборки", "url": "https://github.com/" + REPO + "/releases"}
            ]]
        })
    })


def load_state():
    try:
        _, body = request(API + "/repos/" + os.environ["GITHUB_REPOSITORY"] + "/contents/" + STATE_PATH, headers=gh_headers())
        item = json.loads(body)
        return json.loads(base64.b64decode(item["content"]).decode()), item["sha"]
    except Exception:
        return {}, ""


def save_state(state, sha):
    payload = {"message": "bot: update BradarGram delivery cursor", "content": base64.b64encode(json.dumps(state, sort_keys=True).encode()).decode()}
    if sha:
        payload["sha"] = sha
    request(API + "/repos/" + os.environ["GITHUB_REPOSITORY"] + "/contents/" + STATE_PATH, json.dumps(payload).encode(), dict(gh_headers(), **{"Content-Type": "application/json"}), "PUT")


def latest_build_text(state):
    status = state.get("last_build_status")
    if not status:
        try:
            release, _, _ = latest_release()
            return "Latest published BradarGram build: %s\nA workflow status notification has not been recorded yet." % release.get("tag_name", "unknown")
        except Exception:
            return "No BradarGram build status or release is available yet."
    return "Latest BradarGram build: %s (%s)\nReported: %s" % (state.get("last_build_tag", "manual run"), status, state.get("last_build_time", "unknown"))


def handle_commands(state):
    offset = int(state.get("update_offset", 0))
    url = TG + "/getUpdates?" + urllib.parse.urlencode({"offset": offset, "timeout": 0, "allowed_updates": json.dumps(["message"])})
    _, body = request(url)
    updates = json.loads(body).get("result", [])
    for update in updates:
        state["update_offset"] = max(int(state.get("update_offset", 0)), int(update["update_id"]) + 1)
        message = update.get("message", {})
        chat_id = str(message.get("chat", {}).get("id", ""))
        raw = (message.get("text") or "").strip()
        command = raw.split()[0].split("@")[0].lower() if raw.startswith("/") else ""
        if not command or (CHAT_ID and chat_id != CHAT_ID):
            continue
        if command == "/start":
            send_message(chat_id, "BradarGram delivery. Commands: /latest, /build, /version, /changelog")
        elif command == "/build":
            send_message(chat_id, latest_build_text(state))
        elif command in ("/latest", "/version", "/changelog"):
            try:
                release, apk, checksum = latest_release()
                if command == "/latest":
                    deliver(chat_id, release, apk, checksum)
                    state["last_delivered_tag"] = release.get("tag_name", "")
                elif command == "/version":
                    send_message(chat_id, "Current BradarGram version: " + release.get("tag_name", "unknown"))
                else:
                    send_message(chat_id, release.get("body") or "No changelog provided.")
            except Exception as error:
                send_message(chat_id, "BradarGram release is not available: " + str(error))


def main():
    if not os.environ.get("BOT_TOKEN") or not CHAT_ID:
        raise RuntimeError("Set BOT_TOKEN and CHAT_ID secrets in Blablabla Actions.")
    state, sha = load_state()
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if event_path and os.path.exists(event_path):
        with open(event_path, encoding="utf-8") as event_file:
            event = json.load(event_file)
        payload = event.get("client_payload") or {}
        status = str(payload.get("status", ""))
        if status:
            state["last_build_status"] = status
            state["last_build_tag"] = str(payload.get("tag", "manual run"))
            state["last_build_time"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if status == "failure":
            send_message(CHAT_ID, "BradarGram release build failed. Check https://github.com/" + REPO + "/actions")
    handle_commands(state)
    try:
        release, apk, checksum = latest_release()
        tag = release.get("tag_name", "")
        if tag and tag != state.get("last_delivered_tag"):
            deliver(CHAT_ID, release, apk, checksum)
            state["last_delivered_tag"] = tag
            print("Delivered verified BradarGram " + tag)
    except Exception as error:
        print("No deliverable BradarGram release: " + str(error))
        try:
            send_message(CHAT_ID, "BradarGram delivery failed: " + str(error)[:500] + "\nI will retry automatically; you can also run the workflow again.")
        except Exception as notify_error:
            print("Could not send delivery failure notice: " + str(notify_error))
    save_state(state, sha)


if __name__ == "__main__":
    main()
