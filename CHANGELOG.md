# Echo Light changelog

## v0.0.8 Alpha
Echo Light can now be installed, and updates itself.
- Added a Windows installer, Echo-Light-Setup.exe. It needs no Python and no administrator.
- Added CHECK FOR UPDATES in the bottom-right corner. When a newer version is out it says UPDATE NOW, also after a restart, until the update is installed.
- Added a card that shows while Echo Light opens. Updates happen inside it, from the download to "Updated to", without an installer window.
- Added the UPDATE ON LAUNCH switch, on by default. It updates before the window opens, so it never interrupts anything.
- The installed app keeps its logs and settings in %LOCALAPPDATA%\Echo Light.
- av is now 18.1.1. Version 18.1.0 was withdrawn for a memory corruption bug.

## v0.0.7 Alpha
Strip list finished (S8, S9, S10). What you see and how it behaves are unchanged.
- README.md rewritten for Echo Light only: install, run, using it, ESC, logs, self-test, tests and files. No mention of the full app.
- Removed two old test scripts that only matched strings in source (diagnostic_visual_lock_validation.py, echo_light_fast_hardening_validation.py). The behavior tests (test_shell, test_drag_drop, test_drag_pressed, test_critical_fixes) cover what they checked.
- Removed dead code inside Light: the unused "live" state, write-only attributes (_light_message, _light_started, _discard_on_finish, _selected_media_paths, _save_dir), a dead resizeEvent, a duplicate update() call, two empty hooks, an identical if/else, unused imports and AUDIO/VIDEO extension lists.
- New echo_ui/media_types.py holds the single list of supported file types (MEDIA_EXTENSIONS) used by drops and the file browser.
- _handle_escape_press no longer takes an unused argument.
- Added tests/test_cleanup.py (22 tests) so these things cannot creep back.
- Renders are pixel-identical to v0.0.5.

## v0.0.6 Alpha
Echo Light now has its own window shell. What you see and how it behaves are unchanged, except for one small fix noted below.
- Replaced echo_ui/app.py (the full Echo Transcriber window, 3,106 lines) with echo_ui/light_shell.py (1,499 lines). The window, buttons, mic, drag, resize, Alt navigation and Function Bar expansion carry over; the full app's tabs, panels, Settings, model and language menus, file dialogs, upload bar, Recent Sessions slots and brand-variant loader are gone. app.py is deleted.
- Renders of the idle, resized, pressed, hovered, message, transcribing and file-browser states are pixel-identical to v0.0.5 (checked offscreen).
- Fixed: the landing's old full-app tab strip was still live in a 2 px margin around the file browser. Clicking in the top-right corner of that margin closed the file browser. It now does nothing.
- The window title is now "Echo Light" from the start (it briefly read "Echo Transcriber").
- Removed render diagnostics (render_diagnostics.log is no longer created).
- Removed 202 unused images from assets/ (the old landing background, the brand master and its brand_variants folder, and the five tab icons). assets/ now holds exactly the 12 files Echo Light loads, matching LOCKED_VISUAL_ASSETS.sha256.
- Renamed internals: the output folder field is _save_dir; the landing painter is _paint_landing_layer.
- Added tests/test_shell.py (23 tests: what was removed, plus window drag, resize, buttons, Alt navigation and landing clicks with real mouse and key events). Updated test_strip.py and diagnostic_visual_lock_validation.py for the new file.

## v0.0.5 Alpha
Strip pass: full Echo Transcriber leftovers removed. Echo Light's behavior is unchanged.
- Removed the full-app launchers (main.py, run_windows.bat, run_windows_debug.bat, self_test_windows.bat). run_echo_light.bat is the way to start Echo Light.
- Added a Light self-test: self_test_echo_light.bat (or main_light.py --self-test) checks the 12 assets against LOCKED_VISUAL_ASSETS.sha256 and that the libraries import.
- Removed the unused Windows Explorer browser files and the model picker (model_catalog.py).
- Removed the Esc, Esc+Esc and Alt+Esc entries from the shortcut registry; Echo Light handles ESC itself.
- Removed assets/background.png (nothing loads it), the two preview images, APPROVED_BACKGROUND.sha256 and the old full-app tests (static_validation.py, model_catalog_validation.py). LANDING_REFERENCE_SPEC.txt moved to docs/.
- LOCKED_VISUAL_ASSETS.sha256 now lists exactly the 12 assets Echo Light loads.
- Added tests/test_strip.py (19 tests).
- Not done yet: the rest of S6 (about 200 full-app images) and S4 (replacing app.py). app.py still loads those images at startup.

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
