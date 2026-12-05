"""Before/After "Proposed Civil Concept" images: real dashcam frames, edited by an open image-edit model.

    python scripts/06_concepts.py --export docs/concepts/prompts.json   # prompts for colab/street_depth/qwen_edit.py
    python scripts/06_concepts.py                                        # label + pair the edits in docs/concepts/

The edit runs on Colab (Qwen-Image-Edit-2509, Apache-2.0, 4-bit on an L4): colab/street_depth/qwen_edit.py writes
<id>_after_raw.png next to the prompts. (FLUX.1 Kontext on Fireworks was the first plan; on 2026-12-05 Fireworks
no longer serves it serverless.) The "before" is the untouched frame; the "after" carries a strip saying
"Proposed Civil Concept · AI-generated", so nobody mistakes it for a photo.
Writes docs/concepts/<id>_before.jpg, <id>_after.jpg, <id>_pair.jpg and concepts.json, plus 1280-wide copies in
web/concepts/ and web/data/concepts.json for the web page.
"""

import argparse, json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "docs" / "concepts"
WEB = REPO / "web" / "concepts"

KEEP = ("Keep the camera viewpoint, the perspective, the sky, the buildings and the road geometry exactly as they are; "
        "photorealistic, same daylight and colours, no text, no logos, no watermark.")
VIADUCT = "Keep the monorail viaduct and station exactly as they are. "
NO_VIADUCT = "Do not add any bridge, viaduct, overpass or monorail. "
CONCEPTS = {
    "A": dict(src="F19.jpg", title="Refuge crossing + protected scooter lane, at the station",
              fix="X-06 · signalised crossing with a refuge island",
              prompt="Add a signalised pedestrian crossing across this wide arterial road just ahead of the monorail "
                     "station: crisp white zebra stripes across all lanes, a raised concrete refuge island in the middle "
                     "with low curbs, gentle wheelchair ramps and yellow tactile paving, a slim pedestrian signal on a "
                     "pole at each side, and a 2 m green-painted e-scooter lane along the right curb separated from "
                     "traffic by short white flexible posts. A few pedestrians are waiting on the refuge. " + VIADUCT + KEEP,
              place="South 90th at Narges station"),
    "B": dict(src="H15.jpg", title="Continuous sidewalk: bollards, level driveways, shade",
              fix="Sidewalk fix (SW type) · continuous sidewalk with bollards and level driveways, plus shade trees",
              prompt="Turn the right side of this residential street into a continuous safe sidewalk: a level light-grey "
                     "paved sidewalk 3 m wide running without steps across the driveways, dark grey steel bollards every "
                     "2 m along the curb so no car can park on it, and young shade trees in square tree pits. The two "
                     "people standing in the road now walk on the new sidewalk. Keep every parked car exactly where it "
                     "is, in the street lane. " + NO_VIADUCT + KEEP,
              place="Aziz El-Masry street"),
    "C": dict(src="B14.jpg", title="Evening: lit shade canopy + scooter dock under the station",
              fix="Shade + scooter fixes (SH, M types) · lit shade canopy and a scooter dock, at 19:30",
              prompt="Make it early evening just after sunset, deep blue sky, street lights on. Under the station on the "
                     "right sidewalk add a slim steel shade canopy with warm LED strip lights underneath, a row of 8 "
                     "parked shared e-scooters in a small dock with a sign post, and two people walking under the lit "
                     "canopy toward the station stairs. " + VIADUCT + KEEP,
              place="South 90th, approaching Narges station"),
}


def font(size):
    for f in ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    return ImageFont.load_default()


def labelled(img: Image.Image, text: str, sub: str, accent) -> Image.Image:
    W, H = img.size
    strip = 58
    out = Image.new("RGB", (W, H + strip), "white")
    out.paste(img, (0, 0))
    d = ImageDraw.Draw(out)
    d.rectangle([0, H, 10, H + strip], fill=accent)
    d.text((22, H + 6), text, fill=(27, 34, 48), font=font(22))
    d.text((22, H + 32), sub, fill=(90, 100, 115), font=font(16))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", default="", help="write the prompts as JSON for the Colab run and stop")
    ap.add_argument("--model", default="Qwen/Qwen-Image-Edit-2509")
    a = ap.parse_args()
    if a.export:
        Path(a.export).write_text(json.dumps({k: dict(src=c["src"], prompt=c["prompt"]) for k, c in CONCEPTS.items()},
                                             indent=1), encoding="utf-8")
        print("wrote", a.export)
        return
    run = json.loads((OUT / "run.json").read_text(encoding="utf-8")) if (OUT / "run.json").exists() else {}
    meta = {}
    for cid, c in CONCEPTS.items():
        raw = OUT / f"{cid}_after_raw.png"
        if not raw.exists():
            print(cid, "no edit yet"); continue
        src = Image.open(OUT / "src" / c["src"]).convert("RGB")
        after = Image.open(raw).convert("RGB").resize(src.size, Image.LANCZOS)
        b = labelled(src, f"Today · dashcam frame, {c['place']}", c["src"].replace(".jpg", "") + " · unedited",
                     (120, 128, 140))
        f = labelled(after, "Proposed Civil Concept · AI-generated", c["fix"], (15, 124, 140))
        pair = Image.new("RGB", (b.width * 2 + 16, b.height), "white")
        pair.paste(b, (0, 0)); pair.paste(f, (b.width + 16, 0))
        b.save(OUT / f"{cid}_before.jpg", quality=90); f.save(OUT / f"{cid}_after.jpg", quality=90)
        pair.save(OUT / f"{cid}_pair.jpg", quality=88)
        WEB.mkdir(parents=True, exist_ok=True)       # web copies, 1280 wide, for the "Proposed concepts" panel
        for im, tag in ((b, "before"), (f, "after")):
            im.resize((1280, round(im.height * 1280 / im.width)), Image.LANCZOS).save(WEB / f"{cid}_{tag}.jpg", quality=84)
        meta[cid] = dict(title=c["title"], src=c["src"], fix=c["fix"], prompt=c["prompt"], **run.get(cid, {}))
        print(cid, "pair written")
    (OUT / "concepts.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    (REPO / "web" / "data" / "concepts.json").write_text(json.dumps(
        {k: dict(title=v["title"], fix=v["fix"], before=f"concepts/{k}_before.jpg", after=f"concepts/{k}_after.jpg")
         for k, v in meta.items()}, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
