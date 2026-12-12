# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 share QR | wrong: the phone's Share sheet (web/common/share-sheet.js, opened from the phone's Collections since bb45ff8c) lay unframed under the tabs at the foot of the page, its buttons the browser's: mobile.html loads no .modal-overlay frame (web/tagpup/style.css's). user action: Share on a collection on the phone. tests/test_the_admin_sees_the_share_sheet_in_a_browser.py fails on the old code ('fixed' != 'static'). | fixed: 5648ffa5 web/tagpup/mobile.css frames the sheet, and draws the sheet's and its questions' (.page-question) buttons as the phone's pills |
| B-2 | 2026-12-12 share QR | low: the brief asked the QR drawn "through buildElement"; buildElement makes HTML elements only (document.createElement), and an svg or rect so made is not drawn. user action: Share on a collection with a public name. | decided: web/common/qr.js builds the SVG with createElementNS as web/common/icons.js does: rects and attributes, no markup |
