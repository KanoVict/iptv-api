"""扫描上游直播源与点播源是否变化：有变化立即完整生成，无变化每天至少生成一次。"""

import argparse
import concurrent.futures
import datetime
import hashlib
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JIN18 = "https://raw.githubusercontent.com/hafrey1/LunaTV-config/main/jin18.json"
LOCAL_FILES = ("config/subscribe.txt", "config/user_config.ini", "config/user_demo.txt", "scripts/build_tvbox.py")
MIRRORS = ("", "https://ghproxy.net/", "https://ghfast.top/", "https://gh-proxy.com/")
HEADERS = {"User-Agent": "okhttp/3.12.13"}


def fetch(url):
    last = None
    for prefix in MIRRORS:
        try:
            req = urllib.request.Request(prefix + url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=12) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001 - 逐个镜像尝试，失败换下一个
            last = e
    raise last


def direct_url(url):
    url = url.strip()
    while True:
        m = re.match(r"^https?://[^/]+/(https?://.+)$", url)
        if not m:
            return url
        url = m.group(1)


def today():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d")


def scan():
    parts = [f"local:{rel}:{hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()}" for rel in LOCAL_FILES]
    urls = [JIN18]
    for line in (ROOT / "config" / "subscribe.txt").read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            urls.append(direct_url(line))
    def check(url):
        try:
            return url, hashlib.sha256(fetch(url)).hexdigest(), None
        except Exception as e:  # noqa: BLE001 - 任一源失败就视为有变化，让完整生成去处理
            return url, None, e

    failed = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for url, digest, err in ex.map(check, urls):
            if digest:
                parts.append(f"{url}:{digest}")
                print(f"ok   {digest[:12]} {url}")
            else:
                failed.append(url)
                print(f"FAIL {url}: {err}", file=sys.stderr)
    if failed:
        return None, failed
    return hashlib.sha256("\n".join(parts).encode()).hexdigest(), []


def save_state(path, fingerprint):
    state = {}
    if fingerprint:
        state["fingerprint"] = fingerprint
    state["last_run_date"] = os.environ.get("TODAY") or today()
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"saved state: {state}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default=".upstream-state/state.json")
    ap.add_argument("--save", action="store_true")
    args = ap.parse_args()

    if args.save:
        save_state(args.state, os.environ.get("FINGERPRINT", "").strip())
        return

    try:
        state = json.loads(Path(args.state).read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError):
        state = {}

    fingerprint, failed = scan()
    date = today()
    force = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    changed = fingerprint is None or fingerprint != state.get("fingerprint")
    daily = state.get("last_run_date") != date
    should_run = force or changed or daily

    if force:
        reason = "manual dispatch"
    elif fingerprint is None:
        reason = "upstream fetch failed: " + ", ".join(failed)
    elif not state:
        reason = "no previous state"
    elif changed:
        reason = "upstream changed"
    elif daily:
        reason = "daily fallback"
    else:
        reason = "upstream unchanged and already generated today"
    print(f"should_run={should_run} reason={reason}")
    print(f"fingerprint={fingerprint or ''} last_run_date={state.get('last_run_date')} today={date}")

    outputs = f"should_run={'true' if should_run else 'false'}\nfingerprint={fingerprint or ''}\ntoday={date}\n"
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(outputs)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(
                "### Upstream scan\n\n"
                f"- should_run: `{'true' if should_run else 'false'}`\n"
                f"- reason: {reason}\n"
                f"- last_run_date: `{state.get('last_run_date')}` / today: `{date}`\n"
            )


if __name__ == "__main__":
    main()
