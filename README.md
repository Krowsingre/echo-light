# Echo Light

Echo Light is a single-screen Windows audio and video transcriber. Drop a media file on the Function Bar, or click the bar to browse for one, and Echo Light transcribes it with the faster-whisper Small model (CPU, int8) and writes TXT, SRT and VTT files.

Version: see `VERSION.txt`. What changed in each version: see `CHANGELOG.md`.

## Install
1. Download `Echo-Light-Setup.exe` from the [latest release](https://github.com/Krowsingre/echo-light/releases/latest).
2. Run it. It installs for your Windows account only, so it needs no administrator and no Python. The installer is not code-signed: if Windows shows "Windows protected your PC", choose More info, then Run anyway.
3. Open Echo Light from the Start menu or the desktop. Uninstall it from Windows Settings, Apps; your transcripts in Documents are kept.

## Updates
- CHECK FOR UPDATES, in the bottom-right corner, looks for a newer release on GitHub. If there is one, the button says UPDATE NOW, and keeps saying it after a restart until the update is installed. UPDATE NOW swaps the window for a card that shows the download and the installation, and Echo Light reopens on the new version.
- UPDATE ON LAUNCH is on by default: while the opening card is up, the installed app looks for a newer release, and installs it inside the card before the window opens. If GitHub takes more than three seconds to answer, Echo Light opens anyway and leaves the update to the button. It tries each release once.
- A download is only installed if it matches the SHA-256 checksum GitHub publishes for it.

## Run from source
1. Install Python 3 for Windows (the `py` launcher must work).
2. Run `install_windows.bat` once. It creates a local `.venv` next to the app and installs `requirements.txt`.
3. Run `run_echo_light.bat`.

The first transcription downloads the Small model from Hugging Face if it is not already cached, so it needs an internet connection. After that, transcription works offline.

## Using Echo Light
- Drag a media file onto the Function Bar, or click the Function Bar to open the file browser and pick one. While you hold a file over the bar, the bar shows its pressed look. Files Echo Light cannot open are refused.
- Supported formats: mp3, wav, m4a, aac, flac, ogg, opus, wma, mp4, m4v, mov, avi, mkv, webm, wmv, mpeg, mpg and ts.
- Echo Light first checks that the file has a usable audio stream, then transcribes it. Progress, elapsed time and the estimated time left show in the Activity Bar.
- Each job is saved to `Documents\Echo Light\YYYY-MM-DD HH-MM-SS (source name)` and contains the TXT, SRT and VTT files.
- The Activity Bar also lists your recent transcriptions. Choose OPEN FOLDER to show one in File Explorer.
- While a job runs, click the microphone to stop it.
- Drag any bare part of the window to move it, and drag an edge or corner to resize it (the shape stays fixed). Alt+Backspace restores the default size. Alt, then Left/Right and Enter, selects and presses the minimize, maximize and close buttons from the keyboard.

## Escape key
- While the file browser is open: ESC closes it.
- One ESC during a job: asks you to confirm stopping the job.
- Two quick ESCs: asks you to confirm closing Echo Light.
- Three quick ESCs: emergency exit. A job still in progress is cancelled and its unfinished folder is discarded. Finished transcripts are never deleted.

Closing the window during a job asks for confirmation. Echo Light closes only after CONFIRM CLOSE is pressed.

## Logs
Runtime logs are written to `%LOCALAPPDATA%\Echo Light\logs` (or, when running from source, to the `logs` folder next to the app): `echo.log` (what the app did), `crash.log` (unhandled errors) and `native_fault.log` (crashes inside native libraries). If something goes wrong, send `echo.log`.

## Self-test
Run `self_test_echo_light.bat` to check that the images are intact (against `LOCKED_VISUAL_ASSETS.sha256`) and that the libraries import. It opens no window and ends with PASS or FAIL.

## Tests
Run each script in `tests` with the app's own Python, for example `.venv\Scripts\python.exe tests\test_critical_fixes.py`. Each prints how many checks passed. The window tests run without showing a window.

| Script | What it checks |
|---|---|
| `test_critical_fixes.py` | Emergency exit never deletes a finished transcript; the window never closes without CONFIRM CLOSE |
| `test_drag_drop.py` | Dropping files on the Function Bar, and refusing everything else |
| `test_drag_pressed.py` | The Function Bar's pressed look while a file is dragged over it |
| `test_shell.py` | Window drag, resize, buttons, Alt navigation, the Landing, and that the full app's code is gone |
| `test_strip.py` | The package holds only Echo Light's files, assets and shortcuts |
| `test_cleanup.py` | This README, the tests folder, and dead code in Echo Light |
| `test_updates.py` | The update button, update on launch, the card they happen in, and that only a verified installer is started |
| `test_version.py` | `VERSION.txt`, the package version and the changelog agree |
| `shortcut_registry_validation.py` | The keyboard shortcut table |

## Files
- `main_light.py`: starts Echo Light (`--self-test` runs the self-test).
- `echo_ui/light_app.py`: the window: Function Bar, Activity Bar, history, ESC and close rules.
- `echo_ui/light_shell.py`: the frame: borderless window, resize, buttons, Alt navigation, painting.
- `echo_ui/light_file_browser.py`: the file browser.
- `echo_ui/whisper_engine.py` and `echo_ui/transcribe_worker.py`: the transcription engine.
- `echo_ui/light_splash.py`: the card shown while Echo Light opens and updates.
- `echo_ui/light_updates.py` and `echo_ui/updater.py`: the update controls, and finding and installing updates.
- `packaging/`: `build.ps1` builds the installer with PyInstaller and Inno Setup.
- `.github/workflows/installer.yml`: builds and tests the installer. Merging a new `VERSION.txt` to main publishes it as a release, which is what installed copies update to.
- `assets/`: the 12 images Echo Light loads. `docs/`: reference notes.
