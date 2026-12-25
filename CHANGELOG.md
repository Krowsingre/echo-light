# Echo Light changelog

## Unreleased
- Fixed: dragging a media file onto the Function Bar now works.
- Fixed: the OPEN FOLDER and CONFIRM CLOSE buttons no longer appear together, and a pending confirmation is cleared when its job ends.
- Fixed: the Small speech model is downloaded by install_windows.bat and loaded from disk, so transcription no longer silently downloads or hangs on first use. A missing model shows a plain message.
- Fixed: a job whose engine cannot start, or ends without a result, now shows "Transcription failed" and returns to idle.
- Fixed: transcripts are saved to the Documents folder Windows reports (OneDrive-aware); a Documents folder that cannot be created shows a message instead of stopping launch.
- Removed: the full Echo Transcriber launchers, the parked Windows Explorer host, the model picker, and the ESC/Alt+Esc registry entries Echo Light does not use.
- Added: self_test_echo_light.bat (python main_light.py --self-test).

## v0.0.2 Alpha
- Fixed: pressing ESC three times quickly (emergency exit) could delete the most recent finished transcript folder. Emergency exit now discards only the unfinished folder of a job that is still running.
- Fixed: Echo Light could close without CONFIRM CLOSE being pressed. If you clicked X or pressed ESC twice during a job and left the prompt unanswered, the app closed as soon as the job or file check ended. It now closes only after CONFIRM CLOSE.
- Added tests/test_critical_fixes.py (15 behavior tests) and tests/test_version.py.

## v0.0.1 Alpha
Baseline. Earlier development pass and update history removed.
