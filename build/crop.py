"""Turn the 2x screenshots plus their crop rectangles into 1080p frames.

Every crop is taken from a 3840x2160 render and downscaled to 1920x1080, so even the tightest
framing is built from more pixels than it ends up with. INTER_AREA is the right filter for
shrinking; anything else leaves the text shimmering as the crop moves.
"""
import json, os, sys
import cv2

SRC = sys.argv[1] if len(sys.argv) > 1 else "build/frames"
DST = sys.argv[2] if len(sys.argv) > 2 else "build/cropped"
W, H, SCALE = 1920, 1080, 2          # output size, and the deviceScaleFactor used to capture

os.makedirs(DST, exist_ok=True)
shots = json.load(open(os.path.join(SRC, "crops.json")))

for i, s in enumerate(shots):
    img = cv2.imread(s["file"], cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit("missing frame: " + s["file"])
    ih, iw = img.shape[:2]
    x, y = int(round(s["x"] * SCALE)), int(round(s["y"] * SCALE))
    w, h = int(round(s["w"] * SCALE)), int(round(s["h"] * SCALE))
    x, y = max(0, min(iw - 1, x)), max(0, min(ih - 1, y))
    w, h = max(8, min(iw - x, w)), max(8, min(ih - y, h))
    out = cv2.resize(img[y:y + h, x:x + w], (W, H), interpolation=cv2.INTER_AREA)
    cv2.imwrite(os.path.join(DST, "%05d.jpg" % i), out, [cv2.IMWRITE_JPEG_QUALITY, 94])
    if i % 200 == 0:
        print("  %d/%d" % (i, len(shots)), flush=True)

print("cropped %d frames -> %s" % (len(shots), DST))
