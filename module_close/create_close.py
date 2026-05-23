from common.helper_zeromq import ZMQMessenger
from common.helper_telegram import send_message
from common.helper_jsonl import write_jsonl
from common.helper_order_ticket import MarketMakerOrder

import time, os

sub_url = os.getenv("SUB_URL")

ORDER_FILE = "shared_data/order_signal.jsonl"

mq_SUB = ZMQMessenger(mode=ZMQMessenger.RECEIVER, address=sub_url, topic='profit_done', latest_only=True)

while True:
    try:
        # SUB from profit
        profit = mq_SUB.receive()
        if isinstance(profit, dict):
            print("Profit received upon closing the position: ", profit)
            try:
                mm = MarketMakerOrder(threshold_usd=2, data_open={})
                result_pnl = mm.run_close()
                if result_pnl:
                    # noti to profit
                    send_message(f"✅ PROFIT FILLED: PnL = {result_pnl:.4f} USDC")
                    time.sleep(30)
                    write_jsonl(path=ORDER_FILE, type="w", data={})   # clear state
                # retry check profit ws
                else:
                    # PUB to profit
                    # send_message(f"⚠️ ORDER REJECTED: PnL = {result_pnl}")
                    send_message(f"⚠️ ORDER REJECTED: PnL = {result_pnl}")

            except Exception as e:
                print("ERROR:", e, flush=True)
    
    except Exception as e:
        print("ERROR:", e, flush=True)
