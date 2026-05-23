import asyncio
import json
import time
import hmac
import hashlib
import requests
import websockets
import os

API_KEY = os.getenv("API_KEY")
SECRET_KEY = os.getenv("SECRET_KEY")

BASE_URL = 'https://fapi.binance.com'

SYMBOLS = ['BTCUSDC', 'ETHUSDC' ]

class FutureProfitMonitor():
    def __init__ (self, symbols=None) :
        self.api_key = API_KEY
        self.api_secret = SECRET_KEY
        self.symbols = SYMBOLS if symbols is None else symbols
        self.positions = {} # Lưu vị thế mở
        self.prices = {} # Lưu giá mới nhất


    def _sign(self, params):
        query_string = '&' .join([f"{key}={params[key]}" for key in sorted(params)])
        signature = hmac.new(
            self.api_secret.encode('utf-8'),
            query_string.encode('utf-8'),
            hashlib. sha256
        ) .hexdigest()
        return signature


    def fetch_open_positions(self):
        """Lấy vị thế đang mở qua REST API"""
        url = BASE_URL + '/fapi/v2/positionRisk'
        timestamp = int(time.time()) * 1000
        params = {'timestamp': timestamp}
        signature = self._sign(params)
        params['signature' ] = signature
        headers = {'X-MBX-APIKEY': self.api_key}
        response = requests.get(url, params=params, headers=headers)
        if response.status_code == 200:
            positions = response.json()
            self.positions = {} # Reset
            for pos in positions:
                if pos['symbol'] in self.symbols: #and float(pos['positionAmt']) != 0:
                    self.positions[pos['symbol']] = {
                        "entryPrice": float(pos['entryPrice']),
                        "positionAmt": float(pos['positionAmt']),
                        "unRealizedProfit": float(pos['unRealizedProfit']),
                        "positionSide": pos.get('positionSide', 'BOTH')}

            print('Current positions:', self.positions)
        else:
            print(f"[!] Error {response.status_code}: {response.text}")
            return None

    def calc_total_pnl(self):
        total_pnl = 0.0
        details = []
        for symbol in self.symbols:
            if symbol in self.positions and symbol in self.prices:
                # print(self.symbols, self.positions[symbol])
                entry = self.positions[symbol]['entryPrice']
                amt = self.positions[symbol]['positionAmt']
                price = self.prices[symbol]
                pnl = (price - entry) * amt
                details.append(f"{symbol}: {pnl :.2f}")
                total_pnl += pnl
            else:
                print("ERROR vì không thỏa điều kiện")
            
        print(f"Tổng PNL: {total_pnl :.2f} USDC | Chi tiết: {'; '.join(details) if details else 'Không có vị thế mở'}")
        return total_pnl


    async def monitor(self):
        stream_names = '/'.join([f"{symbol.lower()}@markPrice" for symbol in self.symbols])
        ws_url = f"wss://stream.binancefuture.com/stream?streams={stream_names}"
        self.fetch_open_positions()

        while True:
            try:
                async with websockets.connect(ws_url) as ws:
                    print('WebSocket connected!')
                    last_update = 0
                    while True:
                        msg = await ws.recv()
                        data = json.loads(msg)
                        # print(data)
                        stream = data['stream' ]
                        symbol = stream.split('@')[0].upper()
                        price = float(data['data']['p'])
                        self.prices[symbol] = price

                        # Kiểm tra tổng PNL sau mỗi lần nhận giá
                        if self.calc_total_pnl() > 5:
                            yield True   # 🔥 EMIT EVENT

                        # Cập nhật lại vị thế mỗi 30s
                        now = time.time()
                        if now - last_update > 25:
                            self.fetch_open_positions()
                            last_update = now

            except Exception as e:
                print(f"WS error {symbol}: {e}")
                await asyncio.sleep(5)  # retry

# if __name__ == '__main__':
#     monitor = FutureProfitMonitor(SYMBOLS)
#     asyncio.run(monitor.monitor())