
from pymongo import MongoClient
from werkzeug.security import generate_password_hash
from datetime import datetime

client = MongoClient("mongodb+srv://nerifilippo_db_user:PGN6X5mTRprEaZI3@cluster0.w2vaerq.mongodb.net/")
db = client["verificatorrent"]

users = db["users"]
torrents = db["torrents"]
comments = db["comments"]

# Clear old data
users.delete_many({})
torrents.delete_many({})
comments.delete_many({})

# Users
user_docs = [
    {
        "username": "admin",
        "password": generate_password_hash("admin123"),
        "role": "admin",
        "created_at": datetime.utcnow()
    },
    {
        "username": "moderator",
        "password": generate_password_hash("mod123"),
        "role": "moderator",
        "created_at": datetime.utcnow()
    },
    {
        "username": "testuser",
        "password": generate_password_hash("test123"),
        "role": "user",
        "created_at": datetime.utcnow()
    }
]

users.insert_many(user_docs)

# Torrents
torrent_docs = [
    {
        "title": "Ubuntu Linux ISO",
        "filename": "ubuntu-22.04.torrent",
        "category": "Software",
        "info_hash": "123456789abcdef123456789abcdef",
        "uploaded_by": "admin",
        "created_at": datetime.utcnow()
    },
    {
        "title": "LibreOffice Installer",
        "filename": "libreoffice.torrent",
        "category": "Software",
        "info_hash": "98abcdef98abcdef98abcdef98abcd",
        "uploaded_by": "moderator",
        "created_at": datetime.utcnow()
    },
    {
        "title": "OpenArena Game Files",
        "filename": "openarena.torrent",
        "category": "Games",
        "info_hash": "aff3b92cdef00011ab994fefe123111",
        "uploaded_by": "testuser",
        "created_at": datetime.utcnow()
    }
]

torrents.insert_many(torrent_docs)

# Comments
comment_docs = [
    {
        "torrent_id": "Ubuntu Linux ISO",
        "user_id": "testuser",
        "username": "testuser",
        "text": "Thanks for sharing the ISO!",
        "created_at": datetime.utcnow()
    },
    {
        "torrent_id": "OpenArena Game Files",
        "user_id": "admin",
        "username": "admin",
        "text": "Open-source games rock!",
        "created_at": datetime.utcnow()
    }
]

comments.insert_many(comment_docs)

print("Database seeded successfully!")
