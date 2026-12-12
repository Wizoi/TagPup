# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 public links cut 2a | low: the plan's pass cookie, `__Host-tagpup-s` at `Path=/s/`, cannot be set: a browser refuses a `__Host-` cookie whose Path is not `/`. Built at Path=/ (as the session cookie is), HttpOnly, read only under /s/. user action: give a link's passcode in a browser. | decided: Path=/ keeps the `__Host-` prefix's guarantee (this host alone, Secure); the plan's Path=/s/ was the narrower path, not a security boundary |
| B-2 | 2026-12-12 public links cut 2a | low: a link's passes are kept in the server's memory, as the sign-in limits are: a restart (an install) asks a passcode link's viewers for the passcode again. user action: install while a relative has a passcode link open. | decided: retyping a passcode after an install is a small cost; a home-file migration to keep passes is not worth it, as sign-in limits are kept in memory too |
| B-3 | 2026-12-12 public links cut 2a | low: the viewer's Open Graph image is /common/icons/tagpup-mark.png, 64 px: the pup drawing is an SVG, which link previews ignore, and a chat shows a 64 px picture small or not at all. user action: paste a link into a chat. | fixed: Public links: the link preview card is a 1200x630 picture of the pup, not the 64 px mark |
| B-4 | 2026-12-12 public links cut 2a | low: the door's band and card rules are written twice, in web/signin/signin.css and web/share/share.css; a web/common/door.css both pages link would hold them once. user action: restyle the door. | fixed: Door: the band, brand line and field rules the sign-in pages and the share page both held live once in web/common/door.css |
