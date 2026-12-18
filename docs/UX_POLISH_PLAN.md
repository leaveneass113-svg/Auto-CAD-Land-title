# แผนปรับปรุง UX/UI รอบถัดไป (UX Polish Plan — 6 จุด)

เอกสารนี้ร่างไว้สำหรับดำเนินการต่อจาก Commit `2e84403` (*Initial commit: ผังบริเวณจากโฉนด CAD web app (UX/UI redesign)*) โดยระบุไฟล์เป้าหมาย Element ID แนวทางแก้ไข และชุดทดสอบครบถ้วน เพื่อให้ AI Agent หรือผู้พัฒนาคนอื่นเปิดอ่านแล้วลงมือทำต่อได้ทันที

---

## สถาปัตยกรรมและข้อควรระวัง (Architecture & Guardrails)

- **ไฟล์ต้นทางที่ต้องแก้ไข:** `tools/app_template.html` *(ห้ามแก้ไขไฟล์ `ผังบริเวณจากโฉนด.html` โดยตรง เพราะจะถูกเขียนทับตอน build)*
- **ไฟล์ผลลัพธ์หลังประกอบ:** `ผังบริเวณจากโฉนด.html` (ประกอบจาก `tools/app_template.html` + `tools/build/templates_bundle.json` ด้วยคำสั่ง `python tools/build_html.py`)
- **ส่วนที่ห้ามแก้ให้พัง:**
  - ฟังก์ชันคำนวณ DXF / MTEXT / ZIP ที่ส่งออกใน `module.exports` ท้ายไฟล์ (`cadMetrics`, `placeInFrame`, `chooseBestScale`, `buildFramedDxfFromTemplate`, `buildZip`, ฯลฯ)
  - ต้องคง `<script>` หลักที่มี `const TEMPLATES` ไว้เพียง **1 block** เพื่อให้ `tools/test_verify.py` แยกสคริปต์ไปทดสอบบน Node.js ได้
- **สถานะฐานโค้ดปัจจุบัน:**
  - ปรับปรุง UX รอบใหญ่ครบทั้ง 8 หมวดแล้ว (Floating Toolbar, Contextual `#btnClose`, Interactive `#exportChecklist`, แท็บ `โฉนด` / `เลขหมุด` / `แบบ A3`, `ตั้งค่าขั้นสูง` แบบพับเก็บ, ปุ่ม `ตั้งค่า AI` พร้อมจุดไฟสถานะ, แถบเทียบเนื้อที่ `#canvasAreaPill`, พรีวิว A3 มือถือขนาดใหญ่พร้อม Fullscreen Toggle)
  - ผ่าน `python tools/test_verify.py` ครบ 12/12 มาตราส่วน (`ezdxf audit = 0`, `edge_cases + ZIP = OK`) และ `node --check` ผ่าน

---

## รายละเอียดแผนงานทั้ง 6 จุด

### 1. ลดความซ้ำซ้อนของสวิตช์ `วาดบนโฉนด | พรีวิวแบบ A3` (`#stageTabs`) กับแท็บ 3 ช่อง (`#inspTabs`)
- **ปัญหาปัจจุบัน:**
  - กดแท็บ `แบบ A3` ใน `#inspTabs` ระบบสลับไปหน้าพรีวิว A3 ให้อยู่แล้ว และกด `โฉนด` / `เลขหมุด` ก็สลับกลับมาหน้าวาดให้เอง
  - บนมือถือ (`< 1024px`) มีแถบแท็บซ้อนกัน 2 ชุด ทำให้เสียพื้นที่แนวตั้ง ~48px และหากกด `พรีวิวแบบ A3` บน `#stageTabs` โดยไม่กด `#inspTabs` แผงตั้งค่าจะยังค้างอยู่แท็บ `โฉนด` (state ไม่ซิงก์กัน)
- **แนวทางแก้ไขใน `tools/app_template.html`:**
  - **Mobile (`< 1024px`):** ซ่อน `#stageTabs` ออกจาก `.canvas-bar` และใช้ `#inspTabs` (`โฉนด` · `เลขหมุด` · `แบบ A3`) เป็นจุดสลับหลักเพียงชุดเดียว
  - **Desktop (`>= 1024px`):** คง `#stageTabs` ไว้ได้เพื่อความสะดวกในการสลับดูแบบ A3 คู่กับแท็บใดก็ได้ หรือซิงก์ให้ชัดเจนเมื่อกด `พรีวิวแบบ A3` บน `#stageTabs` (ตรวจไม่ให้ปุ่ม/สถานะขัดแย้งกัน)
- **เงื่อนไขความสำเร็จ (Acceptance Criteria):**
  - บนมือถือ (`390×844`) ไม่แสดงแถบแท็บซ้อนกัน 2 ชุด
  - การสลับไปมาระหว่างหน้าวาดและหน้าพรีวิว A3 ทำงานสอดคล้องกันทั้ง `#stageTabs` และ `#inspTabs`

---

### 2. ตัดความซ้ำซ้อนของเลขพื้นที่ใน Export Footer (`#exportChecklist` + `#footArea`)
- **ปัญหาปัจจุบัน:**
  - เมื่อพร้อมส่งออก (`real === true`) บรรทัดบน (`#exportChecklist`) แสดง `✓ พร้อมส่งออก · 408.00 ตร.ม.` และบรรทัดล่าง (`#footArea`) แสดง `408.00 ตร.ม.` ซ้ำกันติดๆ 2 บรรทัด
- **แนวทางแก้ไขใน `tools/app_template.html`:**
  - ในฟังก์ชัน `renderExportChecklist(...)` และ `update()`:
    - เมื่อ `real === true` ให้ `#exportChecklist` แสดงข้อความสั้นกระชับแค่ `✓ พร้อมส่งออก` (หรือซ่อน `#exportChecklist` เมื่อพร้อม แล้วใส่เครื่องหมาย `✓` สีเขียวไว้หน้า `#footArea` แทน)
- **เงื่อนไขความสำเร็จ:**
  - เมื่อพร้อมส่งออก ไม่มีตัวเลขพื้นที่ซ้ำซ้อน 2 บรรทัดติดกัน และความสูงของ `.export-bar` กะทัดรัดขึ้นบนมือถือ

---

### 3. แก้ชื่อแอปบนมือถือ (`390px`) ไม่ให้ถูกตัดเหลือ `ผังบริ...` และลดป้ายมาตราส่วนซ้ำซ้อน
- **ปัญหาปัจจุบัน:**
  - Topbar มี `#hdrScaleBadge` (`1:100`) ซ้ำกับมาตราส่วนที่แสดงอยู่แล้วใน Export Footer และปุ่ม `ดาวน์โหลด DXF (1:100)` ทำให้บนจอ `390px` ชื่อแอป `<h1>ผังบริเวณจากโฉนด</h1>` โดนตัดเหลือ `ผังบริ...`
- **แนวทางแก้ไขใน `tools/app_template.html`:**
  - เพิ่ม CSS ใน `@media (max-width: 520px)` ให้ซ่อน `#hdrScaleBadge { display: none; }` และปรับ `font-size` ของ `.brand h1` เล็กน้อย (เช่น `1.05rem`) หากจำเป็น
- **เงื่อนไขความสำเร็จ:**
  - บนจอ `390×844` ชื่อแอป `ผังบริเวณจากโฉนด` อ่านได้ครบชัดเจน (ไม่ถูกตัดเหลือ 2 พยางค์), ปุ่ม `ตั้งค่า AI` ยังคงข้อความครบ และไม่มี horizontal overflow

---

### 4. ย่อแถบเครื่องมือหน้าพรีวิว A3 (`.canvas-bar`) บนมือถือไม่ให้ตัดเป็น 3 บรรทัด
- **ปัญหาปัจจุบัน:**
  - บนจอ `390px` หน้าพรีวิว A3 (ทั้งปกติและ Fullscreen) `.canvas-bar` มี 3 กลุ่ม (`#stageTabs`, `#sheetTools`, `#sheetZoomGrp`) ทำให้ตัดบรรทัดเป็น 3 แถว กินพื้นที่ ~140px
- **แนวทางแก้ไขใน `tools/app_template.html`:**
  - เมื่อซ่อน `#stageTabs` บน `< 1024px` (จากข้อ 1) และซ่อน `#stageTabs` ในโหมด `.canvas-pane.sheet-fullscreen` ด้วย
  - จัดให้ `#sheetTools` (`แผ่น A3 | เฉพาะแปลง`) และ `#sheetZoomGrp` (ซูม + พอดีจอ + ปุ่มเต็มจอ `#btnSheetFs`) เรียงกะทัดรัดบน 1–2 แถวบางๆ (ในโหมดเต็มจอควรเหลือ **1 แถวเดียว**)
- **เงื่อนไขความสำเร็จ:**
  - ความสูงของ `.canvas-bar` บนมือถือ (`390×844`) ในหน้าพรีวิว A3 ลดลงอย่างชัดเจน (≤ 96px ในโหมดปกติ และ ~48–56px ในโหมด Fullscreen)

---

### 5. ปรับข้อความ `#canvasAreaPill` ให้มีประโยชน์จริง + ซ่อนชั่วคราวขณะลากหมุด
- **ปัญหาปัจจุบัน:**
  - ปัจจุบันเมื่อกรอกเนื้อที่แล้ว `#canvasAreaPill` แสดง `วาดได้ 408.00 ตร.ม. · โฉนด 408.00 ตร.ม. ✓` ซึ่งเลขทั้ง 2 ฝั่งจะเท่ากันเสมอเพราะระบบคำนวณสเกล `k = Math.sqrt(area.sqm / aPx)` จากเนื้อที่โฉนดโดยตรง
  - ระหว่างลากหมุดใกล้ขอบบน แว่นขยาย `#loupe` (มุมขวาบน) อาจบังหรือชนกับ `#canvasAreaPill` บนจอแคบ
- **แนวทางแก้ไขใน `tools/app_template.html`:**
  - ใน `updateCanvasAreaPill(...)`:
    - เปลี่ยนข้อความเมื่อ `r` พร้อม (`data-tone="ok"`) เป็น:
      `` `${nf(r.area.sqm)} ตร.ม. · รอบรูป ${nf(r.perim)} ม. ✓ · ดูแบบ A3 →` ``
    - เพิ่มเงื่อนไขซ่อนป้าย (`pill.hidden = true`) ชั่วคราวเมื่อ `S.drag >= 0` (กำลังลากหมุดอยู่) และให้กลับมาแสดงอัตโนมัติใน `pointerup` / `pointercancel`
- **เงื่อนไขความสำเร็จ:**
  - แสดงข้อมูลที่มีประโยชน์จริง (พื้นที่ + เส้นรอบรูป + ทางลัดไป `แบบ A3`) ไม่แสดงเลขซ้ำ 2 ฝั่ง
  - ขณะลากหมุด (`S.drag >= 0`) `#canvasAreaPill` ซ่อนตัวไม่ชนกับ `#loupe`

---

### 6. ปรับปุ่ม `AI อ่านเลขหมุด` (`#btnAiPins`) ในแท็บ `เลขหมุด` ให้สอดคล้องกับ `#btnAiRead`
- **ปัญหาปัจจุบัน:**
  - `#btnAiRead` ในแท็บ `โฉนด` มี `#aiHint` อธิบายเหตุผลตอนปุ่มถูกปิด และเมื่อมีรูปแต่ยังไม่มี API Key กดแล้วเปิดหน้าต่างตั้งค่า Key (`openKeyModal()`) ให้อัตโนมัติ
  - แต่ `#btnAiPins` ในแท็บ `เลขหมุด` ยังเป็นปุ่มสีเทาเฉยๆ ไม่มีคำใบ้อธิบาย และถ้ากดตอนยังไม่มี Key จะแสดงข้อความ error แทนการเปิดหน้าต่างตั้งค่า
- **แนวทางแก้ไขใน `tools/app_template.html`:**
  - เพิ่ม `<p id="aiPinHint" class="inline-msg"></p>` ในส่วนหัว/ใต้ปุ่ม `#btnAiPins` ใน `#panePins`
  - อัปเดตสถานะใน `updateAiScanUi()` (และเรียกให้ซิงก์จาก `update()` / `updateKeyUi()`):
    - เมื่อ `!S.img || S.pts.length < 3`: `btnAiPins.disabled = true`, `aiPinHint.hidden = false`, ข้อความ `"อัปโหลดรูปแปลงและปักอย่างน้อย 3 หมุดก่อนเพื่อใช้ AI อ่านเลขหมุด"`
    - เมื่อ `S.img && S.pts.length >= 3` และยังไม่มี API Key (และไม่มี `window.claude?.use`): `btnAiPins.disabled = false`, `aiPinHint.hidden = false`, ข้อความ `"ต้องใส่ Gemini API Key ก่อน (กดปุ่มนี้เพื่อตั้งค่า)"`
    - เมื่อพร้อมครบ (มีรูป + ≥ 3 หมุด + มี Key): `btnAiPins.disabled = false`, `aiPinHint.hidden = true`
  - ใน `$("btnAiPins").onclick`: ก่อนเริ่มสแกน ตรวจสอบ `const claudeSample = await cap("sample"); if (!claudeSample && !$("geminiKey").value.trim()) { openKeyModal(); return; }` (แบบเดียวกับ `#btnAiRead`)
- **เงื่อนไขความสำเร็จ:**
  - พฤติกรรมและคำแนะนำของ `#btnAiPins` สอดคล้องกับ `#btnAiRead` ทุกสถานะ

---

## เช็กลิสต์การตรวจสอบหลังแก้ไข (Verification Checklist)

1. **Build & Syntax Check:**
   ```powershell
   python tools/build_html.py
   python tools/test_verify.py
   node --check tools/build/test_out/extracted_app.js
   ```
   - ต้องสร้าง `ผังบริเวณจากโฉนด.html` สำเร็จ
   - `test_verify.py` ต้องผ่าน 12/12 มาตราส่วน (`audit=0`, `edge_cases + ZIP = OK`)
   - `node --check` ต้อง exit 0

2. **Live Browser Verification (Desktop `1440×900` Light/Dark + Mobile `390×844`):**
   - [ ] `console.error` / `pageerror` = 0 และไม่มี horizontal overflow (`scrollWidth <= clientWidth`)
   - [ ] Mobile `390×844`: ไม่มีแถบแท็บซ้อน 2 ชุด, ชื่อ `ผังบริเวณจากโฉนด` แสดงครบไม่ถูกตัด, `.canvas-bar` ในหน้า A3 กะทัดรัด (≤ 2 แถวปกติ / 1 แถวในโหมด Fullscreen)
   - [ ] Export Footer เมื่อพร้อมส่งออก ไม่แสดงเลขพื้นที่ซ้ำ 2 บรรทัด
   - [ ] `#canvasAreaPill` แสดง `พื้นที่ · รอบรูป · ดูแบบ A3 →` และซ่อนขณะลากหมุด (`S.drag >= 0`)
   - [ ] `#btnAiPins` แสดง `#aiPinHint` ถูกต้องทุกสถานะ และกดตอนไม่มี Key จะเปิด `#keyModal` โดยไม่ขึ้น error
