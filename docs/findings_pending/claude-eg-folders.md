# Findings of a branch

Provisional numbers `B-n`: `tools/add_findings.py --take` gives each row its number in
docs/findings.md when the main session merges the branch, and removes this file.

| # | Found | Finding | Status |
|---|---|---|---|
| B-1 | 2026-12-18 event gathering, Choose the folder | low: tests/test_roots_ingress_keys_cover_the_routes.py sees a route's parameters only when the handler reads request.args or request.get_json() into a local; a handler that reads its body through a module helper (body = _body(): gather_routes, drop_routes, album_routes, collections_routes, connected_routes, account(s)_routes, roots_routes, share_routes, auth) is not seen, so none of its parameters are classified and none of its folder-reading routes (/api/gather/create, /import, /folder) is checked against roots_ingress.ADDING or NOT_ADDING. live: 10 modules with a _body helper (grep, 2026-12-18). Fix: _source takes a call of such a helper as "body", and the names it then sees get classified. | open |
