# Echo Light - Pass 1

Branch base: Echo_v0.0.1_Alpha_fsource_7_pass_2_verification

Implemented in this pass:
- Single-screen Echo Light launch path (`main_light.py`), no landing-page workflow.
- Existing approved Echo shell/assets retained.
- Function Bar click opens OS media picker.
- Function Bar drag/drop accepts recognized media extensions only.
- Media/audio-stream verification runs on a QThread using PyAV.
- Verified media immediately starts the proven Small/int8 Fast transcription engine.
- Automatic output root: `Documents\\Echo Light`.
- Per-job folder: `YYYY-MM-DD HH-MM-SS (source name)`.
- Session history reconciles from folders that still contain transcript output.
- MIC becomes the Fast-mode STOP action while Fast transcription is running.
- Fast cancellation remains asynchronous; GUI never waits synchronously for engine shutdown.
- Echo Light ESC behavior replaces the old Echo double-ESC force-exit while transcription is active:
  - second ESC displays interruption guidance;
  - third ESC requests immediate cancellation and discards the active session folder without waiting on the GUI thread.
- Closing during active Fast transcription is intercepted instead of blocking on worker completion.
- Persistent Echo logging remains enabled.

Deferred to Pass 2:
- Live microphone capture, 3-second countdown, audio recording, rolling buffer, near-live transcript display, and live STOP/finalization.
- Final inline Save Partial / Discard interaction. Pass 1 detects whether recoverable transcript artifacts actually exist after cancellation, but the final two-choice Message Bar control is not yet implemented.
- Click-to-open history/session folders and completed-job Open Location button hit target.

Architecture rule:
No media verification or transcription inference is performed on the GUI thread. Pass 2 must preserve this rule for microphone capture, buffering, decoding, saving, and cleanup.

## Pass 1 Update 1
- Echo Light branding replaces Echo Transcriber in both visible lockups.
- LIGHT uses the same secondary treatment previously used by TRANSCRIBER.
- Session Bar is now the Side Bar component with mutually exclusive Session, Transcription, and Message states.
- Idle/default Side Bar is a collapsed Sessions header; click it to expand/collapse history.
- Transcription state is entered only when Fast transcription actually starts.
- Inherited Recent Sessions painting is suppressed in Echo Light to prevent state overlays.
- Function Bar secondary prompt is now OR CLICK HERE.

## Pass 1 Update 2 - Activity Bar
- Locked permanent component name: Activity Bar.
- Function Bar secondary copy: OR CLICK HERE TO BROWSE.
- Activity views are contextual: History always; Messages after first session message; Status only during Fast/verifying; Transcript reserved for future Live mode.
- History is default while idle; Status is default for Fast work.
- Left stacked chevrons cycle available views with a vertical roll transition and are inactive when History is the only view.
- Far-right chevron points down to expand and up to collapse.
- History displays transcription date/time and type only.
- Messages are in-memory for the current app launch only and are separated by blank lines.
- Idle ESC does nothing. Active ESC opens Messages with a CONFIRM TERMINATION control; cancellation occurs only after confirmation.
- Live Transcription remains intentionally unimplemented and deprioritized.


## Pass 1 Update 3 - Fast Transcription completion and hardening
- Restored approved Echo Light OS-bar lockup by correcting the Light icon crop; no OS-bar redesign.
- Restored ESC hierarchy: single ESC requests active-process termination confirmation, double ESC requests application-close confirmation, triple ESC performs emergency hard exit.
- Fast verification/transcription Status opens in the Activity Bar automatically.
- Failed Fast jobs remove empty incomplete session folders.
- History entries remain date/time + type and now open their corresponding output folder when clicked.
- Heavy media verification and transcription remain on worker threads.
- Live Transcription remains intentionally deferred.


## Pass 1 Update 4 - Activity Bar / Messages / History hardening
- Preserved the approved collapsed Activity Bar surface and geometry.
- Tightened the stacked up/down chevron spacing slightly.
- Added subtle header/content zoning only while the Activity Bar is expanded.
- Messages are transient, single-current-message state rather than navigable/accumulated history; a new message replaces the old.
- Ordinary messages can be left for the underlying Activity view and are not reachable again through Activity navigation.
- Confirmation messages are modal inside Echo Light: Activity navigation/collapse is locked; the confirmation button executes the action; clicking outside the Activity Bar cancels and restores the underlying view.
- The right expand chevron is disabled when History is empty and the current state has no expandable content.
- History remains date/time + type only and continues to reconcile against transcript-bearing session folders.
- Live Transcription remains intentionally deferred.


## Pass 1 Update 5 - Fast Transcription stress and responsiveness hardening
- Began with the approved Activity Bar refinements: locked collapsed appearance, preserved expanded zoning, Function Bar-matched typography, compact message height, Function Bar confirmation cancellation, and drag-safe confirmation behavior.
- Hardened verification lifecycle and cancellation/close races without moving media work onto the GUI thread.
- Added flat-root archive packaging as a required distribution check.
- Live Transcription remains deferred.

## Pass 1 Update 6 - Message interaction and Activity typography
- All transient messages now use click-versus-drag dismissal: a true background click clears the current message, while dragging the Echo Light background preserves it.
- Function Bar activation clears any current message before continuing the browse action.
- Empty History uses the same muted secondary treatment as OR CLICK HERE TO BROWSE; populated History uses the normal active header treatment.
- Message body copy uses the primary Activity-header / DRAG & DROP MEDIA HERE treatment.
- The approved collapsed Activity Bar and expanded zoning remain unchanged.
- Native Windows shell browsing-in-Function-Bar is intentionally not faked with a non-native Qt file browser; the current native picker remains until the Windows shell host is implemented.

## Pass 1 Update 7
- Replaced the standalone native QFileDialog browse path with the proven Course Builder Windows IExplorerBrowser host architecture.
- The Echo Function Bar remains the visual frame and expands equally left/right and downward within the GUI client bounds.
- The native Windows Explorer surface is hosted inside the expanded Function Bar.
- Compatible media activation by Explorer double-click/Enter collapses the Function Bar and enters the existing verification/Fast pipeline.
- ESC while browsing collapses the browser without entering the transcription ESC sequence.
- The Windows bridge is ported from the supplied Course Builder source; Echo's adapter is PyQt6-native.

## Pass 1 Update 8
- Corrected the PyQt6 QAbstractNativeEventFilter return contract used by the ported Windows Explorer host. Update 7 returned the PySide-style boolean and Windows logged repeated `invalid result from _WindowsShellKeyFilter.nativeEventFilter()` errors.
- While the browser is opening/open, the Activity Bar is visually covered and interaction-locked. Its underlying state is preserved and returns unchanged when browsing closes.
- A true left-click on exposed Echo Light background closes the browser. Background window dragging does not close it.
- ESC remains a browser-close action while browsing and does not enter the transcription ESC sequence.

## Pass 1 Update 9 - Landing Workspace Restore
- Parks the experimental embedded Windows IExplorerBrowser host path.
- Function Bar click now reuses Echo's existing landing-workspace expansion and geometry.
- Activity Bar is hidden and interaction-locked while the landing workspace is open.
- A plain click on exposed background closes the landing workspace; dragging the background/window does not.
- ESC closes the landing workspace first without advancing the transcription ESC sequence.
- Existing landing Source/Browse functionality remains the file-selection route.


## Update 11
- File browser is prepared on Function Bar activation but remains hidden throughout Landing expansion.
- Browser is revealed only after the existing Landing animation completes at the fully-open endpoint.
- Browser no longer uses the heavy 10 px nested-panel inset; it occupies the Landing content bounds with only a hairline edge inset.
- Closing/reversing the Landing hides the browser immediately.

## Update 13
- Replaced the Qt QFileDialog browser direction with a purpose-built Echo Light filesystem browser.
- Uses QFileSystemModel for live filesystem data and system-provided file/folder icons.
- Added Echo-styled Explorer navigation, sidebar locations, detail columns, filename/type controls, local search, and media-only file selection while keeping folders navigable.
- Restored a visible inset around the browser so the approved rounded Landing frame remains intact.
- Preserved Update 11 timing: browser remains hidden throughout expansion and appears only after the Landing animation completes.


Update 14 integrated GUI pass
- Browser presentation reuses Echo Light neutral glass/gold surface language instead of blue/cyan.
- Browser navigation glyphs use the thin OS-bar icon language; address history down-chevron restored.
- Approved default 1093x622 is the current Echo Light minimum size.
- Function Bar, Activity Bar, Landing browser and browser columns respond to larger windows.
- Confirmation affirmative action is gold-filled with white text and Enter confirms immediately.


## Pass 1 Update 15
- Refined Activity Status typography and single-source progress metrics.
- Added one-line percent complete, ETA, and elapsed metrics beneath the progress bar.
- Completion state now shows only Transcription complete plus OPEN FOLDER.
- History rows now prioritize source/session name with date/time and mode; height follows 1-5 items and scrolls beyond five.
- Active Fast/Live Function Bar prompts use explicit cancel/stop wording plus verification warning.
- Active transcription microphone face turns red.

## Update 16
- Active transcription mic uses approved Option C: dark face with restrained red rotating gradient ring.
- Intentional Fast cancellation is separated from worker failure and reports: Transcription cancelled. No file was created.
- History rows use uppercase source names, date/time, transcript format(s), mode, and explicit OPEN folder buttons; no leading file icons.

### Update 18
- Restored History to a naturally grouped two-line information row: source title above date/time, transcript format, and FAST/LIVE metadata; OPEN remains the only action at right.
- Reversed and softened the Activity Bar material gradient while retaining the Function Bar material family and opacity range.
- Corrected active mic pulse treatment: no gold while active, deep muted-red rotating gradient ring, and a restrained feathered red aura.

## Pass 1 Update 21
- Corrected expanded History to the approved one-line layout: SOURCE FILE | DATE + TIME | FORMAT | FAST/LIVE | OPEN.
- Expanded History now uses a dedicated 640 px base workspace while the collapsed Activity Bar remains at its locked 360 px base width.
- History columns are allocated right-to-left: OPEN, MODE, FORMAT, DATE/TIME are protected; SOURCE receives all remaining width and elides only when necessary.
- No History icon and no duration field.
- History OPEN hitboxes use the exact same body geometry as the painted rows.
- Dynamic 1-5 row height and 6+ scrolling retained.
