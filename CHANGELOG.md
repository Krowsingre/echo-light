# Echo Light changelog

## v0.0.3 Alpha
- Fixed: dragging a media file onto the Function Bar did nothing. The main window never accepted drops, so Windows refused them before Echo Light saw the file. The window now accepts drops; the minimize, maximize and close buttons no longer do.
- Dragging is now refused while a file is being verified or transcribed, instead of looking accepted and then being ignored.
- Dropping a file while the file browser is open closes the browser and starts on that file. The browser's text boxes no longer take a dropped file as typed text.
- Added tests/test_drag_drop.py (19 tests that send drags through Qt's own drop handling).

## v0.0.2 Alpha
- Fixed: pressing ESC three times quickly (emergency exit) could delete the most recent finished transcript folder. Emergency exit now discards only the unfinished folder of a job that is still running.
- Fixed: Echo Light could close without CONFIRM CLOSE being pressed. If you clicked X or pressed ESC twice during a job and left the prompt unanswered, the app closed as soon as the job or file check ended. It now closes only after CONFIRM CLOSE.
- Added tests/test_critical_fixes.py (15 behavior tests) and tests/test_version.py.

## v0.0.1 Alpha
Baseline. Earlier development pass and update history removed.
