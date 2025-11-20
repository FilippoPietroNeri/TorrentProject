from bson import ObjectId
from flask import Flask, request, jsonify, send_file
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

def clean_obj(o):
    """ Recursively convert ObjectId → string for JSON output """
    if isinstance(o, list):
        return [clean_obj(i) for i in o]
    if isinstance(o, dict):
        return {k: clean_obj(v) for k, v in o.items()}
    if isinstance(o, ObjectId):
        return str(o)
    return o

def valid_username(username):
    return bool(re.match(r"^[a-zA-Z0-9_]{3,20}$", username))

def valid_password(password):
    return len(password) >= 6

def validate_torrent_title(title):
    return 3 <= len(title) <= 100

def require_auth(func):
    """Decorator to verify JWT and ensure user is not banned."""
    from functools import wraps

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

        user_db = userCollection.find_one({"_id": ObjectId(request.user["user_id"])})

        if not user_db:
            return jsonify({"error": "User no longer exists"}), 401

        if user_db.get("role") == "banned":
            return jsonify({
                "error": "Your account has been banned.",
                "reason": "Violation of platform rules.",
                "status": "banned"
            }), 403

        request.user_db = user_db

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
        "role": user.get("role"),
        "exp": datetime.now() + timedelta(hours=12) # Questa sessione (JWT) non sarà più valida dopo 12 ore dal login.
    }, SECRET_KEY, algorithm="HS256")

    return jsonify({
        "message": "Login successful",
        "token": token,
        "username": user["username"],
        "role": user.get("role", "user")
    })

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
    """Public list of torrents with pagination, search and category filter"""

    # PAGE
    page = int(request.args.get("page", 1))
    page_size = 10
    skip = (page - 1) * page_size

    # SEARCH
    search = request.args.get("search", "").strip()
    category = request.args.get("category", "").strip()

    query = {}

    if search:
        query["title"] = {"$regex": search, "$options": "i"}

    if category:
        query["category"] = {"$regex": f"^{category}$", "$options": "i"}

    total = torrentsCollection.count_documents(query)
    total_pages = max(1, (total + page_size - 1) // page_size)

    cursor = (
        torrentsCollection.find(query)
        .skip(skip)
        .limit(page_size)
        .sort("created_at", -1)
    )

    items = []
    for t in cursor:
        items.append({
            "id": str(t["_id"]),
            "title": t["title"],
            "category": t.get("category", "Unknown"),
            "uploaded_by": t.get("uploaded_by"),
            "created_at": t.get("created_at")
        })

    return jsonify({
        "items": items,
        "page": page,
        "total_pages": total_pages
    })


@app.get("/api/torrents/<id>")
def get_torrent(id):
    torrent = torrentsCollection.find_one({"_id": ObjectId(id)})
    if not torrent:
        return jsonify({"error": "Torrent not found"}), 404

    torrent["id"] = str(torrent["_id"])
    del torrent["_id"]

    ratings = torrent.get("ratings", [])

    for r in ratings:
        if isinstance(r.get("user_id"), ObjectId):
            r["user_id"] = str(r["user_id"])

    if ratings:
        avg_rating = sum(r["rating"] for r in ratings) / len(ratings)
    else:
        avg_rating = None

    torrent["avgRating"] = avg_rating
    return jsonify(torrent)


@app.delete("/api/torrents/<id>")
@require_auth
@require_role(["admin", "moderator"])
def delete_torrent(id):
    t = torrentsCollection.find_one({"_id": ObjectId(id)})
    if not t:
        return jsonify({"error": "Torrent not found"}), 404

    try:
        filepath = os.path.join(UPLOAD_FOLDER, t["filename"])
        if os.path.exists(filepath):
            os.remove(filepath)
    except:
        pass

    torrentsCollection.delete_one({"_id": ObjectId(id)})
    commentsCollection.delete_many({"torrent_id": id})

    return jsonify({"message": "Torrent and related comments deleted"})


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
        "ratings": [],        
        "downloads": 0,      
    }

    result = torrentsCollection.insert_one(torrent)

    return jsonify({
        "message": "Torrent metadata uploaded",
        "torrent_id": str(result.inserted_id)
    })

@app.post("/api/torrents/<id>/rate")
@require_auth
def rate_torrent(id):
    data = request.json or {}
    rating = int(data.get("rating", 0))

    if rating < 1 or rating > 5:
        return jsonify({"error": "Rating must be 1–5"}), 400

    user_id = request.user["user_id"]

    t = torrentsCollection.find_one({"_id": ObjectId(id)})
    if not t:
        return jsonify({"error": "Torrent not found"}), 404

    torrentsCollection.update_one(
        {"_id": ObjectId(id)},
        {"$pull": {"ratings": {"user_id": user_id}}}
    )

    torrentsCollection.update_one(
        {"_id": ObjectId(id)},
        {"$push": {"ratings": {"user_id": user_id, "rating": rating}}}
    )

    return jsonify({"message": "Rating saved"})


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
    """Return paginated comments for a torrent."""
    
    page = int(request.args.get("page", 1))
    page_size = 5
    skip = (page - 1) * page_size

    # Query
    query = {"torrent_id": id}
    total = commentsCollection.count_documents(query)
    total_pages = max(1, (total + page_size - 1) // page_size)

    cursor = (
        commentsCollection.find(query)
        .sort("created_at", -1)
        .skip(skip)
        .limit(page_size)
    )

    items = []
    for c in cursor:
        items.append({
            "id": str(c["_id"]),
            "username": c["username"],
            "text": c["text"],
            "created_at": c["created_at"]
        })

    return jsonify({
        "items": items,
        "page": page,
        "total_pages": total_pages
    })

# Search Handler Routes

@app.get("/api/search")
def search():
    q = request.args.get("q", "").lower().strip()
    if not q:
        return jsonify([])

    results = torrentsCollection.find({"title": {"$regex": q, "$options": "i"}})

    output = [{"id": str(t["_id"]), "title": t["title"]} for t in results]
    return jsonify(output)


# ADMIN SECTION

@app.get("/api/admin/users")
@require_auth
@require_role(["admin"])
def admin_get_users():
    users = []
    for u in userCollection.find():
        users.append({
            "id": str(u["_id"]),
            "username": u["username"],
            "role": u.get("role", "user"),
            "created_at": u.get("created_at")
        })
    return jsonify(users)

@app.get("/api/admin/torrents")
@require_auth
@require_role(["admin"])
def admin_get_torrents():
    torrents = []
    for t in torrentsCollection.find():
        torrents.append({
            "id": str(t["_id"]),
            "title": t["title"],
            "category": t.get("category", ""),
            "uploaded_by": t.get("uploaded_by"),
            "created_at": t.get("created_at")
        })
    return jsonify(torrents)

@app.delete("/api/admin/users/<user_id>")
@require_auth
@require_role(["admin"])
def admin_delete_user(user_id):
    userCollection.delete_one({"_id": ObjectId(user_id)})
    torrentsCollection.delete_many({"uploaded_by": user_id})
    commentsCollection.delete_many({"user_id": user_id})
    
    return jsonify({"message": "User and all related data removed"})

@app.post("/api/admin/users/<user_id>/role")
@require_auth
@require_role(["admin"])
def admin_change_role(user_id):
    data = request.json or {}
    new_role = data.get("role")

    if new_role not in ["user", "moderator", "admin"]:
        return jsonify({"error": "Invalid role"}), 400

    userCollection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"role": new_role}}
    )

    return jsonify({"message": f"User role updated to {new_role}"})

@app.get("/api/admin/stats")
@require_auth
@require_role(["admin"])
def admin_stats():
    return jsonify({
        "total_users": userCollection.count_documents({}),
        "total_torrents": torrentsCollection.count_documents({}),
        "total_comments": commentsCollection.count_documents({})
    })

@app.get("/api/moderator/overview")
@require_auth
@require_role(["moderator", "admin"])
def moderator_overview():
    # Users except admins
    users = []
    for u in userCollection.find({"role": {"$ne": "admin"}}):
        users.append({
            "id": str(u["_id"]),
            "username": u["username"],
            "role": u.get("role"),
        })

    # Torrents
    torrents = []
    for t in torrentsCollection.find():
        torrents.append({
            "id": str(t["_id"]),
            "title": t["title"],
            "uploaded_by": t["uploaded_by"],
            "category": t.get("category")
        })

    # Comments
    comments = []
    for c in commentsCollection.find().limit(100):
        comments.append({
            "id": str(c["_id"]),
            "username": c["username"],
            "text": c["text"],
            "torrent_id": c["torrent_id"]
        })

    return jsonify({
        "users": users,
        "torrents": torrents,
        "comments": comments
    })

@app.post("/api/moderator/users/<user_id>/ban")
@require_auth
@require_role(["moderator", "admin"])
def moderator_ban_user(user_id):
    target = userCollection.find_one({"_id": ObjectId(user_id)})
    if not target:
        return jsonify({"error": "User not found"}), 404
    if target["role"] == "admin":
        return jsonify({"error": "Cannot ban admin users"}), 403

    userCollection.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"role": "banned"}}
    )

    return jsonify({"message": "User banned successfully"})

@app.delete("/api/moderator/comments/<comment_id>")
@require_auth
@require_role(["moderator", "admin"])
def moderator_delete_comment(comment_id):
    commentsCollection.delete_one({"_id": ObjectId(comment_id)})
    return jsonify({"message": "Comment removed"})

@app.delete("/api/moderator/torrents/<torrent_id>")
@require_auth
@require_role(["moderator", "admin"])
def moderator_delete_torrent(torrent_id):

    t = torrentsCollection.find_one({"_id": ObjectId(torrent_id)})
    if not t:
        return jsonify({"error": "Torrent not found"}), 404

    filepath = os.path.join(UPLOAD_FOLDER, t["filename"])
    if os.path.exists(filepath):
        os.remove(filepath)

    torrentsCollection.delete_one({"_id": ObjectId(torrent_id)})
    commentsCollection.delete_many({"torrent_id": torrent_id})

    return jsonify({"message": "Torrent and comments removed"})

@app.get("/api/admin/stats/advanced")
@require_auth
@require_role(["admin"])
def admin_advanced_stats():
    top_rated = torrentsCollection.aggregate([
        {"$addFields": {"avgRating": {"$avg": "$ratings.rating"}}},
        {"$sort": {"avgRating": -1}},
        {"$limit": 10}
    ])
    top_rated = list(top_rated)

    top_downloads = torrentsCollection.find().sort("downloads", -1).limit(10)
    top_downloads = [ { "title": t["title"], "downloads": t["downloads"] } for t in top_downloads ]

    one_week_ago = datetime.now() - timedelta(days=7)
    uploads_per_category = torrentsCollection.aggregate([
        {"$match": {"created_at": {"$gte": one_week_ago}}},
        {"$group": {"_id": "$category", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}}
    ])
    uploads_per_category = list(uploads_per_category)

    popular_categories = torrentsCollection.aggregate([
        {"$group": {"_id": "$category", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}}
    ])
    popular_categories = list(popular_categories)

    return jsonify({
        "top_rated": clean_obj(top_rated),
        "top_downloads": clean_obj(top_downloads),
        "uploads_last_week": clean_obj(uploads_per_category),
        "popular_categories": clean_obj(popular_categories)
    })


@app.get("/api/torrents/<id>/download")
@require_auth
def download_torrent(id):
    """Allow logged-in users to download the original .torrent file."""

    torrent = torrentsCollection.find_one({"_id": ObjectId(id)})
    if not torrent:
        return jsonify({"error": "Torrent not found"}), 404

    filename = torrent["filename"]
    filepath = os.path.join(UPLOAD_FOLDER, filename)

    if not os.path.exists(filepath):
        return jsonify({"error": "File not found on server"}), 404

    torrentsCollection.update_one(
        {"_id": ObjectId(id)},
        {"$inc": {"downloads": 1}}
    )

    return send_file(
        filepath,
        as_attachment=True,
        download_name=filename,
        mimetype="application/x-bittorrent"
    )


if __name__ == "__main__":
    app.run(port=5001, debug=True)