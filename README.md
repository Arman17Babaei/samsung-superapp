# Samsung Superapp — playback diagnostics

Target: Samsung UA46F7770BM (2013 F-series, Orsay). Version 1.130 replaces the Hello TV remote-control demo using the same widget ID.

## Install / update

On Ubuntu:
```sh
sudo apt install ffmpeg
git pull
sudo python3 deploy.py 192.168.1.37
```

Replace the IP with the computer's actual LAN address. On Windows, install FFmpeg and use `py deploy.py 192.168.1.37`. The server generates five original 20-second H.264/AAC 720p/25fps test patterns on first run and serves them on HTTP with byte-range support. Allow TCP 80 from the television in your firewall (e.g. `sudo ufw allow from 192.168.1.33 to any port 80 proto tcp`). Do not expose it to the internet.

TV: Smart Features > Samsung Account > Log In as develop > Smart Hub > Apps > More Apps > Options > IP Setting > computer's LAN IP > Start App Sync. If the old Hello TV still appears, delete it and sync again. Launch Samsung Superapp. **Keep deploy.py running while testing videos.** Sign back into your personal account after syncing if desired; account behavior is firmware-dependent.

## Diagnostic checklist

1. Select 2D with Up/Down, Enter to play. Confirm moving test pattern and tone.
2. Enter pauses/resumes; Left/Right seeks by five seconds. Down toggles windowed preview/fullscreen. Return stops and shows diagnostic messages (or exits from the menu).
3. Select SBS, then TAB. It waits for playback before attempting the native Screen API (SBS=2, TAB=1), verifies readback after a delay, retries once and tries the SEF Screen backend if necessary. Press Up during playback to cycle 3D Off/TAB/SBS. Check the TV's 3D indicator and glasses: these clips have horizontally displaced views, not production-quality stereo footage.
4. Try SBS tagged and TAB tagged. Their H.264 frame-packing SEI tells the video decoder the stereo layout. The app waits three seconds to detect auto-switching before trying the Screen API. Do not open the TV system menu during playback; use Up on the app instead. The status after stopping records the API response and readback.
5. If native playback fails, Left/Right on the menu switches to HTML5 fallback; repeat the same tests. 3D switching still requires the native Screen API or the TV remote.
6. Report the exact failing clip/engine and status text, plus TV DIAG lines from the deploy.py terminal. The app sends limited local playback diagnostics to the deployment server; no external logging.

Native API references: [Samsung legacy migration guide](https://developer.samsung.com/smarttv/develop/migrating-applications/migrating-legacy-platform-to-tizen.html), [DeviceAPI Guide 2.20](https://freethetv2011.s3.amazonaws.com/DeviceAPI_Guide%5BV2.20%5D%5B1%5D.pdf) (Player and Screen sections).

## Testing

`python3 -m unittest discover -s tests -v` (requires FFmpeg). `node tests/test_player.js` runs a mock of the Samsung legacy APIs; it does not emulate TV video hardware. Native plugin calls, HDMI/3D and transparency are pending physical TV testing.

## NASA streaming test
Select **NASA: Evolution of the Moon** and press Enter. The TV requests the 960×540 SBS M4V through the laptop's fixed NASA HTTP relay. The relay fetches only this known NASA HTTPS URL, verifies TLS, forwards byte ranges and streams chunks without caching or transcoding. This avoids legacy TV TLS compatibility issues. For comparison, run deploy.py with --nasa-direct and reinstall the widget (delete the existing copy if the URL has not updated). The native Screen API enables SBS after playback starts. Allow up to 60 seconds to connect. If the native engine fails, try HTML5 with Left/Right in the menu. Send the TV DIAG lines (especially URL and failure/readback) if it fails. The laptop must be able to reach NASA. The relay is LAN-only; do not expose port 80 publicly. If relayed playback fails, use the terminal NASA RELAY status and TV DIAG messages to diagnose codec/container or network errors.

Source: [NASA Scientific Visualization Studio — Evolution of the Moon](https://science.nasa.gov/svs/evolution-of-the-moon/) (music/SFX-only stereoscopic edition).

### If NASA playback is slow on the TV
Stop the server, run `git pull` and `sudo python3 deploy.py 192.168.1.37 --nasa-cache`. The exact NASA file downloads once into `dist/media/nasa-moon.mp4` (atomic cache), after which all requests and seeks use the laptop disk, not NASA. The relay URL and widget version stay the same, so re-sync is unnecessary if v1.130 is installed with its default LAN URL. The initial download may take a while. This mode intentionally does not remux or transcode, so it isolates network/remote range latency from the video encoding. Delete the cached file to refresh. If it still stutters, report the Native and HTML5 results and run `ffprobe -hide_banner dist/media/nasa-moon.mp4`.
