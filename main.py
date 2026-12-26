from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
import yt_dlp
import requests

app = FastAPI()

@app.get("/")
def health():
    return {"status": "ok"}

@app.get("/search")
def search_songs(q: str = Query(..., min_length=1), limit: int = 50):
    opts = {
        "quiet": True,
        "extract_flat": True,
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch{limit}:{q}", download=False)
            results = []
            for entry in info.get("entries", []):
                if not entry or not entry.get("id"):
                    continue
                vid = entry["id"]
                results.append({
                    "id": vid,
                    "title": entry.get("title", "Sin título"),
                    "artist": entry.get("channel") or entry.get("uploader") or "Desconocido",
                    "duration": entry.get("duration") or 0,
                    "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                })
            return {"results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"search error: {e}")

@app.get("/stream/{video_id}")
def stream_audio(video_id: str):
    url = f"https://www.youtube.com/watch?v={video_id}"
    opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "quiet": True,
        "noplaylist": True,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "extractor_args": {
            "youtube": {
                "player_client": ["android_vr", "tv_embedded", "ios", "web"]
            }
        },
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            audio_url = info["url"]
            ext = info.get("ext", "m4a")
            mime = "audio/mp4" if ext == "m4a" else "audio/webm"
            req_headers = info.get("http_headers", {})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"yt-dlp error: {e}")

    r = requests.get(audio_url, headers=req_headers, stream=True, timeout=30)
    if r.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"Upstream HTTP {r.status_code}")

    resp_headers = {"Accept-Ranges": "bytes"}
    if "Content-Length" in r.headers:
        resp_headers["Content-Length"] = r.headers["Content-Length"]

    return StreamingResponse(
        r.iter_content(chunk_size=65536),
        media_type=mime,
        headers=resp_headers,
    )
