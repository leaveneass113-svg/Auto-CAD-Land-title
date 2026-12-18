"""
ประกอบไฟล์เว็บแอปเดี่ยว ผังบริเวณจากโฉนด.html จาก tools/app_template.html
และ tools/build/templates_bundle.json (gzip+base64 ทั้ง 6 กรอบ A3)
"""

import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TPL_HTML = os.path.join(ROOT, "tools", "app_template.html")
BUNDLE_JSON = os.path.join(ROOT, "tools", "build", "templates_bundle.json")
OUT_HTML = os.path.join(ROOT, "ผังบริเวณจากโฉนด.html")

PLACEHOLDER = "/*__TEMPLATES_BUNDLE__*/ null"
LEGACY_PLACEHOLDER = "/*__TEMPLATES_BUNDLE__*/"


def main():
    with open(TPL_HTML, encoding="utf-8") as f:
        html = f.read()
    with open(BUNDLE_JSON, encoding="utf-8") as f:
        bundle = f.read().strip()

    target = PLACEHOLDER if PLACEHOLDER in html else LEGACY_PLACEHOLDER
    if target not in html:
        raise RuntimeError(f"Placeholder {PLACEHOLDER} not found in {TPL_HTML}")
    # Avoid breaking </script> if it ever appeared in JSON (base64 never has it, extra safety)
    safe_bundle = bundle.replace("</", "<\\/")
    out = html.replace(target, safe_bundle, 1)

    with open(OUT_HTML, "w", encoding="utf-8", newline="\n") as f:
        f.write(out)

    size_kb = os.path.getsize(OUT_HTML) / 1024.0
    print(f"Built {OUT_HTML} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
