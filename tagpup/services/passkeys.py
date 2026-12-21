"""WebAuthn for the remote door's passkeys: the options a browser is given, and the answer it sends checked
(docs/plans/passkeys-and-google-sign-in.md). Every check is py_webauthn's (Duo Labs, `webauthn`); nothing here reads
CBOR or COSE.

A passkey is discoverable and asks for user verification (Face ID, a fingerprint, a PIN): sign-in sends no
allowCredentials, so nobody types a login. The relying party is given by the caller, built from the door's configured
names, never from a request (tagpup.web.auth.relying_party). Who the passkey is, the ceremony that carries the challenge,
the sessions and the limits are tagpup.services.accounts'; this module only says whether an answer is good.
"""
import logging
from typing import NamedTuple, Tuple

from webauthn import (generate_authentication_options, generate_registration_options, verify_authentication_response,
                      verify_registration_response)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url, options_to_json_dict
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)

logger = logging.getLogger(__name__)


class RelyingParty(NamedTuple):
    """The site a passkey is for: `id` the remote name without its port, `origins` every address the door is reached
    at (`https://name[:port]`), `name` what an authenticator shows."""
    id: str
    origins: Tuple[str, ...]
    name: str = "TagPup"


class NewPasskey(NamedTuple):
    """A registration that checked out: the credential's id and COSE public key, base64url, and its sign count."""
    credential_id: str
    public_key: str
    sign_count: int


def user_handle(person_id):
    """The WebAuthn user handle of a person: their id, no name or login, the same for each of their passkeys."""
    return str(person_id).encode("ascii")


def options_to_add(party, person_id, login, display_name, existing, timeout_ms):
    """The options for navigator.credentials.create(): a discoverable passkey that verifies its user, none of
    `existing` (credential ids, base64url) made again. (challenge, base64url; the options as JSON)."""
    options = generate_registration_options(
        rp_id=party.id, rp_name=party.name, user_name=login, user_id=user_handle(person_id),
        user_display_name=display_name, timeout=timeout_ms,
        authenticator_selection=AuthenticatorSelectionCriteria(resident_key=ResidentKeyRequirement.REQUIRED,
                                                               user_verification=UserVerificationRequirement.REQUIRED),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(known)) for known in existing])
    return bytes_to_base64url(options.challenge), options_to_json_dict(options)


def options_to_sign_in(party, timeout_ms, allowed=()):
    """The options for navigator.credentials.get(): any passkey of this site, or only those of `allowed` (credential
    ids, base64url) when it names some, its user verified. (challenge, options)."""
    options = generate_authentication_options(
        rp_id=party.id, timeout=timeout_ms, user_verification=UserVerificationRequirement.REQUIRED,
        allow_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(known)) for known in allowed] or None)
    return bytes_to_base64url(options.challenge), options_to_json_dict(options)


def credential_id_of(credential):
    """The credential id an answer names (base64url), or None when it names none."""
    found = credential.get("id") if isinstance(credential, dict) else None
    return found if isinstance(found, str) and found else None


def handle_of(credential):
    """The user handle a sign-in answer carries (bytes), or None when it carries none."""
    response = credential.get("response") if isinstance(credential, dict) else None
    handle = response.get("userHandle") if isinstance(response, dict) else None
    try:
        return base64url_to_bytes(handle) if isinstance(handle, str) and handle else None
    except ValueError:
        return b""


def checked_new(party, challenge, credential):
    """A NewPasskey when `credential` (navigator.credentials.create()'s answer, as JSON) answers `challenge` at one of
    the party's origins, for its id, its user verified; else None."""
    if not isinstance(credential, dict):
        return None
    try:
        made = verify_registration_response(credential=credential, expected_challenge=base64url_to_bytes(challenge),
                                            expected_rp_id=party.id, expected_origin=list(party.origins),
                                            require_user_verification=True)
    except (WebAuthnException, ValueError, KeyError, TypeError) as e:
        logger.info("A passkey was not added: %s", type(e).__name__)
        return None
    return NewPasskey(bytes_to_base64url(made.credential_id), bytes_to_base64url(made.credential_public_key),
                      made.sign_count)


def checked_sign_in(party, challenge, credential, public_key, sign_count):
    """The authenticator's new sign count when `credential` (navigator.credentials.get()'s answer, as JSON) is signed by
    `public_key` over `challenge` at one of the party's origins, for its id, its user verified, and its count past
    `sign_count` (a synced passkey's count stays 0, and 0 after 0 is accepted); else None."""
    if not isinstance(credential, dict):
        return None
    try:
        verified = verify_authentication_response(
            credential=credential, expected_challenge=base64url_to_bytes(challenge), expected_rp_id=party.id,
            expected_origin=list(party.origins), credential_public_key=base64url_to_bytes(public_key),
            credential_current_sign_count=sign_count, require_user_verification=True)
    except (WebAuthnException, ValueError, KeyError, TypeError) as e:
        logger.info("A passkey did not sign in: %s", type(e).__name__)
        return None
    return verified.new_sign_count
