<img src="assets/icon.png" width="72" align="right" alt="">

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

## Install (Windows 10/11, 64-bit)

1. Download **`FeakyDownloader-Setup-x.y.z.exe`** from the [latest release](https://github.com/gituser162/yt-dlp-md/releases/latest).
2. Run it and click through the installer. No administrator rights are needed.
3. Open **Feaky Downloader** from the Start menu or the desktop shortcut.

Everything the app needs (yt-dlp and ffmpeg) is included. You don't need Python or any other software.

**Windows SmartScreen:** the installer isn't code-signed, so Windows may show "Windows protected your PC" the first time. Click **More info → Run anyway**.

**Uninstall:** go to *Settings → Apps → Installed apps → Feaky Downloader → Uninstall*.

**Update:** run the installer of a newer version. It replaces the old one and keeps your settings.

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
| Video has no sound or the merge fails | Reinstall the app. ffmpeg is part of the install. |
| Update yt-dlp fails | Check the log. Reinstalling the latest release also brings a fresh yt-dlp. |
| A cancelled download left `.part` files | Download the same link again to resume it, or delete the `.part` files. |

Settings are stored in `%APPDATA%\FeakyDownloader\config.json`. Delete that file to start fresh.

## For developers

### Run from source

Requires [Python 3.10 or newer](https://www.python.org/downloads/).

```
pip install customtkinter
python fetch_tools.py        # downloads yt-dlp and ffmpeg into bin\
python feaky_downloader.py
```

If `bin\` is empty, the app falls back to a `yt-dlp` and `ffmpeg` installed on your PATH.

### Build the installer

Install [Inno Setup 6](https://jrsoftware.org/isinfo.php) once:

```
winget install --id JRSoftware.InnoSetup -e --scope user
```

Then run:

```
python build.py
```

This fetches the tools if they are missing, bundles the app with PyInstaller into `dist\FeakyDownloader\`, and compiles `dist\FeakyDownloader-Setup-<version>.exe`. Use `python build.py --no-installer` to build only the app folder. The version comes from `__version__` in `feaky_downloader.py`.

### Project files

| File | Purpose |
|---|---|
| `feaky_downloader.py` | The app |
| `fetch_tools.py` | Downloads yt-dlp and ffmpeg into `bin\` (`--force` re-downloads them) |
| `build.py` | Builds the app folder and the installer |
| `installer.iss` | Inno Setup installer script (per-user install, Start menu and desktop shortcuts, uninstaller) |
| `assets/` | App icon (`make_icon.py` regenerates it) |

## Credits and licenses

Feaky Downloader is a front-end for [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense). It uses [FFmpeg](https://ffmpeg.org/) ([yt-dlp's builds](https://github.com/yt-dlp/FFmpeg-Builds), GPL) and [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) (MIT). Only download content you have the right to download.
