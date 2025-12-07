# email_alert.py
import smtplib
import os
from email.mime.text import MIMEText
from dotenv import load_dotenv

# explicit .env file
load_dotenv("config.env")

EMAIL = os.getenv("EMAIL_USER")
PASSWORD = os.getenv("EMAIL_PASS")
TO_EMAIL = os.getenv("TO_EMAIL")

def send_email_alert(product_title, product_price, url):
    if not EMAIL or not PASSWORD or not TO_EMAIL:
        print("[email][error] Missing EMAIL_USER / EMAIL_PASS / TO_EMAIL in config.env.")
        return False

    body = f"Price dropped!\n\nProduct: {product_title}\nPrice: {product_price}\n\nLink: {url}"
    msg = MIMEText(body)
    msg["Subject"] = "Price Drop Alert!"
    msg["From"] = EMAIL
    msg["To"] = TO_EMAIL

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
            server.login(EMAIL, PASSWORD)
            server.sendmail(EMAIL, TO_EMAIL, msg.as_string())
        print("[email] Alert sent successfully.")
        return True
    except smtplib.SMTPAuthenticationError as e:
        print(f"[email][auth error] Authentication failed: {e}")
    except smtplib.SMTPResponseException as e:
        print(f"[email][response error] SMTP response error: {e.smtp_code} {e.smtp_error}")
    except Exception as e:
        print(f"[email][error] Failed to send email: {e}")
    return False
