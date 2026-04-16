from common.helper_zeromq import ZMQMessenger
from common.helper_telegram import send_message
from common.helper_jsonl import write_jsonl
from common.helper_mongodb import MongoDBHandler
from common.custom_encoder import clean_dict

import time, os, json
from datetime import datetime
from copy import deepcopy
import asyncio
from collections import deque
import pandas as pd
import numpy as np
from binance import AsyncClient, BinanceSocketManager


# config zeroMq
pub_url = os.getenv("PUB_URL")

# config mongoDB
uri_mongodb = os.getenv("URL_MONGODB")
db_name_mongodb = os.getenv("DB_NAME_MONGODB")
coll_signal_insight_mongodb = os.getenv("COLLECT_SIGNAL_MONGODB")


mq_PUB = ZMQMessenger(mode=ZMQMessenger.SENDER, address=pub_url, topic='signal', latest_only=True)
signal_insight_mongoDB = MongoDBHandler(uri=uri_mongodb,db_name=db_name_mongodb,collection_name=coll_signal_insight_mongodb)



# ================== CONFIGURATION ==================
SYMBOLS = ["BTCUSDC", "ETHUSDC", "ETHBTC"]
KLINE_INTERVAL = "3m"
LIMIT = 120
Z_WINDOW = 120
Z_ENTRY = 0.5
NOTIONAL_USDC =10000

class MultiTokenManager:
    def __init__(self):
        self.latest_closed = {}  # symbol -> timestamp
        self.df = pd.DataFrame()
        self.client = None
        self.is_initialized = False
        # Mỗi token là một deque tối đa 120 phần tử
        self.data_store = {symbol: deque(maxlen=LIMIT) for symbol in SYMBOLS}

    async def init_historical_data(self):
        """Khởi tạo 120 nến đóng từ REST API"""
        print(f"🔄 Đang nạp dữ liệu quá khứ cho {SYMBOLS}...")
        for symbol in SYMBOLS:
            # Lấy 121 nến để chắc chắn có đủ 120 nến đã ĐÓNG (loại bỏ nến cuối cùng)
            klines = await self.client.futures_klines(
                symbol=symbol, 
                interval=KLINE_INTERVAL, 
                limit=LIMIT + 1
            )
            
            for k in klines[:-1]: # Chỉ lấy nến đã đóng
                self.data_store[symbol].append({
                    "datetime": datetime.fromtimestamp(k[0] / 1000).strftime('%Y-%m-%d %H:%M:%S'),
                    "token": symbol,
                    "price_close": float(k[4])
                })
        
        self.is_initialized = True
        print(f"✅ Đã nạp xong {LIMIT} nến cho mỗi token.")

    async def handle_kline_stream(self, bm, symbol):
        """Lắng nghe WebSocket cho từng token cụ thể"""
        async with bm.kline_futures_socket(symbol, interval=KLINE_INTERVAL) as stream:
            while True:
                res = await stream.recv()
                k = res['k']
                
                # Chỉ xử lý khi nến ĐÓNG (x=True)
                if k['x']:
                    ts = k['t']  # timestamp gốc (ms)
                    new_candle = {
                        "datetime": datetime.fromtimestamp(k['t'] / 1000).strftime('%Y-%m-%d %H:%M:%S'),
                        "token": symbol,
                        "price_close": float(k['c'])
                    }
                    
                    # 1. Append vào deque (tự động đẩy nến cũ nhất ra)
                    self.data_store[symbol].append(new_candle)
                    
                    # # 2. Sau khi nạp xong mới gọi hàm dùng data
                    # await self.on_candle_closed(symbol)
                    
                    # đánh dấu symbol đã đóng nến này
                    self.latest_closed[symbol] = ts

                    await self.try_process(ts)

    async def try_process(self, ts):
        # Kiểm tra tất cả symbol đã có cùng timestamp chưa
        if all(self.latest_closed.get(s) == ts for s in SYMBOLS):
            await self.on_all_candles_closed(ts)
        else:
            send_message(f"❌")

    # def format_signal(self, row):

    #     hedge_qty = AMOUNT / row["close_btcusdc"]
    #     base_qty = AMOUNT / row["close_ethusdc"]

    #     if row["spread_z"] < 0:
    #         base_side = "BUY"
    #         hedge_side = "SELL"
    #     else:
    #         base_side = "SELL"
    #         hedge_side = "BUY"

    #     # ====================================
    #     # 🔥 DYNAMIC BETA (ROLLING RETURNS)
    #     # ====================================
    #     window_df = df.iloc[max(0, i-Z_WINDOW):i]

    #     if len(window_df) < 20:
    #         continue

    #     cov = window_df["ret_eth"].cov(window_df["ret_btc"])
    #     var = window_df["ret_btc"].var()

    #     beta = cov / var if var != 0 else 1.0

    #     if np.isnan(beta) or np.isinf(beta):
    #         beta = 1.0

    #     # optional safety clip
    #     beta = np.clip(beta, 0.2, 3.0)

    #     # ====================================
    #     # POSITION SIZE
    #     # ====================================
    #     eth_qty = notional_usdc / eth_price

    #     btc_notional = notional_usdc * abs(beta)
    #     btc_qty = btc_notional / btc_price

    #     return {
    #         "base_symbol": "ETHUSDC",
    #         "hedge_symbol": "BTCUSDC",
    #         "base_qty": round(base_qty, 4),
    #         "hedge_qty": round(hedge_qty, 4),
    #         "ratio": ratio,
    #         "spread_std": row["spread_std"],
    #         "z_score": row["spread_z"],
    #         "datetime": str(row["open_time"]),
    #         "base_side": base_side,
    #         "hedge_side": hedge_side,
    #         "price_base": row["close_ethusdc"],
    #         "price_hedge": row["close_btcusdc"],
    #         "entry_signal": row["entry_signal"]
    #     }

    def calc_notional(self, row):

        if row["spread_z"] > Z_ENTRY:
            side = "SHORT"
        elif row["spread_z"] < -Z_ENTRY:
            side = "LONG"
        else:
            side = "None"


        eth_price = row["close_ethusdc"]
        btc_price = row["close_btcusdc"]

        # ====================================
        # 🔥 DYNAMIC BETA (ROLLING RETURNS)
        # ====================================
        window_df = self.df

        cov = window_df["ret_eth"].cov(window_df["ret_btc"])
        var = window_df["ret_btc"].var()

        beta = cov / var if var != 0 else 1.0

        if np.isnan(beta) or np.isinf(beta):
            beta = 1.0

        # optional safety clip
        beta = np.clip(beta, 0.2, 3.0)

        # ====================================
        # POSITION SIZE
        # ====================================
        eth_qty = NOTIONAL_USDC / eth_price

        btc_notional = NOTIONAL_USDC * abs(beta)
        btc_qty = btc_notional / btc_price

        return {
            "side": side,
            "entry_time": str(row["open_time"]),
            "entry_z": row["spread_z"],
            "eth_entry": row["close_ethusdc"],
            "btc_entry": row["close_btcusdc"],
            "eth_qty": eth_qty,
            "btc_qty": btc_qty,
            "beta": beta
        }

    def processing_signal(self, result_message):
        # try:
        print(f"DEBUG {result_message}")
        result_message_str = self.calc_notional(result_message)
        mq_PUB.send(result_message_str)

        # append vào mongoDB
        mongo_doc = deepcopy(result_message)
        if isinstance(mongo_doc, str):
            mongo_doc = json.loads(mongo_doc)
        # Trước khi chèn vào Mongo:
        mongo_doc = clean_dict(mongo_doc)
        new_id = signal_insight_mongoDB.insert_one(mongo_doc)  
            
        # except Exception as e:
        #     print("ERROR:", e, flush=True)

    # do_something(full_data)
    async def on_all_candles_closed(self, ts):
        full_data = {s: list(self.data_store[s]) for s in SYMBOLS}

        print(f"\n=== ALL SYMBOLS CLOSED @ {ts} ===")

        for symbol in SYMBOLS:
            current_close = self.data_store[symbol][-1]['price_close']
            # print(f"{s}: {price}")
            print(f"Token: {symbol} | Price: {current_close} | Size: {len(self.data_store[symbol])}")

        # 👉 CHỈ chạy 1 lần duy nhất tại đây
        # do_something(full_data)
        signal = self.prepare_dataframe(full_data)
        self.processing_signal(signal)
               

    def build_df(self, candles):
        df = pd.DataFrame(candles)

        df["open_time"] = pd.to_datetime(df["datetime"])
        df["close"] = df["price_close"].astype(float)

        df = (
            df.sort_values("open_time")
            .drop_duplicates(subset="open_time", keep="last")
            .reset_index(drop=True)
        )

        return df[["open_time", "close"]]

    def prepare_dataframe(self, full_data):
        btcusdc = self.build_df(full_data["BTCUSDC"])
        ethusdc = self.build_df(full_data["ETHUSDC"])
        ethbtc  = self.build_df(full_data["ETHBTC"])

        if not (
            len(btcusdc) == len(ethusdc) == len(ethbtc) == Z_WINDOW
        ):
            print("⚠️ Data not đủ 120 candles, skip...")
            return None

        df = (
            ethusdc
            .merge(btcusdc, on="open_time", suffixes=("_ethusdc", "_btcusdc"))
            .merge(ethbtc, on="open_time")
            .rename(columns={"close": "ethbtc"})
        )

        if df.empty:
            print("[Error] df.empty")
            return None

        self.df = df
        # df["open_time"] = df["open_time"].dt.tz_convert("Asia/Ho_Chi_Minh")

        # ======================
        # CORE METRICS
        # ======================
        df["ratio"] = df["close_ethusdc"] / df["close_btcusdc"]

        # 🔥 LOG SPREAD (UPDATED)
        df["spread"] = np.log(df["ratio"]) - np.log(df["ethbtc"])
        df["spread_bps"] = df["spread"] * 10_000

        # ===== RETURNS (FOR BETA)
        df["ret_eth"] = np.log(df["close_ethusdc"]).diff()
        df["ret_btc"] = np.log(df["close_btcusdc"]).diff()

        # ===== Z-SCORE
        df["spread_mean"] = df["spread"].rolling(Z_WINDOW).mean()
        df["spread_std"] = df["spread"].rolling(Z_WINDOW).std()
        df["spread_z"] = (df["spread"] - df["spread_mean"]) / df["spread_std"]

        # ===== ENTRY SIGNAL
        df["entry_signal"] = 0
        df.loc[df["spread_z"] > Z_ENTRY, "entry_signal"] = -1
        df.loc[df["spread_z"] < -Z_ENTRY, "entry_signal"] = 1

        # Lấy dòng cuối cùng và chuyển thành dict
        last_row_dict = df.iloc[-1].to_dict()

        # print(last_row_dict)
        return last_row_dict

    async def start(self):
        # Khởi tạo Client
        self.client = await AsyncClient.create() # Thêm API Key/Secret nếu cần trade
        
        # 1. Nạp dữ liệu lịch sử trước
        await self.init_historical_data()
        
        # 2. Khởi tạo Socket Manager
        bm = BinanceSocketManager(self.client)
        
        # 3. Chạy song song luồng kline cho cả 3 token
        tasks = [self.handle_kline_stream(bm, s) for s in SYMBOLS]
        await asyncio.gather(*tasks)

# ================== RUN ==================
if __name__ == "__main__":
    manager = MultiTokenManager()
    try:
        asyncio.run(manager.start())
    except KeyboardInterrupt:
        print("\nBot đã dừng.")

# {'open_time': Timestamp('2026-04-14 21:39:00'), 'close_ethusdc': 2369.74, 'close_btcusdc': 75313.5, 'ethbtc': 0.031444, 'ratio': 0.03146500959323362, 'spread': 0.0006679359332011359, 'spread_bps': 6.679359332011359, 'ret_eth': -0.004635319604322952, 'ret_btc': -0.0017219791355849168, 'spread_mean': 0.0005431043609756103, 'spread_std': 0.00020684336539237, 'spread_z': 0.6035077411776165, 'entry_signal': -1}

# while True:
#     try:
#         time_now = {"datetime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "status": False}
        
#         result_message = mm_ARB.open_positions()
#         result_signal = result_message.get("signal")
#         if result_signal['status']:
#             try:
#                 print(f"DEBUG {result_message}")
#                 result_message_str = json.dumps(result_message, cls=NumpyEncoder)
#                 mq_PUB.send(result_message_str)

#                 # append vào mongoDB
#                 mongo_doc = deepcopy(result_message)
#                 if isinstance(mongo_doc, str):
#                     mongo_doc = json.loads(mongo_doc)
#                 # Trước khi chèn vào Mongo:
#                 mongo_doc = clean_dict(mongo_doc)
#                 new_id = signal_insight_mongoDB.insert_one(mongo_doc)  
                
#                 # append vào file
#                 write_jsonl(path=LOG_FILE, type="a", data=result_message_str)
#                 # write vào file
#                 write_jsonl(path=HEARTBEAT_FILE, type="w", data=time_now)
#                 time.sleep(60*3)
#             except Exception as e:
#                 print("ERROR:", e, flush=True)
        
#         else:
#             try:
#                 # append vào mongoDB
#                 mongo_doc = deepcopy(result_message)
#                 if isinstance(mongo_doc, str):
#                     mongo_doc = json.loads(mongo_doc)
#                 # Trước khi chèn vào Mongo:
#                 mongo_doc = clean_dict(mongo_doc)
#                 new_id = signal_timeseries_mongoDB.insert_one(mongo_doc)  
#             except Exception as e:
#                 print("ERROR:", e, flush=True)

#         # write vào file
#         write_jsonl(path=HEARTBEAT_FILE, type="w", data=time_now)
#         time.sleep(10)


#     except Exception as e:
#         print("ERROR:", e, flush=True)
