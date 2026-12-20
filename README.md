# Samsung Superapp — Orsay starter

Target TV: Samsung UA46F7770BM (2013 F series).

A minimal offline HTML/CSS/ES5 widget with remote control handling. Python 3 is the only computer-side dependency. The TV is not rooted.

## Deploy
1. Put your PC and TV on the same LAN; find the PC's IP (ipconfig on Windows, hostname -I on Linux).
2. In this directory, run `python3 deploy.py 192.168.1.50`, replacing the address with your PC IP. On Linux/macOS, port 80 may require elevated privileges; use sudo only after reviewing the script. On Windows use `py deploy.py 192.168.1.50`. Ensure port 80 is free and the firewall allows LAN traffic on TCP 80.
3. On TV: Menu > Smart Features > Samsung Account > Log In. Email develop, password blank. If already signed in, log out first.
4. Smart Hub > Apps > More Apps > Options > IP Setting. Enter the PC IP, then select Start App Sync. If it only queues the request, close and reopen Smart Hub.
5. Launch Hello TV. Left/right and Enter adjust the counter; Return exits.

Stop the server after installation. Keep it on your trusted LAN. Do not port-forward it. Sync may replace other developer-installed widgets; retain their packages first.

## Edit and redeploy
Edit app/index.html, style.css, main.js. Increase ver in app/config.xml for updates, restart deploy.py and sync again. If it doesn't update, delete the existing Hello TV widget and sync again. Use ES5 and conservative CSS; stock 2013 WebKit cannot handle modern web syntax. The demo can also be opened in a desktop browser for keyboard testing despite absent TV-only scripts.

This starter is structurally validated, not tested on physical TV hardware. Firmware variations may affect installation.

## Verify on your computer
Run `python3 -m unittest discover -s tests -v` to verify the widget packaging, manifest, and local HTTP delivery.
