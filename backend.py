from bson import ObjectId
from flask import Flask, request, jsonify
from pymongo import MongoClient
from werkzeug.security import generate_password_hash, check_password_hash
import jwt
from datetime import datetime, timedelta
import re
from functools import wraps
import os

try:
    import bencodepy
except:
    bencodepy = None

app = Flask(__name__)

# Secret key molto importante per la sicurezza della nostra password
SECRET_KEY = "a5b949de4721f135925c7505e4db2529"

client = MongoClient(
    "mongodb+srv://nerifilippo_db_user:PGN6X5mTRprEaZI3@cluster0.w2vaerq.mongodb.net/"
)
db = client["verificatorrent"]

userCollection = db["users"]
commentsCollection = db["comments"]
torrentsCollection = db["torrents"]

def valid_username(username):
    return bool(re.match(r"^[a-zA-Z0-9_]{3,20}$", username))

def valid_password(password):
    return len(password) >= 6

def validate_torrent_title(title):
    return 3 <= len(title) <= 100

def require_auth(func):
    """Decorator to verify JWT"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not token:
            return jsonify({"error": "Missing token"}), 401
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
            request.user = payload
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token expired"}), 401
        except Exception:
            return jsonify({"error": "Invalid token"}), 401

        return func(*args, **kwargs)
    return wrapper

def require_role(role):
    """Role-based access"""
    def decorator(func):
        from functools import wraps

        @wraps(func)
        def wrapper(*args, **kwargs):
            if request.user.get("role") not in role:
                return jsonify({"error": "You do not have permission"}), 403
            return func(*args, **kwargs)

        return wrapper
    return decorator

@app.post('/api/register')
def registerFunc():
    data = request.json or {}

    username = data.get("username", "").strip().lower()
    password = data.get("password", "").strip()

    if not valid_username(username):
        return jsonify({"error": "Invalid username. Only letters, numbers, underscores. (3-20 chars)"}), 400

    if not valid_password(password):
        return jsonify({"error": "Password must be at least 6 characters."}), 400

    if userCollection.find_one({"username": username}):
        return jsonify({"error": "Username already taken"}), 400
    
    hashedPwd = generate_password_hash(password)
    userCollection.insert_one({
        "username": username,
        "password": hashedPwd,
        "role": "user",
        "created_at": datetime.now()
    })

    return jsonify({"message": "User registered successfully"}), 201

@app.post("/api/login")
def loginFunc():
    data = request.json or {}

    username = data.get("username", "").strip().lower()
    password = data.get("password", "").strip()

    user = userCollection.find_one({"username": username})
    if (not user) or (not check_password_hash(user["password"], password)):
        return jsonify({"error": "Invalid username or password"}), 401

    token = jwt.encode({
        "user_id": str(user["_id"]),
        "username": user["username"],
        "role": user.get("role", "user"),
        "exp": datetime.now() + timedelta(hours=12) # Questa sessione (JWT) non sarà più valida dopo 12 ore dal login.
    }, SECRET_KEY, algorithm="HS256")

    return jsonify({"message": "Login successful", "token": token}), 201

@app.get('/api/@me')
@require_auth
def meFunc():
    return jsonify({
        "username": request.user["username"],
        "role": request.user["role"]
    })

# Torrents Handling Routes

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

@app.get("/api/torrents")
def list_torrents():
    """List all torrents (public)"""
    data = []
    for t in torrentsCollection.find():
        data.append({
            "id": str(t["_id"]),
            "title": t["title"],
            "category": t.get("category", "Unknown"),
            "uploaded_by": t.get("uploaded_by"),
            "created_at": t["created_at"]
        })
    return jsonify(data)

@app.get("/api/torrents/<id>")
def get_torrent(id):
    torrent = torrentsCollection.find_one({"_id": ObjectId(id)})
    if not torrent:
        return jsonify({"error": "Torrent not found"}), 404

    torrent["id"] = str(torrent["_id"])
    del torrent["_id"]
    return jsonify(torrent)

@app.delete("/api/torrents/<id>")
@require_auth
@require_role(["admin", "moderator"])
def delete_torrent(id):
    torrentsCollection.delete_one({"_id": ObjectId(id)})
    commentsCollection.delete_many({"torrent_id": id})
    return jsonify({"message": "Torrent removed"})

@app.post("/api/torrents/upload")
@require_auth
def upload_torrent():
    """Upload .torrent metadata file + save info"""
    if "file" not in request.files:
        return jsonify({"error": "Missing file"}), 400

    file = request.files["file"]
    title = request.form.get("title", "").strip()
    category = request.form.get("category", "").strip()

    if not validate_torrent_title(title):
        return jsonify({"error": "Title must be between 3 and 100 characters"}), 400

    # Save file
    filepath = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(filepath)

    # Parse .torrent metadata if library is available
    info_hash = None
    if bencodepy:
        try:
            raw = bencodepy.decode_from_file(filepath)
            info = raw[b"info"]
            info_hash = str(abs(hash(repr(info))))  # simplified hash for demo
        except Exception:
            info_hash = None

    torrent = {
        "title": title,
        "filename": file.filename,
        "category": category,
        "info_hash": info_hash,
        "uploaded_by": request.user["user_id"],
        "created_at": datetime.now(),
    }

    result = torrentsCollection.insert_one(torrent)

    return jsonify({
        "message": "Torrent metadata uploaded",
        "torrent_id": str(result.inserted_id)
    })

# Comments Handler Routes

@app.post("/api/torrents/<id>/comments")
@require_auth
def add_comment(id):
    data = request.json or {}
    text = data.get("text", "").strip()

    if len(text) < 1:
        return jsonify({"error": "Comment cannot be empty"}), 400

    comment = {
        "torrent_id": id,
        "user_id": request.user["user_id"],
        "username": request.user["username"],
        "text": text,
        "created_at": datetime.now()
    }

    commentsCollection.insert_one(comment)
    return jsonify({"message": "Comment posted"})


@app.get("/api/torrents/<id>/comments")
def get_comments(id):
    comments = []
    for c in commentsCollection.find({"torrent_id": id}).sort("created_at", -1):
        comments.append({
            "id": str(c["_id"]),
            "username": c["username"],
            "text": c["text"],
            "created_at": c["created_at"]
        })
    return jsonify(comments)

# Search Handler Routes

@app.get("/api/search")
def search():
    q = request.args.get("q", "").lower().strip()
    if not q:
        return jsonify([])

    results = torrentsCollection.find({"title": {"$regex": q, "$options": "i"}})

    output = [{"id": str(t["_id"]), "title": t["title"]} for t in results]
    return jsonify(output)


if __name__ == "__main__":
    app.run(port=5001, debug=True)