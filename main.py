import glob
import os
import shutil
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
import yt_dlp

app = FastAPI()
CACHE_DIR = "/tmp/sonyx_cache"
SECRET_COOKIES = "/etc/secrets/cookies.txt"
TMP_COOKIES = "/tmp/cookies.txt"
VIDEO_META = {}
os.makedirs(CACHE_DIR, exist_ok=True)


def get_cookies_file():
    if os.path.exists(SECRET_COOKIES) and os.path.getsize(SECRET_COOKIES) > 0:
        shutil.copyfile(SECRET_COOKIES, TMP_COOKIES)
        return TMP_COOKIES
    cookies_env = os.environ.get("YOUTUBE_COOKIES", "").strip()
    if cookies_env:
        with open(TMP_COOKIES, "w", encoding="utf-8") as f:
            f.write(cookies_env)
        return TMP_COOKIES
    return None


def cleanup_cache(max_files: int = 8):
    files = sorted(glob.glob(f"{CACHE_DIR}/*"), key=os.path.getmtime)
    for f in files[:-max_files]:
        try:
            os.remove(f)
        except OSError:
            pass


def get_mime(path: str) -> str:
    if path.endswith(".m4a"):
        return "audio/mp4"
    if path.endswith(".mp3"):
        return "audio/mpeg"
    return "audio/webm"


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
                title = entry.get("title", "Sin título")
                artist = entry.get("channel") or entry.get("uploader") or "Desconocido"
                VIDEO_META[vid] = f"{title} {artist}"
                results.append({
                    "id": vid,
                    "title": title,
                    "artist": artist,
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
        return FileResponse(path, media_type=get_mime(path))

    url = f"https://www.youtube.com/watch?v={video_id}"
    outtmpl = f"{CACHE_DIR}/{video_id}.%(ext)s"
    cookies_file = get_cookies_file()

    base_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": outtmpl,
        "quiet": True,
        "noplaylist": True,
        "nocheckcertificate": True,
        "geo_bypass": True,
        "source_address": "0.0.0.0",
        "remote_components": ["ejs:github"],
    }

    attempts = []
    if cookies_file:
        attempts.append({**base_opts, "cookiefile": cookies_file})
    attempts.append({
        **base_opts,
        "extractor_args": {"youtube": {"player_client": ["web_embedded", "tv_embedded"]}},
    })

    last_error = None
    path = None

    for opts in attempts:
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                candidate = ydl.prepare_filename(info)
                if os.path.exists(candidate):
                    path = candidate
                    break
                matches = glob.glob(f"{CACHE_DIR}/{video_id}.*")
                if matches:
                    path = matches[0]
                    break
        except Exception as e:
            last_error = e

    # Respaldo automático en SoundCloud si YouTube bloquea la IP de Render
    if not path and video_id in VIDEO_META:
        query = VIDEO_META[video_id]
        sc_opts = {
            "format": "bestaudio/best",
            "outtmpl": outtmpl,
            "quiet": True,
            "noplaylist": True,
            "nocheckcertificate": True,
            "source_address": "0.0.0.0",
        }
        try:
            with yt_dlp.YoutubeDL(sc_opts) as ydl:
                ydl.extract_info(f"scsearch1:{query}", download=True)
                matches = glob.glob(f"{CACHE_DIR}/{video_id}.*")
                if matches:
                    path = matches[0]
        except Exception as e:
            last_error = e

    if not path:
        raise HTTPException(status_code=500, detail=f"yt-dlp error: {last_error}")

    cleanup_cache()
    return FileResponse(path, media_type=get_mime(path))
