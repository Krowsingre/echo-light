# Echo Light changelog

## v0.0.2 Alpha
- Fixed: pressing ESC three times quickly (emergency exit) could delete the most recent finished transcript folder. Emergency exit now discards only the unfinished folder of a job that is still running.
- Fixed: Echo Light could close without CONFIRM CLOSE being pressed. If you clicked X or pressed ESC twice during a job and left the prompt unanswered, the app closed as soon as the job or file check ended. It now closes only after CONFIRM CLOSE.
- Added tests/test_critical_fixes.py (15 behavior tests) and tests/test_version.py.

## v0.0.1 Alpha
Baseline. Earlier development pass and update history removed.
