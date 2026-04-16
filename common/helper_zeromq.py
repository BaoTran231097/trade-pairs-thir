import zmq
import sys
import json
from common.custom_encoder import NumpyEncoder

class ZMQMessenger:
    SENDER = "sender"
    RECEIVER = "receiver"

    def __init__(self, topic, mode, address="tcp://127.0.0.1:5555", latest_only=True):
        """
        :param latest_only: Nếu True, chỉ giữ lại tin nhắn mới nhất (dùng cho Receiver).
        """
        self.context = zmq.Context ()
        self.mode = mode
        self.address = address
        self.topic = topic

        if self.mode == self.SENDER:
            self.socket = self.context.socket(zmq.PUB)
            self.socket.bind(self.address)
            print(f"[ZMQ] SENDER kết nối tới {self.address}")

        elif self.mode == self.RECEIVER:
            self.socket = self.context.socket(zmq.SUB)
            # --- ĐÂY LÀ PHẦN QUAN TRỌNG NHẤT
            if latest_only:
                # ZMQ_CONFLATE = 1: Chỉ giữ message cuối cùng, hủy message cũ
                self.socket.setsockopt(zmq.CONFLATE, 1)
                print ("[ZMQ] Đã bật chế độ 'chỉ nhận tin mới nhất'")

            try:
                self.socket.connect(self.address)
                self.socket.setsockopt_string(zmq.SUBSCRIBE, self.topic)
                print(f"[ZMQ] RECEIVER lång nghe tại {self.address}")
            except zmq.ZMQError as e:
                print(f"[ZMQ] Lỗi Connect: {e}")
                sys.exit(1)

    def send(self, data):
        if self.mode != self.SENDER: return False
        
        try:
            # pub
            self.socket.send_string(self.topic + " " + json.dumps(data, cls=NumpyEncoder))
            print(f"[{self.topic}] Sent: ", data)
            return True
        except Exception as e:
            print(f"Lỗi gửi: {e}")
            return False

    def receive(self, timeout_ms=None):
        if self.mode != self.RECEIVER: return None
        try:
            if timeout_ms is not None:
                poller = zmq.Poller()
                poller.register(self.socket, zmq.POLLIN)
                socks = dict(poller.poll(timeout_ms))
                if self.socket not in socks:
                    return None

            topic, msg = self.socket.recv_string().split(" ", 1)
            data = json.loads(msg)
            print(f"[{self.topic}] Received: ", data)
            return data
        except Exception as e:
            print(f"Lỗi nhận: {e}")
            return False

def close(self):
    self.socket.close()
    self.context.term() 

def __enter__(self): return self
def __exit__(self, exc_type, exc_val, exc_tb): self.close()