# Skyglow

**Talk to your Windows PC. It sees your screen and does the work.**
Free and open source, powered by Claude Code and your own Claude plan.

Hold a key, say what you want ("open Spotify and play some lo-fi", "draw a clock in Illustrator",
"write a post on X"), let go. Skyglow looks at the screen, plans the steps with Claude and does them:
clicks, typing, shortcuts, scripts in Adobe apps, real design work in Figma. It answers out loud.

## What it can do

- **Use your apps by voice**: Windows apps, the browser, Spotify, Office, Illustrator and Photoshop (scripts), Figma (through the Figma connector of your Claude account).
- **Talks back** with an offline voice, or with any ElevenLabs voice if you add your own key.
- **Learns**: teach it by doing a task while it watches ("watch me"), or paste a video link and it watches the video and takes notes. Tell it "you're wrong" and it works out the mistake and writes itself a rule so it doesn't repeat it.
- **Watches videos for real**: give it a YouTube link and ask a question; it looks at the frames and listens to the audio.
- **Uses your Claude Code skills and connectors**: the same ones you have in Claude Code. To use a skill, say its name in the command, e.g. "use the pdf skill and summarize this file".
- **6 languages**: English, Italian, Spanish, French, German, Portuguese.
- **Asks before risky actions** (sending, posting, deleting, paying). Press Esc twice to stop everything.
- **Hands-free mode**: one click and it keeps listening; click again to stop.

## Requirements

- Windows 10 or 11, a microphone
- [Claude Code](https://claude.com/claude-code), signed in with your Claude account (Skyglow uses your own plan)
- Internet for Claude; speech recognition runs on your PC

## Install

1. Download this repository (Code > Download ZIP) and unzip it.
2. Double-click **install.bat**. It installs Python 3.12 if needed, the packages, ffmpeg and Deno (for video links), and puts a **Skyglow** shortcut on your desktop.
3. Open Skyglow. The first start downloads the speech models once.
4. Hold **Right Ctrl** and talk (you can change the key and everything else in the app).

## Privacy

- Your voice is turned into text on your PC (NVIDIA Parakeet). Audio and screenshots stay in memory and are never saved.
- The history keeps text only. Lessons and notes are plain files in the `data` folder on your PC.
- Commands and screenshots go to Claude through Claude Code, under your own account.
- Your ElevenLabs key (optional) is stored only on your PC.

## Credits and licences

Skyglow is MIT licensed (see LICENSE). It stands on these projects:

- **NVIDIA Parakeet TDT 0.6B v3** speech recognition, CC-BY-4.0, run with [onnx-asr](https://github.com/istupakov/onnx-asr).
- **Supertonic-3** text-to-speech by Supertone, BigScience OpenRAIL-M licence. The model is downloaded from Hugging Face, not included here. Its licence has use-based restrictions that you must respect: read it at https://huggingface.co/Supertone/supertonic-3.
- **[claude-video](https://github.com/bradautomates/claude-video)** by Bradley Bonanno, MIT, bundled in `third_party/claude-video` (watching video links).
- **PySide6 / Qt** (LGPL-3.0), **yt-dlp** (Unlicense), **ONNX Runtime** (MIT), **uiautomation**, **keyboard**, **psutil**, **Pillow**, **sounddevice**, **pywin32**, **numpy** under their own licences.
- **ffmpeg** and **Deno** (MIT) are installed separately by the installer.

Skyglow is an independent project, not affiliated with or endorsed by Anthropic, OpenAI, ElevenLabs, Figma, Adobe or Spotify.
