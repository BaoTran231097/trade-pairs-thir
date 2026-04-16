import json
import os


def write_jsonl(path: str, type: str, data):
        # write vào file
        with open(path, type) as f:
            f.write(json.dumps(data) + "\n")
        print(f"Write {path} successful")

def read_jsonl_first(path: str):
    """
    Read first JSON object from a JSONL file
    Return:
        dict | None
    """
    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                return json.loads(line)
            except json.JSONDecodeError as e:
                print(f"❌ JSON decode error: {e}")
                return None

    return None
