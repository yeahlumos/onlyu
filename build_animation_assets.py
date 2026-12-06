"""Convert the supplied image-frame Lottie animation to a transparent sprite."""
import base64
import io
import json
from pathlib import Path

from PIL import Image

root = Path(__file__).resolve().parent
animation = json.loads((root / "assets/source/跳跳猫.json").read_text(encoding="utf-8-sig"))
assets = {item["id"]: item for item in animation["assets"]}
layers = sorted(animation["layers"], key=lambda item: item["ip"])
frames = []
for index, layer in enumerate(layers):
    assert layer["ty"] == 2 and layer["ip"] == index and layer["op"] == index + 1
    encoded = assets[layer["refId"]]["p"]
    frames.append(Image.open(io.BytesIO(base64.b64decode(encoded.split(",", 1)[1]))).convert("RGBA"))
bounds = [frame.getchannel("A").getbbox() for frame in frames]
bounds = [bound for bound in bounds if bound]
crop = (min(b[0] for b in bounds), min(b[1] for b in bounds),
        max(b[2] for b in bounds), max(b[3] for b in bounds))
width, height = crop[2] - crop[0], crop[3] - crop[1]
columns = 10
sheet = Image.new("RGBA", (columns * width, ((len(frames) + columns - 1) // columns) * height))
for index, frame in enumerate(frames):
    sheet.paste(frame.crop(crop), ((index % columns) * width, (index // columns) * height))
(root / "assets").mkdir(exist_ok=True)
sheet.save(root / "assets/cat-sprite.png", optimize=True)
(root / "assets/cat-animation.json").write_text(json.dumps(dict(
    width=width, height=height, columns=columns, count=len(frames), fps=animation["fr"])), encoding="utf-8")
print(f"Converted {len(frames)} frames at {animation['fr']} fps; transparent bounds {width}x{height}.")
