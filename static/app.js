/************************************************************
 * SIMPLE SPA ROUTER
 ************************************************************/

const app = document.getElementById("app");
const navbar = document.getElementById("navbar");

// Navigate without page reload
function navigate(path) {
    history.pushState({}, "", path);
    router();
}

window.onpopstate = router;

// Static routes
const routes = {
    "/": renderHome,
    "/login": renderLogin,
    "/register": renderRegister,
    "/dashboard": renderDashboard,
    "/upload": renderUpload,
    "/profile": renderProfile,
    "/moderator": renderModerator,
    "/admin": renderAdmin
};


/************************************************************
 * SESSION + COOKIES + NAVBAR
 ************************************************************/

function setCookie(name, value) {
    document.cookie = `${name}=${value}; path=/`;
}
function deleteCookie(name) {
    document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/;`;
}
function getCookie(name) {
    return document.cookie.split("; ").find(r => r.startsWith(name + "="))?.split("=")[1];
}

async function updateNavbar() {
    const username = getCookie("username");
    const role = getCookie("role");

    navbar.innerHTML = `
        <a href="/" onclick="navigate('/'); return false;">Home</a>
        <a href="/dashboard" onclick="navigate('/dashboard'); return false;">Dashboard</a>

        ${username ? `
            <a href="/upload" onclick="navigate('/upload'); return false;">Upload</a>
        ` : ""}

        ${role === "moderator" || role === "admin" ? `
            <a href="/moderator" onclick="navigate('/moderator'); return false;">Moderator</a>
        ` : ""}

        ${role === "admin" ? `
            <a href="/admin" onclick="navigate('/admin'); return false;">Admin</a>
        ` : ""}

        ${username ? `
            <a href="/profile" onclick="navigate('/profile'); return false;">${username}</a>
            <a href="#" onclick="logout()">Logout</a>
        ` : `
            <a href="/login" onclick="navigate('/login'); return false;">Login</a>
        `}
    `;
}


/************************************************************
 * PROXY API HELPERS
 ************************************************************/

async function api(path, method = "GET", data = null, files = null) {
    let options = { method };

    if (data && !files) {
        options.headers = { "Content-Type": "application/json" };
        options.body = JSON.stringify(data);
    }

    if (files) {
        options.body = files;
    }

    const res = await fetch(`/proxy/${path}`, options);

    try { return await res.json(); }
    catch { return {}; }
}

function paginateButtons(page, totalPages, baseUrl) {
    return `
        <div class="pagination">
            ${page > 1 ? `<button onclick="navigate('${baseUrl}?page=${page - 1}')">Prev</button>` : ""}
            <span>Page ${page} / ${totalPages}</span>
            ${page < totalPages ? `<button onclick="navigate('${baseUrl}?page=${page + 1}')">Next</button>` : ""}
        </div>
    `;
}


/************************************************************
 * PAGES
 ************************************************************/

function renderHome() {
    app.innerHTML = `
        <h2>Welcome to Torrent SPA</h2>
        <p>A modern single-page torrent-sharing interface.</p>
    `;
}


/**************** LOGIN ****************/

function renderLogin() {
    app.innerHTML = `
        <h2>Login</h2>
        <form onsubmit="login(event)">
            <input name="username" placeholder="Username" required><br>
            <input name="password" type="password" placeholder="Password" required><br>
            <button>Login</button>
        </form>
    `;
}

async function login(ev) {
    ev.preventDefault();
    const form = ev.target;

    const res = await fetch("/session/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
            username: form.username.value,
            password: form.password.value
        })
    });

    const data = await res.json();

    if (res.status !== 200) {
        if (data.status === "banned") {
            alert("Your account is banned.\nReason: " + (data.reason || "Rule violation."));
            return;
        }
        alert(data.error || "Login failed");
        return;
    }

    if (data.role === "banned") {
        alert("Your account is banned.");
        return;
    }

    setCookie("username", data.username);
    setCookie("role", data.role);

    navigate("/dashboard");
    updateNavbar();
}


/**************** REGISTER ****************/

function renderRegister() {
    app.innerHTML = `
        <h2>Register</h2>
        <form onsubmit="registerUser(event)">
            <input name="username" placeholder="Username" required><br>
            <input name="password" type="password" placeholder="Password" required><br>
            <button>Register</button>
        </form>
    `;
}

async function registerUser(ev) {
    ev.preventDefault();
    const form = ev.target;

    const data = await api("api/register", "POST", {
        username: form.username.value,
        password: form.password.value
    });

    if (data.message) {
        navigate("/login");
    } else {
        alert(data.error);
    }
}


/**************** DASHBOARD ****************/

async function renderDashboard() {
    const url = new URL(window.location.href);
    const page = url.searchParams.get("page") || 1;
    const search = url.searchParams.get("search") || "";
    const category = url.searchParams.get("category") || "";

    const data = await api(`api/torrents?page=${page}&search=${search}&category=${category}`);

    app.innerHTML = `
        <h2>Torrents</h2>

        <input id="search" placeholder="Search..." value="${search}">

        <select id="category">
            <option value="">All Categories</option>
            <option value="Software" ${category == "Software" ? "selected" : ""}>Software</option>
            <option value="Games" ${category == "Games" ? "selected" : ""}>Games</option>
            <option value="Movies" ${category == "Movies" ? "selected" : ""}>Movies</option>
            <option value="Music" ${category == "Music" ? "selected" : ""}>Music</option>
            <option value="Books" ${category == "Books" ? "selected" : ""}>Books</option>
            <option value="Other" ${category == "Other" ? "selected" : ""}>Other</option>
        </select>

        <button onclick="applyFilters()">Search</button>

        <ul>
            ${data.items.map(t => `
                <li>
                    <a href="/torrent/${t.id}" onclick="navigate('/torrent/${t.id}'); return false;">
                        ${t.title} <small>(${t.category})</small>
                    </a>
                </li>
            `).join("")}
        </ul>

        ${paginateButtons(data.page, data.total_pages, "/dashboard")}
    `;
}

function applyFilters() {
    const search = document.getElementById("search").value;
    const category = document.getElementById("category").value;
    navigate(`/dashboard?search=${search}&category=${category}`);
}


/**************** TORRENT PAGE + RATING SYSTEM ****************/

async function renderTorrent(id) {
    const url = new URL(window.location.href);
    const page = url.searchParams.get("page") || 1;

    const torrent = await api(`api/torrents/${id}`);
    const comments = await api(`api/torrents/${id}/comments?page=${page}`);

    const avgRating = torrent.avgRating ? torrent.avgRating.toFixed(2) : "No ratings yet";

    app.innerHTML = `
        <h2>${torrent.title}</h2>
        <p>Category: ${torrent.category}</p>
        <p>Avg Rating: ⭐ ${avgRating}</p>

        <a class="button" href="/download/${id}">Download .torrent</a>

        <h3>Rate this Torrent</h3>
        <select id="rateSelect">
            <option value="">Rate 1–5</option>
            <option value="1">⭐</option>
            <option value="2">⭐⭐</option>
            <option value="3">⭐⭐⭐</option>
            <option value="4">⭐⭐⭐⭐</option>
            <option value="5">⭐⭐⭐⭐⭐</option>
        </select>
        <button onclick="submitRating('${id}')">Submit</button>

        <h3>Comments</h3>
        ${comments.items.map(c => `
            <div><b>${c.username}</b>: ${c.text}</div>
        `).join("")}

        ${paginateButtons(comments.page, comments.total_pages, `/torrent/${id}`)}

        <h4>Add comment</h4>
        <form onsubmit="postComment(event,'${id}')">
            <textarea name="text" required></textarea><br>
            <button>Post</button>
        </form>
    `;
}

async function submitRating(id) {
    const rating = document.getElementById("rateSelect").value;
    if (!rating) return alert("Select a rating!");

    await api(`api/torrents/${id}/rate`, "POST", {
        rating: parseInt(rating)
    });

    alert("Rating saved!");
    navigate(`/torrent/${id}`);
}

async function postComment(ev, id) {
    ev.preventDefault();
    await api(`api/torrents/${id}/comments`, "POST", {
        text: ev.target.text.value
    });

    navigate(`/torrent/${id}`);
}


/**************** UPLOAD ****************/

function renderUpload() {
    app.innerHTML = `
        <h2>Upload Torrent</h2>
        <form onsubmit="uploadTorrent(event)" enctype="multipart/form-data">
            <input name="title" placeholder="Title" required><br>

            <select name="category" required>
                <option value="Software">Software</option>
                <option value="Games">Games</option>
                <option value="Movies">Movies</option>
                <option value="Music">Music</option>
                <option value="Books">Books</option>
                <option value="Other">Other</option>
            </select><br>

            <input type="file" name="file" required><br>
            <button>Upload</button>
        </form>
    `;
}

async function uploadTorrent(ev) {
    ev.preventDefault();
    const form = ev.target;
    const files = new FormData(form);

    const res = await fetch(`/proxy/api/torrents/upload`, {
        method: "POST",
        body: files
    });

    if (res.status === 200) navigate("/dashboard");
    else alert("Upload failed");
}


/**************** PROFILE ****************/

async function renderProfile() {
    const me = await api("api/me");
    app.innerHTML = `
        <h2>My Profile</h2>
        <p><b>Username:</b> ${me.username}</p>
        <p><b>Role:</b> ${me.role}</p>
    `;
}


/**************** MODERATOR PANEL ****************/

async function renderModerator() {
    const data = await api("api/moderator/overview");

    app.innerHTML = `
        <h2>Moderator Panel</h2>

        <h3>Users</h3>
        ${data.users.map(u => `
            <div>
                ${u.username} (${u.role})
                ${u.role !== "banned" ? 
                    `<button class="danger" onclick="banUser('${u.id}')">Ban</button>` : 
                    `<span style="color:red">BANNED</span>`}
            </div>
        `).join("")}

        <h3>Torrents</h3>
        ${data.torrents.map(t => `
            <div>
                ${t.title} (${t.category})
                <button class="danger" onclick="deleteModeratorTorrent('${t.id}')">Delete</button>
            </div>
        `).join("")}

        <h3>Comments</h3>
        ${data.comments.map(c => `
            <div>
                <b>${c.username}</b>: ${c.text}
                <button class="danger" onclick="deleteModeratorComment('${c.id}')">Delete</button>
            </div>
        `).join("")}
    `;
}

async function banUser(id) {
    await api(`api/moderator/users/${id}/ban`, "POST", {});
    navigate("/moderator");
}
async function deleteModeratorTorrent(id) {
    await api(`api/moderator/torrents/${id}`, "DELETE", {});
    navigate("/moderator");
}
async function deleteModeratorComment(id) {
    await api(`api/moderator/comments/${id}`, "DELETE", {});
    navigate("/moderator");
}


/**************** ADMIN PANEL + ADVANCED STATS ****************/

async function renderAdmin() {
    const users = await api("api/admin/users");
    const torrents = await api("api/admin/torrents");
    const stats = await api("api/admin/stats");
    const adv = await api("api/admin/stats/advanced");

    app.innerHTML = `
        <h2>Admin Panel</h2>

        <h3>Advanced Global Statistics</h3>

        <h4>Top Rated Torrents</h4>
        <ul>
            ${adv.top_rated.map(t => `
                <li>${t.title} — ⭐ ${t.avgRating?.toFixed(2) || "No ratings"}</li>
            `).join("")}
        </ul>

        <h4>Most Downloaded Torrents</h4>
        <ul>
            ${adv.top_downloads.map(t => `
                <li>${t.title} — ${t.downloads} downloads</li>
            `).join("")}
        </ul>

        <h4>Uploads per Category (Last Week)</h4>
        <ul>
            ${adv.uploads_last_week.map(c => `
                <li>${c._id}: ${c.count}</li>
            `).join("")}
        </ul>

        <h4>Popular Categories (Overall)</h4>
        <ul>
            ${adv.popular_categories.map(c => `
                <li>${c._id}: ${c.count}</li>
            `).join("")}
        </ul>

        <hr>

        <h3>User Management</h3>
        ${users.map(u => `
            <div>
                ${u.username} (${u.role})
                <select onchange="changeRole('${u.id}', this.value)">
                    <option value="user" ${u.role=="user"?"selected":""}>User</option>
                    <option value="moderator" ${u.role=="moderator"?"selected":""}>Moderator</option>
                    <option value="admin" ${u.role=="admin"?"selected":""}>Admin</option>
                </select>
                <button class="danger" onclick="deleteAdminUser('${u.id}')">Delete</button>
            </div>
        `).join("")}

        <h3>Torrents</h3>
        ${torrents.map(t => `
            <div>
                ${t.title} (${t.category})
                <button class="danger" onclick="deleteAdminTorrent('${t.id}')">Delete</button>
            </div>
        `).join("")}
    `;
}

async function changeRole(id, role) {
    await api(`api/admin/users/${id}/role`, "POST", { role });
    navigate("/admin");
}
async function deleteAdminUser(id) {
    await api(`api/admin/users/${id}`, "DELETE");
    navigate("/admin");
}
async function deleteAdminTorrent(id) {
    await api(`api/torrents/${id}`, "DELETE");
    navigate("/admin");
}


/**************** LOGOUT ****************/

async function logout() {
    await fetch("/session/logout");
    
    deleteCookie("username");
    deleteCookie("role");

    navigate("/");
    updateNavbar();
}


/************************************************************
 * INITIAL LOAD
 ************************************************************/
async function router() {
    updateNavbar();

    const path = window.location.pathname;

    // Dynamic route: /torrent/:id
    if (path.startsWith("/torrent/")) {
        const id = path.split("/")[2];
        renderTorrent(id);
        return;
    }

    const page = routes[path] || renderHome;
    page();
}

router();
