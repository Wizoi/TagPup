# Shared collections: a person shares a collection with family accounts, who can view it or add to it

Status: planned 2026-12-13 (owner, "Sounds good", on the design proposed after the UX review; queue item 2, after
Favorites).
Live count: 2 collections in the home's collections file, no members (none can exist yet). A new feature over existing
data: nothing to backfill; the collections file's schema goes from version 2 to 3, adding a table and a column, applied by
the first read or write after the install (tagpup.store.home_file), on the home's one collections file.
Domains: Data (the collections file and its one access check), Views (the Collections pages, the share sheet, the
panel's and the phone's add question); integration reviews the routes.

**What it is.** The owner of a collection shares it with people who have an account and a grant to the library, each
**Can view** or **Can add**. A member finds it under **Shared with me** on Collections (desktop and phone), with the
owner's name. Can add lets them add photos and folders (from Browse's panel and the phone's Add to..., where the
collections they may add to are listed after their own) and take out what they added. Every item records who added it,
and an opened shared collection says "Added by Rowan" on what someone else added. The owner alone renames, deletes,
picks the members and makes public links. A member is shown, inside a shared collection, only the photos their own role
lets them see (the views' withholding, as now: each request carries the asker's).

**Words.** US English: Share, Shared with me, Can view, Can add, "Added by <name>", "Rowan's" for the owner.

| Mechanism | The ONE place it lives | Its owner | New or existing |
|---|---|---|---|
| Who may do what with a collection | `services.collections._access(cursor, login, library, id, need)`: owner, or a member whose role reaches `need` (`view` < `add` < `owner`); NotFound for anyone else, as now (another person's id stays a 404). Replaces `_held` and the owner-only reads in every verb | Data | new, replacing `_held` |
| Members | table `members(collection_id, login, role 'view'/'add', added)`, schema 3; `services.collections.members` / `set_member` (owner only; a login must have an account and this library's grant or be the admin, read from the accounts file) | Data | new |
| Who added an item | `items.added_by` (a login, '' for an item from before), written by `add` | Data | new column |
| A member takes out only their own | `remove` with `need=add` removes items whose `added_by` is the asker; the owner removes any | Data | existing verb, one condition |
| Listing | `listed` adds `shared`: the collections others shared with the asker in this library, each with `owner` (login) and `role`; the light read lists those the asker may add to, marked `shared` | Data | existing reply, one key |
| Names for logins | `collections_routes` turns `owner` and `added_by` logins into display names from the accounts file (`accounts.people`), one read per reply | integration | new, in the routes |
| Routes | `GET /api/collections/members?id=`, `POST /api/collections/members {id, login, role or null}`; every existing route through `_access` | integration | new + existing |
| Public links | unchanged: owner only (`share_links` asks `_access(need=owner)`) | Data | existing |
| The share sheet's family list | `web/common/share-sheet.js`: a **Family** section for the owner, each person with Can view / Can add / Not shared; the public link part as now, for those who may share publicly | Views | existing module |
| Shared with me | `web/tagpup/collections-page.js` and `web/tagpup/mobile-collections.js`: a group after the person's own, tile with the owner's name; an opened shared collection hides Rename/Delete/Share, shows "Added by" | Views | existing modules |

Steady state: members change only through `set_member`; `added_by` is written by the one `add`. A deleted collection
deletes its members in the same write. A person whose account is disabled or whose grant is taken away is not reached by
the door at all; their membership rows stay and come back with the grant (no special case).

Failure: two owners' tabs setting one member: the last write wins, one row (primary key). A member adding while the owner
takes them off: the add is asked inside the write, so it is refused (404) once they are off. A shared collection deleted
while a member has it open: their next read is a 404 with "There is no such collection", as now.

Cuts:
1. Data + routes: schema 3, `_access`, members, `added_by`, `listed`'s `shared`, the two routes, names in the routes;
   scenario test: the owner shares with a viewer (Can view) and a contributor (Can add); the viewer opens it and cannot
   add (404 for add is wrong: 403 with a sentence), the adder adds and takes out only their own, the hidden tag withheld
   from the viewer inside it, a non-member gets 404, the owner removes a member who then gets 404.
2. Pages: the share sheet's Family list, Shared with me (desktop + phone), "Added by", the add questions listing shared
   collections one may add to.
Later, asked separately: a new-photo badge on a shared collection; Leave a shared collection.
