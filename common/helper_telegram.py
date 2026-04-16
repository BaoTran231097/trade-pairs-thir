import time, os, requests

TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def send_message(msg):
    response = requests.get(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                    params={"chat_id": CHAT_ID, "text": msg})
    if response.status_code==200:
        return True
    else:
        print(f"Telegram error: {response}" )
        return False