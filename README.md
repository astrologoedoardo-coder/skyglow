<p align="center">
  <img src="docs/banner.png" alt="Skyglow — Talk to your PC. Claude does the work." width="100%">
</p>

<p align="center">
  <a href="https://github.com/astrologoedoardo-coder/skyglow/releases/latest"><img src="https://img.shields.io/badge/Download-Skyglow--Setup.exe-17171A?style=for-the-badge&logo=windows&logoColor=white" alt="Download Skyglow-Setup.exe"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-FF8A3D" alt="Windows 10 and 11">
  <img src="https://img.shields.io/badge/runs%20on-Claude%20Code-FF8A3D" alt="Runs on Claude Code">
  <img src="https://img.shields.io/badge/licence-MIT-17171A" alt="MIT licence">
  <img src="https://img.shields.io/badge/languages-6-17171A" alt="6 languages">
</p>

**Skyglow is a voice agent for your Windows PC.** Press a key, say what you want, and it looks at your screen, plans the steps with Claude and does them: clicks, typing, shortcuts, scripts in Adobe apps, real design work in Figma. Then it tells you, out loud, what it did.

It's free and open source, and it runs on your own Claude plan through Claude Code.

<p align="center">
  <img src="docs/demo.gif" alt="Skyglow drawing an analog clock in Illustrator from a voice command" width="100%">
  <br><sub>Real recording, sped up about 4×: "Draw an analog clock: a circle, tick marks, the numbers and two hands."</sub>
</p>

## A look inside

The bar shows up over whatever you're doing, with your buddy (you give it a name) telling you what it's up to:

<p align="center">
  <img src="docs/bar.png" alt="The Skyglow bar over Illustrator, thinking about a voice command" width="70%">
</p>

The app keeps everything in one small window: your plan, what you asked, what it learned, your skills.

<table>
  <tr>
    <td width="50%"><img src="docs/app-home.png" alt="Home: buddy ready, type box, Claude plan left, recent commands"></td>
    <td width="50%"><img src="docs/app-history.png" alt="History: every command with its result and tokens"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Home</b> · how much of your Claude plan is left, at a glance</sub></td>
    <td align="center"><sub><b>History</b> · text only, with the tokens each command used</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/app-learn.png" alt="Learn: watch me work, learn from a video, saved lessons"></td>
    <td width="50%"><img src="docs/app-skills.png" alt="Skills: your Claude Code skills with on/off switches"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Learn</b> · teach it by doing, or with a video</sub></td>
    <td align="center"><sub><b>Skills</b> · the skills you already have in Claude Code</sub></td>
  </tr>
</table>

## What you can say

| You say | Skyglow |
| --- | --- |
| "Open Spotify and play some lo-fi" | opens the app, searches, presses play |
| "Draw a clock in Illustrator" | writes and runs the script in the open document |
| "Open X and write a post about…" | writes it, then **asks you** before posting |
| "Watch this video and tell me how they did the logo" + a link | looks at the frames, listens, answers |
| "You're wrong, the song didn't start" | works out the mistake and saves a rule so it doesn't repeat it |
| "Use the pdf skill and summarize this file" | uses the skills you already have in Claude Code |

## What it can do

- **Uses your apps by voice**: Windows apps, the browser, Spotify, Office, Illustrator and Photoshop (scripts), Figma (through the Figma connector of your Claude account).
- **Talks back** with an offline voice, or with any ElevenLabs voice if you add your own key.
- **Learns**: teach it by doing a task while it watches ("watch me"), or give it a video link and it takes notes. Tell it "you're wrong" and it writes itself a rule.
- **Watches videos for real**: give it a YouTube link and ask a question.
- **Uses your Claude Code skills and connectors**: say a skill's name in the command to use it.
- **6 languages**: English, Italian, Spanish, French, German, Portuguese.
- **Asks before risky actions** (sending, posting, deleting, paying). Press Esc twice to stop everything.
- **Hands-free mode**: one click and it keeps listening; click again to stop.

## Install

1. Download **[Skyglow-Setup.exe](https://github.com/astrologoedoardo-coder/skyglow/releases/latest)** and open it.
2. Follow the window. It installs what it needs (Python, the components and the voice models, about 1 GB) and puts **Skyglow** on your desktop. If Windows says "Windows protected your PC", click *More info* → *Run anyway*.
3. Open Skyglow. The first start asks for a name for your buddy, your language and your microphone.
4. Press the talk key (**Right Ctrl** by default), speak, press it again. Or hold it like a walkie-talkie.

**You need:** Windows 10 or 11, a microphone, and [Claude Code](https://claude.com/claude-code) signed in with your Claude account. Speech recognition runs on your PC; Claude needs internet.

<details>
<summary>Install from source instead</summary>

Download this repository (Code → Download ZIP), unzip it and double-click **install.bat**. It does the same as the setup.
</details>

## Privacy

- Your voice is turned into text on your PC (NVIDIA Parakeet). Audio and screenshots stay in memory and are never saved.
- The history keeps text only. Lessons and notes are plain files in the `data` folder on your PC.
- Commands and screenshots go to Claude through Claude Code, under your own account.
- Your ElevenLabs key (optional) is stored only on your PC.

## Credits and licences

Skyglow is MIT licensed (see [LICENSE](LICENSE)). It stands on these projects:

- **NVIDIA Parakeet TDT 0.6B v3** speech recognition, CC-BY-4.0, run with [onnx-asr](https://github.com/istupakov/onnx-asr).
- **Supertonic-3** text-to-speech by Supertone, BigScience OpenRAIL-M licence. The model is downloaded from Hugging Face, not included here. Its licence has use-based restrictions that you must respect: read it at https://huggingface.co/Supertone/supertonic-3.
- **[claude-video](https://github.com/bradautomates/claude-video)** by Bradley Bonanno, MIT, bundled in `third_party/claude-video` (watching video links).
- **PySide6 / Qt** (LGPL-3.0), **yt-dlp** (Unlicense), **ONNX Runtime** (MIT), **uiautomation**, **keyboard**, **psutil**, **Pillow**, **sounddevice**, **pywin32**, **numpy** under their own licences.
- **ffmpeg** and **Deno** (MIT) are installed separately by the installer.

Skyglow is an independent project, not affiliated with or endorsed by Anthropic, OpenAI, ElevenLabs, Figma, Adobe or Spotify.
