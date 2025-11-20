from flask import Flask, render_template, request, session, redirect, send_from_directory, Response
import requests

app = Flask(__name__)
app.secret_key = "CHANGE_ME"

BACKEND = "https://fuzzy-robot-jj7jqj59rrhvq5-5001.app.github.dev"

@app.after_request
def add_header(response):
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.route("/")
def index():
    return render_template("index.html")

@app.route('/<path:path>')
def catch_all(path):
    return render_template("index.html")

@app.route("/static/<path:path>")
def static_files(path):
    return send_from_directory("static", path)

@app.route("/proxy/<path:path>", methods=["GET", "POST", "PUT", "DELETE"])
def proxy(path):
    token = session.get("token")

    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    # GET
    if request.method == "GET":
        r = requests.get(f"{BACKEND}/{path}", headers=headers, params=request.args)
        return Response(r.content, status=r.status_code, headers=r.headers.items())

    # POST
    elif request.method == "POST":
        if request.files:
            files = {name: (file.filename, file.stream, file.mimetype) for name, file in request.files.items()}
            r = requests.post(f"{BACKEND}/{path}", headers=headers, data=request.form, files=files)
        else:
            r = requests.post(f"{BACKEND}/{path}", headers=headers, json=request.get_json())
        return Response(r.content, status=r.status_code, headers=r.headers.items())

    # PUT
    elif request.method == "PUT":
        r = requests.put(f"{BACKEND}/{path}", headers=headers, json=request.get_json())
        return Response(r.content, status=r.status_code, headers=r.headers.items())

    # DELETE
    elif request.method == "DELETE":
        r = requests.delete(f"{BACKEND}/{path}", headers=headers)
        return Response(r.content, status=r.status_code, headers=r.headers.items())

@app.route("/download/<torrent_id>")
def download(torrent_id):
    token = session.get("token")
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    r = requests.get(f"{BACKEND}/api/torrents/{torrent_id}/download",
                     headers=headers, stream=True)

    response = Response(r.content, status=r.status_code)
    response.headers["Content-Disposition"] = r.headers.get("Content-Disposition")
    response.headers["Content-Type"] = r.headers.get("Content-Type")
    return response

@app.post("/session/login")
def session_login():
    data = request.get_json()
    r = requests.post(f"{BACKEND}/api/login", json=data)
    data = r.json()

    if r.status_code == 200:
        session["token"] = data["token"]
        session["role"] = data["role"]
        session["username"] = data["username"]

    return data, r.status_code


@app.get("/session/logout")
def session_logout():
    session.clear()
    return {"message": "Logged out"}


if __name__ == "__main__":
    app.run(port=5000, debug=True)
