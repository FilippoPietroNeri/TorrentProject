# frontend.py
from flask import Flask, render_template, redirect, request, session, url_for
import requests

app = Flask(__name__)
app.secret_key = "a5b949de4721f135925c7505e4db2529"

BACKEND = "https://fuzzy-robot-jj7jqj59rrhvq5-5001.app.github.dev"

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        r = requests.post(BACKEND + "/api/login", json={
            "username": request.form["username"],
            "password": request.form["password"]
        })

        data = r.json()
        print(r.status_code)
        if r.status_code == 201:
            session["token"] = data["token"]
            return redirect("/dashboard")
        else:
            return render_template("login.html", error=data.get("error"))

    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        r = requests.post(BACKEND + "/api/register", json={
            "username": request.form["username"],
            "password": request.form["password"]
        })

        data = r.json()
        if r.status_code == 201:
            return redirect("/login")
        else:
            return render_template("register.html", error=data.get("error"))
    
    return render_template("register.html")

@app.route("/dashboard")
def dashboard():
    r = requests.get(BACKEND + "/api/torrents")
    torrents = r.json()
    return render_template("dashboard.html", torrents=torrents)

@app.route("/torrent/<id>")
def torrent(id):
    t = requests.get(BACKEND + f"/api/torrents/{id}").json()
    c = requests.get(BACKEND + f"/api/torrents/{id}/comments").json()
    return render_template("torrent.html", torrent=t, comments=c)

@app.route("/upload", methods=["GET", "POST"])
def upload():
    if "token" not in session:
        return redirect("/login")

    if request.method == "POST":
        token = session["token"]
        file = request.files["file"]

        form_data = {
            "title": request.form["title"],
            "category": request.form["category"]
        }

        r = requests.post(
            BACKEND + "/api/torrents/upload",
            headers={"Authorization": f"Bearer {token}"},
            data=form_data,
            files={"file": (file.filename, file.stream, file.mimetype)}
        )

        if r.status_code == 200:
            return redirect("/dashboard")
        else:
            return render_template("upload.html", error=r.json().get("error"))

    return render_template("upload.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


if __name__ == "__main__":
    app.run(port=5000, debug=True)
