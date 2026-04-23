# import time
# import docker
# import requests
# import re
# from datetime import datetime
# import os
# import time

# # ==========================
# # CONFIG
# # ==========================

# CHECK_INTERVAL = 10            # giây giữa mỗi vòng kiểm tra
# RESTART_ALERT_THRESHOLD = 3    # số lần restart vượt mức sẽ cảnh báo
# LAST_LOG_TS = {}

# TELEGRAM_TOKEN = os.getenv("ALERT_TELEGRAM_TOKEN")
# TELEGRAM_CHAT_ID = os.getenv("ALERT_TELEGRAM_CHAT_ID")

# # Từ khóa cần tìm trong log
# ERROR_KEYWORDS = [
#     "error",
#     "failed",
#     "exception",
#     "panic",
#     "traceback",
#     "fatal"
# ]

# # ==========================
# # Functions
# # ==========================

# def telegram_alert(message: str):
#     url = (
#         f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
#         f"?chat_id={TELEGRAM_CHAT_ID}&text={message}"
#     )
#     try:
#         requests.get(url)
#     except Exception:
#         pass


# def format_timestamp():
#     return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# def check_container_status(container):
#     """Check container stopped or restarting"""
    
#     status = container.status.lower()

#     if status not in ["running"]:
#         telegram_alert(
#             f"⚠️ DOCKER ALERT\n"
#             f"Container: {container.name}\n"
#             f"Status: {container.status}\n"
#             f"Time: {format_timestamp()}"
#         )
#         return


# def check_restart_counts(container):
#     """Alert khi container restart nhiều lần"""

#     if container.attrs["RestartCount"] >= RESTART_ALERT_THRESHOLD:
#         telegram_alert(
#             f"🔥 RESTART WARNING\n"
#             f"Container: {container.name}\n"
#             f"RestartCount: {container.attrs['RestartCount']}\n"
#             f"Time: {format_timestamp()}"
#         )


# def check_logs(container):
#     """Scan logs container tìm lỗi (chỉ log mới)"""

#     try:
#         now = int(time.time())

#         last_ts = LAST_LOG_TS.get(container.id, now)

#         logs = container.logs(
#             since=last_ts,
#             stdout=True,
#             stderr=True
#         ).decode("utf-8").lower()

#         LAST_LOG_TS[container.id] = now

#     except Exception:
#         return

#     if not logs.strip():
#         return

#     for keyword in ERROR_KEYWORDS:
#         if re.search(keyword, logs):
#             telegram_alert(
#                 f"❌ ERROR LOG DETECTED\n"
#                 f"Container: {container.name}\n"
#                 f"Keyword: {keyword}\n"
#                 f"Time: {format_timestamp()}\n"
#                 f"Last Logs:\n{logs[-300:]}"
#             )
#             return



# def monitor_loop():
#     client = docker.from_env()
#     telegram_alert("🚀 monitor_agent started successfully!")

#     while True:
#         try:
#             containers = client.containers.list(all=True)

#             for container in containers:
#                 check_container_status(container)
#                 check_restart_counts(container)
#                 check_logs(container)

#         except Exception as e:
#             telegram_alert(f"MONITOR EXCEPTION: {str(e)}")

#         time.sleep(CHECK_INTERVAL)


# if __name__ == "__main__":
#     monitor_loop()


import time
import docker
import requests
import re
from datetime import datetime
import os
from collections import defaultdict

# ==========================
# CONFIG
# ==========================

CHECK_INTERVAL = 10
RESTART_ALERT_THRESHOLD = 3
ALERT_COOLDOWN = 60  # chống spam (giây)

LAST_LOG_TS = {}
RESTART_CACHE = {}
ALERT_CACHE_TIME = defaultdict(int)

TELEGRAM_TOKEN = os.getenv("ALERT_TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("ALERT_TELEGRAM_CHAT_ID")

ERROR_KEYWORDS = [
    "error",
    "failed",
    "exception",
    "panic",
    "traceback",
    "fatal"
]

# ==========================
# Utils
# ==========================

def telegram_alert(message: str):
    url = (
        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        f"?chat_id={TELEGRAM_CHAT_ID}&text={message}"
    )
    try:
        requests.get(url)
    except Exception:
        pass



def format_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def should_alert(key: str) -> bool:
    now = time.time()
    if now - ALERT_CACHE_TIME[key] > ALERT_COOLDOWN:
        ALERT_CACHE_TIME[key] = now
        return True
    return False

# ==========================
# Checks
# ==========================

def check_container_status(container):
    try:
        container.reload()  # 🔥 bắt buộc

        status = container.status.lower()
        name = container.name

        if status != "running":
            key = f"status_{name}"

            if should_alert(key):
                telegram_alert(
                    f"⚠️ DOCKER ALERT\n"
                    f"Container: {name}\n"
                    f"Status: {status}\n"
                    f"Time: {format_timestamp()}"
                )

    except Exception as e:
        telegram_alert(f"❌ STATUS ERROR {container.name}: {e}")


def check_restart_counts(container):
    try:
        container.reload()  # 🔥 bắt buộc

        name = container.name
        current = container.attrs["RestartCount"]
        last = RESTART_CACHE.get(name, 0)

        # chỉ alert khi có restart mới
        if current > last:
            if current >= RESTART_ALERT_THRESHOLD:
                key = f"restart_{name}"

                if should_alert(key):
                    telegram_alert(
                        f"🔥 RESTART WARNING\n"
                        f"Container: {name}\n"
                        f"RestartCount: {current}\n"
                        f"Time: {format_timestamp()}"
                    )

        RESTART_CACHE[name] = current

    except Exception as e:
        telegram_alert(f"❌ RESTART ERROR {container.name}: {e}")


def check_logs(container):
    try:
        now = int(time.time())
        last_ts = LAST_LOG_TS.get(container.id, now)

        logs = container.logs(
            since=last_ts,
            stdout=True,
            stderr=True
        ).decode("utf-8", errors="ignore").lower()

        LAST_LOG_TS[container.id] = now

    except Exception as e:
        telegram_alert(f"❌ LOG ERROR {container.name}: {e}")
        return

    if not logs.strip():
        return

    for keyword in ERROR_KEYWORDS:
        if keyword in logs:
            key = f"log_{container.name}_{keyword}"

            if should_alert(key):
                telegram_alert(
                    f"❌ ERROR LOG DETECTED\n"
                    f"Container: {container.name}\n"
                    f"Keyword: {keyword}\n"
                    f"Time: {format_timestamp()}\n"
                    f"Last Logs:\n{logs[-300:]}"
                )
            return

# ==========================
# Main loop
# ==========================

def monitor_loop():
    client = docker.from_env()
    telegram_alert("🚀 monitor_agent started successfully!")

    while True:
        try:
            containers = client.containers.list(all=True)

            for container in containers:
                check_container_status(container)
                check_restart_counts(container)
                check_logs(container)

        except Exception as e:
            telegram_alert(f"🚨 MONITOR EXCEPTION: {str(e)}")

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    monitor_loop()