/**
 * Passkeys in the browser (docs/plans/passkeys-and-google-sign-in.md): the server's options (py_webauthn's JSON, its
 * binary fields base64url) turned into what navigator.credentials wants, and the authenticator's answer turned back into
 * JSON for the server, which checks it (tagpup/services/passkeys.py). The sign-in, welcome, passkeys and phone link
 * pages use it.
 *
 * A ceremony's options are asked for as the tap begins (`readyCeremony`, on a pointer down or the button's focus), so the
 * tap reaches Face ID at once: Safari lets only a tap start a passkey, and a request answered between the two may spend
 * it. Options older than FRESH_MS are asked for again (the server keeps a ceremony five minutes).
 */

/** How long options asked for ahead are used for a tap. */
export const FRESH_MS = 4 * 60 * 1000;

/** What the page says when the browser or the person stopped the passkey. */
export const NOT_USED = 'The passkey was not used. Try again, or use another way in.';

/** Can this browser use a passkey at all? */
export function passkeysWork() {
    return typeof window !== 'undefined' && typeof window.PublicKeyCredential === 'function'
        && typeof navigator !== 'undefined' && Boolean(navigator.credentials);
}

export function fromBase64url(text) {
    const base64 = text.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((text.length + 3) % 4);
    const binary = atob(base64);
    const bytes = new Uint8Array(binary.length);
    for (let at = 0; at < binary.length; at++) bytes[at] = binary.charCodeAt(at);
    return bytes.buffer;
}

export function toBase64url(buffer) {
    const bytes = new Uint8Array(buffer);
    let binary = '';
    for (const byte of bytes) binary += String.fromCharCode(byte);
    return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

const credentialsOf = (list) => (list || []).map(known => ({ ...known, id: fromBase64url(known.id) }));

/** navigator.credentials.create()'s `publicKey` from the server's registration options. */
export function creationOptions(options) {
    return {
        ...options,
        challenge: fromBase64url(options.challenge),
        user: { ...options.user, id: fromBase64url(options.user.id) },
        excludeCredentials: credentialsOf(options.excludeCredentials),
    };
}

/** navigator.credentials.get()'s `publicKey` from the server's sign-in options. */
export function requestOptions(options) {
    return { ...options, challenge: fromBase64url(options.challenge), allowCredentials: credentialsOf(options.allowCredentials) };
}

/** An authenticator's answer, a PublicKeyCredential, as the JSON the server reads. */
export function credentialJSON(credential) {
    const answer = credential.response;
    const response = { clientDataJSON: toBase64url(answer.clientDataJSON) };
    if (answer.attestationObject) {
        response.attestationObject = toBase64url(answer.attestationObject);
        if (typeof answer.getTransports === 'function') response.transports = answer.getTransports();
    } else {
        response.authenticatorData = toBase64url(answer.authenticatorData);
        response.signature = toBase64url(answer.signature);
        if (answer.userHandle) response.userHandle = toBase64url(answer.userHandle);
    }
    return {
        id: credential.id, rawId: toBase64url(credential.rawId), type: credential.type, response,
        clientExtensionResults: typeof credential.getClientExtensionResults === 'function'
            ? credential.getClientExtensionResults() : {},
        authenticatorAttachment: credential.authenticatorAttachment || undefined,
    };
}

/** A name for a passkey made on this device, which its person may change: what a person would call the device. */
export function deviceName(userAgent = (typeof navigator !== 'undefined' ? navigator.userAgent : '')) {
    for (const [pattern, name] of [[/iPhone/, 'iPhone'], [/iPad/, 'iPad'], [/Android/, 'Android phone'],
        [/Macintosh/, 'Mac'], [/Windows/, 'Windows PC'], [/CrOS/, 'Chromebook']]) {
        if (pattern.test(userAgent)) return name;
    }
    return 'Passkey';
}

/**
 * A ceremony's options asked for ahead of the tap: `ask()` asks the server (a reply {ceremony, options}, or null with
 * the sentence shown); `ahead()` asks unless a fresh reply is held; `take()` is the reply held when it is fresh, else
 * asks now, and is used once.
 */
export function readyCeremony(ask) {
    let ready = null;
    const fresh = () => ready && Date.now() - ready.at < FRESH_MS;
    const fetchNow = () => {
        const asked = { at: Date.now(), reply: ask() };
        ready = asked;
        return asked;
    };
    return {
        ahead() {
            if (!fresh()) fetchNow();
        },
        async take() {
            const held = fresh() ? ready : fetchNow();
            ready = null;
            return held.reply;
        },
    };
}

/** A passkey made with the server's registration options: its JSON, or null when it was not made. */
export async function makePasskey(options) {
    try {
        return credentialJSON(await navigator.credentials.create({ publicKey: creationOptions(options) }));
    } catch (err) {
        return null;
    }
}

/** A passkey used with the server's sign-in options: its JSON, or null when none was used. */
export async function usePasskey(options) {
    try {
        return credentialJSON(await navigator.credentials.get({ publicKey: requestOptions(options) }));
    } catch (err) {
        return null;
    }
}
