# VoiceMitra for iPhone

A SwiftUI app that rings with the iPhone's own call screen (CallKit) **while the app is open**, and connects the patient to the voice
agent. A family contact signs in with their own login and gets alerts, today's medicines and the week instead.

It builds on Windows or Linux with [xtool](https://github.com/xtool-org/xtool), without a Mac, and runs on a free Apple ID.
API: [docs/mobile-api.md](../../docs/mobile-api.md).

| Folder | What |
|---|---|
| `VoiceMitra/` | The app: a Swift package plus `xtool.yml`. `Support/Info.plist` is merged into the app's own. |
| `tools/` | Build scripts, and a relay that lets WSL reach an iPhone plugged into Windows |
| `dist/` | The finished `VoiceMitra.ipa` (ignored by Git) |

## Set up

On Windows, do this inside WSL (Ubuntu).

1. Install [Swift](https://www.swift.org/install/linux/) 6.4 and [xtool](https://github.com/xtool-org/xtool) 1.24, and the libraries
   they need:

   ```bash
   sudo apt-get update && sudo apt-get install -y libncurses6 libncurses-dev libc6-dev libcurl4-openssl-dev libgcc-15-dev libstdc++-15-dev libpython3-dev libxml2-dev libz3-dev pkg-config zip unzip zlib1g-dev gnupg2 libimobiledevice-utils
   ```
2. Create `~/voicemitra-ios-env.sh`, which the build scripts load, so that both are on the `PATH`:

   ```bash
   export PATH="$HOME/toolchains/<your swift folder>/usr/bin:$HOME/.local/bin:$PATH"
   export APPIMAGE_EXTRACT_AND_RUN=1
   ```
3. Download Xcode 27.2 (`.xip`) from [Apple](https://developer.apple.com/download/all/?q=Xcode) and take the iOS SDK from it. Xcode
   itself never runs:

   ```bash
   xtool sdk install /mnt/c/Users/<you>/Downloads/Xcode_27.2.xip
   ```
4. Sign in with `xtool auth login`. Use a **spare** Apple ID: password sign-in goes through private Apple APIs.
5. On Windows, install iTunes or Apple Devices, which connects to the phone over USB. The build script starts a relay to it
   (`tools/muxrelay.py`), which needs Python on Windows. Set `WIN_PYTHON` if it isn't at `C:\Python314\python.exe`.

## Run it on your iPhone

Plug the phone in, unlock it and tap **Trust**. Then, in WSL from the repo folder, either compile only or build, sign, install and start:

```bash
bash mobile/ios/tools/wsl-build.sh VoiceMitra build
```
```bash
bash mobile/ios/tools/wsl-build.sh VoiceMitra run
```

The first time, allow it on the phone:

1. **Settings → General → VPN & Device Management** → your Apple ID → **Trust**
2. **Settings → Privacy & Security → Developer Mode** → on. The phone restarts.

With a free Apple ID the app **stops opening after 7 days**. Run it again, or install it with SideStore, which renews it for you.

## Install it with SideStore

[SideStore](https://docs.sidestore.io) is an app on the iPhone that installs VoiceMitra and renews it every week over Wi-Fi. A free
Apple ID allows three such apps per phone, and SideStore is one of them.

**1. Build the file** in WSL. It goes to `mobile/ios/dist/VoiceMitra.ipa`:

```bash
bash mobile/ios/tools/build-ipa.sh
```

**2. Set up SideStore,** once per phone:

1. On the iPhone, install **LocalDevVPN** from the App Store, open it and tap **Connect**.
2. On the PC, install **iloader** (linked from [docs.sidestore.io](https://docs.sidestore.io)). Plug in the iPhone, sign in with the spare
   Apple ID and choose **Install SideStore (Stable)**.
3. On the iPhone, trust the Apple ID and turn on Developer Mode, as above.
4. Open SideStore with LocalDevVPN connected, sign in with the same Apple ID, and tap **7 DAYS** next to SideStore once.

**3. Install VoiceMitra:**

1. Get `VoiceMitra.ipa` into the iPhone's Files app, for example through a cloud drive.
2. With LocalDevVPN connected: SideStore → **My Apps** → **+** → pick the file.
3. Open VoiceMitra, allow the microphone and sign in.

**Every week,** SideStore renews its apps in the background when LocalDevVPN is connected. To be safe, open it and tap **My Apps →
Refresh All**. If the day counter reaches 0, VoiceMitra won't open until it is refreshed. If SideStore complains about the pairing file,
make a new one with iloader.

**To update,** build a new file and install it over the old one. The sign-in is kept.

## How ringing works

- VoiceMitra must be **open on screen** to ring. Locked or closed, it doesn't ring; after two minutes the family contact gets a "couldn't
  be reached" alert.
- iOS shows the call as a banner, and the app shows large Answer and Decline buttons below it. For a full-screen call, set
  **Settings → Apps → Phone → Incoming Calls → Full Screen**.
- A call that has started keeps going when the screen locks.
- "Not connected" on the home screen means the app has lost the server. It retries by itself.
