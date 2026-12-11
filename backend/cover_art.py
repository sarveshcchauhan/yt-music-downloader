import musicbrainzngs
import requests

# MusicBrainz requires a user agent
musicbrainzngs.set_useragent(
    "YTMusicBatchDownloader",
    "1.0",
    "https://github.com/example/ytmusic-downloader"
)

def get_album_cover_url(artist, title):
    """
    Search MusicBrainz for release matching artist and title,
    then query the Cover Art Archive for the front cover image.
    """
    try:
        # Search recordings or releases
        query = f'recording:"{title}"'
        if artist:
            query += f' AND artist:"{artist}"'

        result = musicbrainzngs.search_recordings(query=query, limit=1)
        recordings = result.get("recording-list", [])

        if not recordings:
            # Fallback: search releases directly
            rel_result = musicbrainzngs.search_releases(query=f'release:"{title}"', limit=1)
            releases = rel_result.get("release-list", [])
            if releases:
                mbid = releases[0]["id"]
                return _fetch_cover_from_mbid(mbid)
            return None

        rec = recordings[0]
        releases = rec.get("release-list", [])
        if releases:
            mbid = releases[0]["id"]
            cover_url = _fetch_cover_from_mbid(mbid)
            if cover_url:
                return cover_url

        return None
    except Exception as e:
        print(f"MusicBrainz search error: {e}")
        return None

def _fetch_cover_from_mbid(mbid):
    """
    Query coverartarchive.org for the release MBID front cover.
    """
    url = f"https://coverartarchive.org/release/{mbid}/front"
    try:
        # Check if front cover exists via HEAD request or direct GET
        resp = requests.head(url, allow_redirects=True, timeout=5)
        if resp.status_code == 200:
            return resp.url
    except Exception:
        pass
    return None
