# SD Capture

A Linux desktop app for the MacroSilicon **AV TO USB2.0** analog capture adapter (USB ID `534d:0021`). Preview composite video, record an MP4, save a JPEG, or send video and audio to OBS on the same computer.

Tested on Ubuntu 24.04 with KDE and one adapter reporting firmware revision 1.21. This unit delivers 640 × 480 MJPEG at approximately 25 fps and stereo audio at 48 kHz. Other devices sharing the USB ID may behave differently.

## Install

On Ubuntu 24.04, install the dependencies and run the installer as your normal user.

```sh
sudo apt install build-essential pkg-config libusb-1.0-0-dev python3-gi gir1.2-gtk-3.0 librsvg2-common ffmpeg pulseaudio-utils gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-pulseaudio acl pkexec psmisc util-linux xdg-user-dirs
git clone https://github.com/Distortions81/SD-Capture.git
cd SD-Capture
./install.sh
```

Connect one grabber, start the source, and open **SD Capture** from the desktop or applications menu. You can also run `~/.local/bin/sd-preview` in a terminal. The first launch after connecting the adapter may request authentication to grant your user read/write access to that USB device via `setfacl`. Unplugging clears this permission. The app runs as your user.

## Capture

- **Record** starts an H.264 MP4 in `~/Videos`. Select **Stop recording** and wait for the saved message before disconnecting.
- **Snapshot** saves the current JPEG in the same folder.
- **Copy OBS URL** copies `udp://127.0.0.1:23045` without turning on streaming.
- **OBS feed** toggles a local MPEG-TS feed with H.264 video and AAC audio when available. The feed uses loopback only. Other processes on this computer can receive it while enabled.

For OBS Studio, enable **OBS feed**, add a **Media Source**, uncheck **Local File**, and paste the copied URL into **Input**. Keep SD Capture open. If OBS also captures desktop sound, launch with `~/.local/bin/sd-preview --mute` to silence local monitoring while retaining capture audio.

Audio depends on the MacroSilicon analog stereo source being available through PulseAudio or PipeWire. The status bar indicates when capture is video only. Check the source in `pactl list short sources` if audio is missing.

## Why direct USB?

The tested adapter rejected the Linux UVC driver's format negotiation and commit requests with error -32. Its default stream still worked. The C reader temporarily detaches the UVC driver, selects streaming interface 1, alternate setting 1, and reads endpoint 0x83 without sending a format change. The GTK preview displays the JPEGs and passes them to FFmpeg for recording or OBS.

Close other capture applications before starting. The normal video device disappears during capture. The reader attempts to restore the driver when it exits. If the adapter stops responding, unplug it and reconnect it. No kernel patch or permanent USB rule is installed.

## Files

The installer builds the reader in a temporary directory and installs under `~/.local/share/sd-grabber`, `~/.local/bin/sd-preview`, and `~/.local/share/applications/sd-capture.desktop`. It also places a launcher in the configured desktop directory when enabled. Run the installer again after updating the source.
