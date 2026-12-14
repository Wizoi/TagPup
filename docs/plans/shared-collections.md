# Shared collections: family members look at, and add to, a collection someone else keeps

Status: approved 2026-12-13 (owner: "Sounds good" to the design below, queued after Favorites).
Live count: 2 collections by 2 people, 2 items, 3 accounts in the home (counted read-only 2026-12-13). A new feature
over existing data: the upgrade fills `added_by` from each collection's owner; nothing else to backfill.
Domains: Data (the collections file, its schema and the one permission check), Views (the Collections pages, desktop
and phone); integration reviews the routes. Builds on docs/plans/collections.md and docs/plans/favorites.md.

**What it is.** The owner of a collection picks family accounts from a Share list, each **Can view** or **Can add**.
A member finds it under **Shared with me** on Collections (desktop and phone), with the owner's name. Each item records
who added it, shown as "Added by Grandma". The owner alone renames, deletes, picks members and makes public links. A
"Can add" member adds photos and folders, and takes out only what they added. Every member sees only the photos their own
role lets them see (the library's hidden tag, as the views withhold it): a folder item that holds nothing they may see is
not shown to them. Favorites stays each person's own and is never offered to share with members.

| Mechanism | The ONE place it lives | Owner | New or existing |
|---|---|---|---|
| Who may do what with a collection | `services.collections._may(cursor, asker, library, id, need)`: owner, or member whose role reaches `need` (VIEW < ADD < OWN), from `store.access`; NotFound for anyone else (as today: another's id tells nothing), Refused with a sentence for a member asking more than their role. Replaces `_held` and the owner-only reads | Data | new, replaces `_held` |
| Members | `store.collection_members(collection_id, login, role 'view'/'add', added)`; `services.collections.members` / `set_member`, the owner's alone; a member must be an account holding a role in this library, not disabled (accounts.people) | Data | new table, schema v3 |
| Who added an item | `items.added_by` (login), written by every add (`store.add_photos`, `add_folder`); the v3 upgrade sets it to the collection's owner for items kept before | Data | new column |
| A member takes out their own | `store.remove_photos` / `remove_folder` with `by`: only rows `added_by` the asker; the owner removes any | Data | existing, one filter |
| Shared with me | `services.collections.listed` adds `shared`: collections where the asker is a member, with `owner` (display name) and `role`; the light read lists the ones they may add to | Data | existing, one list more |
| Routes | `GET /api/collections/members?id=`, `POST /api/collections/members {id, login, role}` (role null removes); VIEW need at the door, the owner check in the service | integration | new routes |
| The Share list | `web/common/collection-members.js`: the family accounts with Can view / Can add / Not shared, one write per change, the server's reply drawn; opened from Share on both pages, beside the public link | Views | new module |
| Shared with me on the pages | `collections-page.js`, `mobile-collections.js`: a second group of tiles with the owner's name; opened, Remove only on what the person may take out, "Added by" under a photo or folder | Views | existing modules |

Public links stay the owner's (share_links asks the owner's own collection); a member's opened reply carries no link.
Steady-state writer: every add writes `added_by`; nothing else keeps it. One-offs: none.

Failure and scenarios: two tabs changing one member make one row (the primary key); a member removed while their page
is open gets 404 at their next request, the same body as a collection not there; the owner deletes a collection and its
members go in the same write; a viewer member never sees a photo or folder name a contributor added under the hidden tag.

Cuts:
1. Data + routes (Data, integration): schema v3, `_may`, members, `added_by`, `shared`, the two routes, scenario tests
   (a member views and adds; a view member is refused an add; an add member removes only their own; the hidden tag
   holds for a viewer member; the owner alone renames, deletes, shares).
2. Pages (Views): the Share list (desktop + phone), Shared with me, Added by, Remove only where allowed.

Later, maybe: a new-photo badge on a shared collection; Leave for a member.

**As built (2026-12-13).** As planned, with these from the review: a person is named to the pages by account id and
display name, never a login; a folder item holding nothing the asker may see is shown only to who added it (the owner
too); a remove leaves a photo the asker may not see; Favorites has no members, asked by `_favorites_alone` in both writes
that could break it (a member added, a rename); a public link asks `collections.must_own` before anything is read. By
design: a membership stays when the admin takes a grant away (the door refuses meanwhile, the owner still sees and can
take them off) and comes back with the grant; a disabled owner's collection stays with its members; sharing needs no
acceptance inside the family (Leave is the later answer).
