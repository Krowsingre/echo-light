# Echo Light

Echo Light is a single-screen Windows audio/video transcriber. Drop or browse to a media file and Echo Light transcribes it with the faster-whisper Small model (CPU, int8), writing TXT, SRT and VTT files.

Version: see `VERSION.txt`. Changes: see `CHANGELOG.md`.

## Install and run
1. Run `install_windows.bat` once. It creates a local `.venv` and installs `requirements.txt`.
2. Run `run_echo_light.bat`.

The first transcription downloads the Small model from Hugging Face if it is not already cached, so it needs an internet connection.

## Using Echo Light
- Drag a media file onto the Function Bar, or click the Function Bar to browse.
- Supported: mp3, wav, m4a, aac, flac, ogg, opus, wma, mp4, m4v, mov, avi, mkv, webm, wmv, mpeg, mpg, ts.
- Each job is saved to `Documents\Echo Light\YYYY-MM-DD HH-MM-SS (source name)`.
- While transcribing, click the microphone to cancel.

## Escape key
- While the file browser is open: ESC closes it.
- One ESC during a job: asks to confirm stopping the job.
- Two quick ESCs: asks to confirm closing Echo Light.
- Three quick ESCs: emergency exit. A job still in progress is cancelled and its unfinished folder is discarded. Finished transcripts are never deleted.

Closing the window during a job asks for confirmation; Echo Light closes only after CONFIRM CLOSE is pressed.

## Logs
Runtime logs are written to the `logs` folder next to the app.

## Self-test
Run `self_test_echo_light.bat` to check that the assets are intact and the libraries import. It opens no window.

## Tests
Run each script in `tests` with the app's Python, for example `.venv\Scripts\python.exe tests\test_critical_fixes.py`.
