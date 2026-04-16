import json
import numpy as np

class NumpyEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, np.integer):
            return int(obj)
        if isinstance(obj, np.floating):
            return float(obj)
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, (np.bool_, bool)):
            return bool(obj)
        return super(NumpyEncoder, self).default(obj)

def clean_dict(data):
    if isinstance(data, dict):
        return {k: clean_dict(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [clean_dict(v) for v in data]
    # Xử lý NumPy Boolean (Cực kỳ quan trọng)
    elif isinstance(data, (np.bool_, np.bool)): 
        return bool(data)
    # Xử lý NumPy Numbers
    elif isinstance(data, (np.integer, np.int64, np.int32)):
        return int(data)
    elif isinstance(data, (np.floating, np.float64, np.float32)):
        return float(data)
    elif isinstance(data, np.ndarray):
        return data.tolist()
    else:
        return data

# # Khi gửi dữ liệu hoặc chuyển sang JSON, hãy dùng encoder này:
# # data_to_send = {...} 
# json_data = json.dumps(data_to_send, cls=NumpyEncoder)
