"""拉取上游 LunaTV-config/jin18.json，转换为 FongMi/TVBox 可用的直链 tvbox.json。"""

import json
import sys
import urllib.request
from pathlib import Path

UPSTREAM = "https://raw.githubusercontent.com/hafrey1/LunaTV-config/main/jin18.json"
MIRRORS = ("", "https://ghproxy.net/", "https://ghfast.top/", "https://gh-proxy.com/")
HEADERS = {"User-Agent": "okhttp/3.12.13"}


def fetch():
    last = None
    for prefix in MIRRORS:
        try:
            req = urllib.request.Request(prefix + UPSTREAM, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode("utf-8-sig"))
        except Exception as e:  # noqa: BLE001 - 逐个镜像尝试，失败换下一个
            last = e
            print(f"fetch failed: {prefix or 'direct'} ({e})", file=sys.stderr)
    raise SystemExit(f"all mirrors failed: {last}")


def convert(data):
    sites = []
    for key, site in data.get("api_site", {}).items():
        api = str(site.get("api", "")).strip()
        if not api:
            continue
        sites.append({
            "key": key,
            "name": str(site.get("name", key)).strip(),
            "type": 1,
            "api": api,
            "searchable": 1,
            "quickSearch": 1,
            "filterable": 1,
        })
    assert sites and all(s["api"].startswith(("http://", "https://")) for s in sites), "upstream sites invalid"
    return {"spider": "", "sites": sites, "parses": [], "lives": []}


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "pages-site/tvbox.json")
    data = convert(fetch())
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out} ({len(data['sites'])} sites)")


if __name__ == "__main__":
    main()
