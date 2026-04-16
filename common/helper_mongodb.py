from pymongo import MongoClient, ReturnDocument
from typing import Dict, Any, Optional


class MongoDBHandler:
    def __init__(self, uri: str, db_name: str, collection_name: str):
        """
        Kết nối database và collection
        """
        self.client = MongoClient(uri)
        self.db = self.client[db_name]
        self.col = self.db[collection_name]

    def insert_one(self, data: Dict[str, Any]) -> str:
        """
        Insert document mới. Trả về _id string
        """
        result = self.col.insert_one(data)
        return str(result.inserted_id)

    def update_one(self, filter_query: Dict[str, Any], update_data: Dict[str, Any]) -> Optional[Dict]:
        """
        Update document dựa vào filter. Không tạo mới.
        Trả về document sau update, hoặc None nếu không có bản ghi nào.
        """
        return self.col.find_one_and_update(
            filter_query,
            {"$set": update_data},
            return_document=ReturnDocument.AFTER,
        )

    def upsert_one(self, filter_query: Dict[str, Any], data: Dict[str, Any]) -> Dict:
        """
        Upsert:
          - Nếu trùng: update
          - Không trùng: insert
        """
        return self.col.find_one_and_update(
            filter_query,
            {"$set": data},
            upsert=True,
            return_document=ReturnDocument.AFTER
        )
    
    
# # ============================
# # Example usage
# # ============================

# if __name__ == "__main__":
#     handler = MongoDBHandler(
#         uri="mongodb://localhost:27017",
#         db_name="test_db",
#         collection_name="users"
#     )

#     # insert
#     new_id = handler.insert_one({"name": "Alice", "age": 18})
#     print("Inserted ID:", new_id)

#     # update
#     updated = handler.update_one({"name": "Alice"}, {"age": 19})
#     print("After update:", updated)

#     # upsert
#     upserted = handler.upsert_one({"name": "Bob"}, {"age": 21})
#     print("Upsert result:", upserted)