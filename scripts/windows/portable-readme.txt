GoMusic {VERSION} - Portable for Windows 10/11 x64

1. Extract the whole GoMusic folder to a writable folder or USB drive. A short path like
   E:\GoMusic is best. Do not run inside the ZIP. Keep Runtime together.
2. Double-click Start GoMusic.cmd for local use. On first launch, type a new
   Admin password twice in the console. Characters are hidden as you type.
   This password belongs only to this copy. Keep it somewhere safe.
3. Wait for the browser to open or visit the localhost URL printed in the
   console. Allow time for slower USB drives. Join from the host first.
4. Use Add Music to upload MP3s or copy MP3s into Data\music while stopped.
   The music, database, Admin hash, playlists and settings travel in Data.
   Use Admin > Audio output to choose speakers on a different computer.
   Bluetooth pairing remains manual. Browser settings stay with each PC.
5. To share the room, set a guest PIN in Admin first, stop the server and
   double-click Start GoMusic LAN.cmd. Share the printed guest link on a
   trusted private network only. A firewall prompt may appear. Guest access
   starts open unless you set a PIN. HTTP is not encrypted. QR is optional.
6. Close the player tab. Press Ctrl+C in the server window and wait for it
   to stop. Use Windows Safely Remove before unplugging. Back up Data with
   the server stopped. Never unplug while running or updating.

Both launchers start the browser outside the portable working directory.
If an older launch still blocks renaming, exit that browser once. Close any
terminal or editor opened directly inside the portable folder before ejecting.

If Windows blocks writes (WinError 19), press Enter to stop. Copy the entire
stopped GoMusic folder including Data to a writable drive to keep your library.
Alternatively type LOCAL at the prompt to use a separate, persistent library
in %LOCALAPPDATA%\GoMusicPortable\Data. It starts empty on first use and is
shared by portable copies for that Windows account. Nothing syncs to USB.
Use LOCAL only on a trusted PC where you can leave your data.

No Python or media-tool setup required. A working Windows browser and
permission to run software from USB are required. Local MP3 playback works
offline. Downloads, online artwork, metadata and prayer updates use internet.
The browser, Windows and temporary tools can keep local caches and history.
Keep this drive private. It includes your personal library once populated.

Admin > GoMusic updates checks GitHub daily. Use Install when a
trusted signed portable update is available. Keep the drive connected until
GoMusic restarts. Allow space for a full Data backup and the new runtime.
Otherwise follow the manual steps below.
For an upgrade, extract into a separate folder, then copy the stopped Data
folder into it. Keep the previous copy intact for rollback. Never merge two
Data folders. Do not copy a running database. Launch only one copy at a time.

Components
  Python 3.13.17 x64   https://www.python.org/downloads/release/python-31317/
  FFmpeg 9.1           https://github.com/GyanD/codexffmpeg/releases/tag/9.1
  FFmpeg source        https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz
  Chromaprint 1.6.2    https://github.com/acoustid/chromaprint/tree/v1.6.2
  Deno 2.9.9           https://github.com/denoland/deno/tree/v2.9.9
  Python packages      Runtime\dependencies.txt
Licenses are included in Runtime and the Python package metadata.
Fingerprint lookup requires your own ACOUSTID_API_KEY environment variable.
Local MP3 playback requires no API key. A current web browser is required.
Windows binaries lack Authenticode signatures. Use it only on PCs
where you have permission to run portable software.
