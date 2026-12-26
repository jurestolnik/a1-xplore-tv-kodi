# A1 Xplore TV for Kodi

Unofficial Kodi video add-on for watching live TV from A1 Xplore TV GO (Slovenia).

You need your own A1 Xplore TV subscription.

## Features

- Live TV channels with logos and the programme currently on air
- Today's programme guide for each channel (context menu → **Spored**)
- Optional bandwidth limit
- Channels outside your package are shown greyed out

## Requirements

- Kodi 19 (Matrix) or newer
- An A1 Xplore TV account
- [InputStream Adaptive](https://github.com/xbmc/inputstream.adaptive)
- Widevine, which plays the protected streams. [InputStream Helper](https://github.com/emilsvennesson/script.module.inputstreamhelper) can install it on platforms that don't include it.

## Installation

1. Download `plugin.video.xploretv-x.y.z.zip` from the [latest release](https://github.com/jurestolnik/a1-xplore-tv-kodi/releases/latest). Don't use GitHub's "Source code" archives, as Kodi can't install them.
2. In Kodi, allow **Settings → System → Add-ons → Unknown sources**.
3. Install the zip from **Settings → Add-ons → Install from zip file**.
4. In the same menu, choose **Install from repository** and check that InputStream Adaptive and InputStream Helper are installed.
5. Open the add-on's settings and enter your A1 Xplore TV username and password.

The first login registers Kodi as a device on your A1 account.

## Settings

| Setting | Description |
| --- | --- |
| Username / Password | Your A1 Xplore TV login. Kodi stores it unencrypted in its local profile folder. |
| Max bandwidth | Upper limit for the stream, from 1 to 16 Mbps, or Max for no limit |

## Reporting problems

Open an [issue](https://github.com/jurestolnik/a1-xplore-tv-kodi/issues) with your Kodi version, platform and the relevant part of the [Kodi log](https://kodi.wiki/view/Log_file). Remove any personal details from the log first.

## Disclaimer

This project is not affiliated with or endorsed by A1. All trademarks belong to their respective owners. The add-on doesn't host any content or bypass DRM.

## License

[MIT](LICENSE)
