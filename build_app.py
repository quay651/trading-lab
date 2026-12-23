"""Builds the app from results/app.json.

python build_app.py          results/app.html, one file with the data inside. Keep it private.
With APP_PASSWORD set        also site/, where the data is locked with that password.
                             Only site/ is safe to put on a public address."""
import base64
import gzip
import json
import os
import shutil
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

HERE = Path(__file__).parent
ROUNDS = 600_000
SALT = b"trading-lab-app-v1"      # fixed, so a phone that has unlocked once stays unlocked
b64 = lambda b: base64.b64encode(b).decode()


def _key(password):
    return PBKDF2HMAC(hashes.SHA256(), 32, SALT, ROUNDS).derive(password.encode())


def lock(raw, password):
    if len(password) < 12:
        raise SystemExit("APP_PASSWORD must be at least 12 characters. The locked file is public, so a short one could be guessed.")
    iv = os.urandom(12)
    return dict(salt=b64(SALT), rounds=ROUNDS, iv=b64(iv), data=b64(AESGCM(_key(password)).encrypt(iv, gzip.compress(raw, 9), None)))


def unlock(box, password):
    return gzip.decompress(AESGCM(_key(password)).decrypt(base64.b64decode(box["iv"]), base64.b64decode(box["data"]), None))


def page(inline):
    html = (HERE / "app" / "index.html").read_text(encoding="utf-8")
    fonts = "".join(
        f"@font-face{{font-family:'{fam}';font-weight:{w};font-display:swap;src:url(data:font/woff2;base64,{b64((HERE / 'app' / f).read_bytes())}) format('woff2')}}"
        for fam, w, f in (("Barlow", 400, "barlow-400.woff2"), ("Barlow", 600, "barlow-600.woff2"),
                          ("Barlow Semi Condensed", 600, "barlow-sc-600.woff2")))
    return html.replace("/*FONTS*/", fonts).replace("/*INLINE*/null", inline.replace("<", "\\u003c") if inline else "null")


def main():
    raw = (HERE / "results" / "app.json").read_text(encoding="utf-8")
    (HERE / "results" / "app.html").write_text(page(raw), encoding="utf-8")
    print("Built results/app.html")
    pw = os.environ.get("APP_PASSWORD", "")
    if pw:
        site = HERE / "site"
        shutil.rmtree(site, ignore_errors=True)
        site.mkdir()
        (site / "index.html").write_text(page(None), encoding="utf-8")
        (site / "data.json").write_text(json.dumps(lock(raw.encode(), pw)), encoding="utf-8")
        shutil.copy(HERE / "app" / "icon.png", site)
        (site / ".nojekyll").touch()
        (site / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
        print("Built site/ (locked)")


if __name__ == "__main__":
    main()
