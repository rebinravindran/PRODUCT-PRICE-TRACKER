# test_selector.py
from bs4 import BeautifulSoup

fn = "last_response.html"
with open(fn, "r", encoding="utf-8") as f:
    html = f.read()

soup = BeautifulSoup(html, "html.parser")
sel = "div.oFEPlD div.QiMO5r div.hZ3P6w.DeU9vF"
el = soup.select_one(sel)
if el:
    text = el.get_text(strip=True)
    print("Found:", text)
else:
    print("Selector did not match. Try: div.hZ3P6w.DeU9vF")
