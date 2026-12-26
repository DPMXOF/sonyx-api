from fastapi import FastAPI, HTTPException
import yt_dlp

app = FastAPI()

@app.get("/")
def health():
    return {"status": "ok"}

@app.get("/audio/{video_id}")
def get_audio(video_id: str):
    url = f"https://www.youtube.com/watch?v={video_id}"
    opts = {
        "format": "bestaudio[ext=m4a]/bestaudio",
        "quiet": True,
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return {
                "url": info["url"],
                "ext": info.get("ext", "m4a"),
                "mime": "audio/mp4" if info.get("ext") == "m4a" else "audio/webm",
                "title": info.get("title", ""),
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
