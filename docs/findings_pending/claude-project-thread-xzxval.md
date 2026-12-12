# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-12 | wrong: the public door's port (8092) is never bound: tagpup_web pre-binds `remote=remote_ports` (8091 only) and serve binds only when no sockets were given, so the public door's app has no socket while the log says it serves on 8092 (Funnel would get connection refused; another program on 8092 would be what Funnel publishes); the start test mocks bind_all and checks only create_app. | fixed: 375ecfe6 |
| B-2 | 2026-12-12 | wrong: a stranger at the public door can lock the admin out of the private door: the sign-in limit's login key has no door, so five wrong guesses at the admin's login from the internet lock it at the tailnet door too. | fixed: 375ecfe6 |
| B-3 | 2026-12-12 | wrong: an admin's invite link points at the public door, which refuses it: the link takes the first of TAGPUP_REMOTE_HOSTS, the public name, and the invite has already cleared the admin's password (user action: reset the admin's password from this PC's Users view). | fixed: 375ecfe6 |
| B-4 | 2026-12-12 | low: the public door told an admin with the right password ADMIN_ELSEWHERE, confirming the password and that the login is the admin's to the open internet (user action: a right guess at the public name). | fixed: The public door's review |
| B-5 | 2026-12-12 | low: any value of the session cookie makes a stranger "somebody using the app" (auth.may_be_someone), so a loop of such requests at the public name can hold back an install's hand-over; older than the public door, reachable from the internet with it (user action: requests carrying `Cookie: __Host-tagpup=x`). | decided: not built. A drain waits for its quiet moment only until its deadline, then the update is retried; holding it needs a stranger looping requests at the PC the whole time, and telling a real session apart needs the gate to read the accounts before Door does, a second reader of the session. Read again if an install is reported held up |
| B-6 | 2026-12-12 | low: no test holds that the version header is withheld from an admin's cookie at the public door (user action: the admin's browser opening the public name). | fixed: The public door's review |
| B-7 | 2026-12-12 | low: at the public door the admin's login was the only one that never locked (it had no login counter), so after five failures its slower answer named it the admin's (user action: a stranger sending six wrong guesses a login at the public name). | fixed: The admin's login locks at the public door |
