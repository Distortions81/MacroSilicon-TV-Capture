import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk, GLib, GdkPixbuf
import os, sys, signal, subprocess as sp, datetime, time, pathlib, threading, queue

OBS_URL = "udp://127.0.0.1:23045"
audio, mute = sys.argv[1:]
folder = pathlib.Path.home() / "Videos"
folder.mkdir(exist_ok=True)


def path(ext):
    return folder / datetime.datetime.now().strftime("SD-%Y%m%d-%H%M%S-%f." + ext)


win = Gtk.Window(title="SD Capture")
win.set_resizable(False)
win.set_icon_from_file(str(pathlib.Path(__file__).with_name("sd-capture.svg")))
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
win.add(box)
picture = Gtk.Image()
picture.set_size_request(640, 480)
box.pack_start(picture, True, True, 0)
bar = Gtk.Box(spacing=8, margin=9)
box.pack_start(bar, False, False, 0)
rec = Gtk.Button(label="Record")
snap = Gtk.Button(label="Snapshot")
status = Gtk.Label(label="Waiting for video…")
obs = Gtk.ToggleButton(label="OBS feed")
obs.set_tooltip_text(f"Send to {OBS_URL} on this computer")
obs.set_sensitive(False)
feed = None
copy_button = Gtk.Button(label="Copy OBS URL")
copy_button.set_tooltip_text(f"Copy {OBS_URL} for an OBS Media Source")
reset_id = None


def reset_copy():
    global reset_id
    reset_id = None
    copy_button.set_label("Copy OBS URL")
    return False


def copy_url(button):
    global reset_id
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    clipboard.set_text(OBS_URL, -1)
    clipboard.store()
    button.set_label("Copied!")
    if reset_id is not None:
        GLib.source_remove(reset_id)
    reset_id = GLib.timeout_add(1800, reset_copy)


copy_button.connect("clicked", copy_url)
status.set_ellipsize(3)
status.set_max_width_chars(26)
for w in [rec, snap, obs, copy_button, status]:
    bar.pack_start(w, w is status, True, 0)
rec.set_sensitive(False)
snap.set_sensitive(False)
latest = None
recording = None
closing = False
monitor = None
if audio and mute != "--mute":
    monitor = sp.Popen(
        [
            "gst-launch-1.0",
            "-q",
            "pulsesrc",
            "device=" + audio,
            "!",
            "queue",
            "!",
            "audioconvert",
            "!",
            "audioresample",
            "!",
            "volume",
            "volume=0.2",
            "!",
            "pulsesink",
        ],
        stdin=sp.DEVNULL,
    )


def save_still(*args):
    if latest:
        p = path("jpg")
        try:
            p.write_bytes(latest)
            status.set_text("Saved " + p.name)
        except OSError as e:
            status.set_text(str(e))


def finished(p, ok):
    global recording
    recording = None
    rec.set_label("Record")
    rec.set_sensitive(True)
    status.set_text(("Saved " if ok else "Recording failed: ") + p.name)
    if closing:
        Gtk.main_quit()
    return False


def encode(q, p):
    args = [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-n",
        "-thread_queue_size",
        "256",
        "-use_wallclock_as_timestamps",
        "1",
        "-f",
        "mjpeg",
        "-framerate",
        "25",
        "-probesize",
        "32768",
        "-analyzeduration",
        "1",
        "-i",
        "pipe:0",
    ]
    if audio:
        args += [
            "-thread_queue_size",
            "256",
            "-f",
            "pulse",
            "-sample_rate",
            "48000",
            "-channels",
            "2",
            "-i",
            audio,
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
        ]
    if p is None:
        args += [
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-tune",
            "zerolatency",
            "-g",
            "25",
            "-bf",
            "0",
            "-muxdelay",
            "0",
            "-f",
            "mpegts",
            OBS_URL + "?pkt_size=1316",
        ]
    else:
        args += [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-fps_mode",
            "vfr",
            "-movflags",
            "+faststart",
            str(p),
        ]
    ok = False
    try:
        with sp.Popen(args, stdin=sp.PIPE) as proc:
            while True:
                frame = q.get()
                if frame is None:
                    break
                proc.stdin.write(frame)
                proc.stdin.flush()
            proc.stdin.close()
            try:
                ok = proc.wait(timeout=8) == 0
            except sp.TimeoutExpired:
                proc.terminate()
    except OSError as e:
        print(e, file=sys.stderr)
    if p is None:
        GLib.idle_add(feed_finished, ok)
    else:
        GLib.idle_add(finished, p, ok)


def feed_finished(ok):
    global feed
    feed = None
    obs.set_active(False)
    obs.set_sensitive(True)
    status.set_text("OBS feed stopped" if ok else "OBS feed failed")
    return False


def feed_toggle(button):
    global feed
    if button.get_active():
        feed = queue.Queue()
        threading.Thread(target=encode, args=(feed, None)).start()
        status.set_text(OBS_URL)
    elif feed is not None:
        button.set_sensitive(False)
        feed.put(None)


def toggle(*args):
    global recording, started
    if not rec.get_sensitive():
        return
    if recording is None:
        recording = queue.Queue()
        started = time.monotonic()
        threading.Thread(target=encode, args=(recording, path("mp4"))).start()
        rec.set_label("Stop recording")
        status.set_text("Recording…")
    else:
        rec.set_sensitive(False)
        recording.put(None)
        status.set_text("Saving…")


def close(*args):
    global closing
    closing = True
    obs.set_active(False)
    if recording is not None:
        if rec.get_sensitive():
            toggle()
    else:
        Gtk.main_quit()
    return True


buf = bytearray()


def read_frame(fd, cond):
    global latest
    data = os.read(fd, 65536)
    if not data:
        close()
        return False
    buf.extend(data)
    while True:
        start = buf.find(b"\xff\xd8")
        if start < 0:
            del buf[:-1]
            break
        if start:
            del buf[:start]
        end = buf.find(b"\xff\xd9", 2)
        if end < 0:
            if len(buf) > 2000000:
                del buf[:2]
            break
        frame = bytes(buf[: end + 2])
        del buf[: end + 2]
        try:
            loader = GdkPixbuf.PixbufLoader.new_with_type("jpeg")
            loader.write(frame)
            loader.close()
            pix = loader.get_pixbuf()
            if not pix:
                continue
        except GLib.Error:
            continue
        picture.set_from_pixbuf(pix)
        if latest is None:
            rec.set_sensitive(True)
            snap.set_sensitive(True)
            obs.set_sensitive(True)
            status.set_text(
                "640 × 480  •  "
                + ("Stereo" if audio else "Video only")
                + "  •  ~/Videos"
            )
        latest = frame
        if feed is not None and obs.get_active():
            if feed.qsize() > 100:
                obs.set_active(False)
            else:
                feed.put(frame)
        if recording is not None and rec.get_sensitive():
            if recording.qsize() > 120:
                toggle()
            else:
                recording.put(frame)
                elapsed = int(time.monotonic() - started)
                status.set_text("● Recording  %02d:%02d" % divmod(elapsed, 60))
    return True


obs.connect("toggled", feed_toggle)
rec.connect("clicked", toggle)
snap.connect("clicked", save_still)
win.connect("delete-event", close)
GLib.io_add_watch(0, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, read_frame)
for sig in (signal.SIGINT, signal.SIGTERM):
    GLib.unix_signal_add(0, sig, close)
GLib.unix_signal_add(0, signal.SIGUSR1, lambda: (toggle(), True)[1])
GLib.unix_signal_add(0, signal.SIGUSR2, lambda: (save_still(), True)[1])
win.show_all()
Gtk.main()
if monitor:
    monitor.terminate()
    monitor.wait()
