"""Render the tray icon to a multi-size .ico for the executable."""

import sys
from pathlib import Path

from protpcb.tray import _icon_image

out = Path(sys.argv[1] if len(sys.argv) > 1 else "packaging/protpcb.ico")
img = _icon_image().resize((256, 256))
img.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(out)
