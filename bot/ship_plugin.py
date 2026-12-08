#!/usr/bin/env python3
"""Sends the newest account_chat_sync_vX_Y_Z.plugin from this repo to Telegram.

Modes:
  default            - compare newest plugin version with state.json, send if newer
  --discover-chat-id - print chats that wrote to the bot (run once to get CHAT_ID)

Env vars: BOT_TOKEN, CHAT_ID, GITHUB_TOKEN (Actions provides it), GITHUB_REPOSITORY.
No third-party dependencies: only stdlib.
"""
import base64
import json
import os
import re
import sys
import urllib.request

API = "https://api.github.com"
TG = "https://api.telegram.org/bot%s" % os.environ.get("BOT_TOKEN", "")
PLUGIN_RE = re.compile(r"^account_chat_sync_v(\d+)_(\d+)_(\d+)\.plugin$")


def http(url, data=None, headers=None, method="GET"):
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.status, resp.read()


def gh_headers():
    return {
        "Authorization": "Bearer %s" % os.environ.get("GITHUB_TOKEN", ""),
        "Accept": "application/vnd.github+json",
    }


def repo():
    return os.environ.get("GITHUB_REPOSITORY", "")


def list_plugins():
    status, body = http("%s/repos/%s/contents/" % (API, repo()), headers=gh_headers())
    items = json.loads(body)
    found = []
    for item in items:
        m = PLUGIN_RE.match(item.get("name", ""))
        if item.get("type") == "file" and m:
            version = tuple(int(x) for x in m.groups())
            found.append((version, item["name"], item.get("sha", "")))
    found.sort()
    return found


def get_state_sha():
    try:
        status, body = http("%s/repos/%s/contents/state.json" % (API, repo()), headers=gh_headers())
        return json.loads(body).get("sha", "")
    except Exception:
        return ""


def get_state():
    try:
        status, body = http(
            "%s/repos/%s/contents/state.json" % (API, repo()), headers=gh_headers()
        )
        data = json.loads(body)
        return json.loads(base64.b64decode(data["content"]).decode()), data.get("sha", "")
    except Exception:
        return {}, ""


def put_state(state, sha):
    content = base64.b64encode(json.dumps(state).encode()).decode()
    payload = {
        "message": "bot: mark shipped %s" % state.get("last_shipped"),
        "content": content,
    }
    if sha:
        payload["sha"] = sha
    http(
        "%s/repos/%s/contents/state.json" % (API, repo()),
        data=json.dumps(payload).encode(),
        headers=dict(gh_headers(), **{"Content-Type": "application/json"}),
        method="PUT",
    )


def download_file(name):
    status, body = http(
        "%s/repos/%s/contents/%s" % (API, repo(), name), headers=gh_headers()
    )
    return base64.b64decode(json.loads(body)["content"])


def multipart(fields, file_field, filename, file_bytes):
    boundary = "----vibe%s" % os.urandom(8).hex()
    body = b""
    for k, v in fields.items():
        body += ("--%s\r\n" % boundary).encode()
        body += ('Content-Disposition: form-data; name="%s"\r\n\r\n' % k).encode()
        body += (str(v) + "\r\n").encode()
    body += ("--%s\r\n" % boundary).encode()
    body += (
        'Content-Disposition: form-data; name="%s"; filename="%s"\r\n'
        % (file_field, filename)
    ).encode()
    body += b"Content-Type: application/octet-stream\r\n\r\n"
    body += file_bytes + b"\r\n"
    body += ("--%s--\r\n" % boundary).encode()
    return {"Content-Type": "multipart/form-data; boundary=%s" % boundary}, body


def send_document(filename, file_bytes, version):
    pretty = ".".join(str(x) for x in version)
    caption = (
        "Account Chat Sync v%s\n"
        "Переименуй в account_chat_sync.plugin и импортируй в exteraGram "
        "(Настройки → Плагины → импорт)." % pretty
    )
    headers, body = multipart(
        {"chat_id": os.environ["CHAT_ID"], "caption": caption},
        "document",
        filename,
        file_bytes,
    )
    status, resp = http(TG + "/sendDocument", data=body, headers=headers, method="POST")
    result = json.loads(resp)
    if not result.get("ok"):
        raise RuntimeError("telegram error: %s" % resp)


def discover_chat_id():
    try:
        status, resp = http(TG + "/getMe")
        me = json.loads(resp)
        if not me.get("ok"):
            print("BOT TOKEN ERROR: %s" % resp)
            return
        info = me["result"]
        print("Token belongs to: @%s (%s)" % (info.get("username"), info.get("first_name")))
    except Exception as e:
        print("BOT TOKEN ERROR: %s" % e)
        return
    status, resp = http(TG + "/getUpdates")
    updates = json.loads(resp)
    seen = {}
    for upd in updates.get("result", []):
        msg = upd.get("message") or upd.get("channel_post")
        if not msg:
            continue
        chat = msg.get("chat", {})
        seen[chat.get("id")] = "%s (%s)" % (
            chat.get("title") or chat.get("username") or "?",
            chat.get("type"),
        )
    if not seen:
        print(
            "No chats yet. Make sure you wrote /start to @%s (the bot above), "
            "then rerun." % (json.loads(http(TG + "/getMe")[1]).get("result", {}).get("username", "?"))
        )
        return
    for chat_id, who in sorted(seen.items()):
        print("CHAT_ID=%s  # %s" % (chat_id, who))


def main():
    if "--discover-chat-id" in sys.argv:
        discover_chat_id()
        return
    plugins = list_plugins()
    if not plugins:
        print("No plugin files matching account_chat_sync_vX_Y_Z.plugin found")
        return
    newest_version, newest_name, _ = plugins[-1]
    state, state_sha = get_state()
    last = tuple(state.get("last_version", [0, 0, 0]))
    if newest_version <= last:
        print("Already shipped %s" % (newest_name,))
        return
    data = download_file(newest_name)
    send_document(newest_name, data, newest_version)
    put_state({"last_shipped": newest_name, "last_version": list(newest_version)}, state_sha)
    print("Shipped %s" % newest_name)


if __name__ == "__main__":
    main()
