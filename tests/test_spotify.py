"""Spotify link reader: parsing, track lists and the search hand-off."""
import json
import unittest
from unittest import mock

from cbnload.engines import spotify

PLAYLIST_PAYLOAD = {
    "props": {"pageProps": {"state": {"data": {"entity": {
        "type": "playlist",
        "name": "Late Night Drive",
        "coverArt": {"sources": [{"url": "https://i.scdn.co/image/playlist.jpg"}]},
        "trackList": [
            {"uri": "spotify:track:aaaa1111bbbb2222cccc33",
             "title": "Midnight City", "subtitle": "M83", "duration": 243000},
            {"uri": "spotify:track:dddd4444eeee5555ffff66",
             "title": "Nightcall", "subtitle": "Kavinsky", "duration": 258000},
        ],
    }}}}},
    "page": "/playlist/[id]",
}

TRACK_PAYLOAD = {
    "props": {"pageProps": {"state": {"data": {"entity": {
        "type": "track",
        "name": "Never Gonna Give You Up",
        "subtitle": "Rick Astley",
        "duration": 213000,
        "coverArt": {"sources": [{"url": "https://i.scdn.co/image/track.jpg"}]},
    }}}}},
    "page": "/track/[id]",
}


def _page(payload: dict) -> str:
    return (
        '<html><script id="__NEXT_DATA__" type="application/json">'
        + json.dumps(payload) + "</script></html>"
    )


class FakeResponse:
    def __init__(self, text: str = "", status: int = 200, url: str = "") -> None:
        self.text = text
        self.status_code = status
        self.url = url

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300

    def json(self):
        return json.loads(self.text)


class SpotifyLinkTests(unittest.TestCase):
    def test_recognises_links(self):
        for url in (
            "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT",
            "https://open.spotify.com/intl-fa/playlist/37i9dQZF1DXcBWIGoYBM5M?si=abc",
            "spotify:album:1DFixLWuPkv3KT3TnV35m3",
            "https://spotify.link/abcdEFGH",
        ):
            self.assertTrue(spotify.is_spotify(url), url)
        for url in (
            "https://soundcloud.com/odesza/say-my-name-feat-zyra",
            "https://www.youtube.com/watch?v=3BFTio5296w",
            "https://example.com/spotify/track/123",
            "",
        ):
            self.assertFalse(spotify.is_spotify(url), url)

    def test_parse_kind_and_id(self):
        self.assertEqual(
            spotify.parse("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT"),
            ("track", "4cOdK2wGLETKBW3PvgPWqT"))
        self.assertEqual(
            spotify.parse("https://open.spotify.com/intl-de/album/1DFixLWuPkv3KT3TnV35m3?si=1"),
            ("album", "1DFixLWuPkv3KT3TnV35m3"))
        self.assertEqual(
            spotify.parse("spotify:playlist:37i9dQZF1DXcBWIGoYBM5M"),
            ("playlist", "37i9dQZF1DXcBWIGoYBM5M"))

    def test_parse_rejects_a_bare_domain(self):
        with self.assertRaises(spotify.SpotifyError):
            spotify.parse("https://open.spotify.com/")


class SpotifyTrackListTests(unittest.TestCase):
    def test_playlist_rows_keep_artist_and_cover(self):
        entity = PLAYLIST_PAYLOAD["props"]["pageProps"]["state"]["data"]["entity"]
        tracks = spotify._tracks_from_entity(entity)
        self.assertEqual([t["title"] for t in tracks], ["Midnight City", "Nightcall"])
        self.assertEqual(tracks[0]["artists"], "M83")
        self.assertEqual(tracks[0]["cover"], "https://i.scdn.co/image/playlist.jpg")
        self.assertAlmostEqual(tracks[1]["duration"], 258.0)

    def test_query_keeps_artist_once(self):
        self.assertEqual(
            spotify.query_for({"title": "Midnight City", "artists": "M83"}),
            "M83 Midnight City")
        # An artist that already sits in the title is not repeated.
        self.assertEqual(
            spotify.query_for({"title": "M83 - Midnight City", "artists": "M83"}),
            "M83 - Midnight City")

    def test_search_url_is_one_result(self):
        url = spotify.search_url({"title": "Nightcall", "artists": "Kavinsky"})
        self.assertTrue(url.startswith("ytsearch1:"))
        self.assertIn("Kavinsky Nightcall", url)

    def test_picker_rows_are_audio(self):
        entity = PLAYLIST_PAYLOAD["props"]["pageProps"]["state"]["data"]["entity"]
        rows = spotify.playlist_entries({
            "tracks": spotify._tracks_from_entity(entity), "name": "Late Night Drive",
        })
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["index"] for r in rows], [1, 2])
        self.assertTrue(all(r["audio_only"] for r in rows))
        self.assertTrue(all(r["url"].startswith("ytsearch1:") for r in rows))
        self.assertEqual(rows[0]["thumbnail"], "https://i.scdn.co/image/playlist.jpg")


class SpotifyTrackPageTests(unittest.TestCase):
    def test_a_track_page_lists_its_artists(self):
        entity = {
            "type": "track",
            "name": "castles",
            "artists": [{"name": "Lil Peep"}, {"name": "Lil Tracy"}],
            "duration": 189000,
        }
        with mock.patch.object(spotify, "embed_entity", return_value=entity):
            row = spotify._track_page_row("dddd4444eeee5555ffff66", None, 5.0)
        self.assertEqual(row["title"], "castles")
        self.assertEqual(row["artists"], "Lil Peep, Lil Tracy")
        self.assertEqual(spotify.query_for(row), "Lil Peep, Lil Tracy castles")


class SpotifyCollectionTests(unittest.TestCase):
    def _session(self, pages):
        session = mock.MagicMock()

        def get(url, **kwargs):
            for needle, resp in pages.items():
                if needle in url:
                    return resp
            return FakeResponse("", 404)

        session.get.side_effect = get
        return session

    def test_playlist_comes_back_whole(self):
        session = self._session({
            "oembed": FakeResponse(json.dumps({"title": "Late Night Drive"})),
            "embed/playlist": FakeResponse(_page(PLAYLIST_PAYLOAD)),
        })
        with mock.patch.object(spotify, "_session", return_value=session):
            data = spotify.collection("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
        self.assertEqual(data["name"], "Late Night Drive")
        self.assertEqual(len(data["tracks"]), 2)
        self.assertEqual(data["span"], "2 songs")

    def test_the_songs_past_row_100_are_added(self):
        payload = json.loads(json.dumps(PLAYLIST_PAYLOAD))
        payload["props"]["pageProps"]["state"]["settings"] = {
            "session": {"accessToken": "anonymous-token"}}
        new_id = "gggg7777hhhh8888iiii99"
        spclient = {"length": 3, "contents": {"items": [
            {"uri": "spotify:track:dddd4444eeee5555ffff66"},
            {"uri": "spotify:track:" + new_id},
            {"uri": "spotify:track:aaaa1111bbbb2222cccc33"},
        ]}}
        session = self._session({
            "oembed": FakeResponse(json.dumps({"title": "Late Night Drive"})),
            "embed/playlist": FakeResponse(_page(payload)),
            "spclient": FakeResponse(json.dumps(spclient)),
            "embed/track": FakeResponse(_page(TRACK_PAYLOAD)),
        })
        with mock.patch.object(spotify, "_session", return_value=session):
            data = spotify.collection("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
        self.assertEqual(data["span"], "3 songs")
        self.assertEqual([t["title"] for t in data["tracks"]],
                         ["Nightcall", "Never Gonna Give You Up", "Midnight City"])
        self.assertEqual(data["tracks"][1]["artists"], "Rick Astley")

    def test_country_block_is_one_readable_sentence(self):
        session = self._session({
            "oembed": FakeResponse(json.dumps({"title": ""})),
            "embed/playlist": FakeResponse("blocked", 451),
        })
        with mock.patch.object(spotify, "_session", return_value=session):
            with self.assertRaises(spotify.SpotifyError) as caught:
                spotify.collection("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
        self.assertIn("proxy", str(caught.exception))
        self.assertIn("Settings", str(caught.exception))

    def test_single_track_survives_a_blocked_embed(self):
        session = self._session({
            "oembed": FakeResponse(json.dumps({
                "title": "Never Gonna Give You Up",
                "thumbnail_url": "https://i.scdn.co/image/track.jpg",
            })),
            "embed/track": FakeResponse("blocked", 451),
        })
        with mock.patch.object(spotify, "_session", return_value=session):
            data = spotify.collection("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT")
        self.assertEqual(data["tracks"][0]["title"], "Never Gonna Give You Up")
        self.assertEqual(data["span"], "one song")

    def test_single_track_keeps_the_artist_when_the_embed_answers(self):
        session = self._session({
            "oembed": FakeResponse(json.dumps({"title": "Never Gonna Give You Up"})),
            "embed/track": FakeResponse(_page(TRACK_PAYLOAD)),
        })
        with mock.patch.object(spotify, "_session", return_value=session):
            data = spotify.collection("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT")
        self.assertEqual(data["tracks"][0]["artists"], "Rick Astley")
        self.assertEqual(spotify.query_for(data["tracks"][0]),
                         "Rick Astley Never Gonna Give You Up")


if __name__ == "__main__":
    unittest.main()
