# Echo Light

Echo Light is a single-screen Windows audio/video transcriber. Drop or browse to a media file and Echo Light transcribes it on your PC with the faster-whisper Small model (CPU, int8), writing TXT, SRT and VTT files. Nothing is uploaded; after installation it works without an internet connection.

Version: see `VERSION.txt`. Changes: see `CHANGELOG.md`.

## Install and run
1. Run `install_windows.bat` once. It creates a local `.venv`, installs `requirements.txt` and downloads the Whisper Small speech model (about 480 MB). This is the only step that needs an internet connection.
2. Run `run_echo_light.bat`.

If the speech model is missing, Echo Light says so and asks you to run `install_windows.bat` again.

To check an installation, run `self_test_echo_light.bat`. It verifies Echo Light's images and Python packages and reports whether the speech model is installed.

## Using Echo Light
- Drag a media file onto the Function Bar, or click the Function Bar to browse.
- Supported: mp3, wav, m4a, aac, flac, ogg, opus, wma, mp4, m4v, mov, avi, mkv, webm, wmv, mpeg, mpg, ts.
- Each job is saved to `Echo Light\YYYY-MM-DD HH-MM-SS (source name)` inside your Documents folder (the one Windows Explorer shows, including when OneDrive backs it up).
- While transcribing, click the microphone to cancel.

## Escape key
- While the file browser is open: ESC closes it.
- One ESC during a job: asks to confirm stopping the job.
- Two quick ESCs: asks to confirm closing Echo Light.
- Three quick ESCs: emergency exit. A job still in progress is cancelled and its unfinished folder is discarded. Finished transcripts are never deleted.

Closing the window during a job asks for confirmation; Echo Light closes only after CONFIRM CLOSE is pressed.

## Keyboard
Hold Alt to select the window buttons: Alt+Left and Alt+Right move between them, Alt+Enter presses the selected one, and Alt+Backspace resets the window size.

## Logs
Runtime logs are written to the `logs` folder next to the app.

## Tests
Install `pytest` and `pytest-qt` in the same environment, then run `python -m pytest tests` from the app folder.
