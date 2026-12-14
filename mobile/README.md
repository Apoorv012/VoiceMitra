# VoiceMitra phone apps

Native apps that make a VoiceMitra call **ring like a normal phone call**, and connect the patient to the same voice agent as the
website. A family contact can sign in too, and sees alerts, today's medicines and the week.

| | [Android](android/README.md) | [iPhone](ios/README.md) |
|---|---|---|
| Built with | Kotlin, Jetpack Compose | SwiftUI |
| Rings | Always, also when locked or closed | While the app is open |
| Family alerts | Notification | While the app is open |
| Languages | English, Hindi | English, Hindi |
| Install | APK file | SideStore or a USB cable |

The iPhone app can't ring while closed because that needs Apple's push service, which is only available with a paid Apple
Developer account.

Both apps use the same API: [docs/mobile-api.md](../docs/mobile-api.md).
