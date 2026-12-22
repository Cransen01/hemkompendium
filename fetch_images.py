import io
import json
import os
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from PIL import Image

DATA_PATH = "data.json"
IMG_DIR = "images"
MAX_SIZE = 240
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "sv-SE,sv;q=0.9,en;q=0.8",
}


def safe_id(raw: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "", str(raw)) or "item"


def find_og_image(url: str):
    r = requests.get(url, headers=HEADERS, timeout=12, allow_redirects=True)
    if r.status_code >= 400 or "html" not in r.headers.get("Content-Type", "").lower():
        return None, r.url
    soup = BeautifulSoup(r.text, "html.parser")
    selectors = [
        ("meta", {"property": "og:image:secure_url"}),
        ("meta", {"property": "og:image"}),
        ("meta", {"name": "twitter:image"}),
        ("meta", {"name": "og:image"}),
        ("link", {"rel": "image_src"}),
    ]
    for tag, attrs in selectors:
        el = soup.find(tag, attrs=attrs)
        if not el:
            continue
        val = el.get("href") if tag == "link" else el.get("content")
        if val and not val.startswith("data:") and not val.lower().endswith(".svg"):
            return urljoin(r.url, val.strip()), r.url
    return None, r.url


def save_thumb(img_url: str, dest: str, referer: str) -> bool:
    h = dict(HEADERS)
    h["Referer"] = referer
    r = requests.get(img_url, headers=h, timeout=12, allow_redirects=True)
    if r.status_code >= 400 or len(r.content) < 500:
        return False
    im = Image.open(io.BytesIO(r.content))
    if im.width < 60 or im.height < 60:
        return False
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, (19, 28, 49))
        rgba = im.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    im.thumbnail((MAX_SIZE, MAX_SIZE), Image.LANCZOS)
    im.save(dest, "JPEG", quality=82, optimize=True)
    return True


def main():
    os.makedirs(IMG_DIR, exist_ok=True)
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    changed = False
    ok_count = 0
    skip_count = 0

    for sp in data.get("shopping", []):
        cur = (sp.get("image") or "").strip()
        if cur:
            if cur.startswith("./images/") and not os.path.exists(cur[2:]):
                pass
            else:
                continue
        url = (sp.get("url") or "").strip()
        if not url.startswith("http"):
            continue
        sid = safe_id(sp.get("id", ""))
        dest = os.path.join(IMG_DIR, f"{sid}.jpg")
        try:
            if os.path.exists(dest) and os.path.getsize(dest) > 500:
                sp["image"] = f"./images/{sid}.jpg"
                changed = True
                ok_count += 1
                continue
            img_url, final_url = find_og_image(url)
            if img_url and save_thumb(img_url, dest, final_url):
                sp["image"] = f"./images/{sid}.jpg"
                changed = True
                ok_count += 1
                print(f"OK   {sid}: {img_url}")
            else:
                skip_count += 1
                print(f"SKIP {sid}: ingen bild hittad ({url})")
        except Exception as exc:
            skip_count += 1
            print(f"FAIL {sid}: {exc}")

    if changed:
        with open(DATA_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Klart! Sparade: {ok_count}, hoppade över: {skip_count}")


if __name__ == "__main__":
    main()
