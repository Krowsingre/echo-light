# Echo Light Pass 1 Update 22 verification

Corrective scope:
- Restored locked Activity Bar width for expanded History. History expands vertically only.
- History row remains SOURCE | DATE+TIME | FORMAT | FAST/LIVE | OPEN.
- One shared P=7 logical-pixel padding is used at both row edges and between every information section. Source receives remaining width and elides if required.
- History remains capped at five visible rows before scrolling.
- Exit/termination confirmation button no longer uses solid gold fill.
- Confirmation mouse interaction now arms on left-button press and executes only on release over the same button.
- Enter/Return routes directly to the pending confirmation action.

Verification performed in this environment:
1. Changed module compiled with py_compile and the full Python tree compiled with compileall.
2. Static Update 22 assertions checked locked History width, equal-P implementation, source elision, five-field row, 5-row cap, Enter/Return confirmation, normal confirmation fill, and press-versus-release event routing.
3. Source audit checked that the old 640px History expansion and mouse-press confirmation call are absent.
4. ZIP integrity is checked after packaging.

Environment limitation:
PyQt6 is not installed in the packaging container, so a live Qt render/event-loop test cannot truthfully be performed here. The included validation therefore does not claim a Windows runtime visual verification. The Windows self-test/runtime remains the final visual/event confirmation environment.
