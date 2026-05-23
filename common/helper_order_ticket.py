# mm_dev_optimized_clean.py
"""
Market Making / Hedge Bot (Binance Futures)
-----------------------------------------
- Lấy bid/ask raw (không ép tick size)
- Đặt POST-ONLY LIMIT (GTX)
- Retry + backoff an toàn
- Đóng / mở vị thế song song bằng threading

Mục tiêu: code rõ ràng, dễ đọc, dễ bảo trì.
"""

# =========================
# IMPORTS
# =========================
import time
import math
import hmac
import hashlib
import threading
from typing import Tuple, Optional, Dict

import requests
from binance.client import Client
from binance.exceptions import BinanceAPIException
import time, os
# =========================
# GLOBAL CONFIG
# =========================
API_KEY = os.getenv("API_KEY")
SECRET_KEY = os.getenv("SECRET_KEY")

BASE_URL_FAPI = "https://fapi.binance.com"

SAFE_RETRIES = 5          # số lần retry cho API call
SAFE_BACKOFF = 0 #1.0        # backoff cơ bản (giây)

SYMBOL_1 = "BTCUSDC"
SYMBOL_2 = "ETHUSDC"


# =========================
# INIT BINANCE CLIENT
# =========================
client = Client(API_KEY, SECRET_KEY)
# Lấy exchange info cho futures
futures_info = client.futures_exchange_info()
# Tạo dict lookup để truy cập nhanh
SYMBOL_INFO = {s["symbol"]: s for s in futures_info["symbols"]}

# =========================
# SAFE API WRAPPER
# =========================
def safe_request(func, *args, retries=SAFE_RETRIES, backoff=SAFE_BACKOFF, **kwargs):
    """
    Wrapper gọi API an toàn:
    - Retry nhiều lần
    - Có sleep backoff
    - Nếu fail hoàn toàn → raise exception cuối
    """
    last_exception = None
    for i in range(retries):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            last_exception = e
            time.sleep(backoff * (1 + i * 0.5))
    raise last_exception


# =========================
# ORDERBOOK (RAW BID / ASK)
# =========================
def get_raw_bid_ask(symbol: str) -> Tuple[float, float]:
    """
    Lấy best bid / ask trực tiếp từ orderbook futures
    KHÔNG ép tick size → dùng để đặt POST-ONLY nhanh nhất
    """
    depth = safe_request(client.futures_order_book, symbol=symbol, limit=5)
    bid = float(depth["bids"][0][0])
    ask = float(depth["asks"][0][0])
    return bid, ask


# =========================
# POSITION HELPERS
# =========================
def _signed_request(path: str, params: str) -> requests.Response:
    """Tạo signed REST request cho Binance Futures"""
    timestamp = int(time.time() * 1000)
    query = f"{params}&timestamp={timestamp}"
    signature = hmac.new(SECRET_KEY.encode(), query.encode(), hashlib.sha256).hexdigest()

    headers = {"X-MBX-APIKEY": API_KEY}
    url = f"{BASE_URL_FAPI}{path}?{query}&signature={signature}"
    return requests.get(url, headers=headers)


def fetch_open_positions(symbol: str):
    """Lấy thông tin positionRisk cho 1 symbol"""
    res = _signed_request("/fapi/v2/positionRisk", f"symbol={symbol}")
    if res.status_code == 200:
        return res.json()

    print(f"[!] Position fetch error {res.status_code}: {res.text}")
    return None


def get_position(symbol: str) -> Tuple[Optional[str], float, float, float]:
    """
    Trả về:
    - side: LONG / SHORT / None
    - qty : khối lượng tuyệt đối
    - entry price
    - liquidation distance (%) : còn bao nhiêu % nữa thì bị thanh lý
    """

    data = fetch_open_positions(symbol)
    if not data:
        return None, 0.0, 0.0, 0.0

    pos = data[0]
    amt = float(pos["positionAmt"])
    if amt == 0:
        return None, 0.0, 0.0, 0.0

    entry = float(pos["entryPrice"])
    mark = float(pos["markPrice"])
    liq = float(pos["liquidationPrice"])

    side = "LONG" if amt > 0 else "SHORT"

    # tính % còn lại tới liquidation
    if side == "LONG":
        liq_percent = (mark - liq) / mark * 100
    else:  # SHORT
        liq_percent = (liq - mark) / mark * 100

    return side, abs(amt), entry, round(liq_percent, 2)


# =========================
# POST-ONLY LIMIT LOGIC
# =========================
# 2. Tick size
def get_price_tick(symbol: str) -> float:
    for f in SYMBOL_INFO[symbol]["filters"]:
        if f["filterType"] == "PRICE_FILTER":
            return float(f["tickSize"])
    return None

def place_post_only_limit(
    symbol: str,
    qty: float,
    side: str,
    reduce_only: bool = False,
    max_retries: int = 50,
):
    """
    Đặt POST-ONLY LIMIT (GTX)
    - SELL → dùng bid
    - BUY  → dùng ask

    Retry nhiều lần nếu giá bị reject
    DỪNG NGAY nếu bị lỗi ReduceOnly (-2022)
    """
    tick = get_price_tick(symbol)
    offset = 1
    for attempt in range(1, max_retries + 1):
        if attempt >= 30:
            offset = 5
        bid, ask = get_raw_bid_ask(symbol)
        # price = bid if side == "SELL" else ask
        if side == "SELL":  # close LONG
            price = ask + tick * offset
        else:  # BUY close SHORT
            price = bid - tick * offset


        try:
            return safe_request(
                client.futures_create_order,
                symbol=symbol,
                side=side,
                type="LIMIT",
                timeInForce="GTX",   # POST-ONLY
                reduceOnly=reduce_only,
                quantity=qty,
                price=str(price),
            )

        except Exception as e:
            msg = str(e)
            print(f"[{symbol}][{side}] Retry {attempt}/{max_retries} → price={price} → {msg}")

            # ReduceOnly reject → dừng hẳn
            if "ReduceOnly" in msg or "-2022" in msg:
                print(f"[{symbol}] ❗ ReduceOnly rejected → stop retry")
                return None

    print(f"[{symbol}] ❌ Failed after {max_retries} retries")
    return None


# =========================
# ORDER MONITOR & REPOST
# =========================
# def wait_and_repost(
#     symbol: str,
#     order_id: int,
#     qty: float,
#     side: str,
#     reduce_only: bool = False,
#     sleep_sec: int = 10,
# ):
#     """
#     Theo dõi lệnh:
#     - Nếu FILLED → done
#     - Nếu chưa fill → cancel → repost POST-ONLY mới
#     """
#     while True:
#         try:
#             order = safe_request(client.futures_get_order, symbol=symbol, orderId=order_id)
#             status = order["status"]
#             executed = float(order["executedQty"])
#         except BinanceAPIException:
#             # order biến mất → coi như đã fill
#             print(f"[{symbol}] order disappeared → assume filled")
#             return

#         # if status == "FILLED" or executed >= qty:
#         #     print(f"[{symbol}] ✅ position completed")
#         #     return

#         if status == "FILLED":
#             print(f"[{symbol}] ✅ position completed")
#             return
#         elif status == "PARTIALLY_FILLED":
#             print(f"[{symbol}] ✅ position partially completed")
#             qty=qty-executed


#         # cancel & repost
#         try:
#             safe_request(client.futures_cancel_order, symbol=symbol, orderId=order_id)
#             print(f"[{symbol}] ❌ Not filled → cancel & repost")
#         except Exception as e:
#             print(f"[{symbol}] cancel error: {e}")
#             return

#         new_order = place_post_only_limit(symbol, qty, side, reduce_only)
#         if new_order is None:
#             print(f"[{symbol}] ❌ repost failed → stop")
#             return

#         order_id = new_order["orderId"]
#         time.sleep(sleep_sec)


def wait_and_repost(
    symbol: str,
    order_id: int,
    qty: float,
    side: str,
    reduce_only: bool = False,
    sleep_sec: int = 10,
):
    filled_total = 0.0  # 🔥 quan trọng nhất

    while filled_total < qty:
        try:
            order = safe_request(
                client.futures_get_order,
                symbol=symbol,
                orderId=order_id
            )
            status = order["status"]
            executed = float(order["executedQty"])
        except Exception:
            # order biến mất → sync lại position
            print(f"[{symbol}] order disappeared → stop monitor")
            return

        # cập nhật tổng khớp (KHÔNG reset)
        filled_total += executed
        filled_total = min(filled_total, qty)

        if status == "FILLED":
            print(f"[{symbol}] ✅ position completed")
            return

        # cancel order cũ
        try:
            safe_request(
                client.futures_cancel_order,
                symbol=symbol,
                orderId=order_id
            )
        except Exception:
            pass

        remain_qty = qty - filled_total
        if remain_qty <= 0:
            print(f"[{symbol}] ✅ position completed")
            return

        # repost phần còn lại
        new_order = place_post_only_limit(
            symbol=symbol,
            qty=remain_qty,
            side=side,
            reduce_only=reduce_only
        )
        if not new_order:
            print(f"[{symbol}] ❌ repost failed")
            return

        order_id = new_order["orderId"]
        time.sleep(sleep_sec)


# =========================
# THREAD HELPERS
# =========================
def close_position_thread(symbol: str):
    """Đóng vị thế 1 symbol trong thread riêng"""
    side, qty, _1, _2 = get_position(symbol)
    if side is None:
        print(f"[{symbol}] no open position")
        return

    close_side = "SELL" if side == "LONG" else "BUY"
    print(f"[{symbol}] Closing {side} qty={qty}")

    order = place_post_only_limit(symbol, qty, close_side, reduce_only=True)
    if not order:
        return

    wait_and_repost(symbol, order["orderId"], qty, close_side, reduce_only=True)
    return


def open_position_thread(symbol: str, qty: float, side: str):
    """Mở vị thế 1 symbol trong thread riêng"""
    print(f"[{symbol}] Opening {side} qty={qty}")

    order = place_post_only_limit(symbol, qty, side, reduce_only=False)
    if not order:
        print(f"[{symbol}] ❌ cannot open position")
        return

    wait_and_repost(symbol, order["orderId"], qty, side)
    return


# =========================
# MARKET MAKER CORE CLASS
# =========================
class MarketMakerOrder:
    def __init__(self, threshold_usd: float, data_open: Dict[str, any]):
        self.threshold_usd = threshold_usd
        self.data_open = data_open

    def pnl(self) -> float:
        """Tính tổng PnL 2 symbol theo bid/ask hiện tại"""
        total = 0.0
        for sym in (SYMBOL_1, SYMBOL_2):
            side, qty, entry, liq_percent = get_position(sym)
            if side is None:
                continue

            bid, ask = get_raw_bid_ask(sym)
            mark = bid if side == "LONG" else ask
            pnl = (mark - entry) * qty if side == "LONG" else (entry - mark) * qty
            total += pnl
        return total

    def print_status(self):
        """Print trạng thái của 2 symbol theo bid/ask hiện tại và return liq_percent """
        liq_percent_sym = []
        for sym in (SYMBOL_1, SYMBOL_2):
            side, qty, entry, liq_percent = get_position(sym)
            bid, ask = get_raw_bid_ask(sym)
            print(f"{sym} | side={side} qty={qty} entry={entry} liq_percent={liq_percent} | bid={bid} ask={ask}")
            liq_percent_sym.append(liq_percent)
        return liq_percent_sym

    def close_both(self):
        t1 = threading.Thread(target=close_position_thread, args=(SYMBOL_1,))
        t2 = threading.Thread(target=close_position_thread, args=(SYMBOL_2,))
        t1.start(); t2.start()
        t1.join();  t2.join()

    def open_both(self):
        t1 = threading.Thread(
            target=open_position_thread,
            args=(self.data_open["base_symbol"], self.data_open["base_qty"], self.data_open["base_side"]),
        )
        t2 = threading.Thread(
            target=open_position_thread,
            args=(self.data_open["hedge_symbol"], self.data_open["hedge_qty"], self.data_open["hedge_side"]),
        )
        t1.start(); t2.start()
        t1.join();  t2.join()

    def run_close(self):
        pnl = self.pnl()
        print(f"PnL = {pnl:.4f} USDT")
        self.print_status()

        if self.threshold_usd is None:
            print(">>> PROFIT TAKE → closing both")
            self.close_both()
            return pnl
        else:
            if pnl >= self.threshold_usd:
                print(">>> PROFIT TAKE → closing both")
                self.close_both()
                return pnl
            return False


    def run_open(self):
        pnl = self.pnl()
        print(f"PnL = {pnl:.4f} USDT")
        liq_percent_sym = self.print_status()
        # risk check position pair
        SAFE_LIQ_THRESHOLD = 5.0
        valid_liq = [x for x in liq_percent_sym if x > 0]
        if valid_liq and min(valid_liq) < SAFE_LIQ_THRESHOLD:
            print(f">>> RISK ACTION: liq% = {valid_liq}")
            return False
        # print(">>> No position → opening both")
        self.open_both()
        return True

# =========================
# MAIN
# =========================
# if __name__ == "__main__":
#     data_open = {
#     "base_symbol": "BTCUSDC",
#     "hedge_symbol": "ETHUSDC",
#     "base_qty": 0.1,
#     "hedge_qty": 0.525,
#     "beta": 5.252690969931642,
#     "alpha": 74021.68540180215,
#     "spread_std": 116.4276431853819,
#     "z_score": -1.6214352049504717,
#     "datetime": "2025-12-13 16:11:41",
#     "status": True,
#     "base_side": "BUY",
#     "hedge_side": "SELL",
#     "price_base": 90162.55,
#     "price_hedge": 3108.815,
#     "mode": "price",
#     "method_choose_case": "min_notional_diff"
# }

#     mm = MarketMakerOrder(threshold_usd=1, data_open=data_open)
#     # mm.run_open()
#     mm.run_close()
