from common.helper_zeromq import ZMQMessenger
from common.helper_telegram import send_message
from common.helper_jsonl import write_jsonl, read_jsonl_first
from common.helper_order_ticket import MarketMakerOrder
import time, os, json


sub_url = os.getenv("SUB_URL")
pub_url = os.getenv("PUB_URL")

ORDER_FILE = "shared_data/order_signal.jsonl"

mq_PUB = ZMQMessenger(mode=ZMQMessenger.SENDER, address=pub_url, topic='profit_done', latest_only=True)
mq_SUB = ZMQMessenger(mode=ZMQMessenger.RECEIVER, address=sub_url, topic='signal', latest_only=True)


def normalize_trade_key(signal):
    """
    Chuẩn hoá trade key theo economic exposure:
    (LONG_SYMBOL, SHORT_SYMBOL)
    """

    if signal["base_side"] == "BUY":
        long_symbol = signal["base_symbol"]
        short_symbol = signal["hedge_symbol"]
    else:
        long_symbol = signal["hedge_symbol"]
        short_symbol = signal["base_symbol"]

    return (long_symbol, short_symbol)


action = None
while True:
    # try:
    # SUB from signal
    order_result = mq_SUB.receive()

    # đặt lệnh
    if isinstance(order_result, dict):
        send_message(f"✅ ORDER FILLED - TYPE: {order_result}")

            # base_symbol = order_result["base_symbol"]
            # hedge_symbol = order_result["hedge_symbol"]
            # base_side = order_result["base_side"]
            # hedge_side = order_result["hedge_side"]

            # last_data = read_jsonl_first(path=ORDER_FILE)
            # if last_data != {}:
            #     last_key = normalize_trade_key(last_data)
            #     last_dev = abs(last_data["spread_std"] * last_data["z_score"])
            # else:
            #     last_key = None
            #     last_dev = None

            # if last_data == {}:
            #     action = "OPEN"

            # elif key == last_key:
            #     if dev >= last_dev * 1.3:
            #         action = "DCA"
            #     else:
            #         action = "HOLD"
            # else:
            #     action = "CLOSE_AND_REVERSE"

            # print(last_key, last_dev, action)

            # if((action=="OPEN" or action=="DCA") and calc_notional_diff(order_result) and confirm_rsi_cci(order_result)):
            #     try:
            #         mm = MarketMakerOrder(threshold_usd=15, data_open=order_result)
            #         result = mm.run_open()
            #         if result:
            #             # PUB to profit
            #             send_message(f"✅ ORDER FILLED - TYPE: {action}: {order_result}")

            #             # write vào file
            #             write_jsonl(path=ORDER_FILE, type="w", data=order_result)
            #         else:
            #             continue
            #     except Exception as e:
            #         print("ERROR:", e, flush=True)
            # elif(action=="CLOSE_AND_REVERSE"):
            #     try:
            #         mq_PUB.send(order_result) 
            #     except Exception as e:
            #         print("ERROR:", e, flush=True)  

    # except Exception as e:
    #     print("ERROR:", e, flush=True)
