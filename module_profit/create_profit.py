from common.helper_zeromq import ZMQMessenger
from common.helper_telegram import send_message
from common.helper_jsonl import write_jsonl
from common.check_profit_ws import FutureProfitMonitor

import time, os, asyncio

sub_url = os.getenv("SUB_URL")
pub_url = os.getenv("PUB_URL")

mq_SUB = ZMQMessenger(mode=ZMQMessenger.RECEIVER, address=sub_url, topic='order_done', latest_only=True)
mq_PUB = ZMQMessenger(mode=ZMQMessenger.SENDER, address=pub_url, topic='profit_done', latest_only=True)

# while True:
#     try:
#         monitor = FutureProfitMonitor()
#         profit_ok = asyncio.run(monitor.monitor())
        
#         if profit_ok:
#             order = {'status': 'CLOSE ORDER'}
#             # PUB to take profit
#             mq_PUB.send(order) 
#             send_message(f"⏳ PROFIT REACHED → CLOSE ORDER")
#             print("Closed order", order)
    
#     except Exception as e:
#         print("ERROR:", e, flush=True)


# async def run():
#     monitor = FutureProfitMonitor()

#     async for profit_ok in monitor.monitor():
#         if profit_ok:
#             mq_PUB.send({"status": "CLOSE ORDER"})
#             send_message("⏳ PROFIT REACHED → CLOSE ORDER")

#             await asyncio.sleep(60)  # ⏸️ chờ 1 phút

# if __name__ == "__main__":
#     asyncio.run(run())


import asyncio

async def handle_profit():
    mq_PUB.send({"status": "CLOSE ORDER"})
    send_message("⏳ PROFIT REACHED → CLOSE ORDER")

    # cooldown 60s nhưng KHÔNG block monitor
    await asyncio.sleep(30)


async def run():
    monitor = FutureProfitMonitor()

    cooldown = False  # tránh spam lệnh

    async for profit_ok in monitor.monitor():
        if profit_ok and not cooldown:
            cooldown = True

            # chạy task riêng → không block websocket
            asyncio.create_task(handle_profit())

            # reset cooldown sau 60s
            async def reset_cd():
                nonlocal cooldown
                await asyncio.sleep(30)
                cooldown = False

            asyncio.create_task(reset_cd())


if __name__ == "__main__":
    asyncio.run(run())