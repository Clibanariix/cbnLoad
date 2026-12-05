import os
import re
import json
import time
import glob
import shutil
import threading
import queue
import subprocess
import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from urllib.parse import urlparse

try:
    import yt_dlp
except ImportError:
    raise SystemExit(
        "yt-dlp is not installed. Open CMD and run:\n"
        "python -m pip install -U yt-dlp"
    )

# ============================================================
# CONFIG
# ============================================================
DEFAULT_FFMPEG_DIR = r"C:\Users\Admin\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_DIR = os.path.join(BASE_DIR, "Downloads")
QUEUE_FILE = os.path.join(BASE_DIR, "download_queue.json")
SETTINGS_FILE = os.path.join(BASE_DIR, "app_settings.json")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Catppuccin Mocha palette
C = {
    "crust": "#11111b",
    "mantle": "#181825",
    "base": "#1e1e2e",
    "surface0": "#313244",
    "surface1": "#45475a",
    "surface2": "#585b70",
    "overlay0": "#6c7086",
    "subtext0": "#a6adc8",
    "subtext1": "#bac2de",
    "text": "#cdd6f4",
    "blue": "#89b4fa",
    "lavender": "#b4befe",
    "green": "#a6e3a1",
    "yellow": "#f9e2af",
    "red": "#f38ba8",
    "peach": "#fab387",
    "teal": "#94e2d5",
    "mauve": "#cba6f7",
}

# Runtime state
ui_events = queue.Queue()
tasks = []
playlist_items = []
is_fetching = False
is_downloading = False


def load_settings():
    result = {"ffmpeg_dir": DEFAULT_FFMPEG_DIR}
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            result.update(data)
    except (OSError, json.JSONDecodeError):
        pass
    return result


SETTINGS = load_settings()
FFMPEG_DIR = SETTINGS.get("ffmpeg_dir") or DEFAULT_FFMPEG_DIR


def save_settings():
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump({"ffmpeg_dir": FFMPEG_DIR}, f, ensure_ascii=False, indent=2)
    except OSError as exc:
        log_line(f"Could not save settings: {exc}")


def safe_name(value):
    value = re.sub(r'[<>:"/\\|?*]', "_", str(value or ""))
    value = re.sub(r"\s+", " ", value).strip(" .")
    return (value[:140] or "Untitled")


def executable_path(name):
    candidate = os.path.join(FFMPEG_DIR, name)
    if os.path.isfile(candidate):
        return candidate
    found = shutil.which(name)
    return found if found and os.path.isfile(found) else None


def ffmpeg_ready():
    return bool(executable_path("ffmpeg.exe") or executable_path("ffmpeg"))


def resolved_ffmpeg_dir():
    local_exe = executable_path("ffmpeg.exe") or executable_path("ffmpeg")
    if local_exe:
        return os.path.dirname(local_exe)
    return FFMPEG_DIR


def ffprobe_path():
    return executable_path("ffprobe.exe") or executable_path("ffprobe")


def save_queue():
    try:
        temp_file = QUEUE_FILE + ".tmp"
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(tasks, f, ensure_ascii=False, indent=2)
        os.replace(temp_file, QUEUE_FILE)
    except Exception as exc:
        ui_events.put(("log", f"Could not save queue: {exc}"))


def load_queue():
    global tasks
    try:
        if os.path.isfile(QUEUE_FILE):
            with open(QUEUE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                tasks = data
                # A forced close must not leave a permanently locked queue item.
                for task in tasks:
                    if task.get("status") == "Downloading":
                        task["status"] = "Queued"
                save_queue()
    except Exception as exc:
        messagebox.showwarning("Queue", f"The saved queue could not be loaded:\n{exc}")


def log_line(message):
    ui_events.put(("log", str(message)))


# ============================================================
# YT-DLP / DOWNLOAD INTEGRITY
# ============================================================
def _has_video(fmt):
    return bool(fmt.get("vcodec") and fmt.get("vcodec") != "none")


def _has_audio(fmt):
    return bool(fmt.get("acodec") and fmt.get("acodec") != "none")


def _fmt_height(fmt):
    try:
        return int(fmt.get("height") or 0)
    except (TypeError, ValueError):
        return 0


def _fmt_score(fmt):
    return (
        _fmt_height(fmt),
        float(fmt.get("fps") or 0),
        float(fmt.get("tbr") or 0),
        1 if fmt.get("ext") == "mp4" else 0,
    )


def choose_format(info, max_height):
    """Choose complete media streams under the requested height cap.

    Separate streams are preferred when they provide higher quality. MP4 is
    used only for an MP4 video + M4A audio pair; other codec/container pairs
    are safely muxed into MKV instead of forcing a potentially invalid MP4.
    """
    formats = [f for f in (info.get("formats") or []) if f.get("format_id")]
    videos = [f for f in formats if _has_video(f)]
    audios = [f for f in formats if _has_audio(f) and not _has_video(f)]

    within_cap = [f for f in videos if not _fmt_height(f) or _fmt_height(f) <= max_height]
    if not within_cap:
        known = [_fmt_height(f) for f in videos if _fmt_height(f)]
        if known:
            raise RuntimeError(
                f"No video format is available at or below {max_height}p. "
                f"The lowest listed height is {min(known)}p. Increase the quality limit."
            )
        within_cap = videos

    video_only = [f for f in within_cap if not _has_audio(f)]
    audio_only = audios
    if video_only and audio_only:
        best_video = max(video_only, key=_fmt_score)
        best_audio = max(
            audio_only,
            key=lambda f: (float(f.get("abr") or 0), float(f.get("tbr") or 0),
                           1 if f.get("ext") == "m4a" else 0),
        )
        video_ext = (best_video.get("ext") or "").lower()
        audio_ext = (best_audio.get("ext") or "").lower()
        video_codec = (best_video.get("vcodec") or "").lower()
        audio_codec = (best_audio.get("acodec") or "").lower()
        mp4_video_codecs = ("avc1", "h264", "av01", "hev1", "hvc1", "mp4v", "vp09")
        mp4_audio_codecs = ("mp4a", "aac", "alac", "ac-3", "ec-3", "mp3")
        mp4_compatible = (
            video_ext == "mp4" and audio_ext == "m4a"
            and video_codec.startswith(mp4_video_codecs)
            and audio_codec.startswith(mp4_audio_codecs)
        )
        container = "mp4" if mp4_compatible else "mkv"
        height = _fmt_height(best_video)
        label = f"{height}p" if height else "unknown resolution"
        return f"{best_video['format_id']}+{best_audio['format_id']}", container, label, True

    progressive = [f for f in within_cap if _has_audio(f)]
    if progressive:
        best = max(progressive, key=_fmt_score)
        height = _fmt_height(best)
        label = f"{height}p" if height else "unknown resolution"
        return str(best["format_id"]), None, label, True

    # Some extractors expose only a video format and audio is genuinely absent.
    # Do not pretend it contains audio; keep the video file if that is all offered.
    if within_cap:
        best = max(within_cap, key=_fmt_score)
        height = _fmt_height(best)
        label = f"{height}p video-only" if height else "unknown resolution, video-only"
        return str(best["format_id"]), None, label, False

    raise RuntimeError("yt-dlp did not find a usable video format for this URL.")


def _candidate_paths(info, ydl, postprocessor_paths, folder, started_at):
    candidates = []

    def add(path):
        if isinstance(path, str) and path and path not in candidates:
            candidates.append(path)

    for path in reversed(postprocessor_paths):
        add(path)
    if isinstance(info, dict):
        for key in ("filepath", "_filename"):
            add(info.get(key))
        for item in info.get("requested_downloads") or []:
            if isinstance(item, dict):
                add(item.get("filepath"))
        try:
            prepared = ydl.prepare_filename(info)
            add(prepared)
            stem, _ = os.path.splitext(prepared)
            for ext in (".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".ts", ".flv"):
                add(stem + ext)
        except Exception:
            pass

    # Last-resort discovery for extractors that do not return a final filepath.
    try:
        for path in glob.glob(os.path.join(folder, "*")):
            try:
                if os.path.isfile(path) and os.path.getmtime(path) >= started_at - 2:
                    if not path.endswith((".part", ".ytdl", ".tmp")):
                        add(path)
            except OSError:
                continue
    except OSError:
        pass

    return [p for p in candidates if os.path.isfile(p)]


def verify_media_file(path, require_audio=True, deep_check=True):
    """Check file existence, container readability, packet counts and video stream."""
    if not os.path.isfile(path):
        return False, "The final media file was not found."
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        return False, f"Cannot read the output file: {exc}"
    if size < 256:
        return False, f"Output file is suspiciously small ({size} bytes)."

    probe = ffprobe_path()
    if not probe:
        return False, "ffprobe.exe was not found, so file integrity could not be verified."

    command = [
        probe, "-v", "error", "-count_packets",
        "-show_entries", "format=duration,size:stream=codec_type,nb_read_packets",
        "-of", "json", path,
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", check=False)
    except OSError as exc:
        return False, f"Could not run ffprobe: {exc}"
    if result.returncode != 0:
        detail = (result.stderr or "ffprobe returned an error").strip()
        return False, f"Media container check failed: {detail[:300]}"
    try:
        data = json.loads(result.stdout or "{}")
    except json.JSONDecodeError:
        return False, "ffprobe returned invalid verification data."

    streams = data.get("streams") or []
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    if not video_streams:
        return False, "No video stream was found in the downloaded file."
    if require_audio and not audio_streams:
        return False, "The downloaded file has no audio stream."
    for stream in video_streams + (audio_streams if require_audio else []):
        packets = stream.get("nb_read_packets")
        if packets is not None:
            try:
                if int(packets) <= 0:
                    return False, "The video stream contains no readable packets."
            except (TypeError, ValueError):
                return False, "Could not verify the video packet count."
    raw_duration = (data.get("format") or {}).get("duration")
    if raw_duration not in (None, "", "N/A"):
        try:
            if float(raw_duration) < 0:
                return False, "The media duration is invalid."
        except (TypeError, ValueError):
            pass  # Some extractors do not expose duration; packet checks still apply.

    if deep_check:
        ffmpeg = executable_path("ffmpeg.exe") or executable_path("ffmpeg")
        if not ffmpeg:
            return False, "ffmpeg was not found for the full media check."
        # Decode the whole video/audio stream. This is slower, but catches many
        # decode errors that a container/packet-only check cannot detect.
        decode_command = [
            ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-xerror",
            "-threads", "2", "-i", path,
            "-map", "0:v:0", "-map", "0:a?", "-f", "null", "-",
        ]
        try:
            decoded = subprocess.run(decode_command, capture_output=True, text=True,
                                     encoding="utf-8", errors="replace", check=False)
        except OSError as exc:
            return False, f"Could not run the deep media check: {exc}"
        if decoded.returncode != 0:
            detail = (decoded.stderr or "FFmpeg reported a decoding error").strip()
            return False, f"Full decode check failed: {detail[-350:]}"

    suffix = " · full decode passed" if deep_check else " · packet check passed"
    return True, f"Verified ({size / (1024 * 1024):.1f} MB){suffix}"


class YtLogger:
    def debug(self, message):
        # yt-dlp sends progress chatter here; the progress bar handles that.
        pass

    def warning(self, message):
        log_line(f"yt-dlp warning: {message}")

    def error(self, message):
        log_line(f"yt-dlp error: {message}")


def download_and_verify(task, quality, position, total, deep_check):
    url = task["url"]
    title = task.get("title") or "Video"
    folder = task.get("folder") or DOWNLOAD_DIR
    filename = task.get("filename") or "%(title)s.%(ext)s"
    outtmpl = os.path.join(folder, filename)
    subtitle_choice = task.get("subtitle", "Off")
    os.makedirs(folder, exist_ok=True)

    subtitle_langs = []
    if subtitle_choice == "English":
        subtitle_langs = ["en", "en-US", "en-GB"]
    elif subtitle_choice == "Persian":
        subtitle_langs = ["fa", "fa-IR"]

    started_at = time.time()
    last_error = "Unknown download error"
    for attempt in range(1, 4):
        postprocessor_paths = []
        try:
            ui_events.put(("stage", f"Checking available formats: {title}", 1))
            probe_opts = {
                "quiet": True,
                "no_warnings": False,
                "logger": YtLogger(),
                "noplaylist": True,
                "skip_download": True,
                "socket_timeout": 30,
                "extractor_retries": 5,
            }
            with yt_dlp.YoutubeDL(probe_opts) as probe_ydl:
                info = probe_ydl.extract_info(url, download=False)
            if not isinstance(info, dict):
                raise RuntimeError("No video information was returned by the site.")
            if info.get("entries"):
                entries = [e for e in info.get("entries") or [] if e]
                if not entries:
                    raise RuntimeError("The playlist/page did not contain downloadable videos.")
                info = entries[0]
            format_selector, merge_container, quality_label, expect_audio = choose_format(info, quality)
            log_line(f"Selected format for {title}: {quality_label}; container: {merge_container or 'source'}")

            def progress_hook(data):
                status = data.get("status")
                if status == "downloading":
                    got = data.get("downloaded_bytes", 0) or 0
                    total_bytes = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                    pct = min(99.0, (got / total_bytes * 100)) if total_bytes else 0.0
                    speed = data.get("speed")
                    speed_text = f" — {speed / (1024 * 1024):.2f} MB/s" if speed else ""
                    ui_events.put(("item_progress", pct, position, total, title, speed_text))
                elif status == "finished":
                    ui_events.put(("stage", f"Merging and finalizing: {title}", position))

            def postprocessor_hook(data):
                if data.get("status") == "finished":
                    ui_events.put(("stage", f"Finalizing media: {title}", position))

            def final_file_hook(final_path):
                # yt-dlp calls post_hooks only after all postprocessors and moves.
                if isinstance(final_path, str) and final_path not in postprocessor_paths:
                    postprocessor_paths.append(final_path)

            options = {
                "format": format_selector,
                "ffmpeg_location": resolved_ffmpeg_dir(),
                "outtmpl": outtmpl,
                "noplaylist": True,
                "continuedl": True,
                "nopart": False,
                "overwrites": False,
                "retries": 15,
                "fragment_retries": 25,
                "file_access_retries": 10,
                "extractor_retries": 5,
                "socket_timeout": 30,
                "ignoreerrors": False,
                "quiet": True,
                "no_warnings": False,
                "logger": YtLogger(),
                "progress_hooks": [progress_hook],
                "postprocessor_hooks": [postprocessor_hook],
                "post_hooks": [final_file_hook],
                "fixup": "detect_or_warn",
            }
            if merge_container:
                options["merge_output_format"] = merge_container
            if subtitle_langs:
                options.update({
                    "writesubtitles": True,
                    "writeautomaticsub": True,
                    "subtitleslangs": subtitle_langs,
                    "subtitlesformat": "srt/best",
                    "postprocessors": [
                        {"key": "FFmpegSubtitlesConvertor", "format": "srt"}
                    ],
                })

            ui_events.put(("stage", f"Downloading {position}/{total}: {title}", position))
            with yt_dlp.YoutubeDL(options) as ydl:
                result_info = ydl.extract_info(url, download=True)
                if result_info and result_info.get("entries"):
                    entries = [e for e in result_info.get("entries") or [] if e]
                    result_info = entries[0] if entries else result_info
                candidates = _candidate_paths(result_info or info, ydl, postprocessor_paths,
                                              folder, started_at)

            if not candidates:
                raise RuntimeError("yt-dlp finished, but no final media file could be located.")

            ui_events.put(("stage", f"Verifying downloaded file: {title}", position))
            verification_errors = []
            for candidate in candidates:
                valid, detail = verify_media_file(candidate, require_audio=expect_audio, deep_check=deep_check)
                if valid:
                    return True, candidate, detail
                verification_errors.append(f"{os.path.basename(candidate)}: {detail}")
                # Remove a newly-created invalid final file so a retry is not
                # blocked by yt-dlp seeing it as an already-downloaded file.
                try:
                    if os.path.getmtime(candidate) >= started_at - 2:
                        os.remove(candidate)
                except OSError:
                    pass
            raise RuntimeError("Downloaded file did not pass verification. " + " | ".join(verification_errors[:3]))

        except Exception as exc:
            last_error = str(exc)
            log_line(f"Attempt {attempt}/3 failed — {title}: {last_error}")
            if attempt < 3:
                ui_events.put(("stage", f"Retrying {title} ({attempt + 1}/3)…", position))
                time.sleep(4 * attempt)

    return False, "", last_error


# ============================================================
# GUI - CATPPUCCIN MOCHA
# ============================================================
root = tk.Tk()
root.title("Media Downloader • Catppuccin Mocha")
root.geometry("1160x850")
root.minsize(940, 700)
root.configure(bg=C["base"])

style = ttk.Style()
try:
    style.theme_use("clam")
except tk.TclError:
    pass

style.configure(".", font=("Segoe UI", 10), background=C["base"], foreground=C["text"])
style.configure("TFrame", background=C["base"])
style.configure("Card.TFrame", background=C["mantle"])
style.configure("TLabel", background=C["base"], foreground=C["text"])
style.configure("Muted.TLabel", background=C["base"], foreground=C["subtext0"])
style.configure("Title.TLabel", background=C["base"], foreground=C["text"], font=("Segoe UI Semibold", 21))
style.configure("Subtitle.TLabel", background=C["base"], foreground=C["subtext0"], font=("Segoe UI", 9))
style.configure("Card.TLabelframe", background=C["mantle"], bordercolor=C["surface0"], relief="solid", borderwidth=1)
style.configure("Card.TLabelframe.Label", background=C["mantle"], foreground=C["lavender"], font=("Segoe UI Semibold", 10))
style.configure("TButton", background=C["surface0"], foreground=C["text"], borderwidth=0, padding=(12, 8), focusthickness=0)
style.map("TButton", background=[("active", C["surface1"]), ("disabled", C["mantle"])],
          foreground=[("disabled", C["overlay0"])])
style.configure("Accent.TButton", background=C["blue"], foreground=C["crust"], font=("Segoe UI Semibold", 10))
style.map("Accent.TButton", background=[("active", C["lavender"]), ("disabled", C["surface1"])],
          foreground=[("disabled", C["overlay0"])])
style.configure("Success.TButton", background=C["green"], foreground=C["crust"], font=("Segoe UI Semibold", 10))
style.map("Success.TButton", background=[("active", C["teal"])])
style.configure("Danger.TButton", background=C["surface0"], foreground=C["red"])
style.map("Danger.TButton", background=[("active", C["surface1"])])
style.configure("TEntry", fieldbackground=C["surface0"], foreground=C["text"], insertcolor=C["text"], bordercolor=C["surface1"], padding=8)
style.map("TEntry", fieldbackground=[("focus", C["surface1"])])
style.configure("TCombobox", fieldbackground=C["surface0"], background=C["surface0"], foreground=C["text"], arrowcolor=C["blue"], padding=6)
style.map("TCombobox", fieldbackground=[("readonly", C["surface0"])], foreground=[("readonly", C["text"])],
          selectbackground=[("readonly", C["surface1"])], selectforeground=[("readonly", C["text"])])
style.configure("TCheckbutton", background=C["mantle"], foreground=C["text"])
style.map("TCheckbutton", background=[("active", C["mantle"])], foreground=[("disabled", C["overlay0"])])
style.configure("Treeview", background=C["mantle"], fieldbackground=C["mantle"], foreground=C["text"],
                rowheight=31, bordercolor=C["surface0"], lightcolor=C["surface0"], darkcolor=C["surface0"])
style.map("Treeview", background=[("selected", C["surface1"])], foreground=[("selected", C["text"])])
style.configure("Treeview.Heading", background=C["surface0"], foreground=C["lavender"], relief="flat", padding=8,
                font=("Segoe UI Semibold", 9))
style.map("Treeview.Heading", background=[("active", C["surface1"])])
style.configure("TNotebook", background=C["base"], borderwidth=0, tabmargins=(0, 0, 0, 0))
style.configure("TNotebook.Tab", background=C["mantle"], foreground=C["subtext0"], padding=(17, 10), borderwidth=0)
style.map("TNotebook.Tab", background=[("selected", C["surface0"]), ("active", C["surface1"])],
          foreground=[("selected", C["text"])])
style.configure("Horizontal.TProgressbar", troughcolor=C["surface0"], background=C["blue"], thickness=13, bordercolor=C["surface0"])

root.columnconfigure(0, weight=1)
root.rowconfigure(1, weight=1)

# Header
header = ttk.Frame(root, padding=(22, 16, 22, 8))
header.grid(row=0, column=0, sticky="ew")
header.columnconfigure(0, weight=1)
ttk.Label(header, text="Media Downloader", style="Title.TLabel").grid(row=0, column=0, sticky="w")
ttk.Label(header, text="Download queue  ·  Resume support  ·  Post-download file verification",
          style="Subtitle.TLabel").grid(row=1, column=0, sticky="w", pady=(2, 0))

# Main layout
main = ttk.Frame(root, padding=(18, 8, 18, 10))
main.grid(row=1, column=0, sticky="nsew")
main.columnconfigure(0, weight=1)
main.rowconfigure(1, weight=1)

# Settings card
settings = ttk.LabelFrame(main, text="  DOWNLOAD SETTINGS  ", style="Card.TLabelframe", padding=(12, 10))
settings.grid(row=0, column=0, sticky="ew", pady=(0, 10))
settings.columnconfigure(8, weight=1)
deep_verify_var = tk.BooleanVar(value=True)
quality_var = tk.StringVar(value="480")
subtitle_var = tk.StringVar(value="Off")
ttk.Label(settings, text="Max resolution:", background=C["mantle"]).grid(row=0, column=0, sticky="w")
quality_combo = ttk.Combobox(settings, textvariable=quality_var,
    values=["144", "240", "360", "480", "720", "1080", "1440", "2160"],
    state="readonly", width=8)
quality_combo.grid(row=0, column=1, sticky="w", padx=(8, 20))
ttk.Label(settings, text="Subtitles:", background=C["mantle"]).grid(row=0, column=2, sticky="w")
subtitle_combo = ttk.Combobox(settings, textvariable=subtitle_var,
    values=["Off", "English", "Persian"], state="readonly", width=11)
subtitle_combo.grid(row=0, column=3, sticky="w", padx=(8, 18))
ffmpeg_state = ttk.Label(settings, text="", background=C["mantle"], foreground=C["green"])
ffmpeg_state.grid(row=0, column=4, sticky="w", padx=(0, 10))
ttk.Button(settings, text="Locate FFmpeg", command=lambda: locate_ffmpeg()).grid(row=0, column=5, sticky="e")
ttk.Checkbutton(settings, text="Deep verify", variable=deep_verify_var).grid(row=0, column=6, sticky="w", padx=(12, 0))
ttk.Label(settings, text="Container + audio/video tracks are checked; Deep verify decodes the entire file (more time/CPU).",
          background=C["mantle"], foreground=C["subtext0"]).grid(row=1, column=0, columnspan=6, sticky="w", pady=(9, 0))

# Tabs
notebook = ttk.Notebook(main)
notebook.grid(row=1, column=0, sticky="nsew")
playlist_tab = ttk.Frame(notebook, padding=12)
single_tab = ttk.Frame(notebook, padding=12)
queue_tab = ttk.Frame(notebook, padding=12)
notebook.add(playlist_tab, text="  Playlist  ")
notebook.add(single_tab, text="  Single URL  ")
notebook.add(queue_tab, text="  Queue  ")

# Playlist tab
playlist_tab.columnconfigure(0, weight=1)
playlist_tab.rowconfigure(2, weight=1)
pl_url_var = tk.StringVar()
pl_top = ttk.Frame(playlist_tab)
pl_top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
pl_top.columnconfigure(0, weight=1)
ttk.Entry(pl_top, textvariable=pl_url_var).grid(row=0, column=0, sticky="ew", padx=(0, 9))
fetch_btn = ttk.Button(pl_top, text="Fetch playlist", style="Accent.TButton", command=lambda: fetch_playlist())
fetch_btn.grid(row=0, column=1)
select_all_var = tk.BooleanVar(value=False)
ttk.Checkbutton(playlist_tab, text="Select all videos", variable=select_all_var,
                command=lambda: select_all_playlist()).grid(row=1, column=0, sticky="w", pady=(0, 7))
pl_tree_frame = ttk.Frame(playlist_tab)
pl_tree_frame.grid(row=2, column=0, sticky="nsew")
pl_tree_frame.columnconfigure(0, weight=1)
pl_tree_frame.rowconfigure(0, weight=1)
pl_cols = ("check", "num", "title", "url")
pl_tree = ttk.Treeview(pl_tree_frame, columns=pl_cols, show="headings", selectmode="browse")
for col, label in zip(pl_cols, ("✓", "#", "Video title", "URL")):
    pl_tree.heading(col, text=label)
pl_tree.column("check", width=48, anchor="center", stretch=False)
pl_tree.column("num", width=48, anchor="center", stretch=False)
pl_tree.column("title", width=370)
pl_tree.column("url", width=430)
pl_scroll = ttk.Scrollbar(pl_tree_frame, orient="vertical", command=pl_tree.yview)
pl_tree.configure(yscrollcommand=pl_scroll.set)
pl_tree.grid(row=0, column=0, sticky="nsew")
pl_scroll.grid(row=0, column=1, sticky="ns")
pl_tree.bind("<Button-1>", lambda e: toggle_playlist_check(e))
pl_bottom = ttk.Frame(playlist_tab)
pl_bottom.grid(row=3, column=0, sticky="ew", pady=(10, 0))
pl_status = ttk.Label(pl_bottom, text="Paste a playlist or collection URL to inspect its videos.", style="Muted.TLabel")
pl_status.pack(side="left")
ttk.Button(pl_bottom, text="Add selected to queue", style="Accent.TButton",
           command=lambda: add_playlist_selection()).pack(side="right")

# Single URL tab
single_tab.columnconfigure(0, weight=1)
ttk.Label(single_tab, text="Video URL or direct video-stream URL", font=("Segoe UI Semibold", 11)).grid(row=0, column=0, sticky="w", pady=(8, 5))
single_url_var = tk.StringVar()
single_entry = ttk.Entry(single_tab, textvariable=single_url_var)
single_entry.grid(row=1, column=0, sticky="ew", pady=(0, 10))
ttk.Button(single_tab, text="Add to download queue", style="Accent.TButton",
           command=lambda: add_single_video()).grid(row=2, column=0, sticky="w")
ttk.Label(single_tab,
          text="Uses yt-dlp extractors and its generic extractor. Support depends on the website and the URL.",
          style="Muted.TLabel", wraplength=820).grid(row=3, column=0, sticky="w", pady=(18, 0))

# Queue tab
queue_tab.columnconfigure(0, weight=1)
queue_tab.rowconfigure(1, weight=1)
q_controls = ttk.Frame(queue_tab)
q_controls.grid(row=0, column=0, sticky="ew", pady=(0, 9))
ttk.Button(q_controls, text="Remove selected", style="Danger.TButton",
           command=lambda: remove_queue_selected()).pack(side="left")
ttk.Button(q_controls, text="Clear completed", command=lambda: clear_completed()).pack(side="left", padx=7)
ttk.Button(q_controls, text="Retry failed", command=lambda: retry_failed()).pack(side="left")
start_queue_btn = ttk.Button(q_controls, text="START QUEUE", style="Success.TButton", command=lambda: start_queue())
start_queue_btn.pack(side="right")
queue_tree_frame = ttk.Frame(queue_tab)
queue_tree_frame.grid(row=1, column=0, sticky="nsew")
queue_tree_frame.columnconfigure(0, weight=1)
queue_tree_frame.rowconfigure(0, weight=1)
q_cols = ("status", "title", "kind", "folder")
q_tree = ttk.Treeview(queue_tree_frame, columns=q_cols, show="headings", selectmode="extended")
for col, label in zip(q_cols, ("Status", "Title", "Type", "Folder")):
    q_tree.heading(col, text=label)
q_tree.column("status", width=105, anchor="center", stretch=False)
q_tree.column("title", width=400)
q_tree.column("kind", width=120, anchor="center", stretch=False)
q_tree.column("folder", width=260)
q_scroll = ttk.Scrollbar(queue_tree_frame, orient="vertical", command=q_tree.yview)
q_tree.configure(yscrollcommand=q_scroll.set)
q_tree.grid(row=0, column=0, sticky="nsew")
q_scroll.grid(row=0, column=1, sticky="ns")

# Progress and log panels
progress_card = ttk.LabelFrame(main, text="  DOWNLOAD STATUS  ", style="Card.TLabelframe", padding=(12, 9))
progress_card.grid(row=2, column=0, sticky="ew", pady=(10, 8))
progress_card.columnconfigure(0, weight=1)
global_status = ttk.Label(progress_card, text="Ready", background=C["mantle"])
global_status.grid(row=0, column=0, sticky="w")
overall_bar = ttk.Progressbar(progress_card, maximum=100)
overall_bar.grid(row=1, column=0, sticky="ew", pady=(5, 8))
current_status = ttk.Label(progress_card, text="Current item: —", background=C["mantle"], foreground=C["subtext0"])
current_status.grid(row=2, column=0, sticky="w")
current_bar = ttk.Progressbar(progress_card, maximum=100)
current_bar.grid(row=3, column=0, sticky="ew", pady=(5, 7))
counts_label = ttk.Label(progress_card, text="Queue: 0  ·  Done: 0  ·  Failed: 0  ·  Remaining: 0",
                         background=C["mantle"], foreground=C["subtext1"])
counts_label.grid(row=4, column=0, sticky="w")
log_frame = ttk.LabelFrame(main, text="  ACTIVITY LOG  ", style="Card.TLabelframe", padding=(8, 7))
log_frame.grid(row=3, column=0, sticky="ew")
log_frame.columnconfigure(0, weight=1)
log_box = tk.Text(log_frame, height=5, bg=C["crust"], fg=C["subtext1"], insertbackground=C["text"],
                  selectbackground=C["surface1"], font=("Cascadia Code", 9), relief="flat", padx=9, pady=7,
                  wrap="word", state="disabled")
log_box.grid(row=0, column=0, sticky="ew")


# ============================================================
# GUI HELPERS / QUEUE LOGIC
# ============================================================
def update_ffmpeg_label():
    if ffmpeg_ready() and ffprobe_path():
        ffmpeg_state.configure(text="● FFmpeg + ffprobe ready", foreground=C["green"])
    elif ffmpeg_ready():
        ffmpeg_state.configure(text="● FFmpeg found · ffprobe missing", foreground=C["yellow"])
    else:
        ffmpeg_state.configure(text="● FFmpeg not found", foreground=C["red"])


def locate_ffmpeg():
    global FFMPEG_DIR
    selected = filedialog.askopenfilename(
        title="Select ffmpeg.exe",
        filetypes=[("FFmpeg executable", "ffmpeg.exe"), ("All files", "*.*")],
    )
    if selected:
        FFMPEG_DIR = os.path.dirname(selected)
        save_settings()
        update_ffmpeg_label()
        log_line(f"FFmpeg folder set to: {FFMPEG_DIR}")


def refresh_queue():
    q_tree.delete(*q_tree.get_children())
    for i, task in enumerate(tasks):
        q_tree.insert("", "end", iid=str(i), values=(
            task.get("status", "Queued"), task.get("title", "Untitled"),
            task.get("kind", "Video"), os.path.basename(task.get("folder", "")),
        ))
    counts_label.configure(
        text=(f"Queue: {len(tasks)}  ·  Done: {sum(t.get('status') == 'Done' for t in tasks)}  ·  "
              f"Failed: {sum(t.get('status') == 'Failed' for t in tasks)}  ·  "
              f"Remaining: {sum(t.get('status') in ('Queued', 'Downloading') for t in tasks)}")
    )


def add_task(task):
    task["status"] = "Queued"
    tasks.append(task)
    save_queue()
    refresh_queue()
    log_line(f"Added to queue: {task.get('title')}")


def select_all_playlist():
    value = "☑" if select_all_var.get() else "☐"
    for i in range(len(playlist_items)):
        pl_tree.set(str(i), "check", value)


def toggle_playlist_check(event):
    row = pl_tree.identify_row(event.y)
    col = pl_tree.identify_column(event.x)
    if not row or col != "#1":
        return
    current = pl_tree.set(row, "check")
    pl_tree.set(row, "check", "☐" if current == "☑" else "☑")
    all_checked = bool(playlist_items) and all(
        pl_tree.set(str(i), "check") == "☑" for i in range(len(playlist_items))
    )
    select_all_var.set(all_checked)
    return "break"


def resolve_playlist_entry(entry):
    """Return an actual page URL; never assume every extractor is YouTube."""
    for key in ("webpage_url", "original_url", "url"):
        value = entry.get(key)
        if isinstance(value, str) and value.strip():
            value = value.strip()
            parsed = urlparse(value)
            if parsed.scheme in ("http", "https") and parsed.netloc:
                return value
            if value.startswith("//"):
                return "https:" + value
    extractor = str(entry.get("ie_key") or entry.get("extractor_key") or "").lower()
    video_id = entry.get("id")
    if video_id and "youtube" in extractor:
        return "https://www.youtube.com/watch?v=" + str(video_id)
    return None


def fetch_playlist():
    global is_fetching
    if is_fetching or is_downloading:
        return
    url = pl_url_var.get().strip()
    if not url:
        messagebox.showwarning("Playlist", "Enter a playlist or collection URL.")
        return
    is_fetching = True
    fetch_btn.configure(state="disabled")
    pl_status.configure(text="Reading collection metadata…")
    pl_tree.delete(*pl_tree.get_children())
    select_all_var.set(False)

    def worker():
        try:
            opts = {
                "extract_flat": True,
                "skip_download": True,
                "quiet": True,
                "no_warnings": False,
                "ignoreerrors": True,
                "noplaylist": False,
                "logger": YtLogger(),
                "extractor_retries": 5,
                "socket_timeout": 30,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            if not info:
                raise RuntimeError("The website did not return collection information.")
            playlist_name = safe_name(info.get("title", "Collection"))
            entries = []
            skipped = 0
            for entry in info.get("entries") or []:
                if not entry:
                    continue
                entry_url = resolve_playlist_entry(entry)
                if not entry_url:
                    skipped += 1
                    continue
                entries.append({
                    "title": entry.get("title") or f"Video {len(entries) + 1}",
                    "url": entry_url,
                    "playlist": playlist_name,
                    "index": len(entries) + 1,
                })
            if not entries:
                raise RuntimeError("No usable video URLs were found in this collection.")
            ui_events.put(("playlist_loaded", entries, skipped, playlist_name))
        except Exception as exc:
            ui_events.put(("fetch_error", str(exc)))
        finally:
            ui_events.put(("fetch_finished",))

    threading.Thread(target=worker, daemon=True).start()


def add_playlist_selection():
    if not playlist_items:
        messagebox.showwarning("Playlist", "Fetch a playlist first.")
        return
    chosen = [i for i in range(len(playlist_items)) if pl_tree.set(str(i), "check") == "☑"]
    if not chosen:
        messagebox.showwarning("Playlist", "Select at least one video.")
        return
    for i in chosen:
        item = playlist_items[i]
        folder = os.path.join(DOWNLOAD_DIR, item["playlist"])
        filename = f'{item["index"]:03d} - {safe_name(item["title"])}.%(ext)s'
        add_task({
            "url": item["url"], "title": item["title"], "kind": "Playlist video",
            "folder": folder, "filename": filename, "subtitle": subtitle_var.get(),
            "playlist": item["playlist"],
        })
    pl_status.configure(text=f"Added {len(chosen)} videos to the queue.")
    notebook.select(queue_tab)


def add_single_video():
    url = single_url_var.get().strip()
    if not url:
        messagebox.showwarning("Single URL", "Enter a media or video URL.")
        return
    folder = os.path.join(DOWNLOAD_DIR, "Single Videos")
    add_task({
        "url": url, "title": url, "kind": "Single URL", "folder": folder,
        "filename": "%(title)s.%(ext)s", "subtitle": subtitle_var.get(), "playlist": "",
    })
    single_url_var.set("")
    notebook.select(queue_tab)


def remove_queue_selected():
    if is_downloading:
        messagebox.showinfo("Queue", "Queue items cannot be removed while downloading.")
        return
    ids = sorted((int(i) for i in q_tree.selection()), reverse=True)
    for index in ids:
        if 0 <= index < len(tasks):
            tasks.pop(index)
    save_queue()
    refresh_queue()


def clear_completed():
    global tasks
    if is_downloading:
        messagebox.showinfo("Queue", "Wait until the current queue finishes.")
        return
    tasks = [task for task in tasks if task.get("status") != "Done"]
    save_queue()
    refresh_queue()


def retry_failed():
    if is_downloading:
        return
    count = 0
    for task in tasks:
        if task.get("status") == "Failed":
            task["status"] = "Queued"
            count += 1
    save_queue()
    refresh_queue()
    log_line(f"Moved {count} failed item(s) back to the queue.")


def start_queue():
    global is_downloading
    if is_downloading or is_fetching:
        return
    pending = [task for task in tasks if task.get("status") == "Queued"]
    if not pending:
        messagebox.showinfo("Queue", "There are no queued items.")
        return
    if not ffmpeg_ready() or not ffprobe_path():
        messagebox.showerror(
            "Media tools missing",
            "FFmpeg and ffprobe are required for merging and integrity verification.\n\n"
            "Use 'Locate FFmpeg' and select the ffmpeg.exe file in the bin folder.",
        )
        return
    try:
        quality = int(quality_var.get())
    except ValueError:
        messagebox.showerror("Quality", "Choose a valid maximum resolution.")
        return
    is_downloading = True
    start_queue_btn.configure(state="disabled")
    fetch_btn.configure(state="disabled")
    deep_check = bool(deep_verify_var.get())
    threading.Thread(target=queue_worker, args=(quality, deep_check), daemon=True).start()


def queue_worker(quality, deep_check):
    global is_downloading
    pending_indices = [i for i, task in enumerate(tasks) if task.get("status") == "Queued"]
    total = len(pending_indices)
    done = 0
    failed = 0
    for position, task_index in enumerate(pending_indices, start=1):
        task = tasks[task_index]
        task["status"] = "Downloading"
        save_queue()
        ui_events.put(("queue_refresh",))
        ui_events.put(("overall_progress", (position - 1) / max(total, 1) * 100, position, total, done, failed))
        ok, output_path, detail = download_and_verify(task, quality, position, total, deep_check)
        task["status"] = "Done" if ok else "Failed"
        task["output"] = output_path if ok else ""
        task["last_error"] = "" if ok else detail
        save_queue()
        if ok:
            done += 1
            log_line(f"Verified and saved: {output_path} — {detail}")
        else:
            failed += 1
            log_line(f"FAILED: {task.get('title')} — {detail}")
        ui_events.put(("queue_refresh",))
        ui_events.put(("overall_progress", position / max(total, 1) * 100, position, total, done, failed))

    ui_events.put(("queue_finished", done, failed, total))


# ============================================================
# EVENT LOOP
# ============================================================
def process_events():
    global is_fetching, is_downloading, playlist_items
    try:
        while True:
            event = ui_events.get_nowait()
            kind = event[0]
            if kind == "log":
                log_box.configure(state="normal")
                log_box.insert("end", event[1] + "\n")
                log_box.see("end")
                log_box.configure(state="disabled")
            elif kind == "playlist_loaded":
                playlist_items = event[1]
                skipped = event[2]
                for i, item in enumerate(playlist_items):
                    pl_tree.insert("", "end", iid=str(i), values=("☑", i + 1, item["title"], item["url"]))
                select_all_var.set(bool(playlist_items))
                suffix = f" · {skipped} entries skipped (no page URL provided)" if skipped else ""
                pl_status.configure(text=f"{len(playlist_items)} videos found. All selected by default{suffix}.")
                log_line(f"Collection loaded: {len(playlist_items)} entries; skipped {skipped}.")
            elif kind == "fetch_error":
                messagebox.showerror("Collection error", event[1])
                pl_status.configure(text="Could not read the collection.")
            elif kind == "fetch_finished":
                is_fetching = False
                fetch_btn.configure(state="normal")
            elif kind == "item_progress":
                pct, pos, count, title, speed_text = event[1:]
                current_bar["value"] = pct
                current_status.configure(text=f"Downloading {pos}/{count}: {title}  ·  {pct:.1f}%{speed_text}")
                global_status.configure(text=f"Queue is running · item {pos}/{count}")
            elif kind == "stage":
                current_status.configure(text=event[1])
                current_bar["value"] = 100 if "Verifying" in event[1] or "finalizing" in event[1].lower() else 0
                global_status.configure(text=f"Processing queue · item {event[2]}")
            elif kind == "overall_progress":
                pct, pos, count, done, failed = event[1:]
                overall_bar["value"] = pct
                counts_label.configure(
                    text=f"Queue: {count}  ·  Done: {done}  ·  Failed: {failed}  ·  Remaining: {count - pos}"
                )
            elif kind == "queue_refresh":
                refresh_queue()
            elif kind == "queue_finished":
                done, failed, total = event[1:]
                is_downloading = False
                start_queue_btn.configure(state="normal")
                fetch_btn.configure(state="normal")
                global_status.configure(text="Queue finished")
                current_status.configure(text="Current item: —")
                current_bar["value"] = 0
                overall_bar["value"] = 100
                refresh_queue()
                messagebox.showinfo(
                    "Queue finished",
                    f"Queue finished.\n\nVerified: {done}\nFailed: {failed}\nTotal: {total}\n\n"
                    "Only files that passed the media checks are marked Done.",
                )
    except queue.Empty:
        pass
    root.after(100, process_events)


# Startup
load_queue()
refresh_queue()
update_ffmpeg_label()
root.protocol("WM_DELETE_WINDOW", lambda: on_close())


def on_close():
    if is_downloading:
        answer = messagebox.askyesno(
            "Download is running",
            "A download is still running. Closing now may interrupt it.\n"
            "The queue will be restored on next launch and .part files can resume. Close anyway?",
        )
        if not answer:
            return
    save_queue()
    root.destroy()


root.after(100, process_events)
root.mainloop()
