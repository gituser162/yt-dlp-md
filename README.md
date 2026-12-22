<img src="assets/icon.png" width="72" align="right" alt="">

# Feaky Downloader

A modern, dark desktop app for downloading video and audio with [yt-dlp](https://github.com/yt-dlp/yt-dlp).
Paste a link and press **Download**, or **Parse** it first to pick the exact format.

| Solo: one link | Multiple: a list of links |
|:-:|:-:|
| ![Solo](docs/main.png) | ![Multiple](docs/multiple.png) |

## Features

- **Quick downloads:** paste a link and press **Download**. Your saved settings are used, so you don't have to pick options every time. Copied links are pasted for you, and nothing starts until you click Download.
- **Solo or Multiple:** download one link, or build a list of links and download them all at once.
- **Parse for full control:** see the thumbnail, title, channel and length, then choose the exact video and audio format (with file sizes), subtitles, a time range to cut, and more.
- **Download queue:** run several downloads at once with live progress, speed and time left. Pause, resume, cancel or retry any of them.
- **Completed list:** everything you've downloaded, grouped by day, with buttons to play the file or show it in its folder.
- **Video or audio:** up to 4K in mp4, mkv or webm, or audio as mp3, m4a, opus, wav or flac.
- **Presets:** *Best video*, *1080p*, *720p*, *Audio - mp3*, *Audio - m4a*, plus your own.
- **Extras:** embed thumbnails, metadata, chapters and subtitles; skip sponsor segments (SponsorBlock); download whole playlists; skip files you already have; speed limit; browser cookies; custom yt-dlp arguments.
- **Everything included:** the installer contains yt-dlp, ffmpeg and Deno (which yt-dlp needs for YouTube), so there's nothing else to install.

| Parse a link | Pick formats and options |
|:-:|:-:|
| ![Details](docs/details.png) | ![Options](docs/details-options.png) |

| Downloading | Completed |
|:-:|:-:|
| ![Downloading](docs/downloading.png) | ![Completed](docs/completed.png) |

## Install (Windows 10/11, 64-bit)

1. Download **`FeakyDownloader-Setup-x.y.z.exe`** from the [latest release](https://github.com/gituser162/yt-dlp-md/releases/latest).
2. Run it and click through the installer. No administrator rights are needed.
3. Open **Feaky Downloader** from the Start menu or the desktop shortcut.

**Windows SmartScreen:** the installer isn't code-signed, so Windows may show "Windows protected your PC" the first time. Click **More info → Run anyway**.

**Update:** when a new version is out, an **Update** button appears in the top bar. Press it and the app downloads the update, installs it and restarts, keeping your settings and history. Updates are small because ffmpeg and the other tools are only downloaded again when they change. Version 1.2.1 and older don't have this button: run the newer installer once.

**Uninstall:** go to *Settings → Apps → Installed apps → Feaky Downloader → Uninstall*.

## How to use it

The top bar has three pages: **Home** (⌂), **Downloads** (↓) and **Settings** (⚙). The Downloads button shows how many downloads are active.

### Quick download

The **Solo / Multiple** switch above the link box picks how many links you download at once. Feaky remembers your choice.

**Solo** (one link):

1. Copy a link from YouTube or any [site yt-dlp supports](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md).
2. Switch to Feaky Downloader. The link is pasted automatically, or use **Paste from Clipboard**. A newly copied link replaces the old one.
3. Press **Enter** or click **Download**.

**Multiple** (a list of links):

1. Paste a list of links, one per line. Or copy links one by one: each time you switch back to Feaky, the copied link is added to the list. Duplicates are skipped.
2. Click **Download** (or press **Ctrl+Enter**) to queue every link in the list.

Nothing downloads until you click Download. **Clear** empties the link box. **Parse** is only available in Solo, because it shows the details of one video.

The download uses the settings shown under the link box: **Video / Audio**, the **preset**, and the **download folder**. Change them there or in Settings, and they stay that way.

### Parse: choose exactly what to download

In Solo mode, click **Parse** instead of Download. After a few seconds you'll see:

| Section | What you can do |
|---|---|
| **Video card** | Check that you have the right video: thumbnail, title, channel, views and length. |
| **Download Method** | **Default** downloads video and audio merged into one file. **Video Only** skips the sound. **Audio Only** downloads just the sound, either as is or converted (mp3, m4a, …). |
| **Video / Audio** | Every available quality with its codec and size, or *Best available*. |
| **Subtitles** | Embed subtitles in one language, or all languages. |
| **Extra Options** | Filename style, **time trim** (download only part of a video, e.g. `1:30` to `2:45`), speed limit, and switches for thumbnail, metadata, chapters and skipping sponsors. |
| **Download Directory** | Where this download is saved. |

The bar at the bottom shows the **estimated size**. Click **Download Now** to add it to the queue. Choices you make here apply to this download only and don't change your saved settings.

For a **playlist** link, Parse shows the playlist with its number of videos, and you pick a quality for all of them. (Turn on *Download whole playlists* in Settings to treat links like `watch?v=…&list=…` as playlists.)

### Downloads page

Each download shows its thumbnail, quality, a progress bar, speed, size and time left. The buttons on the right are:

| Button | Action |
|---|---|
| ⏸ / ▶ | Pause or resume. Resuming continues where it stopped. |
| ✕ | Cancel |
| ↻ / 🗑 | Retry or remove a failed or cancelled download |
| ☰ | Show yt-dlp's output for this download, which is useful when something fails |
| 📁 | Show the file in Explorer |

Finished downloads move to **Completed**, grouped by day. Use ▶ to play the file, 📁 to show it in its folder, and 🗑 to remove it from the list (the file is kept). **Clear list** empties the whole list. **Simultaneous downloads** in Settings sets how many run at the same time (default 2). The rest wait in the queue.

### Settings

Every change is saved immediately.

- **Download Folder** and **Simultaneous downloads**.
- **Download Defaults:** what the Download button uses: video or audio, quality, container, audio format and quality. You can also manage presets here.
- **Extras:**
  - Embed thumbnail, metadata and chapters into the file.
  - Skip sponsors: cuts sponsor segments using SponsorBlock.
  - Download whole playlists.
  - Skip already downloaded: remembers what you downloaded and skips it next time.
  - Safe filenames: plain letters only.
  - Embed subtitles: e.g. `en`, `en,de` or `all`.
- **Cookies:** log in to a site to get its private videos (see below), paste cookies, or read them from a browser.
- **Advanced:**
  - **Filename template** ([yt-dlp output templates](https://github.com/yt-dlp/yt-dlp#output-template); e.g. `%(uploader)s/%(title)s.%(ext)s` gives each channel its own folder).
  - **Speed limit**, e.g. `2M` for 2 MB/s.
  - **Extra yt-dlp arguments.**
- **Behaviour:** auto-paste copied links into the link box (downloads still wait for the Download button), look for a new version when the app starts, and the glass effect (Windows 11; needs *Transparency effects* on in Windows' Settings → Personalization → Colors).
- **About:** versions of the bundled tools, **Check for updates**, **Update yt-dlp**, **Settings folder**, **Project page** and **Reset settings**.

### Private videos (cookies)

Some videos only open when you're logged in, such as private Instagram videos from people you follow. Your cookies let Feaky use your login. It can only get videos your account can already see.

1. In Feaky, go to Settings → **Cookies**, pick the site and press **Log in**.
2. Log in in the browser window that opens. It closes by itself and the cookies are saved.

For a site that isn't in the list, choose **Other site…**, enter its login page, log in, then close the window yourself. Repeat the steps to add another site. Logging in again replaces a site's old cookies, and each site only gets its own.

The window needs Chrome, Edge or Brave. It uses a new, temporary profile that is deleted afterwards, so your own browser isn't touched, and Feaky never sees your password.

If a site refuses to log in there, export its cookies from your own browser with an extension you trust, as `cookies.txt` or JSON. Copy the text and press **Paste** → **Save cookies**.

- **Cookies work like a password.** Never share them. Feaky stores them encrypted for your Windows user, and **Remove saved** deletes them.
- **YouTube** changes its cookies often. If you export them yourself, use a private window and then close it, so they last longer.
- Sites may limit accounts that download a lot.

## Troubleshooting

| Problem | What to try |
|---|---|
| A download fails or a site stops working | Settings → **Update yt-dlp**, then try again. Sites change often, and yt-dlp keeps up. |
| "Sign in to confirm your age" or a private video | Log in under Settings → **Cookies** (see [Private videos](#private-videos-cookies)). |
| Parse shows an error | Check the link in a browser. Some sites need cookies (see above). |
| Something else failed | Open the download's log (☰) to see yt-dlp's exact message. |

Settings and the download history are stored in `%APPDATA%\FeakyDownloader\`. Delete that folder to start fresh.

## For developers

### Run from source

Requires [Python 3.10 or newer](https://www.python.org/downloads/).

```
pip install customtkinter pillow
python fetch_tools.py        # downloads yt-dlp, ffmpeg and deno into bin\
python feaky_downloader.py
```

If `bin\` is empty, the app falls back to `yt-dlp`, `ffmpeg` and `deno` on your PATH.

### Build the installer

Install [Inno Setup 6](https://jrsoftware.org/isinfo.php) once:

```
winget install --id JRSoftware.InnoSetup -e --scope user
```

Then run:

```
python build.py
```

This fetches the tools if they are missing, bundles the app with PyInstaller into `dist\FeakyDownloader\`, and compiles `dist\FeakyDownloader-Setup-<version>.exe`. Use `--no-installer` to build only the app folder. The version comes from `__version__` in `feaky/__init__.py`.

### Publish a release

1. Raise `__version__` in `feaky/__init__.py`. If the ffmpeg or deno in `bin\` changed since the last release, raise `TOOLS_VERSION` too, so older copies download the full installer.
2. Run `python build.py`.
3. Create a GitHub release tagged `v<version>` and upload **both** files: `FeakyDownloader-Setup-<version>.exe` and the small `FeakyDownloader-Update-<version>-tools<n>.exe`. Keep the file names, because the app looks for them.

### Project layout

| Path | Purpose |
|---|---|
| `feaky_downloader.py` | Entry point |
| `feaky/app.py` | The window: top bar, Home, details (Parse), Downloads and Settings pages |
| `feaky/core.py` | Non-UI logic: settings, yt-dlp command building, parsing, the download queue |
| `feaky/cookies.py` | Reading, encrypting and using cookies |
| `feaky/login.py` | The login window that collects a site's cookies |
| `feaky/updater.py` | Finding, downloading and starting app updates |
| `feaky/widgets.py` | Smooth scrolling and flicker-free navigation buttons |
| `feaky/theme.py` | Colours, icons (Windows' Segoe icon font), thumbnail rendering |
| `fetch_tools.py` | Downloads yt-dlp, ffmpeg and deno into `bin\` (`--force` re-downloads them) |
| `build.py` / `installer.iss` | App and installer build |
| `assets/` | App icon, built from `mascot.png` by `make_icon.py` |

## Credits and licenses

Feaky Downloader is a front-end for [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense). The installer bundles [FFmpeg](https://ffmpeg.org/) ([yt-dlp's builds](https://github.com/yt-dlp/FFmpeg-Builds), GPL) and [Deno](https://deno.com/) (MIT). The UI uses [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) (MIT) and [Pillow](https://python-pillow.org/) (MIT-CMU). The layout is inspired by [imsyy/yt-dlp-gui](https://github.com/imsyy/yt-dlp-gui) (MIT).

Only download content you have the right to download.
