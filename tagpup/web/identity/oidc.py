"""OpenID Connect: the remote door's "Continue with Google" (docs/plans/passkeys-and-google-sign-in.md, cut 2).

Not a header add-on (tagpup.web.identity): a redirect flow TagPup runs itself. The start route (tagpup.web.auth) sends
the browser to the provider for a code (scope `openid email`, a state, a nonce, PKCE S256: `start_url`); the callback's
code is exchanged here with the client's secret and the verifier for an ID token, whose signature (the provider's
published keys, through PyJWT's PyJWKClient), issuer, audience, expiry, nonce and `email_verified` are checked here
(`verified_email`). What it answers is a verified email, or why not: who that is, the ceremony, the limits and the
session are tagpup.services.accounts'.

A provider is configured on this PC (the Users view, the local door only): its client id and secret in a file of their
own beside the accounts file (PROVIDERS_FILE), written whole and renamed into place, made only by that save. The secret
is write-only: `shown` says only whether one is set, and nothing here logs it, a code or a token. `google` alone has
a built-in issuer (ISSUERS); no other is offered (Microsoft was dropped unused, its tokens carrying no email_verified). No environment value is read (owner, 2026-12-12: the
environment does not reach an installed server reliably).

A provider's discovery document and keys are fetched over HTTPS when first needed (`_fetch`, urllib, TIMEOUT) and kept
a while; a provider that does not answer raises Unavailable, which the sign-in page says as a sentence, never a 500.
"""
import base64
import hashlib
import hmac
import http.client
import json
import logging
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import jwt

from tagpup.core.result import Unavailable

logger = logging.getLogger(__name__)

#: The file beside the accounts file that holds each provider's client id and secret.
PROVIDERS_FILE = "sign-in-providers.json"
#: The providers there are, by the name in their routes, and the issuer each is discovered at.
ISSUERS = {"google": "https://accounts.google.com"}
#: How each is named to a person.
LABELS = {"google": "Google"}
#: The issuers a provider's ID tokens may name besides its discovery document's: Google's say `accounts.google.com` or
#: `https://accounts.google.com` (its documentation, "Validating an ID token").
_ALSO_ISSUED_AS = {"google": ("accounts.google.com",)}
#: What the ID token may be signed with: Google signs RS256.
ALGORITHMS = ["RS256"]
#: The most a request to a provider may take, in seconds.
TIMEOUT = 10.0
#: How long a discovery document is kept, in seconds; the keys are refetched when a token names one not known.
DISCOVERY_KEPT = 3600.0
#: How long a provider that did not answer its discovery is taken as away without asking again, in seconds.
AWAY_KEPT = 30.0
#: The clock difference allowed between this PC and the provider, in seconds.
LEEWAY = 60
#: The most of a provider's answer read.
_MOST_BYTES = 1 << 20

NO_PROVIDER = "Only Google is offered."
NO_CLIENT_ID = "Paste the client ID Google gave you."
NO_SECRET = "Paste the client secret Google gave you."
NOT_A_VALUE = "That is not a client ID or secret: one line, no spaces."


class Refused(Exception):
    """The provider's answer did not vouch for a verified email: why, for the events (never a token or a secret)."""


_file_lock = threading.Lock()
_cache_lock = threading.Lock()
_discovery_lock = threading.Lock()   # one discovery asked at a time: two taps at once ask the provider once
_discovered = {}   # issuer -> (monotonic tick, document)
_away = {}         # issuer -> (monotonic tick, why) of its last failed discovery
_key_sets = {}     # jwks_uri -> _Keys


def file_of(folder):
    """The providers file in the accounts folder `folder`."""
    return os.path.join(folder, PROVIDERS_FILE)


def _read(folder):
    """{name: {"client_id", "client_secret"}} of each provider configured; {} when the file is not there yet."""
    path = file_of(folder)
    try:
        with open(path, encoding="utf-8") as handle:   # unbounded: the home's own settings file, not a photo
            data = json.load(handle)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Unavailable("the sign-in providers file cannot be read (%s)" % type(e).__name__) from e
    found = data.get("providers") if isinstance(data, dict) else None
    if not isinstance(found, dict):
        raise Unavailable("the sign-in providers file is not one")
    return {name: {"client_id": entry["client_id"], "client_secret": entry["client_secret"]}
            for name, entry in found.items() if name in ISSUERS and isinstance(entry, dict)
            and isinstance(entry.get("client_id"), str) and isinstance(entry.get("client_secret"), str)}


def _write(folder, providers):
    """The file written whole beside its final name and renamed over it: a crash leaves the old one or the new one."""
    path = file_of(folder)
    temporary = "%s.%d.tmp" % (path, os.getpid())
    try:
        os.makedirs(folder, exist_ok=True)
        with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
            json.dump({"version": 1, "providers": providers}, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError as e:
        raise Unavailable("the sign-in providers file cannot be written (%s)" % type(e).__name__) from e
    finally:
        if os.path.exists(temporary):   # unbounded: the home's own settings file, not a photo
            os.remove(temporary)


def configured(folder):
    """Each provider configured on this PC: {name: {"client_id", "client_secret"}}. Unavailable when the file cannot
    be read."""
    with _file_lock:
        return _read(folder)


def shown(folder):
    """What the Users view is told: {name: {"client_id", "secret_set"}}, never the secret."""
    return {name: {"client_id": entry["client_id"], "secret_set": bool(entry["client_secret"])}
            for name, entry in configured(folder).items()}


def _value(text):
    """A pasted value trimmed of the blanks around it; None when what is left is not one line without spaces."""
    text = text.strip() if isinstance(text, str) else ""
    return text if len(text) <= 512 and not any(c.isspace() for c in text) else None


def save(folder, name, client_id, client_secret):
    """The provider's client id, and its secret when one is given (none given keeps the one set), written: (changed 0
    or 1, None), or (0, a refusal sentence)."""
    client_id, client_secret = _value(client_id), _value(client_secret)
    if not isinstance(name, str) or name not in ISSUERS:
        return 0, NO_PROVIDER
    if client_id is None or client_secret is None:
        return 0, NOT_A_VALUE
    if not client_id:
        return 0, NO_CLIENT_ID
    with _file_lock:
        providers = _read(folder)
        was = providers.get(name)
        if not client_secret and not (was and was["client_secret"]):
            return 0, NO_SECRET
        now = {"client_id": client_id, "client_secret": client_secret or was["client_secret"]}
        if now == was:
            return 0, None
        providers[name] = now
        _write(folder, providers)
    logger.info("Sign-in with %s is set on this PC.", LABELS[name])
    return 1, None


def remove(folder, name):
    """The provider's settings removed: changed 1, or 0 when it was not set."""
    if not isinstance(name, str) or name not in ISSUERS:
        return 0
    with _file_lock:
        providers = _read(folder)
        if providers.pop(name, None) is None:
            return 0
        _write(folder, providers)
    logger.info("Sign-in with %s is removed on this PC.", LABELS[name])
    return 1


# --- the provider, over HTTPS ---

def _fetch(url, form=None):
    """The JSON object `url` answers, POSTing `form` when given. Unavailable when it does not answer, or answers
    something else; Refused when it refuses a form (a code it will not exchange)."""
    host = urllib.parse.urlsplit(url).netloc
    if not url.startswith("https://"):
        raise Unavailable("%s is not asked: only https" % host)
    data = urllib.parse.urlencode(form).encode("ascii") if form is not None else None
    asked = urllib.request.Request(url, data=data, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(asked, timeout=TIMEOUT) as reply:
            body = reply.read(_MOST_BYTES + 1)
    except urllib.error.HTTPError as e:
        status = e.code
        e.close()
        if form is not None and 400 <= status < 500:
            raise Refused("the provider refused the code (%d)" % status) from None
        raise Unavailable("%s answered %d" % (host, status)) from None
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:   # HTTPException: cut mid-answer
        raise Unavailable("%s did not answer (%s)" % (host, type(e).__name__)) from None
    try:
        answer = json.loads(body) if len(body) <= _MOST_BYTES else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise Unavailable("%s answered something that is not a JSON object" % host)
    return answer


def discovery(name):
    """The provider's discovery document: its issuer, authorization, token and keys addresses, each https. Kept
    DISCOVERY_KEPT; Unavailable when the provider does not answer one, and for AWAY_KEPT after without asking it
    again. Asked under one lock, so taps at once ask once."""
    issuer = ISSUERS[name]
    with _discovery_lock:
        with _cache_lock:
            kept, away = _discovered.get(issuer), _away.get(issuer)
        now = time.monotonic()
        if kept and now - kept[0] < DISCOVERY_KEPT:
            return kept[1]
        if away and now - away[0] < AWAY_KEPT:
            raise Unavailable(away[1])
        try:
            document = _fetch(issuer.rstrip("/") + "/.well-known/openid-configuration")
            needed = ("issuer", "authorization_endpoint", "token_endpoint", "jwks_uri")
            if not all(isinstance(document.get(key), str) and document[key].startswith("https://") for key in needed):
                raise Unavailable("%s's discovery document is not one" % LABELS[name])
        except Unavailable as e:
            with _cache_lock:
                _away[issuer] = (time.monotonic(), str(e))
            raise
        with _cache_lock:
            _discovered[issuer] = (time.monotonic(), document)
            _away.pop(issuer, None)
        return document


class _Keys(jwt.PyJWKClient):
    """PyJWT's key client, its keys fetched by _fetch: one way to the provider, its timeout and its errors."""

    def fetch_data(self):
        try:
            data = _fetch(self.uri)
        except Unavailable as e:
            raise jwt.PyJWKClientConnectionError(str(e)) from None
        if self.jwk_set_cache is not None:
            self.jwk_set_cache.put(data)
        return data


def _keys_at(jwks_uri):
    with _cache_lock:
        if jwks_uri not in _key_sets:
            _key_sets[jwks_uri] = _Keys(jwks_uri, timeout=TIMEOUT)
        return _key_sets[jwks_uri]


def forget():
    """Every discovery document and key set forgotten, as a restart does."""
    with _cache_lock:
        _discovered.clear()
        _away.clear()
        _key_sets.clear()


def _b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def new_secrets():
    """A fresh nonce and PKCE verifier, each 43 characters of [A-Za-z0-9_-]."""
    return secrets.token_urlsafe(32), secrets.token_urlsafe(32)


def start_url(name, client_id, redirect_uri, state, nonce, verifier):
    """Where the browser is sent to sign in: the provider's authorization address asking for a code, `openid email
    profile` (`profile` is the scope that carries the `name` claim, the display name of one who asks to join), the state, the nonce and the verifier's S256 challenge. The provider offers its account chooser, so a person who
    signed into the wrong account can choose another. Unavailable when the provider does not answer its discovery."""
    endpoint = discovery(name)["authorization_endpoint"]
    query = urllib.parse.urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri, "scope": "openid email profile",
        "state": state, "nonce": nonce, "prompt": "select_account",
        "code_challenge": _b64url(hashlib.sha256(verifier.encode("ascii")).digest()), "code_challenge_method": "S256"})
    return endpoint + ("&" if "?" in endpoint else "?") + query


def verified_email(name, settings, code, redirect_uri, nonce, verifier):
    """The email the provider vouches for, the account's subject (`sub`) and the name it gives (`name`, None when it
    gives none), (email, sub, name): `code` exchanged with the client's secret and the verifier, and the ID token
    it answers checked (signed by one of the provider's keys, RS256; its issuer the provider's; its audience the client
    id, and its authorized party this client whenever named, and named when the audience is more than one; unexpired; the ceremony's nonce; `email_verified` true).
    Refused with why not; Unavailable when the provider does not answer."""
    if not isinstance(code, str) or not code or len(code) > 2048:
        raise Refused("no code")
    document = discovery(name)
    answer = _fetch(document["token_endpoint"], form={
        "grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
        "client_id": settings["client_id"], "client_secret": settings["client_secret"], "code_verifier": verifier})
    token = answer.get("id_token")
    if not isinstance(token, str) or not token:
        raise Refused("no ID token")
    try:
        key = _keys_at(document["jwks_uri"]).get_signing_key_from_jwt(token)
    except jwt.PyJWKClientConnectionError as e:
        raise Unavailable(str(e)) from None
    except jwt.PyJWTError as e:
        raise Refused("no key of the provider's (%s)" % type(e).__name__) from None
    try:
        claims = jwt.decode(token, key.key, algorithms=ALGORITHMS, audience=settings["client_id"],
                            issuer=[document["issuer"], *_ALSO_ISSUED_AS.get(name, ())], leeway=LEEWAY,
                            options={"require": ["exp", "iat", "iss", "aud", "sub"]})
    except jwt.PyJWTError as e:
        raise Refused("the ID token (%s)" % type(e).__name__) from None
    audience, party = claims["aud"], claims.get("azp")
    if (party is not None or (isinstance(audience, list) and len(audience) > 1)) and party != settings["client_id"]:
        raise Refused("the ID token is for another party")   # azp, when named, is this client, and must be with two
    if not isinstance(claims.get("nonce"), str) or not hmac.compare_digest(claims["nonce"], nonce):
        raise Refused("the ID token's nonce is not the ceremony's")
    email = claims.get("email")
    if claims.get("email_verified") is not True or not isinstance(email, str) or "@" not in email:
        raise Refused("no verified email")
    if not isinstance(claims["sub"], str) or not claims["sub"] or len(claims["sub"]) > 255:
        raise Refused("no subject")
    name = claims.get("name")
    return email, claims["sub"], name if isinstance(name, str) else None
