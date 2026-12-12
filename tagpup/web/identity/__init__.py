"""Identity add-ons: what a proxy in front of a door has verified about who is asking (docs/plans/logins-roles-and-
public-access.md, "Sign-in: the native core and identity add-ons").

Native sign-in (tagpup.web.auth, a password and then a session cookie) is the core and the default of every door. An
add-on is a module beside this one, chosen per door by TAGPUP_IDENTITY_<DOOR>, and is the only code that reads an
identity header (`Cf-Access-*`, `Tailscale-User-*`). None is built yet: phase two's cut adds `cloudflare-access` and
`tailscale`, each to the interface below. An add-on never grants a role, makes an account or opens a library; the
person it names is matched to an account the admin made, and the core then issues its own session.

OpenID Connect (`oidc`, "Continue with Google") is not one of these: no proxy vouches for anyone, TagPup runs the
redirect to the provider and back itself (tagpup.web.auth's start and callback routes), and the add-on answers only
whether the provider's ID token vouches for a verified email. It is set on this PC in the Users view, never by the
environment, and ends the same way: the email matched to an account the admin made, then the core's session.
"""
from typing import Mapping, Optional, Protocol, Union


class IdentityAddOn(Protocol):
    #: The value a deployment writes to choose it: `cloudflare-access`, `tailscale`, later `oidc`.
    name: str

    def configure(self, environ_values: Mapping[str, str]) -> None:
        """Read its own settings at start; missing or malformed settings stop the door from starting, never open it."""

    def who(self, request_environ: Mapping[str, object]) -> Union[None, str, Mapping[str, str]]:
        """The verified identity ({"email"} or {"login"}), None when the request carries none, or a refusal sentence
        when it carries one that fails verification."""

    def client_address(self, request_environ: Mapping[str, object]) -> Optional[str]:
        """The client's address as this add-on's proxy reports it: for the sign-in limits and the events, never trust."""


#: The add-ons there are, by name. None yet: every door signs in natively.
ADD_ONS: Mapping[str, IdentityAddOn] = {}
