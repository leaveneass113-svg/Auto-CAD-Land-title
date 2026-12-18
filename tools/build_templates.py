"""
แยกไฟล์ กรอบผังบริเวณ.dxf (6 กรอบ A3 มาตราส่วน 1:100 ถึง 1:600)
เป็นเทมเพลต DXF เดี่ยวทีละกรอบ ทั้งแบบไม่มีรูป (noimg) และมีช่องรูปแผนที่สังเขป (img)
พร้อมใส่ placeholders 17 จุด และสร้างไฟล์ JSON (gzip+base64) สำหรับฝังลงเว็บแอป
"""

import base64
import gzip
import io
import json
import os
import re
import sys

import ezdxf
from ezdxf import bbox, recover

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DXF = os.path.join(ROOT, "กรอบผังบริเวณ.dxf")
BUILD_DIR = os.path.join(ROOT, "tools", "build")
BUNDLE_JSON = os.path.join(BUILD_DIR, "templates_bundle.json")

SKETCH_PX_W = 1200


def ebox(e):
    try:
        b = bbox.extents([e])
        if b.has_data:
            return [
                float(b.extmin.x),
                float(b.extmin.y),
                float(b.extmax.x),
                float(b.extmax.y),
            ]
    except Exception:
        pass
    return None


def inside(b, o, pad=0.5):
    cx = (b[0] + b[2]) / 2.0
    cy = (b[1] + b[3]) / 2.0
    return (o[0] - pad <= cx <= o[2] + pad) and (o[1] - pad <= cy <= o[3] + pad)


def find_frames(msp):
    cands = []
    for e in msp.query("LWPOLYLINE"):
        b = ebox(e)
        if b and e.closed:
            w = b[2] - b[0]
            h = b[3] - b[1]
            if w > 40 and h > 0 and abs(w / h - 1.414) < 0.03:
                cands.append((w, b))
    cands.sort(key=lambda t: -t[0])
    outers = []
    for _, b in cands:
        if not any(
            o[0] <= b[0] + 1e-6
            and o[1] <= b[1] + 1e-6
            and o[2] >= b[2] - 1e-6
            and o[3] >= b[3] - 1e-6
            for o in outers
        ):
            outers.append(b)
    outers.sort(key=lambda b: b[0])
    if len(outers) != 6:
        raise RuntimeError(f"Expected 6 frames, got {len(outers)}")
    return outers


def extract_scale(msp, o):
    for e in msp.query("INSERT"):
        if e.dxf.name != "TITLE":
            continue
        b = ebox(e)
        if not b or not inside(b, o):
            continue
        atts = {a.dxf.tag: a.dxf.text.strip() for a in e.attribs}
        sc = atts.get("SCALE", "")
        m = re.match(r"^1\s*:\s*(\d+)$", sc)
        if m:
            return int(m.group(1))
    raise RuntimeError(f"Could not detect scale for frame {o}")


def replace_mtext_placeholders(msp):
    """Replace the 9 editable MTEXT fields with clean @@PLACEHOLDER@@ tokens,
    preserving fonts, sizes, colors, alignment, and TH Sarabun styling."""
    replaced = set()
    default_drawnby = ""
    default_project = ""
    default_dwgno = "A-01"

    for e in msp.query("MTEXT"):
        plain = e.plain_text()
        raw = e.text

        # 1. DRAWING NO (e.g. A-01)
        if "A-01" in plain and len(plain.strip()) <= 10:
            e.text = raw.replace("A-01", "@@DWGNO@@")
            replaced.add("DWGNO")

        # 2. DRAWN BY (contains signature line + draftsman name)
        elif "นายพงศธร" in plain or "เทคโนโลยีโยธา" in plain:
            # Extract default draftsman lines after the signature parentheses
            m = re.search(r"\\H[0-9.]+x;(.*)\}$", raw, re.S)
            if m:
                default_drawnby = m.group(1).replace("\\P", "\n").strip()
                prefix = raw[: m.start(1)]
                e.text = prefix + "@@DRAWNBY@@}"
            else:
                e.text = "{\\C1;@@DRAWNBY@@}"
            replaced.add("DRAWNBY")

        # 3. LOCATION
        elif "บ้านทุ่งขามใต้" in plain or ("หมู่ที่" in plain and "ต." in plain):
            e.text = "{\\C1;@@LOCATION@@}"
            replaced.add("LOCATION")

        # 4. OWNER
        elif "นางพรเพ็ญ" in plain or "วงศ์สุวรรณ์" in plain:
            e.text = "{\\C1;@@OWNER@@}"
            replaced.add("OWNER")

        # 5. PROJECT
        elif "บ้านอาศัย" in plain or "พื้นที่ใช้สอย" in plain:
            default_project = plain.strip()
            m = re.match(r"^(\\pt[0-9.]+;)", raw)
            pref = m.group(1) if m else ""
            e.text = pref + "{\\C1;@@PROJECT@@}"
            replaced.add("PROJECT")

        # 6. Deed right box (โฉนดที่ดิน: เลขที่ เล่ม หน้า อำเภอ จังหวัด)
        elif "โฉนดที่ดิน" in plain and "เลขที่" in plain:
            m = re.match(r"^(\\pi[^;]+;)", raw)
            pref = m.group(1) if m else ""
            e.text = (
                pref
                + "{\\fTH SarabunIT๙|b1|i0|c222|p34;\\H1.5x;\\C0;โฉนดที่ดิน"
                + "\\P\\H0.6667x;เลขที่   \\C1;@@NO@@"
                + "\\P\\C0;เล่ม  \\C1;@@VOL@@\\C0; หน้า \\C1;@@PAGE@@"
                + "\\P\\C0;อำเภอ   @@AMPHOE@@"
                + "\\Pจังหวัด   @@PROVINCE@@}"
            )
            replaced.update(["NO", "VOL", "PAGE", "AMPHOE", "PROVINCE"])

        # 7. Deed area line (ที่ดินแปลงนี้มีเนื้อที่ประมาณ ... ไร่ ... งาน ... ตารางวา)
        elif "ที่ดินแปลงนี้มีเนื้อที่ประมาณ" in plain:
            m = re.search(r"(\\H[0-9.]+x;)", raw)
            hcode = m.group(1) if m else "\\H7.246x;"
            e.text = (
                "\\A1;{\\fTH SarabunIT๙|b1|i0|c222|p34;"
                + hcode
                + "\\C0;ที่ดินแปลงนี้มีเนื้อที่ประมาณ "
                + "\\C1;@@RAI@@\\C0; ไร่ "
                + "\\C1;@@NGAN@@\\C0; งาน "
                + "\\C1;@@WA@@\\C0; ตารางวา}"
            )
            replaced.update(["RAI", "NGAN", "WA"])

        # 8. Deed left box (ตำแหน่งที่ดิน: ระวาง เลขที่ดิน หน้าสำรวจ ตำบล)
        elif "ตำแหน่งที่ดิน" in plain and "ระวาง" in plain:
            m = re.match(r"^(\\pi[^;]+;)", raw)
            pref = m.group(1) if m else ""
            e.text = (
                pref
                + "{\\fTH SarabunIT๙|b1|i0|c222|p34;\\H1.5x;\\C0;ตำแหน่งที่ดิน"
                + "\\P\\H0.6667x;ระวาง   \\C1;@@RAWANG@@"
                + "\\P\\C0;เลขที่ดิน  \\C1;@@PARCEL@@"
                + "\\P\\C0;หน้าสำรวจ \\C1;@@SURVEY@@"
                + "\\P\\C0;ตำบล  @@TAMBON@@}"
            )
            replaced.update(["RAWANG", "PARCEL", "SURVEY", "TAMBON"])

    expected = {
        "DWGNO",
        "DRAWNBY",
        "LOCATION",
        "OWNER",
        "PROJECT",
        "NO",
        "VOL",
        "PAGE",
        "AMPHOE",
        "PROVINCE",
        "RAI",
        "NGAN",
        "WA",
        "RAWANG",
        "PARCEL",
        "SURVEY",
        "TAMBON",
    }
    missing = expected - replaced
    if missing:
        raise RuntimeError(f"Missing placeholders: {sorted(missing)}")
    return default_drawnby, default_project, default_dwgno


def collect_landmarks(msp, w, h):
    """Collect normalized [x0, y0, x1, y1] boxes for the frame after translating to (0, 0)."""
    inner = None
    sketch = None
    deed = None
    title = None
    sktitle = None
    north = None

    for e in msp.query("LWPOLYLINE"):
        b = ebox(e)
        if not b or not e.closed:
            continue
        bw, bh = b[2] - b[0], b[3] - b[1]
        # Inner border: just slightly smaller than outer (w, h)
        if bw > w * 0.9 and bw < w * 0.995:
            inner = b
        # Sketch-map box: bottom-right left of titleblock (y0 close to inner y0, x0 > 0.6*w)
        elif b[0] > w * 0.55 and b[1] < h * 0.15 and bw > w * 0.15 and bw < w * 0.3:
            sketch = b
        # Outer deed info box: top-right (y1 > 0.85*h, x0 > 0.6*w)
        elif b[0] > w * 0.6 and b[3] > h * 0.85:
            if deed is None or (bw * bh) > (deed[2] - deed[0]) * (deed[3] - deed[1]):
                deed = b

    for e in msp.query("INSERT"):
        b = ebox(e)
        if not b:
            continue
        if e.dxf.name == "ทิศ_nui":
            north = b
        elif e.dxf.name == "TITLE":
            atts = {a.dxf.tag: a.dxf.text.strip() for a in e.attribs}
            if "สังเขป" in atts.get("TITLE", ""):
                sktitle = b
            else:
                title = b

    for name, val in [
        ("inner", inner),
        ("sketch", sketch),
        ("deed", deed),
        ("sktitle", sktitle),
        ("title", title),
        ("north", north),
    ]:
        if val is None:
            raise RuntimeError(f"Could not detect landmark '{name}' in frame ({w:.2f}x{h:.2f})")

    # Titleblock box on right edge (from sketch.x1 to inner.x1)
    tb_xs, tb_ys = [], []
    for e in msp.query("LINE"):
        b = ebox(e)
        if b and b[0] >= sketch[2] - 0.1:
            tb_xs.extend([b[0], b[2]])
            tb_ys.extend([b[1], b[3]])
    if not tb_xs or not tb_ys:
        raise RuntimeError(f"Could not detect titleblock lines in frame ({w:.2f}x{h:.2f})")
    titleblock = [min(tb_xs), min(tb_ys), max(tb_xs), max(tb_ys)]

    # Expand deed bbox slightly upward to include "น.ส.๔.จ." header above the box
    deed_full = [deed[0], deed[1], deed[2], inner[3]]

    # Margin scaled to frame size (~1.8% of width)
    pad = round(w * 0.018, 4)

    # Candidate free rectangles for auto-placing the site polygon:
    # Rect A (tall left): full height left of sketch box (avoiding title at bottom, north at top-left)
    rect_main = [
        round(inner[0] + pad, 4),
        round(title[3] + pad, 4),
        round(sketch[0] - pad, 4),
        round(inner[3] - pad, 4),
    ]
    # Rect B (wide middle): wider band between sketch title and deed box
    rect_wide = [
        round(inner[0] + pad, 4),
        round(sktitle[3] + pad, 4),
        round(titleblock[0] - pad, 4),
        round(deed[1] - pad, 4),
    ]

    r = lambda arr: [round(v, 4) for v in arr]
    return {
        "outer": [0.0, 0.0, round(w, 4), round(h, 4)],
        "inner": r(inner),
        "sketch": r(sketch),
        "sktitle": r(sktitle),
        "deed": r(deed),
        "deedFull": r(deed_full),
        "title": r(title),
        "north": r(north),
        "titleblock": r(titleblock),
        "planMain": rect_main,
        "planWide": rect_wide,
        "pad": pad,
    }


def export_dxf_text(doc):
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue()


def get_dxf_injection_meta(dxf_text):
    """Extract ModelSpace block_record handle (330 owner) and $HANDSEED hex value."""
    m_seed = re.search(r"\n\s*9\r?\n\$HANDSEED\r?\n\s*5\r?\n([0-9A-Fa-f]+)\r?\n", dxf_text)
    if not m_seed:
        raise RuntimeError("Could not find $HANDSEED in DXF")
    handseed = m_seed.group(1).strip()

    # Find ModelSpace BLOCK_RECORD handle from an existing entity's group 330 in ENTITIES
    m_ent = re.search(r"\n\s*0\r?\nSECTION\r?\n\s*2\r?\nENTITIES\r?\n(.*?)\n\s*0\r?\nENDSEC", dxf_text, re.S)
    if not m_ent:
        raise RuntimeError("Could not find ENTITIES section")
    m_owner = re.search(r"\n\s*330\r?\n([0-9A-Fa-f]+)\r?\n", m_ent.group(1))
    if not m_owner:
        raise RuntimeError("Could not find 330 owner handle in ENTITIES")
    owner_handle = m_owner.group(1).strip()
    return owner_handle, handseed


def build_single_frame(frame_index, outer_box, with_image=False):
    doc = ezdxf.readfile(SRC_DXF)
    msp = doc.modelspace()

    ox, oy, ox2, oy2 = outer_box
    w = ox2 - ox
    h = oy2 - oy
    scale_num = extract_scale(msp, outer_box)

    # Delete entities outside this frame or on old 'เส้นโฉนด' layer
    to_delete = []
    for e in list(msp):
        if e.dxf.layer == "เส้นโฉนด":
            to_delete.append(e)
            continue
        b = ebox(e)
        if b is None or not inside(b, outer_box):
            to_delete.append(e)
    for e in to_delete:
        msp.delete_entity(e)

    # Translate all remaining entities so outer lower-left is (0, 0)
    for e in msp:
        e.translate(-ox, -oy, 0)

    # Verify ATTRIBs on INSERTs also moved properly relative to their parent INSERT
    for ins in msp.query("INSERT"):
        ix, iy = float(ins.dxf.insert.x), float(ins.dxf.insert.y)
        for att in ins.attribs:
            ax, ay = float(att.dxf.insert.x), float(att.dxf.insert.y)
            if abs(ax - ix) > w * 0.5 or abs(ay - iy) > h * 0.5:
                att.translate(-ox, -oy, 0)

    # Replace editable MTEXTs with placeholders
    default_drawnby, default_project, default_dwgno = replace_mtext_placeholders(msp)

    # Ensure layers for site plan drawing exist
    if "เส้นโฉนด" not in doc.layers:
        doc.layers.add("เส้นโฉนด", color=4)
    if "SITE-TEXT" not in doc.layers:
        doc.layers.add("SITE-TEXT", color=3)
    if "SITE-DIM" not in doc.layers:
        doc.layers.add("SITE-DIM", color=2)
    if "SITE-PIN" not in doc.layers:
        doc.layers.add("SITE-PIN", color=7)

    # Set clean metric header & extents
    doc.header["$INSUNITS"] = 6  # meters
    doc.header["$MEASUREMENT"] = 1  # metric
    doc.header["$EXTMIN"] = (0.0, 0.0, 0.0)
    doc.header["$EXTMAX"] = (w, h, 0.0)
    doc.header["$LIMMIN"] = (0.0, 0.0)
    doc.header["$LIMMAX"] = (w, h)

    # Update active viewport to frame center
    try:
        vp = doc.viewports.get("*Active")
        vp.dxf.center = (w / 2.0, h / 2.0)
        vp.dxf.height = h * 1.1
    except Exception:
        pass

    landmarks = collect_landmarks(msp, w, h)

    # Sketch image dimensions in pixels matching box aspect ratio
    sk = landmarks["sketch"]
    sk_w = sk[2] - sk[0]
    sk_h = sk[3] - sk[1]
    sk_inset = min(sk_w, sk_h) * 0.015
    sk_px_w = SKETCH_PX_W
    sk_px_h = max(100, round(SKETCH_PX_W * (sk_h - 2 * sk_inset) / (sk_w - 2 * sk_inset)))
    landmarks["sketchPx"] = [sk_px_w, sk_px_h]

    if with_image:
        img_def = doc.add_image_def(filename="sketch_map.png", size_in_pixel=(sk_px_w, sk_px_h))
        msp.add_image(
            image_def=img_def,
            insert=(sk[0] + sk_inset, sk[1] + sk_inset),
            size_in_units=(sk_w - 2 * sk_inset, sk_h - 2 * sk_inset),
            rotation=0,
            dxfattribs={"layer": "0"},
        )

    dxf_text = export_dxf_text(doc)
    owner_handle, handseed = get_dxf_injection_meta(dxf_text)

    # Write debug file and audit with ezdxf.recover
    os.makedirs(BUILD_DIR, exist_ok=True)
    variant = "img" if with_image else "noimg"
    out_path = os.path.join(BUILD_DIR, f"frame_{scale_num}_{variant}.dxf")
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        f.write(dxf_text)

    check_doc, auditor = recover.readfile(out_path)
    if auditor.errors:
        raise RuntimeError(f"Audit errors in {out_path}: {auditor.errors}")

    # Verify all 17 placeholders present in raw DXF text
    ph_found = sorted(set(re.findall(r"@@[A-Z]+@@", dxf_text)))
    if len(ph_found) != 17:
        raise RuntimeError(f"Expected 17 placeholders in {out_path}, got {len(ph_found)}: {ph_found}")

    # Verify Thai text preserved as UTF-8 (not mangled)
    if "โฉนดที่ดิน" not in dxf_text or "น.ส.๔.จ." not in dxf_text:
        raise RuntimeError(f"Thai text missing or mangled in {out_path}")

    gz_b64 = base64.b64encode(gzip.compress(dxf_text.encode("utf-8"), compresslevel=9)).decode("ascii")
    return {
        "scale": scale_num,
        "variant": variant,
        "entities": len(list(check_doc.modelspace())),
        "owner": owner_handle,
        "handseed": handseed,
        "landmarks": landmarks,
        "defaultDrawnBy": default_drawnby,
        "defaultProject": default_project,
        "defaultDwgNo": default_dwgno,
        "rawBytes": len(dxf_text.encode("utf-8")),
        "gzB64": gz_b64,
    }


def main():
    base_doc = ezdxf.readfile(SRC_DXF)
    outers = find_frames(base_doc.modelspace())

    frames_out = {}
    default_drawnby = ""
    default_project = ""
    default_dwgno = "A-01"
    total_b64 = 0

    for idx, o in enumerate(outers):
        r_no = build_single_frame(idx, o, with_image=False)
        r_im = build_single_frame(idx, o, with_image=True)
        sc = r_no["scale"]
        if not default_drawnby:
            default_drawnby = r_no["defaultDrawnBy"]
        if not default_project:
            default_project = r_no["defaultProject"]
        default_dwgno = r_no["defaultDwgNo"]
        frames_out[str(sc)] = {
            "scale": sc,
            "landmarks": r_no["landmarks"],
            "noimg": {
                "owner": r_no["owner"],
                "handseed": r_no["handseed"],
                "gz": r_no["gzB64"],
            },
            "img": {
                "owner": r_im["owner"],
                "handseed": r_im["handseed"],
                "gz": r_im["gzB64"],
            },
        }
        total_b64 += len(r_no["gzB64"]) + len(r_im["gzB64"])
        print(
            f"1:{sc} OK | entities={r_no['entities']}/{r_im['entities']} "
            f"| raw={r_no['rawBytes']}B | gzB64={len(r_no['gzB64'])}/{len(r_im['gzB64'])} "
            f"| owner={r_no['owner']}/{r_im['owner']} seed={r_no['handseed']}/{r_im['handseed']}"
        )

    bundle = {
        "scales": sorted([int(k) for k in frames_out.keys()]),
        "defaultDrawnBy": default_drawnby,
        "defaultProject": default_project,
        "defaultDwgNo": default_dwgno,
        "frames": frames_out,
    }
    with open(BUNDLE_JSON, "w", encoding="utf-8") as f:
        json.dump(bundle, f, ensure_ascii=False, separators=(",", ":"))

    print(f"\nSaved {BUNDLE_JSON}")
    print(f"Total embedded gzip+base64 size: {total_b64:,} chars ({total_b64/1024:.1f} KB)")
    print(f"Default DRAWN BY:\n{default_drawnby}")


if __name__ == "__main__":
    main()
