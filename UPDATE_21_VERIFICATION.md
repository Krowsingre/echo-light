# Echo Light Pass 1 Update 21 Verification

## Pass 1 - Change in isolation
PASS. At supported scale factors 1.00, 1.10, 1.20, and 1.32, the expanded History workspace reserves non-overlapping regions for SOURCE FILE, DATE + TIME, FORMAT, FAST/LIVE, and OPEN. At minimum/default scale SOURCE retains 176 px after all protected fields and four explicit 14 px gaps.

## Pass 2 - Full codebase integration
PASS. All Python files compile and parse. Collapsed Activity geometry remains based on SESSION_BAR_W. Expanded History alone uses the wider workspace. Painted History body geometry and OPEN-button interaction geometry match. Existing 1-5 dynamic height and 6+ scroll window remain in place.

## Pass 3 - Requirement audit
PASS. History is one line per transcription and ordered SOURCE FILE | DATE + TIME | FORMAT | FAST/LIVE | OPEN. No left icon. No elapsed/duration field. FORMAT is separately painted. OPEN remains the explicit folder action. SOURCE is the flexible field; protected fields cannot collapse into it. New sessions preserve the source media extension; older sessions are not assigned fabricated extensions.
