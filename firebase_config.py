import os
import firebase_admin
from firebase_admin import credentials, firestore


def initialize_firebase():
    if not firebase_admin._apps:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

        key_path = os.path.join(
            base_dir,
            "config",
            "firebase_service_account.json"
        )

        if not os.path.exists(key_path):
            raise FileNotFoundError("Firebase service account file not found")

        cred = credentials.Certificate(key_path)
        firebase_admin.initialize_app(cred)

    return firestore.client()