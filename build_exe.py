"""Create the application icon and build a windowless standalone executable."""
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw

root = Path(__file__).resolve().parent
assets = root / "assets"
assets.mkdir(exist_ok=True)
image = Image.new("RGBA", (256, 256))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((8, 8, 248, 248), radius=62, fill="#012f48")
draw.rounded_rectangle((55, 63, 200, 171), radius=28, outline="#f1f5f9", width=12)
draw.line([(86, 171), (73, 199), (119, 172)], fill="#f1f5f9", width=11)
for x in (91, 128, 165):
    draw.ellipse((x-7, 110, x+7, 124), fill="#f1f5f9")
draw.ellipse((172, 38, 226, 92), fill="#be1420", outline="#012f48", width=6)
image.save(assets / "onlyu.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
subprocess.run([sys.executable, str(root / "build_animation_assets.py")], cwd=root, check=True)
subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm",
                "--workpath", ".cache/build/onlyu", "OnlyU.spec"],
               cwd=root, check=True)
