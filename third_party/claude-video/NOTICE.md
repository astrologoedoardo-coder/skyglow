# claude-video (bundled)

Skyglow uses the scripts of **claude-video** by Bradley Bonanno
(https://github.com/bradautomates/claude-video), MIT License — see LICENSE in this folder.

Copied from commit 03ceb42f7fa2c4439aca01752118044baabffb8f, folder `skills/watch/scripts`, unchanged.
Skyglow runs `watch.py` with the local engine (no keys, nothing sent to Google) to get
scene-aware frames and native captions of a video link. If it can't run, Skyglow falls back
to its own reader. Needs ffmpeg/ffprobe and yt-dlp on PATH; YouTube may also need Deno.
