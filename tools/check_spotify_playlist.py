"""Live check: read a Spotify playlist and count the songs (temporary tool)."""

from __future__ import annotations

import sys

from cbnload.engines import spotify


def main(url: str) -> int:
    data = spotify.collection(url, timeout=25)
    tracks = data.get("tracks") or []
    print(f"name={data.get('name')!r} span={data.get('span')!r} rows={len(tracks)}")
    for index, track in enumerate(tracks[95:], start=96):
        print(f"  {index:3d}. {track.get('artists')} - {track.get('title')}")
    return 0 if len(tracks) > 100 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
