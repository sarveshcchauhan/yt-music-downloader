import yt_dlp
import os

URL = "https://www.youtube.com/watch?v=aqz-KE-bpKQ" # Just a sample
DOWNLOAD_DIR = "test_downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

def hook(d):
    print(f"Status: {d.get('status')}, Progress: {d.get('_percent_str', '0%')}")

opts = {
    "format": "bestaudio[ext=m4a]/bestaudio/best",
    "outtmpl": os.path.join(DOWNLOAD_DIR, "%(title)s.%(ext)s"),
    "progress_hooks": [hook],
}

print("Starting test download...")
try:
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([URL])
    print("Success")
except Exception as e:
    print(f"Error: {e}")
