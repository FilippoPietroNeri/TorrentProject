async function postComment(torrentId) {
    const text = document.getElementById("commentText").value;
    const token = "{{ session.token }}";

    const res = await fetch(`https://fuzzy-robot-jj7jqj59rrhvq5-5001.app.github.dev/api/torrents/${torrentId}/comments`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + token
        },
        body: JSON.stringify({ text })
    });

    if (res.status === 200) {
        location.reload();
    } else {
        alert("Error posting comment");
    }
}
