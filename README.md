# Feaky Downloader

A minimal, dark desktop app for downloading video and audio with [yt-dlp](https://github.com/yt-dlp/yt-dlp).
Set your options once, then just paste a link and press **Download**.

![Main window](docs/main.png)

## Features

- **Paste and go:** copy a link, switch to the app, press Enter. Copied links are pasted automatically.
- **Video or audio:** pick the quality (up to 4K) and container (mp4, mkv, webm), or extract audio as mp3, m4a, opus, wav or flac.
- **Presets:** one click switches between *Best video*, *1080p*, *720p*, *Audio - mp3* and *Audio - m4a*. You can save your own presets too.
- **Remembers everything:** every setting is saved as you change it and used for every download after that.
- **Batteries included:** the built app contains yt-dlp and ffmpeg, so nothing else needs to be installed.
- Several links at once, whole playlists, embedded thumbnails, metadata and subtitles, skipping files you already downloaded, speed limit, browser cookies and custom yt-dlp arguments.

| Downloading | Settings |
|---|---|
| ![Downloading](docs/downloading.png) | ![Settings](docs/settings.png) |

## Getting the app (Windows)

You need [Python 3.10 or newer](https://www.python.org/downloads/) to build it. The finished app does not need Python.

1. Download this repository (**Code → Download ZIP**, then unzip it) or clone it:
   ```
   git clone https://github.com/gituser162/yt-dlp-md.git
   ```
2. Double-click **`build.bat`**. It will:
   - download `yt-dlp.exe`, `ffmpeg.exe` and `ffprobe.exe` into `bin\` (about 230 MB, first build only),
   - install the build tools (`pyinstaller`, `customtkinter`),
   - build the app.
3. Open **`dist\FeakyDownloader\FeakyDownloader.exe`**.

The `dist\FeakyDownloader` folder is the whole app. You can move it anywhere or copy it to another PC, but keep the folder together. The `.exe` needs the `_internal` folder next to it. Pin the `.exe` to Start or the taskbar for quick access.

### Run without building

```
pip install customtkinter
python fetch_tools.py
python feaky_downloader.py
```

Or double-click `run.bat` after the first two commands. If `bin\` is empty, the app falls back to a `yt-dlp` and `ffmpeg` installed on your PATH.

## How to use it

1. **Copy a link** from YouTube or any [site yt-dlp supports](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md).
2. **Switch to Feaky Downloader.** The link is pasted for you. You can also paste it yourself (Ctrl+V). Put each link on its own line to download several at once. Shift+Enter starts a new line.
3. **Press Enter** or click **Download**.

The progress bar shows the percentage, size, speed and time left. When the download is done, the status line turns green and the link box is cleared for the next one.

### The main screen

| Control | What it does |
|---|---|
| **Video / Audio** | Download the video with sound, or only the audio. |
| **Preset menu** | Switches several settings at once. It shows *Custom* after you change a setting by hand. |
| **↓ folder button** | Choose where files are saved (default: your Downloads folder). |
| **↗** | Open the download folder. |
| **Download / Cancel** | Starts the download. While a download runs, the button becomes **Cancel**. |
| **Show log** | Shows yt-dlp's full output. It opens by itself if a download fails. |

### Settings (⚙)

Click **⚙** to open the settings page and **✕** to go back. Changes are saved immediately.

- **Quality:** video resolution and container, or audio format and quality (0 = best, 9 = smallest).
- **Extras:**
  - **Embed thumbnail / metadata:** puts the cover image and the title and artist information into the file.
  - **Whole playlist:** when a link points into a playlist, download the whole playlist instead of one video.
  - **Skip already downloaded:** remembers what you downloaded and skips it next time. Useful for playlists you update regularly.
  - **Safe filenames:** only plain letters in file names, with no spaces or special characters.
  - **Subtitles:** embeds subtitles in these languages (e.g. `en`, `en,de` or `all`).
- **Advanced:**
  - **Filename template:** how files are named. See [yt-dlp output templates](https://github.com/yt-dlp/yt-dlp#output-template). Example: `%(uploader)s/%(title)s.%(ext)s` puts each channel in its own folder.
  - **Cookies from browser:** uses your browser's login for videos that need you to be signed in (age-restricted, members-only). Close the browser first if it fails.
  - **Speed limit:** e.g. `2M` for 2 MB/s.
  - **Extra yt-dlp arguments:** any other [yt-dlp option](https://github.com/yt-dlp/yt-dlp#usage-and-options), e.g. `--sponsorblock-remove sponsor`.
- **Behaviour:** turn auto-paste on or off, and choose whether a pasted link starts downloading by itself.
- **Save as preset / Delete preset / Reset:** manage your own presets, or go back to the default settings.
- **Update yt-dlp:** gets the newest yt-dlp. Do this when downloads from a site suddenly stop working, because sites change often.

## Troubleshooting

| Problem | What to try |
|---|---|
| A download fails or says "unavailable" | Click **Update yt-dlp** in Settings, then try again. |
| "Sign in to confirm your age" or a private video | Set **Cookies from browser** to the browser where you are logged in. |
| Video has no sound or the merge fails | Make sure `ffmpeg.exe` is in the app's `bin` folder (run `fetch_tools.py` and rebuild). |
| Update yt-dlp fails | The app folder must be writable. Don't put it in `C:\Program Files`. |
| A cancelled download left `.part` files | Download the same link again to resume it, or delete the `.part` files. |

Settings are stored in `%APPDATA%\FeakyDownloader\config.json`. Delete that file to start fresh.

## Project files

| File | Purpose |
|---|---|
| `feaky_downloader.py` | The app |
| `fetch_tools.py` | Downloads yt-dlp and ffmpeg into `bin\` (`--force` re-downloads them) |
| `build.bat` | Builds `dist\FeakyDownloader\` with PyInstaller |
| `run.bat` | Runs the app from source |

## Credits and licenses

Feaky Downloader is a front-end for [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense). It uses [FFmpeg](https://ffmpeg.org/) ([yt-dlp's builds](https://github.com/yt-dlp/FFmpeg-Builds), GPL) and [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) (MIT). Only download content you have the right to download.
