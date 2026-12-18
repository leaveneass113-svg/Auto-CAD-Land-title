"""
End-to-end verification of ผังบริเวณจากโฉนด.html (v3.1):
- Verifies AC1021 DXF across all 6 scales (noimg + img)
- Verifies SITE-PIN (⊕ circle + cross), pin codes (2-line split & empty pin),
  center Thai parcel number, neighbor extension lines on เส้นโฉนด,
  neighbor Thai parcel numbers on SITE-TEXT, and SITE-DIM layer
- Verifies ezdxf audit == 0 and renders visual verification PNGs
"""

import json
import math
import os
import re
import subprocess
import sys
import zipfile

import ezdxf
from ezdxf import bbox, recover
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML_PATH = os.path.join(ROOT, "ผังบริเวณจากโฉนด.html")
OUT_DIR = os.path.join(ROOT, "tools", "build", "test_out")
os.makedirs(OUT_DIR, exist_ok=True)


def extract_script_to_js(html_path, js_path):
    with open(html_path, encoding="utf-8") as f:
        html = f.read()
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    app_blocks = [s for s in scripts if "const TEMPLATES" in s]
    assert len(app_blocks) == 1, f"Expected 1 app <script> block, got {len(app_blocks)}"
    with open(js_path, "w", encoding="utf-8") as f:
        f.write(app_blocks[0])


def load_real_3_1_58_pts():
    doc = ezdxf.readfile(os.path.join(ROOT, "siteplan_3-1-58.dxf"))
    msp = doc.modelspace()
    for p in msp.query("POLYLINE"):
        pts = [(float(v.dxf.location.x), float(v.dxf.location.y)) for v in p.vertices]
        if len(pts) >= 3:
            return pts
    raise RuntimeError("No POLYLINE found in siteplan_3-1-58.dxf")


def polygon_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def render_dxf_png(dxf_path, png_path, img_w=1400):
    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()
    ext = bbox.extents(msp)
    minx, miny = float(ext.extmin.x), float(ext.extmin.y)
    maxx, maxy = float(ext.extmax.x), float(ext.extmax.y)
    w, h = maxx - minx, maxy - miny
    pad = 24
    scale = (img_w - 2 * pad) / w
    img_h = int(round(h * scale + 2 * pad))

    im = Image.new("RGB", (img_w, img_h), (255, 255, 255))
    dr = ImageDraw.Draw(im)

    def pt(x, y):
        return (pad + (x - minx) * scale, img_h - pad - (y - miny) * scale)

    for e in msp.query("IMAGE"):
        ix, iy = float(e.dxf.insert.x), float(e.dxf.insert.y)
        ux, uy = float(e.dxf.u_pixel.x), float(e.dxf.u_pixel.y)
        vx, vy = float(e.dxf.v_pixel.x), float(e.dxf.v_pixel.y)
        sx, sy = float(e.dxf.image_size.x), float(e.dxf.image_size.y)
        p0 = pt(ix, iy)
        p1 = pt(ix + ux * sx + vx * sy, iy + uy * sx + vy * sy)
        dr.rectangle([min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])],
                     fill=(226, 244, 240), outline=(10, 125, 140), width=2)

    for e in msp.query("LINE"):
        if e.dxf.layer == "เส้นโฉนด":
            col, lw = (0, 130, 145), 3
        elif e.dxf.layer == "SITE-PIN":
            col, lw = (20, 20, 20), 2
        else:
            col, lw = (70, 75, 85), 1
        dr.line([pt(e.dxf.start.x, e.dxf.start.y), pt(e.dxf.end.x, e.dxf.end.y)], fill=col, width=lw)

    for e in msp.query("LWPOLYLINE"):
        pts = [pt(p[0], p[1]) for p in e.get_points()]
        if e.closed and len(pts) > 2:
            pts.append(pts[0])
        is_deed = e.dxf.layer == "เส้นโฉนด"
        col = (0, 130, 145) if is_deed else (30, 35, 45)
        lw = 4 if is_deed else 2
        if is_deed and len(pts) >= 4:
            dr.polygon(pts[:-1], fill=(224, 244, 247))
        dr.line(pts, fill=col, width=lw)

    for e in msp.query("CIRCLE"):
        cx, cy = pt(e.dxf.center.x, e.dxf.center.y)
        rr = max(3, e.dxf.radius * scale)
        dr.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(255, 255, 255), outline=(20, 20, 20), width=2)

    for e in msp.query("INSERT"):
        b = bbox.extents([e])
        if b.has_data:
            p0 = pt(b.extmin.x, b.extmin.y)
            p1 = pt(b.extmax.x, b.extmax.y)
            col = (200, 90, 20) if e.dxf.name == "ทิศ_nui" else (90, 110, 150)
            dr.rectangle([min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])],
                         outline=col, width=2)

    for e in list(msp.query("TEXT")) + list(msp.query("MTEXT")):
        if e.dxf.layer not in ("SITE-DIM", "SITE-TEXT"):
            continue
        p = pt(e.dxf.insert.x, e.dxf.insert.y)
        col = (195, 130, 0) if e.dxf.layer == "SITE-DIM" else (20, 135, 65)
        dr.ellipse([p[0] - 3, p[1] - 3, p[0] + 3, p[1] + 3], fill=col)

    im.save(png_path)


def main():
    app_js = os.path.join(OUT_DIR, "extracted_app.js")
    extract_script_to_js(HTML_PATH, app_js)

    pts_big_cad = load_real_3_1_58_pts()
    pts_big_px = [[x * 5.0, -y * 5.0] for (x, y) in pts_big_cad]
    pts_small_px = [[656, 771], [390, 830], [440, 1087], [713, 1033]]

    runner_js = os.path.join(OUT_DIR, "run_node_tests.js")
    with open(runner_js, "w", encoding="utf-8") as f:
        f.write(f"""
const fs = require('fs');
const path = require('path');
const app = require({json.dumps(app_js)});

function makePlotResult(pts, pins, rai, ngan, wa) {{
  const sqwa = rai * 400 + ngan * 100 + wa;
  const area = {{ sqwa, sqm: sqwa * 4 }};
  const aPx = Math.abs(app.signedArea(pts));
  const k = Math.sqrt(area.sqm / aPx);
  let M = pts.map(([x, y]) => [x * k, -y * k]);
  const minX = Math.min(...M.map(p => p[0])), minY = Math.min(...M.map(p => p[1]));
  M = M.map(([x, y]) => [x - minX, y - minY]);
  const n = M.length, sA = app.signedArea(M), orient = sA >= 0 ? 1 : -1;
  const sides = [];
  for (let i = 0; i < n; i++) {{
    const q = M[i], r = M[(i + 1) % n];
    sides.push(Math.hypot(r[0] - q[0], r[1] - q[1]));
  }}
  let cx = 0, cy = 0;
  for (let i = 0; i < n; i++) {{
    const [x1, y1] = M[i], [x2, y2] = M[(i + 1) % n], ff = x1 * y2 - x2 * y1;
    cx += (x1 + x2) * ff; cy += (y1 + y2) * ff;
  }}
  const cen = [cx / (6 * sA), cy / (6 * sA)];
  // Add 2 neighbor extension lines radiating outward from vertices 0 and 1, plus 3 neighbor labels
  const nbLines = [
    [M[0], [M[0][0] - 8, M[0][1] - 4]],
    [M[1], [M[1][0] - 3, M[1][1] + 9]],
  ];
  const nbLabels = [
    {{ pt: [M[0][0] - 10, M[0][1] + 6], text: "118" }},
    {{ pt: [cen[0], Math.max(...M.map(p => p[1])) + 7], text: "119" }},
    {{ pt: [Math.max(...M.map(p => p[0])) + 9, cen[1]], text: "390" }},
  ];
  return {{
    k, M, pins, nbLines, nbLabels, sides, orient, cen, area, angle: 0,
    w: Math.max(...M.map(p => p[0])), h: Math.max(...M.map(p => p[1])),
    deed: {{ rai, ngan, wa }},
  }};
}}

const form = {{
  no: "51552", vol: "515", page: "52",
  rawang: "4845 I 3620", parcel: "95", survey: "1743",
  tambon: "ใหม่พัฒนา", amphoe: "เกาะคา", province: "ลำปาง",
  owner: "นายสมชาย ทดสอบ",
  location: "บ้านตัวอย่าง หมู่ที่ 1\\nต.ใหม่พัฒนา อ.เกาะคา จ.ลำปาง",
}};

(async () => {{
  const outDir = {json.dumps(OUT_DIR)};
  const smallPlot = makePlotResult({json.dumps(pts_small_px)}, ["4ข 1111", "4ข 1019", "", "4ข 1319"], 0, 1, 2);
  const bigPlot = makePlotResult({json.dumps(pts_big_px)}, ["4ข 1111", "4ข 1019", "4ข 1298", "5ค 2238", "5ค 4238", "5ค 5754", ""], 3, 1, 58);

  const recSmall = app.chooseBestScale(smallPlot, {{ dims: true, showPins: true }});
  const recBig = app.chooseBestScale(bigPlot, {{ dims: true, showPins: true }});
  const summary = {{ recSmall, recBig, files: [] }};

  for (const sc of app.TEMPLATES.scales) {{
    const plot = sc <= 300 ? smallPlot : bigPlot;
    const pl = app.placeInFrame(plot, sc, {{ dims: true, showPins: true, offX: 0, offY: 0 }});
    for (const hasImg of [false, true]) {{
      const tpl = await app.getTemplateDxf(sc, hasImg);
      const meta = hasImg ? app.TEMPLATES.frames[String(sc)].img : app.TEMPLATES.frames[String(sc)].noimg;
      const dxf = app.buildFramedDxfFromTemplate(tpl, meta, plot, pl, form, {{
        dims: true, showPins: true, showCenterParcel: true, showAreaTxt: false,
        dimFmt: sc === 200 ? "full" : "short",
      }});
      const fname = `out_${{sc}}_${{hasImg ? 'img' : 'noimg'}}.dxf`;
      fs.writeFileSync(path.join(outDir, fname), dxf, 'utf8');
      summary.files.push({{
        fname, scale: sc, hasImg, expectedArea: plot.area.sqm,
        nVerts: plot.M.length, fits: pl.fits, dimFmt: sc === 200 ? "full" : "short",
      }});
    }}
  }}
  // Edge-case checks: ZIP builder, UTF-8 MTEXT chunking, TEXT newline sanitization, placeholder chaining, neighbor bounds
  const tpl200 = await app.getTemplateDxf(200, true);
  const meta200 = app.TEMPLATES.frames["200"].img;
  const pl200 = app.placeInFrame(smallPlot, 200, {{ dims: true, showPins: true, offX: 0, offY: 0 }});

  const edgePlot = {{
    ...smallPlot,
    pins: ["6ก\\n1111", "5ค\\n2238\\nพิเศษ", "", "4ข 1319"],
    nbLabels: [{{ pt: [smallPlot.cen[0] + 6, smallPlot.cen[1]], text: "ทางสาธารณะ\\n118" }}],
  }};
  const edgeForm = {{
    ...form,
    no: "@@OWNER@@",
    parcel: "95\\r\\nBADLINE",
    location: "ก".repeat(120) + "\\n" + "ข".repeat(120),
  }};
  const edgeDxf = app.buildFramedDxfFromTemplate(tpl200, meta200, edgePlot, pl200, edgeForm, {{
    dims: true, showPins: true, showCenterParcel: true, showAreaTxt: false, dimFmt: "short",
  }});
  fs.writeFileSync(path.join(outDir, "out_edge_cases.dxf"), edgeDxf, "utf8");

  // Check UTF-8 byte lengths of formatMtextChunks
  const chunked = app.formatMtextChunks("ก".repeat(100) + "\\\\P" + "ข".repeat(100), "\\n", false);
  const chunkLines = chunked.split("\\n");
  const chunkByteMax = Math.max(...chunkLines.filter((_, idx) => idx % 2 === 1).map(s => Buffer.byteLength(s, "utf8")));
  const splitEscape = chunkLines.some((s, idx) => idx % 2 === 1 && s.endsWith("\\\\") && !s.endsWith("\\\\\\\\"));

  // Check neighbor bounds collision detection
  const hugeNbPlot = {{
    ...smallPlot,
    nbLines: [[[0, 0], [500, 0]]],
  }};
  const hugePl = app.placeInFrame(hugeNbPlot, 200, {{ dims: true, showPins: true, offX: 0, offY: 0 }});

  // Build test ZIP package (DXF + mock PNG bytes)
  const fakePng = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x00, 0x01, 0x02, 0x03]);
  const zipBytes = app.buildZip([
    {{ name: "siteplan_test.dxf", data: new TextEncoder().encode(edgeDxf) }},
    {{ name: "sketch_map.png", data: new Uint8Array(fakePng) }},
  ]);
  fs.writeFileSync(path.join(outDir, "test_package.zip"), Buffer.from(zipBytes));

  summary.edge = {{
    chunkByteMax,
    splitEscape,
    hugeNbFits: hugePl.fits,
    chainedReplaced: edgeDxf.includes("เลขที่   \\\\C1;นายสมชาย"),
    literalTokenKept: edgeDxf.includes("เลขที่   \\\\C1;@@OWNER@@"),
  }};

  console.log(JSON.stringify(summary));
}})().catch(e => {{ console.error(e); process.exit(1); }});
""")

    res = subprocess.run(["node", runner_js], capture_output=True, text=True, encoding="utf-8")
    if res.returncode != 0:
        print("NODE FAILED:\n", res.stdout, res.stderr)
        sys.exit(1)

    summary = json.loads(res.stdout.strip())
    print(f"Auto-scale: small -> 1:{summary['recSmall']} | big -> 1:{summary['recBig']}")

    for item in summary["files"]:
        fpath = os.path.join(OUT_DIR, item["fname"])
        with open(fpath, encoding="utf-8") as f:
            raw = f.read()
        assert not re.findall(r"@@[A-Z]+@@", raw), f"Leftover placeholder in {item['fname']}"
        assert "บ้านอาศัยชั้นเดียว" in raw, f"Missing default PROJECT in {item['fname']}"
        assert "นายพงศธร" in raw, f"Missing default DRAWN BY in {item['fname']}"
        assert "A-01" in raw, f"Missing default DWG NO in {item['fname']}"

        doc, aud = recover.readfile(fpath)
        assert len(aud.errors) == 0, f"Audit errors in {item['fname']}: {aud.errors}"

        msp = doc.modelspace()
        # Check layers exist with expected colors
        assert doc.layers.get("เส้นโฉนด").dxf.color == 4
        assert doc.layers.get("SITE-DIM").dxf.color == 2
        assert doc.layers.get("SITE-TEXT").dxf.color == 3
        assert doc.layers.get("SITE-PIN").dxf.color == 7

        # Check closed LWPOLYLINE on เส้นโฉนด + exact area
        deed_polys = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "เส้นโฉนด"]
        assert len(deed_polys) == 1 and deed_polys[0].closed
        area = polygon_area([(float(p[0]), float(p[1])) for p in deed_polys[0].get_points()])
        assert abs(area - item["expectedArea"]) < 0.01

        # Check neighbor extension lines on เส้นโฉนด
        nb_lines = [e for e in msp.query("LINE") if e.dxf.layer == "เส้นโฉนด"]
        assert len(nb_lines) == 2, f"Expected 2 neighbor lines, got {len(nb_lines)}"

        # Check ⊕ survey pins on SITE-PIN (1 CIRCLE + 2 LINEs per vertex, exact 1:600 scaled metrics)
        sf = item["scale"] / 600.0
        pin_circles = [e for e in msp.query("CIRCLE") if e.dxf.layer == "SITE-PIN"]
        pin_lines = [e for e in msp.query("LINE") if e.dxf.layer == "SITE-PIN"]
        assert len(pin_circles) == item["nVerts"], f"Expected {item['nVerts']} pin circles, got {len(pin_circles)}"
        assert len(pin_lines) == item["nVerts"] * 2, f"Expected {item['nVerts']*2} pin cross lines, got {len(pin_lines)}"
        for c in pin_circles:
            assert abs(float(c.dxf.radius) - 0.285 * sf) < 1e-4, f"Wrong pin radius at 1:{item['scale']}: {c.dxf.radius}"
        for ln in pin_lines:
            l_len = math.hypot(ln.dxf.end.x - ln.dxf.start.x, ln.dxf.end.y - ln.dxf.start.y)
            assert abs(l_len - 1.0 * sf) < 1e-4, f"Wrong pin cross length at 1:{item['scale']}: {l_len}"

        # Check center parcel TEXT ('๙๕') + pin codes & neighbor labels as MTEXT (TH SarabunIT๙ Bold)
        site_texts = [e.dxf.text for e in msp.query("TEXT") if e.dxf.layer == "SITE-TEXT"]
        assert "๙๕" in site_texts, f"Missing center parcel '๙๕' in SITE-TEXT TEXT of {item['fname']}"

        site_mtexts = [e for e in msp.query("MTEXT") if e.dxf.layer == "SITE-TEXT"]
        site_m_plains = [e.plain_text() for e in site_mtexts]
        for expected_mt in ["๑๑๘", "๑๑๙", "๓๙๐", "4ข\n1111"]:
            assert expected_mt in site_m_plains, f"Missing MTEXT {expected_mt!r} in SITE-TEXT of {item['fname']}: {site_m_plains}"
        assert all("TH SarabunIT๙|b1" in e.text for e in site_mtexts), "SITE-TEXT MTEXT must use TH SarabunIT๙ Bold"
        pin_mt = [e for e in site_mtexts if e.plain_text() == "4ข\n1111"][0]
        assert abs(float(pin_mt.dxf.char_height) - 1.2 * sf) < 1e-4, f"Wrong pin char_height at 1:{item['scale']}: {pin_mt.dxf.char_height}"
        poly_pts = [(float(p[0]), float(p[1])) for p in deed_polys[0].get_points()]
        min_v_dist = min(math.hypot(pin_mt.dxf.insert.x - vx, pin_mt.dxf.insert.y - vy) for vx, vy in poly_pts)
        assert abs(min_v_dist - 4.0 * sf) < 1e-3, f"Wrong pin offset at 1:{item['scale']}: {min_v_dist} vs {4.0 * sf}"

        # Check SITE-DIM as MTEXT (h=0.70*sf, gap=0.35*sf from edge midpoint, attach 8 or 2, TH SarabunIT๙ Bold)
        dim_mtexts = [e for e in msp.query("MTEXT") if e.dxf.layer == "SITE-DIM"]
        assert len(dim_mtexts) == item["nVerts"], f"Expected {item['nVerts']} SITE-DIM MTEXTs, got {len(dim_mtexts)}"
        for idx_d, dm in enumerate(dim_mtexts):
            assert "TH SarabunIT๙|b1" in dm.text, "SITE-DIM MTEXT must use TH SarabunIT๙ Bold"
            assert abs(float(dm.dxf.char_height) - 0.7 * sf) < 1e-4, f"Wrong dim char_height at 1:{item['scale']}: {dm.dxf.char_height}"
            assert dm.dxf.attachment_point in (2, 8), f"Expected Top/Bottom-Center attachment (2 or 8), got {dm.dxf.attachment_point}"
            p1, p2 = poly_pts[idx_d], poly_pts[(idx_d + 1) % len(poly_pts)]
            mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
            gap_d = math.hypot(dm.dxf.insert.x - mx, dm.dxf.insert.y - my)
            assert abs(gap_d - 0.35 * sf) < 1e-3, f"Wrong dim gap at 1:{item['scale']}: {gap_d} vs {0.35 * sf}"
            ptxt = dm.plain_text()
            if item["dimFmt"] == "full":
                assert ptxt.startswith("เขตที่ดินยาว ") and ptxt.endswith(" เมตร"), f"Unexpected full dim: {ptxt}"
            else:
                assert ptxt.endswith(" ม."), f"Unexpected short dim: {ptxt}"

        print(f"  PASS {item['fname']:18s} | audit=0 | pinØ={2*0.285*sf:.3f} | dimH={0.7*sf:.3f} | pinH={1.2*sf:.3f} | area={area:.2f}")

    # Edge-case verification (UTF-8 MTEXT chunking, TEXT newline sanitization, placeholder chaining, neighbor bounds, ZIP)
    edge = summary["edge"]
    assert edge["chunkByteMax"] <= 240, f"MTEXT chunk exceeded 240 UTF-8 bytes: {edge['chunkByteMax']}"
    assert not edge["splitEscape"], "MTEXT chunk split inside escape sequence!"
    assert not edge["hugeNbFits"], "placeInFrame should report fits=False when neighbor line exceeds frame!"
    assert not edge["chainedReplaced"] and edge["literalTokenKept"], "Placeholder chaining occurred!"

    edge_dxf_path = os.path.join(OUT_DIR, "out_edge_cases.dxf")
    edge_doc, edge_aud = recover.readfile(edge_dxf_path)
    assert len(edge_aud.errors) == 0, f"Audit errors in out_edge_cases.dxf: {edge_aud.errors}"
    edge_text_ents = [e for e in edge_doc.modelspace().query("TEXT") if e.dxf.layer == "SITE-TEXT"]
    edge_texts = [e.dxf.text for e in edge_text_ents]
    assert "๙๕ BADLINE" in edge_texts, f"Expected sanitized parcel text, got {edge_texts}"
    # Verify multi-line pin codes & multi-line neighbor label are unified single MTEXTs
    edge_mtexts = [e for e in edge_doc.modelspace().query("MTEXT") if e.dxf.layer == "SITE-TEXT"]
    edge_m_plains = [e.plain_text() for e in edge_mtexts]
    for expected_ml in ["6ก\n1111", "5ค\n2238\nพิเศษ", "4ข\n1319", "ทางสาธารณะ\n๑๑๘"]:
        assert expected_ml in edge_m_plains, f"Missing multi-line MTEXT {expected_ml!r} in {edge_m_plains}"
    assert all("TH SarabunIT๙|b1" in e.text for e in edge_mtexts), "All edge SITE-TEXT MTEXTs must use TH SarabunIT๙ Bold"

    zip_path = os.path.join(OUT_DIR, "test_package.zip")
    with zipfile.ZipFile(zip_path, "r") as zf:
        assert zf.testzip() is None, "ZIP CRC check failed!"
        assert sorted(zf.namelist()) == ["siteplan_test.dxf", "sketch_map.png"]
        with open(edge_dxf_path, "rb") as f:
            assert zf.read("siteplan_test.dxf") == f.read(), "ZIP DXF content mismatch!"
        assert zf.read("sketch_map.png").startswith(b"\x89PNG\r\n\x1a\n")
    print(f"  PASS edge_cases + ZIP | maxMtextBytes={edge['chunkByteMax']} | audit=0 | zip=OK")

    render_dxf_png(os.path.join(OUT_DIR, f"out_{summary['recSmall']}_img.dxf"), os.path.join(OUT_DIR, "preview_v31_small.png"))
    render_dxf_png(os.path.join(OUT_DIR, f"out_{summary['recBig']}_img.dxf"), os.path.join(OUT_DIR, "preview_v31_big.png"))
    print("All v3.1 tests passed and PNGs rendered!")


if __name__ == "__main__":
    main()
