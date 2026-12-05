import io
import time
from datetime import datetime, timezone

from PIL import Image, ImageDraw, ImageFont


WIDTH, HEIGHT = 640, 360


def make_frame(camera_id: str, location: str, frame_number: int) -> bytes:
    image = Image.new("RGB", (WIDTH, HEIGHT), (18, 29, 29))
    draw = ImageDraw.Draw(image)
    horizon = 184
    draw.rectangle((0, 0, WIDTH, horizon), fill=(37, 55, 53))
    draw.rectangle((0, horizon, WIDTH, HEIGHT), fill=(26, 36, 34))
    draw.polygon(((0, 300), (255, horizon), (385, horizon), (WIDTH, 300), (WIDTH, HEIGHT), (0, HEIGHT)), fill=(38, 47, 44))
    draw.line((320, horizon + 18, 320, HEIGHT), fill=(126, 129, 94), width=2)
    draw.line((0, 252, WIDTH, 252), fill=(69, 78, 70), width=2)
    for x in range(30, WIDTH, 90):
        draw.rectangle((x, 55, x + 48, 175), fill=(47, 66, 63), outline=(77, 94, 88), width=2)
        draw.rectangle((x + 8, 70, x + 40, 119), fill=(73, 94, 87))
    offset = frame_number % 120
    person_x = (offset * 5) % (WIDTH + 80) - 40
    draw.ellipse((person_x - 8, 202, person_x + 8, 220), fill=(176, 169, 139))
    draw.polygon(((person_x - 12, 220), (person_x + 12, 220), (person_x + 18, 263), (person_x - 18, 263)), fill=(95, 111, 102))
    draw.line((0, 0, WIDTH, 0), fill=(99, 184, 150), width=3)
    draw.rectangle((12, 12, 245, 58), fill=(6, 13, 13))
    draw.text((23, 20), f"{camera_id}  |  LIVE", fill=(119, 226, 172))
    draw.text((23, 39), location[:30], fill=(181, 194, 184))
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    draw.rectangle((WIDTH - 230, 12, WIDTH - 12, 38), fill=(6, 13, 13))
    draw.text((WIDTH - 220, 19), now, fill=(224, 230, 221))
    draw.rectangle((0, HEIGHT - 22, WIDTH, HEIGHT), fill=(5, 10, 10))
    draw.text((12, HEIGHT - 16), "SYNTHETIC SOURCE  |  640x360  |  MJPEG", fill=(145, 160, 150))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=78)
    return buffer.getvalue()


def mjpeg_stream(camera_id: str, location: str):
    frame_number = 0
    while True:
        frame = make_frame(camera_id, location, frame_number)
        yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n"
        frame_number += 1
        time.sleep(0.5)
