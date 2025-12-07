# tracker.py — safer price tracker
import requests
from bs4 import BeautifulSoup
import schedule
import time
import re
from email_alert import send_email_alert
from dotenv import load_dotenv
import os

# load env explicitly from config.env
load_dotenv("config.env")

# ===== CONFIG =====
URL = "https://www.amazon.in/iPhone-16-128-GB-Control/dp/B0DGJHBX5Y/ref=sr_1_3?sr=8-3"   # <-- replace with your product URL
TARGET_PRICE = 100000                               # <-- set your desired alert threshold
CHECK_INTERVAL_MINUTES = 10
SAVE_HTML = "last_response.html"

# Minimum plausible price to accept as a real product price (adjust per product type)
MIN_REASONABLE_PRICE = 1000

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9"
}

# Add the selector you found. You may add more if needed.
PRICE_SELECTORS = [
    "#priceblock_ourprice",
    "#priceblock_dealprice",
    "span.a-price > span.a-offscreen",
    "span.offer-price",
    ".price",
    ".product-price",
    ".a-price-whole",
    "div#priceblock > span",
    "div.oFEPlD div.QiMO5r div.hZ3P6w.DeU9vF",  # specific selector you found
    "div.hZ3P6w.DeU9vF"
]

TITLE_SELECTORS = [
    "#productTitle",
    "h1.product-title",
    ".product-title",
    "h1",
    "title"
]

def save_response_html(text):
    try:
        with open(SAVE_HTML, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[debug] Saved response to {SAVE_HTML}")
    except Exception as e:
        print(f"[debug] Unable to save response HTML: {e}")

def get_soup(url):
    try:
        r = requests.get(url, headers=headers, timeout=25)
    except Exception as e:
        print(f"[error] Request failed: {e}")
        return None, None
    print(f"[http] Status: {r.status_code}")
    save_response_html(r.text)
    soup = BeautifulSoup(r.text, "html.parser")
    return r, soup

# ---------------- Normalization & extraction ----------------
def _normalize_number_token(token: str) -> str:
    """
    Normalize token by removing common unicode separators/marks and
    leaving digits, commas and decimal point.
    """
    if not token:
        return ""
    # Remove common invisible or locale-specific whitespace/marks
    token = token.replace("\u00A0", "")   # NO-BREAK SPACE
    token = token.replace("\u202F", "")   # NARROW NO-BREAK SPACE
    token = token.replace("\u200E", "")   # LTR MARK
    token = token.replace("\u200F", "")   # RTL MARK
    token = token.replace("\u2066", "")
    token = token.replace("\u2069", "")
    token = token.strip()
    # remove anything except digits, comma and dot
    cleaned = re.sub(r"[^\d\.,]", "", token)
    return cleaned

# ---- Replace these two functions in tracker.py with the code below ----

def extract_numbers_with_context(text, window=40):
    """
    Returns list of tuples: (original_token, cleaned_numeric_string, numeric_value_or_None, context)
    and prints them for debugging.
    """
    results = []
    pattern = r"([₹Rs\u20B9\.\s]*[0-9][0-9\.,\s\u00A0\u202F\u200E\u200F]{0,30})"
    for m in re.finditer(pattern, text, flags=re.IGNORECASE):
        token = m.group(1).strip()
        start = max(0, m.start() - window)
        end = min(len(text), m.end() + window)
        context = text[start:end].replace("\n", " ")
        cleaned = _normalize_number_token(token)
        value = None
        if cleaned:
            numstr = cleaned.replace(",", "").replace(" ", "")
            try:
                value = float(numstr) if "." in numstr else int(numstr)
            except Exception:
                value = None
        results.append((token, cleaned, value, context))
    return results

def extract_reliable_price_from_text(text):
    """
    Preference order:
      1. token contains currency marker (₹, Rs, INR)
      2. token contains comma (thousands separator)
      3. numeric value >= MIN_REASONABLE_PRICE
    If none match, return None and ALL candidates for debugging.
    """
    candidates = extract_numbers_with_context(text, window=60)
    if not candidates:
        return None, []

    # Print candidates for immediate debugging so we can see what matched
    print("[debug] Candidate tokens (original | cleaned | numeric_value | context):")
    for orig, cleaned, value, ctx in candidates:
        print(f"  - {repr(orig)} | {cleaned} | {value} | ...{ctx}...")

    # 1) currency-marked matches first
    for orig, cleaned, value, ctx in candidates:
        if any(sym in orig for sym in ["₹", "Rs", "INR", "rs."]) and value is not None:
            print(f"[debug] Choosing currency-marked token: {orig} -> {value}")
            return value, candidates

    # 2) numbers with comma (thousands grouping)
    for orig, cleaned, value, ctx in candidates:
        if cleaned and ("," in cleaned) and value is not None:
            print(f"[debug] Choosing comma-grouped token: {orig} -> {value}")
            return value, candidates

    # 3) numbers above MIN_REASONABLE_PRICE
    for orig, cleaned, value, ctx in candidates:
        if value is not None and value >= MIN_REASONABLE_PRICE:
            print(f"[debug] Choosing large numeric token: {orig} -> {value}")
            return value, candidates

    # none reliable — return None but keep candidates printed
    print("[debug] No reliable price found automatically (none matched currency/comma/min threshold).")
    return None, candidates

# -----------------------------------------------------------------------

# ---------------- Find title & price ----------------
def find_title(soup):
    for sel in TITLE_SELECTORS:
        el = soup.select_one(sel)
        if el and el.get_text(strip=True):
            text = el.get_text(strip=True)
            if sel == "title" and " - " in text:
                text = text.split(" - ")[0]
            return text
    return None

def find_price(soup):
    # try explicit selectors first
    for sel in PRICE_SELECTORS:
        el = soup.select_one(sel)
        if el:
            raw = el.get_text(" ", strip=True)
            val, _ = extract_reliable_price_from_text(raw)
            if val is not None:
                return val, raw
    # fallback to page text analysis (but still require reliability)
    page_text = soup.get_text(" ", strip=True)
    val, candidates = extract_reliable_price_from_text(page_text)
    if val is not None:
        return val, str(val)
    return None, candidates

def check_price():
    print("Checking price...")
    r, soup = get_soup(URL)
    if not r or not soup:
        print("[error] Failed to fetch or parse page.")
        return

    short_text = soup.get_text(" ", strip=True)[:2000].lower()
    if "captcha" in short_text or "verify" in short_text or "unusual traffic" in short_text:
        print("[warn] Bot-check detected. Use Playwright/Selenium or a proxy.")
        return

    title = find_title(soup) or "Product"
    price, raw = find_price(soup)
    print(f"[info] Title: {title}")

    if price is None:
        # raw is candidate list; print for debugging
        print("[warn] No reliable price found automatically.")
        if isinstance(raw, list) and raw:
            print("[debug] Candidate numeric tokens found (original | cleaned | value | context):")
            for orig, cleaned, value, ctx in raw:
                print(f"  - {repr(orig)} | {cleaned} | {value} | ...{ctx}...")
            print("Open last_response.html and search for the real price token, then add its CSS selector to PRICE_SELECTORS.")
        else:
            print("[debug] No numeric tokens at all found in page text.")
        return

    print(f"[info] Found reliable price: {price}")

    try:
        price_val = float(price)
    except Exception:
        print("[error] Parsed price not numeric.")
        return

    if price_val <= TARGET_PRICE:
        print(f"[alert] Price {price_val} <= target {TARGET_PRICE}. Attempting to send email...")
        ok = send_email_alert(title, price_val, URL)
        if not ok:
            print("[email] Sending email failed (see logs).")
    else:
        print(f"[info] Price {price_val} is higher than target {TARGET_PRICE}. No alert sent.")

if __name__ == "__main__":
    print("Price tracker running (safer).")
    check_price()
    schedule.every(CHECK_INTERVAL_MINUTES).minutes.do(check_price)
    while True:
        schedule.run_pending()
        time.sleep(1)
