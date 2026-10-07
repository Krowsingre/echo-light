# Echo Light changelog

## v0.0.4 Alpha
- Added: while a file Echo Light can open is held over the Function Bar, the bar shows the same pressed look as a mouse press. It returns to normal when the file moves off the bar, leaves the window, or is dropped. Files Echo Light refuses (such as .txt), drags during a job, and drags over the open file browser do not press it.
- Fixed: a file dragged into the window beside the Function Bar could not then be dropped on the bar, because Qt stops sending drag updates after a refused entry. Echo Light now follows the file anywhere in the window and shows the no-drop cursor off the bar.
- Added tests/test_drag_pressed.py (11 tests) and one test to tests/test_drag_drop.py (now 20).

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
