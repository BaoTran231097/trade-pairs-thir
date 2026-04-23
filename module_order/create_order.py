from common.helper_zeromq import ZMQMessenger
from common.helper_telegram import send_message
from common.helper_jsonl import write_jsonl, read_jsonl_first
from common.helper_order_ticket import MarketMakerOrder
import time, os, json
from datetime import datetime


sub_url = os.getenv("SUB_URL")
pub_url = os.getenv("PUB_URL")

ORDER_FILE = "shared_data/order_signal.jsonl"

mq_PUB = ZMQMessenger(mode=ZMQMessenger.SENDER, address=pub_url, topic='profit_done', latest_only=True)
mq_SUB = ZMQMessenger(mode=ZMQMessenger.RECEIVER, address=sub_url, topic='signal', latest_only=True)


# os.makedirs("shared_data", exist_ok=True)
# write_jsonl(path=ORDER_FILE, type="w", data={})   # clear state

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


def format_signal(signal):
    if signal["side"] == "SHORT":
        base_side = "SELL"
        hedge_side = "BUY"
    elif signal["side"] == "LONG":
        base_side = "BUY"
        hedge_side = "SELL"
    return {
        "base_symbol": "ETHUSDC",
        "hedge_symbol": "BTCUSDC",
        "base_qty": round(signal["eth_qty"], 3),
        "hedge_qty": round(signal["btc_qty"], 3),
        "base_side": base_side,
        "hedge_side": hedge_side,

        "datetime": str(row["entry_time"]),
        "price_base": row["eth_entry"],
        "price_hedge": row["btc_entry"],
    }

action = None
EXIT_Z=0.3
while True:
    # try:
    # SUB from signal
    row = mq_SUB.receive()
    try:
        # processing order open/close
        if isinstance(row, dict):

            position = read_jsonl_first(path=ORDER_FILE)
            # have position
            # if position != {}:
                
            #     exit_by_sign_flip = row["entry_z"] * position["entry_z"] < 0
            #     exit_by_mean = abs(row["entry_z"]) < EXIT_Z

            #     if exit_by_sign_flip or exit_by_mean: # or i - position["entry_idx"] >15:
            #         action="CLOSE"
            #         print("Profit received upon closing the position")
            #         mm = MarketMakerOrder(threshold_usd=None, data_open={})
            #         result_pnl = mm.run_close()
            #         if result_pnl:
            #             write_jsonl(path=ORDER_FILE, type="w", data={})   # clear state
            #             send_message(f"✅ PROFIT FILLED: PnL = {result_pnl:.4f} USDC")
            #         else:
            #             continue

            if position == {} and row["side"] != "None":

                try:
                    action="OPEN"
                    order_result = format_signal(signal=row)
                    mm = MarketMakerOrder(threshold_usd=None, data_open=order_result)
                    result = mm.run_open()
                    if result:
                        # PUB to profit
                        # mq_PUB.send(order_result) 
                        # Noti telegram
                        send_message(f"🔄 ORDER FILLED - TYPE: {action}: {order_result}")
                        # write vào file
                        write_jsonl(path=ORDER_FILE, type="w", data=row)
                    else:
                        continue

                except Exception as e:
                    print("ERROR:", e, flush=True) 
            else:
                continue

    except Exception as e:
        print("ERROR:", e, flush=True)
