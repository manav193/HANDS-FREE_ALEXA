# Hands-Free Alexa Android Hub

Android implementation of openWakeWord in Kotlin, extended into a DIY hands-free Alexa hub.

## Current features

- Local `Alexa` wake-word detection using TFLite + ONNX Runtime (50% confidence threshold).
- Direct Amazon Alexa voice activity handoff without flashing an intermediate app screen.
- Wake-word detector reset before and after Alexa handoff to prevent repeated triggers.
- Foreground microphone service so the detector remains active while the tablet is on the Android home screen.
- Automatic startup on device boot via `BootReceiver` (when microphone permission is already granted).
- Persistent low-priority notification while hands-free mode is active.
- Dashboard for wake-word status/confidence and detection count.

## Home-screen hands-free architecture

```text
Android Home Screen
       |
       v
WakeWordService (foreground microphone service)
       |
       v
openWakeWord detector
       |
   "Alexa" (>= 50%)
       |
       +--> release detector microphone
       |
       v
Amazon Alexa VoiceHandsFreeSearchActivity
       |
       +--> auto re-arm after 7s (or immediately on app resume)
       |
       v
WakeWordService resumes listening
```

The microphone service is started once microphone permission has been granted. On newer Android versions, foreground microphone services require `RECORD_AUDIO` and have background-start restrictions; granting `SYSTEM_ALERT_WINDOW` allows direct handoff to Alexa from the background.

## Build

Build and run unit tests with the Gradle wrapper (requires Android SDK with platform 34):

```bash
./gradlew assembleDebug testDebugUnitTest
```

On Android/Termux ARM64 environments, pass the local `aapt2` override if needed:

```bash
./gradlew assembleDebug -Pandroid.aapt2FromMavenOverride=/data/data/com.termux/files/home/bin/aapt2
```

## Laptop integration

A standalone local-network desktop agent is implemented in `desktop-agent/` for:

- Windows 11 (`desktop-agent/platform_windows.py`)
- macOS Catalina (`desktop-agent/platform_macos.py`, Python 3.9+)

The agent exposes an HMAC-SHA256 authenticated WebSocket server on TCP `8765` with timestamp validation, replay protection, and an explicit allow-list of safe media/app/keyboard/mouse actions (no arbitrary shell execution). Android tablet pairing/routing to the desktop agent is the planned next step.

See [`desktop-agent/README.md`](desktop-agent/README.md) for setup, dependencies (`requirements-windows.txt` / `requirements-macos.txt`), and manual LAN testing with `desktop-agent/test_client.py`. Run the desktop-agent unit tests with:

```bash
pytest desktop-agent/tests
```
