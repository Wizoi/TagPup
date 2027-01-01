"""The OAuth clients set on this PC: each service's client id and secret, in a file of their own beside the accounts
file (PROVIDERS_FILE), written whole and renamed into place, made only by a save.

One client a service, two uses: Google's serves "Continue with Google" (tagpup.web.identity.oidc, which offers only
the services it has an issuer for) and the connected accounts' Google Photos Picker (tagpup.services.connected_accounts);
Microsoft's serves the connected accounts alone and is never offered as a sign-in. Set from this PC (Admin, People,
Settings' Connected accounts) or by the admin signed in at the private door (DECISIONS 2026-12-20); Google's, which
decides which Google sign-ins are taken, a way in, only in accounts.RECENT_SIGN_IN after that admin's sign-in or confirm
(accounts.confirmed_lately), asked here in `save` and `remove`, the one write every route goes through. The secret is write-only: `shown` says only whether one is set, and nothing here
logs it. No environment value is read (owner, 2026-12-12: the environment does not reach an installed server reliably).

Each secret is kept sealed where a value is sealed by the key file (tagpup.core.sealing.BY_KEY_FILE: off Windows; on
Windows from L8w, until then kept as it always was), for its service (sealing.PROVIDER_SECRET), so the home copied
elsewhere opens none and one copied to the other service does not open. A file of plain secrets (version 1, every
file before) is read once and written again sealed (`configured`, or the next save or remove). A sealed secret that
does not open (the key lost and made again, or a wrong key mounted) is a client whose secret is not set: `shown` says
so and the admin pastes it again. Until then every write keeps it as it was read, so a save or remove of the other
client loses nothing and the right key put back opens it again. With no key, the file is not read and nothing is
written: sealing.NoKey, an Unavailable saying why.
"""
import base64
import json
import logging
import os
import re
import threading

from tagpup.core import sealing
from tagpup.core.result import Result, Unavailable
from tagpup.services import accounts

logger = logging.getLogger(__name__)

#: The file beside the accounts file that holds each service's client id and secret (its name from when it held the
#: sign-in providers alone).
PROVIDERS_FILE = "sign-in-providers.json"
#: The services a client is kept for, and how each is named to a person.
LABELS = {"google": "Google", "microsoft": "Microsoft"}
#: The services whose client is a way in, each with the issuer it is discovered at: Google's serves "Continue with
#: Google" (tagpup.web.identity.oidc.ISSUERS is this, the one list).
SIGNS_IN = {"google": "https://accounts.google.com"}

NO_SERVICE = "Only Google and Microsoft clients are kept."
#: Why a session at the remote door not proven in the last accounts.RECENT_SIGN_IN does not set or remove the Google
#: client: it decides which Google sign-ins are taken, a way in, as an email is (accounts.SIGN_IN_TO_SET_AN_EMAIL).
#: Refused as CONFIRM (accounts.unconfirmed).
SIGN_IN_TO_SET_GOOGLE = ("Confirm it's you first, or sign out and sign in again: sign-in with Google is set only in "
                         "the %s after you sign in or confirm." % accounts.RECENTLY)
NO_CLIENT_ID = "Paste the client ID %s gave you."
NO_SECRET = "Paste the client secret %s gave you."
NOT_A_VALUE = "That is not a client ID or secret: one line, no spaces."
NOT_A_GUID = ("The application (client) ID is a GUID like 0f1e2d3c-4b5a-6978-8a9b-0c1d2e3f4a5b, shown on the "
              "app's Overview page in Azure. A long value without dashes is the client secret: paste it in the "
              "secret field, not here.")

#: A Microsoft application (client) id is always a GUID. Google's has a shape of its own and is not checked here:
#: Google answers a wrong one in words, and no user action has pasted a wrong one.
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

_file_lock = threading.Lock()


def file_of(folder):
    """The clients file in the accounts folder `folder`."""
    return os.path.join(folder, PROVIDERS_FILE)


def _read(folder):
    """({name: {"client_id", "client_secret"}} of each client set, its secret "" when it does not open here, and then
    "sealed_secret" as the file keeps it; whether one is kept plain where secrets are sealed). ({}, False) when the
    file is not there yet."""
    path = file_of(folder)
    try:
        with open(path, encoding="utf-8") as handle:   # unbounded: the home's own settings file, not a photo
            data = json.load(handle)
    except FileNotFoundError:
        return {}, False
    except (OSError, ValueError) as e:
        raise Unavailable("the sign-in providers file cannot be read (%s)" % type(e).__name__) from e
    found = data.get("providers") if isinstance(data, dict) else None
    if not isinstance(found, dict):
        raise Unavailable("the sign-in providers file is not one")
    providers, plain = {}, False
    for name, entry in found.items():
        if name not in LABELS or not isinstance(entry, dict) or not isinstance(entry.get("client_id"), str):
            continue
        if isinstance(entry.get("client_secret"), str):
            secret, plain = entry["client_secret"], plain or sealing.BY_KEY_FILE
        elif isinstance(entry.get("sealed_secret"), str):
            secret = _opened(entry["sealed_secret"], name)
        else:
            continue
        providers[name] = {"client_id": entry["client_id"], "client_secret": secret}
        if "sealed_secret" in entry and not secret:
            providers[name]["sealed_secret"] = entry["sealed_secret"]   # kept as it is until the admin pastes it again
    return providers, plain


def _opened(kept, name):
    """The secret sealed for the service `name`; "" when it does not open here. sealing.NoKey when there is no key."""
    try:
        return sealing.unseal(base64.b64decode(kept, validate=True), sealing.PROVIDER_SECRET, name).decode("utf-8")
    except (sealing.Unsealable, ValueError):
        return ""


def _kept(name, entry):
    """An entry as the file keeps it: a sealed secret that did not open as it was read, else its secret sealed where
    secrets are (sealing.NoKey when there is no key)."""
    if "sealed_secret" in entry:
        return {"client_id": entry["client_id"], "sealed_secret": entry["sealed_secret"]}
    if not sealing.BY_KEY_FILE:
        return entry
    return {"client_id": entry["client_id"],
            "sealed_secret": base64.b64encode(sealing.seal(entry["client_secret"].encode("utf-8"),
                                                           sealing.PROVIDER_SECRET, name)).decode("ascii")}


def _write(folder, providers):
    """The file written whole beside its final name and renamed over it: a crash leaves the old one or the new one.
    Each secret sealed first: with no key (sealing.NoKey) nothing is written."""
    path = file_of(folder)
    kept = {name: _kept(name, entry) for name, entry in providers.items()}
    temporary = "%s.%d.tmp" % (path, os.getpid())
    try:
        os.makedirs(folder, exist_ok=True)
        with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"version": 2 if sealing.BY_KEY_FILE else 1, "providers": kept}, handle, indent=2,
                      sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError as e:
        raise Unavailable("the sign-in providers file cannot be written (%s)" % type(e).__name__) from e
    finally:
        if os.path.exists(temporary):   # unbounded: the home's own settings file, not a photo
            os.remove(temporary)


def _settled(folder):
    """The clients as _read finds them, the file written again sealed when it kept a secret plain. Under _file_lock."""
    providers, plain = _read(folder)
    if plain:
        _write(folder, providers)
        logger.info("The sign-in providers file's secrets are sealed now (%d).", len(providers))
    return providers


def configured(folder):
    """Each client set on this PC whose secret opens here: {name: {"client_id", "client_secret"}}. Unavailable when the
    file cannot be read, or there is no key to open it with (sealing.NoKey)."""
    with _file_lock:
        return {name: entry for name, entry in _settled(folder).items() if entry["client_secret"]}


def shown(folder, names=None):
    """What a page is told of the clients set (of `names`, every service when None): {name: {"client_id",
    "secret_set"}}, never the secret; secret_set False for one that does not open here."""
    with _file_lock:
        providers = _settled(folder)
    return {name: {"client_id": entry["client_id"], "secret_set": bool(entry["client_secret"])}
            for name, entry in providers.items() if names is None or name in names}


def _value(text):
    """A pasted value trimmed of the blanks around it; None when what is left is not one line without spaces."""
    text = text.strip() if isinstance(text, str) else ""
    return text if len(text) <= 512 and not any(c.isspace() for c in text) else None


def _not_lately(accounts_file, name, asker):
    """SIGN_IN_TO_SET_GOOGLE as CONFIRM (accounts.unconfirmed) when `asker` (the person signed in at the remote door;
    None for this PC, never asked) may not change the client of `name`, a way in, now; else None."""
    if name in SIGNS_IN and asker is not None:
        return accounts.unconfirmed(accounts_file, asker, SIGN_IN_TO_SET_GOOGLE)
    return None


def save(folder, name, client_id, client_secret, *, asker, accounts_file):
    """The service's client id, and its secret when one is given (none given keeps the one set), written: a Result,
    changed 0 or 1, or refused with its sentence. `asker`: the person signed in at the remote door who asked
    (tagpup.web.auth.person), None for this PC; a way in (SIGNS_IN) is refused SIGN_IN_TO_SET_GOOGLE as CONFIRM to a
    session not proven in the last accounts.RECENT_SIGN_IN."""
    client_id, client_secret = _value(client_id), _value(client_secret)
    if not isinstance(name, str) or name not in LABELS:
        return Result.refusing(NO_SERVICE)
    refusal = _not_lately(accounts_file, name, asker)
    if refusal:
        return refusal
    if client_id is None or client_secret is None:
        return Result.refusing(NOT_A_VALUE)
    if not client_id:
        return Result.refusing(NO_CLIENT_ID % LABELS[name])
    if name == "microsoft" and not _GUID.fullmatch(client_id):
        return Result.refusing(NOT_A_GUID)
    with _file_lock:
        providers = _settled(folder)
        was = providers.get(name)
        if not client_secret and not (was and was["client_secret"]):
            return Result.refusing(NO_SECRET % LABELS[name])
        now = {"client_id": client_id, "client_secret": client_secret or was["client_secret"]}
        if now == was:
            return Result(attempted=1)
        providers[name] = now
        _write(folder, providers)
    logger.info("The %s client is set on this PC.", LABELS[name])
    return Result(attempted=1, changed=1)


def remove(folder, name, *, asker, accounts_file):
    """The service's client removed: a Result, changed 1, or 0 when it was not set; refused SIGN_IN_TO_SET_GOOGLE as
    CONFIRM to `asker` as `save` is."""
    if not isinstance(name, str) or name not in LABELS:
        return Result(attempted=1)
    refusal = _not_lately(accounts_file, name, asker)
    if refusal:
        return refusal
    with _file_lock:
        providers = _settled(folder)
        if providers.pop(name, None) is None:
            return Result(attempted=1)
        _write(folder, providers)
    logger.info("The %s client is removed on this PC.", LABELS[name])
    return Result(attempted=1, changed=1)
