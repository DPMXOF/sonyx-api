import glob
import os
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
import yt_dlp

app = FastAPI()
CACHE_DIR = "/tmp/sonyx_cache"
os.makedirs(CACHE_DIR, exist_ok=True)


def cleanup_cache(max_files: int = 8):
    files = sorted(glob.glob(f"{CACHE_DIR}/*"), key=os.path.getmtime)
    for f in files[:-max_files]:
        try:
            os.remove(f)
        except OSError:
            pass


@app.get("/")
def health():
    return {"status": "ok"}


@app.get("/search")
def search_songs(q: str = Query(..., min_length=1), limit: int = 50):
    opts = {
        "quiet": True,
        "extract_flat": True,
        "skip_download": True,
        "source_address": "0.0.0.0",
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
    existing = glob.glob(f"{CACHE_DIR}/{video_id}.*")
    if existing:
        path = existing[0]
        mime = "audio/mp4" if path.endswith(".m4a") else "audio/webm"
        return FileResponse(path, media_type=mime)

    url = f"https://www.youtube.com/watch?v={video_id}"
    outtmpl = f"{CACHE_DIR}/{video_id}.%(ext)s"
    opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": outtmpl,
        "quiet": True,
        "noplaylist": True,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "source_address": "0.0.0.0",
        "extractor_args": {
            "youtube": {
                "player_client": ["android_vr", "tv_embedded", "ios", "web"]
            }
        },
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            path = ydl.prepare_filename(info)
            if not os.path.exists(path):
                matches = glob.glob(f"{CACHE_DIR}/{video_id}.*")
                if not matches:
                    raise RuntimeError("Archivo descargado no encontrado")
                path = matches[0]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"yt-dlp error: {e}")

    cleanup_cache()
    mime = "audio/mp4" if path.endswith(".m4a") else "audio/webm"
    return FileResponse(path, media_type=mime)
