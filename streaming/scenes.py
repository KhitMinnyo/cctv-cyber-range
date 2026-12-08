"""Procedural synthetic surveillance scenes rendered by Pillow into FFmpeg frames."""

from PIL import Image, ImageDraw, ImageFont
import math
from PIL import ImageFilter

# Scene IDs intentionally describe the desired camera view, not just a color palette.
SCENES = {
    "cctv_hallway": ("NORTH ENTRANCE", "entrance"), "cctv_loading_bay": ("LOADING BAY", "loading"),
    "cctv_lobby": ("MAIN LOBBY", "lobby"), "cctv_corridor": ("EAST CORRIDOR", "corridor"),
    "cctv_parking": ("PARKING GARAGE", "parking"), "cctv_server_room": ("SERVER ROOM", "servers"),
    "cctv_perimeter": ("SOUTH ENTRANCE", "outdoor"), "cctv_reception": ("RECEPTION", "reception"),
    "cctv_warehouse": ("WAREHOUSE AISLE A", "warehouse"), "cctv_retail": ("WAREHOUSE AISLE B", "retail"),
    "cctv_office": ("EAST PERIMETER", "perimeter_east"), "cctv_stairwell": ("WEST PERIMETER", "perimeter_west"),
}
SCENE_PRESETS = {
    "cctv_hallway": ("0x777c75", "0x454744", "0xb4b9ae", "NORTH ENTRANCE"),
    "cctv_lobby": ("0x9b968b", "0x565248", "0xc7b98f", "MAIN LOBBY"),
    "cctv_parking": ("0x555d60", "0x34383a", "0xc7b85a", "PARKING GARAGE"),
    "cctv_warehouse": ("0x746d5c", "0x49473f", "0xa99a70", "WAREHOUSE AISLE A"),
    "cctv_server_room": ("0x48565a", "0x303b3d", "0x47b8aa", "SERVER ROOM"),
    "cctv_reception": ("0x969087", "0x54504a", "0x7297a4", "RECEPTION"),
    "cctv_loading_bay": ("0x77776d", "0x464643", "0xc68d52", "LOADING BAY"),
    "cctv_perimeter": ("0x626c5f", "0x374239", "0xb5ad76", "SOUTH ENTRANCE"),
    "cctv_office": ("0x848078", "0x4e4d49", "0x7994aa", "EAST PERIMETER"),
    "cctv_stairwell": ("0x696863", "0x3b3b39", "0xa69a7c", "WEST PERIMETER"),
    "cctv_corridor": ("0x7e8079", "0x454744", "0xb4b9ae", "EAST CORRIDOR"),
    "cctv_retail": ("0x928b7b", "0x514d45", "0xc28165", "WAREHOUSE AISLE B"),
}
PALETTES = {
    "indoor": ((94, 101, 98), (169, 164, 148), (59, 64, 61)),
    "warehouse": ((103, 99, 81), (142, 130, 101), (43, 45, 40)),
    "outdoor": ((82, 103, 91), (126, 132, 109), (47, 64, 54)),
    "parking": ((69, 77, 81), (85, 87, 84), (39, 43, 46)),
    "server": ((41, 58, 63), (48, 61, 63), (24, 32, 35)),
}


def scene_for_camera(camera: dict) -> dict:
    pattern = camera.get("stream", {}).get("pattern", "")
    if pattern not in SCENE_PRESETS:
        presets = tuple(SCENE_PRESETS)
        try:
            index = (int(camera["device_id"][-2:]) - 1) % len(presets)
        except (KeyError, TypeError, ValueError):
            index = 0
        pattern = presets[index]
    label, kind = SCENES[pattern]
    wall, floor, accent, _ = SCENE_PRESETS[pattern]
    palette = PALETTES["warehouse" if kind.startswith("warehouse") or kind in {"loading", "loading_aisle", "retail"} else "outdoor" if kind.startswith("outdoor") or kind.startswith("perimeter") else "parking" if kind == "parking" else "server" if kind == "servers" else "indoor"]
    return {"name": pattern, "kind": kind, "label": label, "palette": palette, "wall": wall, "floor": floor, "accent": accent, "night": kind in {"perimeter_east", "perimeter_west", "servers"}}


def _polygon(draw, xy, fill, outline=None, width=1):
    draw.polygon(xy, fill=fill)
    if outline:
        draw.line(xy + [xy[0]], fill=outline, width=width)


def _person(draw, x, ground, scale, phase, color):
    # Alternating stride and arm swing provide a readable CCTV walking silhouette.
    stride = math.sin(phase) * scale * 3
    head = (int(x), int(ground - scale * 25))
    r = max(2, int(scale * 4))
    draw.ellipse((head[0]-r, head[1]-r, head[0]+r, head[1]+r), fill=(186, 157, 128))
    torso = int(scale * 13)
    draw.line((x, ground-scale*21, x, ground-scale*8), fill=color, width=max(2, int(scale*4)))
    draw.line((x, ground-scale*18, x-scale*5, ground-scale*12+stride), fill=color, width=max(2,int(scale*2)))
    draw.line((x, ground-scale*18, x+scale*5, ground-scale*12-stride), fill=color, width=max(2,int(scale*2)))
    draw.line((x, ground-scale*8, x-scale*4-stride, ground), fill=(35,37,36), width=max(2,int(scale*3)))
    draw.line((x, ground-scale*8, x+scale*4+stride, ground), fill=(35,37,36), width=max(2,int(scale*3)))


def _vehicle(draw, x, y, scale, color, forklift=False):
    x, y, s = int(x), int(y), scale
    body = [(x-30*s,y-13*s),(x+24*s,y-13*s),(x+30*s,y),(x+29*s,y+6*s),(x-30*s,y+6*s)]
    _polygon(draw, body, color, (24,27,27), max(1,int(s)))
    if forklift:
        draw.rectangle((x-13*s,y-25*s,x+8*s,y-13*s), fill=(111,141,142), outline=(31,38,38), width=max(1,int(s)))
        draw.line((x+29*s,y-28*s,x+29*s,y+9*s), fill=(27,31,29), width=max(1,int(2*s)))
        draw.line((x+25*s,y+9*s,x+48*s,y+9*s), fill=(27,31,29), width=max(1,int(2*s)))
        draw.line((x+26*s,y-2*s,x+44*s,y-2*s), fill=(27,31,29), width=max(1,int(s)))
    else:
        _polygon(draw, [(x-15*s,y-13*s),(x-8*s,y-24*s),(x+13*s,y-24*s),(x+22*s,y-13*s)], (133,151,151), (37,42,41), max(1,int(s)))
    for wx in (x-19*s,x+17*s):
        rr=max(2,int(5*s)); draw.ellipse((wx-rr,y+2*s-rr,wx+rr,y+2*s+rr), fill=(21,23,23))


def render_frame(camera: dict, timestamp: float, width: int, height: int) -> Image.Image:
    """Draw a perspective-rich, continuously animated frame for a camera."""
    spec = scene_for_camera(camera); kind=spec["kind"]; t=timestamp
    wall, floor, dark = spec["palette"]
    im=Image.new("RGB",(width,height),wall); d=ImageDraw.Draw(im)
    horizon=int(height*.45) if kind in {"outdoor","perimeter","perimeter_east","perimeter_west","parking","warehouse","loading","loading_aisle","retail"} else int(height*.38)
    # Ceiling and converging floor edges establish a fixed, elevated camera viewpoint.
    _polygon(d,[(0,0),(width,0),(width,horizon+18),(0,horizon+18)],tuple(max(0,c-18) for c in wall))
    d.rectangle((0,horizon,width,height),fill=floor)
    if kind in {"outdoor","perimeter","perimeter_east","perimeter_west"}:
        d.rectangle((0,horizon,width,int(height*.64)),fill=(69,91,72))
        for i in range(9):
            x=i*width//8
            d.line((x,horizon,x+int((x-width/2)*.13),height),fill=(101,104,88),width=max(1,width//320))
        for x in (width*.12,width*.83):
            d.rectangle((x,horizon-12,x+width*.018,height*.56),fill=(40,48,42))
        for i in range(5):
            x=int(width*(.05+i*.2)); d.ellipse((x,horizon-38,x+width*.12,horizon+15),fill=(47+i*2,71+i*2,52))
        for x in (width*.2,width*.79):
            d.rectangle((x,horizon-30,x+width*.12,horizon-15),fill=(189,190,159))
        if kind in {"perimeter_east","perimeter_west"}:
            # Fence rails, posts, warning placards, and alternating security-light pools.
            for yoff in (0,.13,.27):
                y=int(horizon+height*yoff)
                d.line((0,y,width,y),fill=(151,157,140),width=max(2,width//240))
            for i in range(11):
                x=int(width*i/10)
                d.line((x,horizon-4,x,height*.72),fill=(47,53,47),width=max(2,width//320))
            for x in (width*.12,width*.78):
                d.rectangle((x,horizon-28,x+width*.13,horizon+8),fill=(185,179,142),outline=(48,49,41))
                d.text((x+4,horizon-24),"SECURITY",fill=(43,48,42),font=ImageFont.load_default())
            for x in (width*.25,width*.75):
                d.ellipse((x-width*.10,horizon-10,x+width*.10,horizon+height*.16),fill=(125,132,95))
    elif kind == "retail":
        # Supermarket shelving and a checkout counter distinguish retail from industrial storage.
        for side in (0,1):
            x=int(width*(.04 if side==0 else .70))
            d.rectangle((x,horizon*.25,x+width*.26,height*.80),fill=(67,73,65),outline=(38,43,39),width=max(2,width//240))
            for level in range(4):
                sy=int(horizon*.28+level*height*.13)
                d.line((x,sy,x+width*.26,sy),fill=(179,164,132),width=max(2,width//180))
                for item in range(4):
                    ix=x+int(width*(.02+item*.055)); iy=sy-int(height*.07)
                    d.rectangle((ix,iy,ix+width*.04,sy-2),fill=((143+item*9,102+level*11,67+item*5)),outline=(46,43,37))
        d.polygon([(width*.27,horizon),(width*.73,horizon),(width*.92,height),(width*.08,height)],fill=(132,124,102))
    elif kind in {"warehouse","loading","loading_aisle"}:
        # Tall industrial racks recede toward the vanishing point, with beams, cartons and labels.
        for side in (0,1):
            for bay in range(5):
                depth=(bay+1)/5; y=int(horizon+(height-horizon)*depth*.75); x=int((.02+bay*.025)*width) if side==0 else int(width*(.78+bay*.035))
                rackw=int(width*(.16-depth*.055)); d.rectangle((x,y-height*.30*depth,x+rackw,y),fill=(69,67,57),outline=(35,38,35),width=max(1,width//240))
                for shelf in range(1,4):
                    sy=y-int(height*.30*depth)+shelf*int(height*.075*depth)
                    d.line((x,sy,x+rackw,sy),fill=(187,151,74),width=max(2,width//180))
                    for box in range(3):
                        bx=x+int(rackw*(.08+box*.29)); d.rectangle((bx,sy-int(height*.06*depth),bx+int(rackw*.22),sy-2),fill=((139+box*7,113+bay*3,77)))
        for lane in range(7):
            x=int(width*(.28+lane*.075)); d.line((width//2,horizon,x,height),fill=(194,173,105),width=max(1,width//360))
    elif kind=="servers":
        for i in range(5):
            x=int(width*(.06+i*.19)); d.rectangle((x,horizon-4,x+width*.14,height*.94),fill=(25,33,36),outline=(117,130,131),width=max(2,width//300))
            for row in range(7):
                y=int(horizon+row*height*.065); d.rectangle((x+width*.012,y,x+width*.128,y+height*.052),fill=(42,53,57),outline=(78,90,91))
                for led in range(4):
                    c=((70,220,148),(56,172,223),(217,178,73))[(row+led+i)%3]
                    d.ellipse((x+width*(.022+led*.022),y+height*.015,x+width*(.03+led*.022),y+height*.027),fill=c)
        d.rectangle((0,int(height*.93),width,height),fill=(23,29,30))
    elif kind == "lobby":
        # Open atrium, broad glazing, and a central reception island.
        d.rectangle((width*.07,horizon*.08,width*.93,horizon*.94),fill=(89,108,104),outline=(38,47,46),width=3)
        for k in range(1,7): d.line((width*(.07+k*.123),horizon*.1,width*(.07+k*.123),horizon*.92),fill=(174,190,181),width=2)
        d.rectangle((width*.20,horizon*.22,width*.80,horizon*.62),fill=(137,159,155),outline=(43,54,52),width=2)
        for xx in (width*.29,width*.48,width*.67): d.line((xx,horizon*.22,xx,horizon*.62),fill=(207,210,191),width=2)
        d.polygon([(width*.34,height*.72),(width*.67,height*.72),(width*.76,height*.84),(width*.26,height*.84)],fill=(112,89,68),outline=(42,39,34))
        d.rectangle((width*.43,height*.65,width*.57,height*.73),fill=(169,150,125))
    else:
        # Door and window geometry; different spatial arrangement for lobby, reception, corridor.
        if kind == "reception":
            d.rectangle((width*.04,horizon*.20,width*.41,horizon*.92),fill=(65,89,91),outline=(31,42,42),width=3)
            for k in range(5): d.line((width*(.07+k*.075),horizon*.22,width*(.07+k*.075),horizon*.90),fill=(149,179,177),width=2)
            d.rectangle((width*.48,horizon*.69,width*.96,horizon*.90),fill=(105,81,59),outline=(42,39,34),width=3)
            d.rectangle((width*.54,horizon*.57,width*.82,horizon*.72),fill=(174,160,137),outline=(55,48,42),width=2)
            for xx in (width*.19,width*.52,width*.84): d.ellipse((xx,horizon*.06,xx+width*.10,horizon*.25),fill=(225,218,192))
        elif kind == "lobby":
            d.rectangle((width*.10,horizon*.22,width*.36,horizon*.98),fill=(73,84,82),outline=(34,41,40),width=3)
            for k in range(3): d.line((width*(.16+k*.07),horizon*.25,width*(.16+k*.07),horizon*.95),fill=(178,194,187),width=2)
            d.rectangle((width*.57,horizon*.42,width*.94,horizon*.92),fill=(113,103,83),outline=(46,47,42),width=3)
            d.ellipse((width*.74,horizon*.32,width*.79,horizon*.42),fill=(210,188,157))
            d.rectangle((width*.70,horizon*.42,width*.84,horizon*.56),fill=(83,95,96))
            for xx in (width*.15,width*.45,width*.81): d.ellipse((xx,horizon*.05,xx+width*.09,horizon*.25),fill=(217,211,183))
        else:
            for side in (0,1):
                x=int(width*(.08 if side==0 else .77)); d.rectangle((x,horizon*.15,x+width*.15,horizon),fill=(57,64,62),outline=(32,37,36),width=3)
                d.rectangle((x+width*.012,horizon*.19,x+width*.138,horizon*.94),fill=(113,120,112))
                d.ellipse((x+width*.11,horizon*.60,x+width*.125,horizon*.64),fill=(211,186,106))
            d.line((width*.5,horizon,width*.5,height),fill=(202,195,174),width=max(1,width//300))
            for xx in (width*.22,width*.5,width*.78): d.ellipse((xx,horizon*.08,xx+width*.09,horizon*.21),fill=(222,218,200))
        for i in range(8):
            y=int(horizon+(height-horizon)*i/8); spread=int(width*(.02+.17*i/8)); d.line((width//2-spread,y,width//2+spread,y),fill=(floor[0]+18,floor[1]+17,floor[2]+14),width=1)
    # Parking columns and road bays.
    if kind=="parking":
        for x in (width*.12,width*.48,width*.84):
            d.rectangle((x,horizon*.38,x+width*.055,height*.91),fill=(122,124,117),outline=(38,41,41),width=3)
            d.rectangle((x-width*.03,horizon*.36,x+width*.085,horizon*.40),fill=(183,180,164))
        for i in range(7): d.line((width*(.18+i*.10),height,width*(.38+i*.035),horizon),fill=(204,190,125),width=max(1,width//320))
    # Add believable room detail: perspective tile seams, acoustic ceiling panels,
    # practical lights, signage, furniture and soft-edged architectural shadows.
    # Keep fixed geometry deterministic so every frame of a stream is a seamless scene.
    horizon = max(1, horizon)
    for i in range(13):
        u = i / 12
        x = int(width * u)
        draw_y = horizon + int((height - horizon) * (u ** 1.65))
        d.line((width // 2, horizon, x, height), fill=tuple(max(0, c - 12) for c in floor), width=max(1, width // 900))
        d.line((0, draw_y, width, draw_y), fill=tuple(min(255, c + 8) for c in floor), width=max(1, width // 800))
    # Light fixtures, wall panels and dimensional doors create a recognizable elevated view.
    for i in range(5):
        lx = int(width * (.10 + i * .20))
        d.polygon([(lx, 8), (lx + width*.07, 8), (lx + width*.10, horizon*.17), (lx-width*.025, horizon*.17)], fill=(192, 191, 169))
        d.polygon([(lx+width*.01, 12), (lx+width*.06, 12), (lx+width*.078, horizon*.15), (lx-width*.005, horizon*.15)], fill=(225, 220, 194))
    if kind not in {"servers", "parking", "outdoor", "perimeter", "perimeter_east", "perimeter_west"}:
        for side in (0, 1):
            x = int(width * (.035 if side == 0 else .865))
            d.rectangle((x, int(horizon*.30), x+width*.10, int(horizon*.83)), fill=(68, 72, 67), outline=(35, 38, 36), width=max(1,width//500))
            for shelf in range(3):
                sy=int(horizon*.38+shelf*height*.11)
                d.line((x+width*.008,sy,x+width*.092,sy),fill=(151,139,115),width=max(1,width//400))
                d.rectangle((x+width*.02,sy-height*.065,x+width*.075,sy-height*.012),fill=(117+shelf*8,101+shelf*5,78))
    # Shadows and animated subjects remain grounded in the scene.
    seed=int(camera["device_id"][-2:]); phase=seed*1.71
    if kind in {"parking"}:
        x=width*((t*.08+seed*.13)%1); _vehicle(d,x,height*.75,width/320,(142,153,157)); _vehicle(d,width*(1-((t*.055+seed*.31)%1)),height*.62,width/430,(137,95,67))
    elif kind in {"loading","loading_aisle","warehouse","retail"}:
        x=width*((t*.075+seed*.17)%1); _vehicle(d,x,height*.78,width/340,(195,139,50),True)
        if kind=="loading": _vehicle(d,width*(1-((t*.025+seed*.12)%1)),height*.59,width/470,(172,176,167))
        for i in range(2):
            px=width*((t*.025+seed*.21+i*.43)%1); _person(d,px,int(height*.84),width/90,t*3+i,(53,81,70))
    else:
        for i in range(3 if kind in {"outdoor","perimeter","perimeter_east","perimeter_west","lobby","reception"} else 2):
            depth=.22+i*.17; ground=int(horizon+(height-horizon)*depth+.12*height)
            x=width*((t*(.045+i*.009)+seed*.19+i*.31)%1)
            scale=(.36+depth*1.25)*width/280
            d.ellipse((x-scale*8,ground-2,x+scale*8,ground+3),fill=(45,45,39))
            _person(d,x,ground,scale,t*3.3+i+phase,((55+i*23,70+i*9,76),(117,83,66),(56,79,65))[i%3])
    # CCTV camera-specific HUD, timestamp, subtle scan/noise and optional IR look.
    font=ImageFont.load_default(); stamp=f"{camera['device_id']}  |  {camera.get('location','CAMERA').upper()}"; clock=f"REC  ●  {int(t//3600)%24:02}:{int(t//60)%60:02}:{int(t)%60:02}"
    d.rectangle((6,6,min(width-8,width//2+28),30),fill=(8,11,11)); d.text((12,10),stamp,fill=(236,238,228),font=font)
    d.rectangle((width-95,6,width-6,30),fill=(8,11,11)); d.text((width-90,10),clock,fill=(232,233,220),font=font)
    for y in range(0,height,4): d.line((0,y,width,y),fill=(0,0,0),width=1)
    if spec["night"]:
        im=im.convert("L").convert("RGB"); tint=Image.new("RGB",im.size,(20,46,27)); im=Image.blend(im,tint,.34)
    # Low-amplitude deterministic sensor grain conveys compression without obscuring detail.
    px=im.load()
    for y in range(0,height,3):
        for x in range((y//3+seed)%3,width,3):
            r,g,b=px[x,y]; delta=((x*17+y*13+int(t*11)+seed)%9)-4; px[x,y]=(max(0,min(255,r+delta)),max(0,min(255,g+delta)),max(0,min(255,b+delta)))
    # Broadcast-style lens falloff and restrained chromatic sensor response.
    vignette = Image.new("L", (width, height), 0)
    vd = ImageDraw.Draw(vignette)
    vd.ellipse((-width*.22, -height*.28, width*1.22, height*1.28), fill=205)
    vignette = vignette.filter(ImageFilter.GaussianBlur(max(2, width//10)))
    shade = Image.new("RGB", (width, height), (0, 0, 0))
    im = Image.composite(im, shade, vignette)
    return im
