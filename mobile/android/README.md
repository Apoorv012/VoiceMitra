# VoiceMitra for Android

Rings like a normal call, also when the phone is locked or the app is closed, and connects the patient to the voice agent.
A family contact signs in with their own login and gets alerts, today's medicines and the week instead.

- Kotlin and Jetpack Compose, Android 8 (API 26) and newer.
- The application id is `in.voicemitra.patient`. The code is under `com.voicemitra.patient`, because `in` is a Kotlin keyword.
- It builds from the command line; Android Studio is optional.
- API: [docs/mobile-api.md](../../docs/mobile-api.md).

## Set up

You need a JDK (25 is known to work) and the Android SDK.

1. Download Google's **command line tools only** from [developer.android.com/studio](https://developer.android.com/studio) and unzip them
   so that `<sdk>\cmdline-tools\latest\bin\sdkmanager.bat` exists, for example with `<sdk>` = `C:\Users\<you>\Android\Sdk`.
2. Install the packages. This asks you to accept Google's licence:

   ```powershell
   & "<sdk>\cmdline-tools\latest\bin\sdkmanager.bat" --sdk_root=<sdk> platform-tools platforms/android-37.0
   ```
3. Create `mobile/android/local.properties` with the SDK's path, forward slashes and the colon escaped:

   ```properties
   sdk.dir=C\:/Users/<you>/Android/Sdk
   ```
4. To ring phones while the app is closed, put your Firebase project's `google-services.json` in `mobile/android/app/`. Without it the
   app builds and runs, but rings only while open. Git ignores both files.

## Build

In PowerShell, from `mobile/android/`:

```powershell
$env:JAVA_HOME = "C:\Program Files\Java\<your jdk>"
```
```powershell
.\gradlew.bat assembleRelease
```

The APK is `app/build/outputs/apk/release/app-release.apk`. It is signed with this PC's debug key, which is fine for installing it
directly; a later update has to be built on the same PC. For a debug build, use `assembleDebug`.

The app talks to the live API by default. To use another server, build with `-Pvoicemitra.serverUrl=https://<host>`, or change the
address in the app under **Me → Advanced**. Debug builds also accept plain `http://<pc-ip>:8000` on the same Wi-Fi.

## Install

- **From a file:** send the APK to the phone, open it, and allow installing unknown apps when asked.
- **Over USB:** turn on USB debugging in the phone's developer options, plug it in, then:

  ```powershell
  & "<sdk>\platform-tools\adb.exe" install -r app\build\outputs\apk\release\app-release.apk
  ```

On first start, the app's checklist helps the patient allow calls, notifications and the microphone.

## Tests and screenshots

```powershell
.\gradlew.bat testDebugUnitTest
```

This draws every screen on the PC, without a phone or emulator, in English and Hindi, light and dark:

```powershell
.\gradlew.bat screenshots
```

The images go to `mobile/android/screenshots/`, which Git ignores.

## Design

The app follows the website's patient app: same colours, tabs and wording. `ui/Strings.kt` mirrors `web/src/lib/i18n.tsx`, so change
both together. Text and buttons are larger than usual, for older users; every tap target is at least 56 dp.

The font is Plus Jakarta Sans, bundled under the [SIL Open Font License](app/src/main/assets/licenses/PlusJakartaSans-OFL.txt).
