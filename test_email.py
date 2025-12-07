# test_email.py
from dotenv import load_dotenv
import os
import smtplib

load_dotenv("config.env")

EMAIL = os.getenv("EMAIL_USER")
PASSWORD = os.getenv("EMAIL_PASS")

if not EMAIL or not PASSWORD:
    print("EMAIL_USER or EMAIL_PASS not set in config.env.")
    exit(1)

try:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as s:
        s.login(EMAIL, PASSWORD)
    print("SMTP login OK.")
except Exception as e:
    print("SMTP login failed:", e)
