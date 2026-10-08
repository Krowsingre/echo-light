from pathlib import Path
import ast
import hashlib

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "echo_ui" / "light_shell.py"

EXPECTED_VISUAL_FUNCTION_HASHES = {'WindowButton.paintEvent': 'aacf2d10bc5b1d4febbf88af6c63e5ad2160ebfc483fd6f9f28700d6a643593b', 'LightShell._position_window_controls': '66134b851cb7527135e9a6673dd691b7eb974d9b8478c6d0f3a88435d196beed', 'LightShell._paint_background': 'a2bbbba6b7bf7b1c2bb183873f4d8c890130c947a73b81fdd2e1fd52e3247757', 'LightShell._brand_scale_factor': '34280f625031d12018289e7a0b5eac6df72ead085a4409bbb2984ef8a25dde66', 'LightShell._brand_target_rect': 'aca9ba4c8d5993e0a0e9dc5331922eb2436ff8a0c481817a955f00e8a1fb7c0e'}

# Every visual asset must be byte-for-byte identical to the approved OSBar 18 package.
manifest = (ROOT / "LOCKED_VISUAL_ASSETS.sha256").read_text(encoding="utf-8").splitlines()
for line in manifest:
    expected, rel = line.split(None, 1)
    path = ROOT / rel.strip()
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    assert actual == expected, (rel, expected, actual)

# Locked OSBar rendering/geometry functions remain AST-identical to the FBar 5 baseline.
# paintEvent is intentionally excluded because CText 2 adds approved text layers to it.
# _paint_brand_top_left is Light's own (echo_ui/light_app.py) and is not part of this lock.
tree = ast.parse(APP.read_text(encoding="utf-8"))
actual_hashes = {}
for node in tree.body:
    if isinstance(node, ast.ClassDef):
        for child in node.body:
            key = f"{node.name}.{getattr(child, 'name', '')}"
            if key in EXPECTED_VISUAL_FUNCTION_HASHES:
                actual_hashes[key] = hashlib.sha256(
                    ast.dump(child, include_attributes=False).encode("utf-8")
                ).hexdigest()

assert actual_hashes == EXPECTED_VISUAL_FUNCTION_HASHES, (EXPECTED_VISUAL_FUNCTION_HASHES, actual_hashes)

print("diagnostic visual lock validation: PASS")
