# Echo Light Update 26 — verification questions and results

Baseline: supplied Echo_Light_v0.0.1_Pass_1_Update_25.zip.
Only application source changed: echo_ui/light_app.py. Version metadata advances to update26.

## Approved changes

- All Activity Bar headers, including both layers during view animation, are horizontally centered within the existing header zone.
- All Messages are horizontally centered within the existing content zone, retaining top alignment and word wrapping.
- Messages use the exact browse-prompt font: Segoe UI, 9px, normal weight, absolute 1.2px letter spacing, kerning enabled. Update 25 already used the same size/spacing; this update explicitly retains and verifies it. The existing message-height calculation is preserved to avoid changing approved dimensions.
- History Open and both confirmation labels retain the original normal fill, border, font, text color, geometry and corner radii.
- Hover uses opaque gold RGB 184/158/103 and opaque white text. Press retains that treatment and adds the Function Bar circle's existing micro-relief to the text: shadow at +1.10/+1.10, highlight at -0.95/-0.95, then unchanged live glyphs. Shadow/highlight colors and alpha formula come directly from Ubar 11, using the first circle's existing alpha.
- History Open now arms on press and opens on release over the same row. Release restores hover; moving out restores normal. Dragging out and releasing cancels the click. Confirmation retains its existing release-based action.

## Three verification passes

1. **Source and scope:** PASS. All Python sources parse. 266 original files are byte-identical to Update 25. All existing EchoLightWindow methods are AST-identical except initialization, Activity Bar painting, mouse press and mouse release; three narrowly scoped painting/pointer helpers are added. Geometry methods, message sizing, History data/layout, keyboard behavior, persistent logging, Function Bar, browser code and all assets are preserved. All 18 inherited History/keyboard questions pass using the new normal-fill source location; the historical test files remain unchanged.
2. **Interaction behavior:** PASS. Offscreen Qt mouse events verify arming, held appearance, release over the original target, drag-out cancellation, re-entry, release over another row, and mouse-out. Both CONFIRM CLOSE and CONFIRM TERMINATION are checked. Folder-opening and termination callbacks are intercepted so verification does not open folders or close a working session.
3. **Rendered appearance and typography:** PASS. With the actual Windows Segoe UI font loaded, normal-state button crops are pixel-identical to the baseline. Hover fills are checked by pixel color, held text produces relief, release/mouse-out restores the expected pixels. Font objects match the browse prompt exactly; centered flags are checked for all three headers, both animated layers, and wrapped Messages. Relief offsets, colors and white live glyphs are verified. The focused suite contains 33 passing checks across passes 2 and 3.

The delivered ZIP is extracted into a clean verification directory and the focused source/runtime checks are rerun against its contents before delivery.

## Requirement questions

| Question | Result / evidence |
|---|---|
| Are all Activity Bar headers centered? | PASS — History, Status, Messages, outgoing and incoming animated headers. |
| Are all Messages centered and still wrapped? | PASS — shared Messages rendering path, centered and word-wrap flags. |
| Does Messages kerning/letter spacing match “or click here to browse”? | PASS — exact QFont equality, including kerning and absolute tracking. |
| Is the current normal button appearance preserved exactly? | PASS — baseline pixel equality for History Open and both confirmation labels. |
| Does hover fill the entire button gold and make its text white? | PASS — opaque established gold fill and white text; original rounded geometry retained. |
| Does a held press retain gold/white and emboss only the text using the circular-control reference? | PASS — exact relief reference values; live glyph positions unchanged. |
| Does release while hovered restore hover, and mouse-out restore normal? | PASS — pixel equality after release and after leaving; re-entry also checked. |
| Are approved dimensions, layout and History structure preserved? | PASS — geometry methods/History data AST-identical; row/button rect equality against baseline. |
| Is OS file-browser behavior preserved? | PASS — all browser files and launch routing unchanged. |
| Is persistent logging intact? | PASS — logging files/setup unchanged; startup self-test writes echo.log, native_fault.log and render_diagnostics.log. History-open log still runs when the release activates the action. |

## Supporting checks and limits

- General static validation: PASS.
- Shortcut registry validation: PASS.
- Startup/asset self-test: PASS.
- Two inherited checks fail identically on the untouched Update 25 ZIP and on Update 26: diagnostic_visual_lock_validation.py has outdated expected AST hashes; model_catalog_validation.py expects only its synthetic cache entries but also discovers existing installed models. These are documented baseline failures, not repaired in this UI-only change. The locked visual asset manifest portion passes, and direct baseline file comparisons independently verify unchanged visuals/code.
- Older Update 22–25 checks that require the exact old inline confirmation-fill expression are superseded for this change by pixel comparisons and the Update 26 scope audit. Their original files are preserved for historical reference.
- Verification uses offscreen Qt rendering and events, not a live end-to-end transcription run. Original transcribing and native browser code remain byte-identical.

Full focused question results: UPDATE_26_RUNTIME_RESULTS.txt.
Actual rendered button states: UPDATE_26_BUTTON_STATES.png.
Run the app using the existing run_echo_light.bat after extracting the ZIP and using the existing dependencies.
