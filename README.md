# Echo Transcriber v0.0.1 Alpha - Tabs 7

- Home Mic, home Function Bar click, and media drag/drop now always enter the Transcription tab.
- Tab micro-relief is slightly stronger than Tabs 4 without changing locked geometry or local-background sampling.
- Existing tab press feedback, landing geometry, section geometry, and locked shell assets remain unchanged.

Echo Transcriber v0.0.1 Alpha - Mic 2

This iteration starts from FBar 5 without regenerating or replacing the approved shell.

Preserved unchanged
- OSBar visuals, assets, interaction, responsive brand rendering, and logging
- function-bar geometry, glass material, opacity, edge treatment, and radius
- session-bar geometry, top anchoring, glass material, opacity, edge treatment, and radius
- zero-session height of 34 logical px and no fake/preloaded session rows
- restored-window aspect behavior and square maximized/fullscreen presentation

CText 2 additions
- corrected the default-size vertical spacing of ECHO TRANSCRIBER and CAPTURE EVERY WORD against the approved concept
- added the thin centered warm-gold divider between CAPTURE EVERY WORD and the function bar
- preserved RECENT SESSIONS inside the existing zero-session bar
- no View All control, fake sessions, listening controls, drop controls, or other unrequested content

Version remains v0.0.1 Alpha. Iteration advances from CText 1 to CText 2.

CText 4 refinement:
- View All empty-state color now exactly matches center TRANSCRIBER.
- View All remains live antialiased vector text for clean OS-icon-like edge rendering.
- Enabled View All remains divider gold when real sessions exist.

## Mic 1
- begins the Mic phase from the approved CText 4 baseline
- adds the centered interactive vector microphone button to the function panel
- adds the approved-concept concentric resting audio-wave/ripple design around the microphone
- microphone hover/press visuals are implemented, but recording/transcription behavior is intentionally not connected yet
- preserves all approved CText 4 shell, identity, divider, View All, session, background, and OSBar work


## Mic 2
- replaces the Mic 1 compact bullseye treatment with a broader atmospheric acoustic field
- enlarges and deepens the microphone control, with a soft warm aura instead of a hard gold ring
- increases ring spacing and sharply reduces outer-ring contrast so the waves merge into the glass panel
- preserves the approved CText 4 shell, header, divider, View All states, panels, background, OSBar, and logging
- recording/transcription remains intentionally disconnected in this visual pass


## Mic 12
- precision refinement of the Mic 2 assembly against the approved concept
- slightly enlarges the microphone control and glyph while preserving the thin, clean icon language
- moves the complete mic assembly upward inside the unchanged function panel
- localizes the acoustic rings, reduces their outer definition, and accelerates opacity falloff
- concentrates the warm button aura closer to the control for more dimensional lighting
- preserves the approved CText 4 shell, function/session geometry, header, divider, View All states, background, OSBar, and logging
- recording/transcription remains intentionally disconnected in this visual pass


## FBF 2
- begins the FBF phase from the approved Mic 14 baseline
- locks the approved Mic 14 microphone assembly unchanged
- adds only the empty upload/drop bar at the bottom of the function panel
- uses equal 20 px left, right, and bottom padding
- upload bar fill is fully opaque (alpha 255)
- no upload text, icon, dashed border, interaction, or other content is added yet


## FBF 5
- upload-bar border uses the approved OS-icon tone at 15% opacity
- upload-bar interior no longer re-composites the translucent function gradient; it preserves the exact function-panel pixels beneath it so there is almost no visual fill difference
- geometry and all locked Mic 14 / shell visuals remain unchanged


FBF 9: Upload bar now reproduces and flattens the approved function-bar composite at its exact location, with OS-icon-tone dashed border at 12% opacity. Function bar and window-drag behavior remain locked from FBF 8.


## Sbar 2
- begins the Recent Sessions bar phase from the approved FBF 9 baseline
- temporarily hides the upload bar while session-bar geometry is developed
- keeps the Recent Sessions panel permanently expanded to the three-session footprint, even when empty
- reserves three empty rounded session slots with equal spacing between rows
- preserves the approved microphone button, concentric rings, function-bar material, background dragging, center identity, OSBar, and logging
- detailed session-slot styling/content is intentionally deferred


## Sbar 3
- Recent Sessions bottom clearance now equals the 11 px gap between the function bar and session bar at the approved default 1093 x 622 layout.
- The three empty concept-style session rows remain reserved inside the expanded panel.
- View All is completely hidden for zero through three sessions and appears only when more than three sessions exist.
- When visible, View All uses only the approved divider gold.


## Ubar 4

- Restarted from the user-supplied Sbar 3 source.
- Preserves the locked 360 px function-bar width, code-defined function material, mic geometry, rings, background, OS bar, and three Recent Sessions slots.
- Uses the approved 240 px function-bar height and moves Recent Sessions by the same 62 px to preserve the established 11 px gap.
- Adds the approved broken gold ellipse as left/right side segments with a restrained feathered glow.
- Enlarges the approved upload guidance for the real restored-window scale: DRAG & DROP MEDIA HERE / OR CLICK TO BROWSE.
- The legacy separate upload bar remains unpainted.

Ubar 6
- Keeps the approved Ubar 4 resting appearance unchanged.
- Clicking the function bar depresses the function surface visually while the microphone remains stationary; release on the bar opens the OS file browser.
- The function bar accepts local files by drag-and-drop. Accepted paths are retained for the session and written to the persistent runtime log.
- No hover treatment or other resting-state visual changes are introduced.


## Ubar 7

- Restores the microphone button outline to Echo's approved warm gold, using the same gold value as the approved center divider.
- Keeps the approved Ubar 6 function-bar press/depress appearance exactly as-is.
- Clicking and releasing the function bar intentionally performs no action for now.
- Function-bar drag-and-drop remains enabled and continues accepting local files.
- No other visual or interaction changes are introduced.


## Ubar 10
- Reduced pressed-state face darkening while preserving the approved click feel.
- Strengthened the mic-ring pressed-state micro-relief so the rings read as embossed rigid ridges over the depressed panel.
- Reduced text pressed-state relief to a very subtle embossed response.
- No geometry, mic-button, clipping, click-action, or drag-and-drop changes.


Ubar 11
- Refined the pressed function-bar face so it darkens less than Ubar 10.
- Reworked mic rings as a three-layer embossed ridge during press: highlight, original ring, and shadow.
- Restored visible three-layer embossed response to both upload prompt text lines while preserving their normal live colors.
- No geometry, mic position, ring clipping, click action, or drag-and-drop behavior changed.


Ubar 12: corrected only the pressed text relief. Ubar 11 ring/ridge rendering and all spacing/geometry remain locked and unchanged.


## Ubar 13
Pressed prompt text now uses a clearly visible embossed micro-relief while preserving the approved Ubar 11 mic-ring relief, current text geometry, and all function-bar geometry/behavior.

Ubar 14: tightened pressed-text embossing for clean normal-state-like glyph edges; approved ring ridges and all geometry remain unchanged.


## Landing 1
- Resets the design iteration to Landing 1.
- Function-bar secondary prompt is now `OR CLICK FOR MORE OPTIONS`.
- Clicking the function bar or microphone opens the blank landing workspace.
- Function-bar content and the complete Recent Sessions panel fade away while the approved function surface expands into the landing workspace.
- Clicking outside the landing workspace retracts it back into the function bar and restores Home content.
- Landing content is intentionally blank in this pass.


## Landing 2
- Corrects the blank Landing workspace to the approved recessed workspace design.
- The expanded workspace uses the restored-window corner curvature and leaves the Echo background visible outside it.
- Removes click-outside-to-Home behavior. Background clicks/drags remain available for moving the restored window.
- Escape remains the Home/retract trigger.
- Landing content remains intentionally blank.


## Landing 3
- Blank landing workspace geometry/material corrected against the approved concept.
- Escape remains the sole temporary return-to-Home trigger.
- Background dragging remains available while Landing is open.


## Landing 5
- Keeps the approved Landing workspace geometry unchanged.
- Rebuilds the blank workspace as a true recessed Echo-shell surface using the physical depth language established by the approved Ubar press/embossing work.
- The original function-bar material fades away during expansion instead of remaining beneath the expanded workspace.
- Removes conventional panel-outline styling in favor of broad inward pressure bands and restrained reflected return light.
- Escape remains the temporary return-to-Home trigger; exposed background remains a window-drag surface.


## Landing 6
- Matches the blank workspace silhouette to the supplied approved reference using shell-relative measurements.
- Narrows the side margins to the reference relationship while preserving its top/bottom placement and sweeping corners.
- Replaces the flat Landing 5 face with the reference's broad center illumination, clipped entirely inside the workspace.
- Keeps a single restrained perimeter edge. No embossing, bevel stack, halo, glow outside the workspace, or secondary outline.
- Landing remains blank; Escape returns Home; exposed background remains draggable.


## Landing 7

- Geometry-only correction against the approved 1650 x 928 blank-workspace reference.
- Restores literal reference margins: 36 px sides, 214 px top, 28 px bottom at reference scale.
- Replaces Landing's generic `addRoundedRect()` construction with an explicit cubic workspace silhouette path.
- Leaves Landing 6 face coloration in place temporarily so silhouette and placement can be judged independently.
- Escape remains the temporary return-to-Home trigger; exposed background remains draggable.

### Landing 7 rebuilt verification
- Rebuilt Landing 7 without incrementing because the prior Landing 7 did not satisfy its geometry objective.
- Uses the approved reference PNG as the literal workspace-face source instead of reconstructing its material from guessed gradients.
- Workspace top is structurally tied to `FUNCTION_BAR_TOP`.
- Left, right, and bottom use one shared shell margin.
- See `LANDING_REFERENCE_SPEC.txt` for the measured reference specification.


## Tpage 1
- Resets the development iteration from Landing 7 to Tpage 1.
- Preserves the approved Landing 7 shell, workspace geometry, assets, OS bar, background, and logging unchanged.
- Establishes the Transcription page as the only implemented landing-page destination for the next development phase.
- Live Transcription, History, and Preferences remain intentionally mapped to the blank landing template until their own page phases begin.
- At the default 1093 x 622 restored window, the code-defined landing workspace is x=23.54, y=156.00, w=1045.92, h=442.46 logical px.

## Tpage 2
- Implements the first active Transcription landing-page surface inside the existing code-defined landing workspace only.
- Adds persistent four-destination landing navigation. Transcription renders the active Tpage; Live Transcription, History, and Preferences deliberately route to the approved blank landing template.
- Preserves the existing shell, OS bar, center identity, background, landing geometry, and all content outside the landing workspace.
- Transcription queue uses only real selected media paths; no fake files are inserted.
- Adds the first compact right-side Transcription Options layout and a Start Transcription action surface. Backend transcription execution is intentionally not connected in this pass.
- No Pause or Stop controls are introduced.


## Tpage 4
- Fixes the landing-workspace mouse latch: the expanded landing page is now explicitly non-draggable and consumes presses before the global restored-window drag handler.
- Clears any stale window-drag state before routing landing-page releases.
- Restores the dedicated Return/Exit control at the far right of the landing navigation rail.
- Reworks Tpage navigation and Transcription content toward the approved Echo visual language while preserving the existing shell/background/OSBar assets.
- Transcription remains the only implemented page. Live Transcription, History, and Preferences continue to route to the blank landing template.
- Start Transcription remains a visual/action surface only; backend execution is deferred.

### Tpage 4 visual correction
- Rebuilds the active Transcription page around the approved two-column template while retaining the existing Echo shell palette and restrained treatment.
- Keeps the far-right Return/Exit control in the persistent function navigation.
- Keeps Live Transcription, History, and Preferences routed to the blank landing template.
- Removes Source/Save-To icon sections and Pause/Stop controls from the Transcription page design.
- Uses a single Start Transcription action area; this is reserved to become Cancel Transcription during an active operation.
- Preserves the Tpage 3 landing-workspace mouse-drag exclusion fix.

## Tpage 5

Tpage 5 replaces the earlier generic Qt-style approximation with a concept-measured reconstruction of the approved Transcription page. The navigation glyphs are fixed concept-derived transparent assets, while panels, controls, rows, action states, and navigation remain code-rendered for functional behavior and scaling. The existing Echo shell remains the palette/material source of truth. The far-right Return control remains present. Live Transcription, History, and Preferences continue to route to the blank landing template. The landing workspace remains excluded from frameless-window dragging.

## Tpage 6
Tabs-only calibration pass. The lower Transcription page body is intentionally blank. The approved landing surface is not reconstructed. Navigation icon crops are transparent fixed assets derived from the approved concept, including a dedicated Return asset. Primary tab labels use the exact approved ECHO tone (`UBAR_PRIMARY_COLOR`); secondary labels use the exact approved TRANSCRIBER tone (`UBAR_SECONDARY_COLOR`). The selected tab uses Echo's restrained warm-gold accent rather than the concept's brighter cyan. Existing routing and the landing-workspace no-drag fix remain intact.


## Outline 1
- Renames the landing-page development phase from Tpage to Outline and resets the iteration to 1.
- Replaces the unfinished landing-page content with temporary development scaffolding only.
- Defines five visible section boundaries: Tabs, Source / Upload, Output / Download, Transcript, and Transcribe Options.
- Keeps Tabs compact and unobtrusive at 42 logical px high.
- Keeps Source / Upload and Output / Download compact at 48 logical px high and side-by-side.
- Gives the remaining working area to Transcript and Transcribe Options at approximately a 2:1 width split.
- Section outlines/labels are temporary and can be removed independently as each section is completed.
- Landing-workspace clicks remain consumed so the frameless window cannot latch into drag behavior.


## Outline 2

- Transcript section now uses permanent section geometry rather than its temporary dashed development separator.
- Landing-edge inset is 12 logical px on both the left and bottom of Transcript.
- Transcript bottom-left curve is concentric with the landing shell bottom-left curve by using `landing_radius - inset`.
- Tabs, Source/Upload, Output/Download, and Transcribe Options remain temporary outlined scaffolding.
- No transcript controls/content have been introduced yet.


## Outline 5
- splits the temporary Tabs scaffold into four contiguous regions
- makes the first three tab regions equal width and the fourth exactly one third of a primary tab
- curves only the outer top-left and top-right corners, concentrically following the landing shell
- keeps all internal tab divisions and all bottom tab corners straight
- preserves the approved Transcript, Transcribe Options, and square Source/Output geometry from Outline 3


## Outline 5
- Added the same 8 logical px gap used by the other landing sections between all four tab regions.
- Preserved three equal primary tabs and a fourth tab exactly one third of a primary tab.
- Preserved only the outer top-left and top-right landing-concentric curves; all internal and bottom tab corners remain square.


## Tabs 1
- resets the landing navigation phase from Outline 5 to Tabs 1
- preserves the approved Outline 5 landing geometry exactly
- replaces the temporary dashed tab scaffold with restrained solid tab boundaries
- adds Transcription, Live Transcription, History, and Exit labels
- uses the approved warm Echo accent for a thin centered active-tab underline
- preserves the 8 px equal inter-tab padding, three equal primary widths, and one-third-width Exit tab
- preserves only the outer top-left and top-right landing-concentric curves
- routes Transcription, Live Transcription, and History through the existing landing page state; Exit retracts the landing workspace
- leaves Source/Upload and Output/Download as temporary development scaffolding
- preserves the approved Transcript and Transcribe Options geometry unchanged


## Tabs 2

The locked Tabs 1 geometry is unchanged. The tab-band gaps now reveal the exact Echo background, while each tab is painted as its own raised Echo surface. The active line-under treatment remains restrained warm gold.


## Tabs 3

- restores the complete landing-workspace top edge and approved 12 px padding above the tabs
- removes the Tabs 2 whole-band background repaint
- paints only each tab interior from the exact corresponding location in Echo's normal GUI background
- keeps the locked Outline 5 / Tabs 1 geometry, 8 px gaps, labels, and active warm-gold underline unchanged
- raises tabs only with restrained edge and shadow strokes, without tinting or replacing their local background artwork


## Tabs 7
- Mic entry opens Live Transcription.
- Function-bar click and media drop continue to open Transcription.
- Preserved approved tab elevation/click feel while removing intrusive perimeter and side borders for a cleaner edge treatment.


## Tabs 7
- Fixed Mic entry active-state mismatch: Mic now sets the same `live` page key used by the Live Transcription tab renderer and click routing.


## tSet 2
- Split Transcribe Options into padded Progress and Settings sections with the same 8 px internal gap used elsewhere.
- Progress is intentionally outlined for development.
- Progress and Settings sample the exact home-GUI background at their screen location and use the approved tab elevation.
- Began functional settings: auto-detect language, optimized Small model, TXT/SRT/VTT formats, Start/Cancel.
- Added lazy faster-whisper CPU/int8 transcription worker; selected/dropped media can transcribe without blocking the GUI.


## tSet 2
- Removed extra outer padding around Progress/Settings while preserving the approved 8 px gap between them.
- Reduced and darkened the Start Transcription control.
- No language, model, or output format is preselected.
- Language and Model are selectable dropdown-style controls; current selections feed the worker.
- Progress/Settings text uses clean high-contrast main-GUI typography.
- Added a transparent black readability veil over the exact location-matched GUI background.


## tSet 3
- Progress and Settings now use the exact GlassPanelSurface used by the Home function bar.
- Restored the approved bottom-right curve to Settings and kept Start Transcription clear of it.
- Dropdowns, checkboxes, and the progress track use the main-GUI TRANSCRIBER surface tone; dropdown text is black.
- Rebalanced typography, row spacing, dropdown height, progress bar height, and content alignment for the available panel size.


## tSet 4
- Rebuilt Progress to follow the supplied sample: heading/gold rule, white progress track, percent, and three metric columns.
- Rebuilt Settings to follow the supplied sample: heading/gold rule, aligned Language/Model dropdown rows, Output Formats row, separator, and action control.
- Language/Model controls and checkbox surfaces are white with black dropdown text.
- Restored full Start Transcription width and shaped its lower-right edge concentrically with the Settings section curve.


## tSet 5
- Progress and Settings now clip one continuous function-bar gradient; the 8 px physical gap remains.
- Progress and Settings headings use the bold counterpart to the clean main-GUI type treatment.
- Removed the gold header rules.
- Settings height is reduced by tightening only the header gap; Language/Model/Output row spacing is unchanged.
- Recovered vertical space is assigned to Progress, whose body labels now use the same 8 pt body size as Settings.
- Start Transcription remains full width and its lower-right radius is calculated concentrically from the Settings radius and inset.


## tSet 6
- Rebalanced Progress/Settings less aggressively while preserving the 8 px gap.
- Settings header-to-Language spacing now matches Progress header-to-progress-bar spacing.
- Progress and Settings use the exact tab raised-edge border language: same highlight/shadow colors and weights.
- Progress metrics use content-aware widths so Estimated Completion is not clipped.
- Start button uses equal bottom/right inset and a concentric lower-right curve derived from Settings.

## tscript 1
- Reset iteration under the tscript branch.
- Transcript now uses the same function-bar surface as Progress/Settings and the exact tab top-highlight/bottom-shadow depth treatment while preserving its locked lower-left curve.
- Fixed Settings lower-right rendering by clipping its raised-edge relief to the curved Settings path, preventing the bottom shadow from visually squaring the corner.
- Language and Model are real popup dropdown menus rather than click-to-cycle controls.
- Language choices are loaded lazily from Faster-Whisper's supported language map when available, with Auto-detect first; Model exposes only Echo worker-supported model configurations.


## tscript 2
- Transcript explicitly uses the same FUNCTION_FILL_STOPS transparency progression as the Home function bar.
- Progress and Settings retain one shared function-surface coordinate space, so their transparency/gradient progression is continuous across both sections and does not restart at Settings.
- Transcript heading now exactly matches Progress/Settings heading typography, size, weight, spacing, color, and inset.


## tscript 3
- Experiment only on active Transcription content surfaces: exact location-matched main GUI background is painted beneath Transcript, Progress, and Settings before their existing translucent function-bar material.
- Progress and Settings remain one continuous transparency/gradient coordinate space.
- No Import/Source, Export/Output, tab, geometry, border, curve, control, heading, navigation, or transcription behavior was changed.


## tscript 4
- Transcript now has one reusable segment-row format repeated dynamically for every Faster-Whisper segment.
- Each row displays start/end time, segment number, and transcript text.
- Worker emits completed segments to the GUI as transcription proceeds.
- Newest rows remain visible when the available transcript area is filled.
- Existing Transcript surface, heading, geometry, bottom-left curve, tab-depth treatment, and tscript 3 background experiment are preserved.
- No Source/Output, Progress/Settings, tabs, navigation, or unrelated GUI geometry was redesigned.


## tscript 5
- The Transcript row architecture is now visible in the idle state.
- Empty rows show only structure: timestamp column, segment-number column, text region, and row separators. No fake transcript data is inserted.
- Real Faster-Whisper segments populate those same rows during transcription.
- No other application section or behavior was changed.


## tscript 6
- Transcript only: replaced the location-matched background artwork underlay with a coded atmospheric gradient derived from the main GUI's upper tonal progression.
- No main-background image, arcs, mountains, or texture are painted into Transcript.
- Existing Transcript transparency material, depth, geometry, curve, heading, and repeated row architecture remain on top.
- Progress/Settings and all other program sections are unchanged.


## tscript 7
- Transcript only: replaced the tscript 6 invented atmospheric gradient/glow with the measured vertical tonal progression between the two green-marked GUI background bands in the supplied screenshot.
- Sampled broad band means (green annotation excluded): upper approximately RGB 34/45/40; lower approximately RGB 25/32/30.
- No background artwork, circle, landscape, texture, or radial glow is reproduced.
- Existing Transcript transparency overlay, rows, heading, geometry, curve, and depth remain unchanged.


## tscript 8
- Corrected the Transcript gradient starting point. It no longer restarts with the upper reference-band color at the top of Transcript.
- Transcript now represents the later Y-slice of one conceptual gradient continuing from the upper marked reference, through Source/Output, through Transcript, toward the lower marked reference.
- Removed the overly bright top-of-Transcript starting state while preserving the lower target.
- No other section or behavior changed.


## tscript 9
- Transcript background now uses one page-space gradient whose 0% coordinate is the top edge of Source/Upload and Output/Download.
- The gradient continues through the Source/Output vertical span and through the main content area to the bottom.
- Transcript clips its own portion of that gradient rather than restarting it at the Transcript top.
- Removed the second Function Bar vertical fill overlay from Transcript so it cannot distort the page-space progression.
- Transcript retains its approved tab-like top highlight/bottom shadow, geometry, curve, heading, and repeating rows.
- No other section was changed.


## tscript 10
- One shared page-space gradient now begins at the top of Source/Upload + Output/Download and ends at the bottom of the Transcription content area.
- Source/Upload, Output/Download, Transcript, Transcription Progress, and Transcription Settings all display their own clipped portion of that exact same gradient.
- Physical gaps/padding are not painted. The gradient mathematically continues behind them and resumes at the correct Y-coordinate in the next section.
- Progress and Settings no longer use the competing background-artwork/function-bar fill stack; they retain their existing depth strokes, geometry, curves, headings, and controls.
- No navigation, tab geometry, transcript-row behavior, or transcription-engine behavior changed.


## tscript 11
- Replaced the hand-authored RGB gradient with a gradient/illumination field derived directly from the approved main GUI background.
- The field is generated by reducing the approved background to 8x5 samples, reconstructing smoothly, and heavily blurring it. Fine artwork is destroyed: no rings, shoreline, rocks, ripples, reflections, or texture remain.
- Source/Upload, Output/Download, Transcript, Progress, and Settings all sample this one field using the exact same full-window coordinate mapping as the main GUI background.
- Padding/gaps are never painted, but the field continues mathematically behind them, so each next section resumes at the correct X/Y state.
- Existing section geometry, borders/depth, curves, headings, controls, transcript rows, navigation, and transcription behavior are unchanged.


## tscript 12
- Removed the tscript 11 reconstructed 2D illumination field completely.
- Uses exactly one linear vertical gradient with exactly two color stops.
- Start endpoint sampled from the bottom edge inside the upper green reference: RGB (np.int64(45), np.int64(61), np.int64(52)).
- End endpoint sampled from the top edge inside the lower green reference: RGB (np.int64(25), np.int64(29), np.int64(30)).
- The gradient coordinate span is top of Source/Upload + Output/Download through bottom of Transcript/Settings.
- Source, Output, Transcript, Progress, and Settings reveal their corresponding slices of that same gradient.
- Padding and physical gaps are not painted.
- No secondary Function Bar gradient, glow, illumination field, artwork crop, or intermediate color stops are applied.


## tscript 14
- Corrected the secondary landing background mapping: it now uses the exact same full-window coordinate formula as Echo's primary `background_square.png`.
- The secondary image is therefore treated as though it replaced the primary background, but it is visible only through the raised Source/Upload, Output/Download, Transcript, Progress, and Settings sections.
- Landing workspace padding/gaps are not painted by the secondary-background helper and remain the existing landing workspace surface.
- The existing Function Bar color/alpha stops were not edited. Its overlay is clipped to the raised sections only and uses one full-window coordinate space so its progression does not restart per section.
- Existing section geometry, controls, curves, transcript rows, tabs, and transcription behavior are unchanged.


## Pass 2 Windows model-discovery verification
Open the Transcription tab and open the Model selector once. Echo writes `logs/model_discovery.log`.
That report records every Whisper cache candidate, exact snapshot path, the files present in that snapshot, why it was advertised or rejected, and the final models shown by Echo. Discovery itself performs no network download. Send `logs/model_discovery.log` back for the Base/Small/Tiny verification gate.


## Echo Light Pass 1 Update 5
- Fast Transcription stress/responsiveness hardening.
- Approved collapsed Activity Bar remains unchanged.
- Expanded Activity headers now use Function Bar primary typography; content and action-button text use Function Bar secondary typography.
- Message Activity instances size organically to their content instead of using the fixed Status/History height.
- Function Bar clicks cancel a pending confirmation and continue into the normal browse interaction.
- Window dragging does not cancel a pending confirmation; a true outside click does.
- Media-verification cancellation/close lifecycle hardened so late verifier results cannot start transcription after cancellation.
- Distribution ZIP root is flat: application contents are at archive root with no extra wrapper directory.

### Echo Light Pass 1 Update 9
Echo Light now reuses the existing Echo landing workspace when the Function Bar is clicked. The experimental embedded Explorer host is parked. Activity is locked beneath the expanded workspace; background click closes it, while window drag does not.

Update 13: Echo Light now uses its own dark filesystem-backed browser modeled on the approved Echo Files concept. The browser is revealed only after the Landing opening animation completes.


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
