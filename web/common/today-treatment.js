/**
 * On This Day's look, as numbers (docs/plans/on-this-day.md, "Mechanisms": the one place of the treatment): the
 * owner's start of 2026-12-06 -- a taped print, tilt 5 degrees, depth 1, vignette 5%, the hero full bleed with Ken Burns
 * (no parallax: the owner took it out on 2026-12-08, #4086), a collage card a year; Calm (no motion, no tilt) when the device asks for reduced motion. The desktop
 * page reads it as CSS variables (`cssOf`), the phone screen (cut 6) and the image export's painter (cut 7,
 * today-export.js) read the same numbers -- the frame, the tape, the paper, the depth's shadows, the vignette -- so what
 * is exported is what the screen showed. No DOM here: it is read where there is none.
 *
 * The layout is seeded by the photo ids and the date (`seeded`), never Math.random: a reload, the phone and the export
 * draw the same tilts and the same collage. Colours inside the effects are theme tokens (web/common/theme.css), resolved
 * where they are used; the photo-derived palette is today-colours.js's.
 */

/** The owner's chosen start (2026-12-06). Frames other than the taped print are not offered in the page (owner). */
export const TREATMENT = Object.freeze({
    frame: 'tape', tilt: 5, depth: 1, vignette: 0.05, kenBurns: true,
});

/** The frame of a taped print, as shares of the print's width: [top, side, bottom]. */
export const FRAME_PAD = Object.freeze({ tape: [0.03, 0.03, 0.03] });
/**
 * The tape across a print's top edge, as shares of the print's width (`top` above its edge, centred); turned `turn` times
 * the print's tilt the other way; the accent at `accent`; its torn edge, points in percent of the tape.
 */
export const TAPE = Object.freeze({
    top: -0.04, width: 0.36, height: 0.09, turn: -1.5, accent: 0.42,
    edge: [[3, 0], [97, 4], [100, 20], [97, 40], [100, 62], [97, 82], [99, 100], [2, 96], [0, 78], [3, 58], [0, 38], [3, 18]],
});
/** A print's paper: the words' colour over a photo (--on-scrim) with this share of the accent. */
export const PAPER_TINT = 0.06;
/** The depth's shadows under a print: [down px, blur px, share of the scrim], at depth 1. */
export const DEPTH_SHADOWS = Object.freeze([[1, 2, 0.30], [4, 8, 0.45]]);
/** Ken Burns on the hero alone: scale from, to, over seconds (towards the faces). */
export const KEN_BURNS = Object.freeze({ from: 1.02, to: 1.16, seconds: 16 });
/** How long a year's hero stays on the stage before the next (none under Calm), and the years the stage turns through. */
export const SLIDE_MS = 7000;
export const STAGE_YEARS = 10;
/** A story's picture on the phone is blurred by this many px until its large copy has loaded. A tile is never veiled: its
 *  thumbnail, then a copy sized for it (DECISIONS 2026-12-08, PHONE TODAY'S TILES ARE SHARP). */
export const VEIL_PX = Object.freeze({ story: 4 });
/** The photos a collage card shows (the reply's picks a year). */
export const COLLAGE_MAX = 5;

/** The treatment this device gets: Calm under reduced motion (no Ken Burns, no tilt, no turning). */
export function treatmentFor({ reduceMotion = false } = {}) {
    const calm = Boolean(reduceMotion);
    return { ...TREATMENT, calm, tilt: calm ? 0 : TREATMENT.tilt, kenBurns: TREATMENT.kenBurns && !calm };
}

/** A stream of numbers in [0, 1) from `text`: the same text, the same numbers (FNV-1a, then mulberry32). */
export function seeded(text) {
    let hash = 2166136261;
    for (const char of String(text)) {
        hash ^= char.codePointAt(0);
        hash = Math.imul(hash, 16777619) >>> 0;
    }
    return () => {
        hash = (hash + 0x6D2B79F5) >>> 0;
        let t = hash;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}

/** The tilt of each print of a card, in degrees, seeded by the card's photo ids and the date ("MM-DD"). */
export function tiltsOf(picks, md, treatment = TREATMENT) {
    const next = seeded(`${md}|${picks.map(pick => pick.id).join(',')}`);
    return picks.map(() => Math.round((next() * 2 - 1) * treatment.tilt * 10) / 10);
}

/** A pick's shape: 'tall' (portrait or square) or 'wide'; a pick with no size is wide. */
export function shapeOf(pick) {
    return pick && pick.width && pick.height && pick.height >= pick.width ? 'tall' : 'wide';
}

/**
 * The collage of a card: its grid's areas, columns and rows, by how many prints it holds and the first print's shape
 * (a tall first print gets the tall slot). The prints take the areas a, b, c, d, e in order.
 */
export function collageOf(count, firstShape) {
    const tall = firstShape === 'tall';
    const n = Math.max(1, Math.min(COLLAGE_MAX, count));
    return {
        1: [['a'], '1fr', tall ? '20rem' : '14rem'],
        2: [['a b'], tall ? '1fr 1fr' : '3fr 2fr', '13rem'],
        3: tall ? [['a b', 'a c'], '1fr 1fr', '7.5rem 7.5rem'] : [['a a', 'b c'], '1fr 1fr', '10rem 7rem'],
        4: tall ? [['a b', 'a c', 'a d'], '3fr 2fr', '5.25rem 5.25rem 5.25rem'] : [['a a a', 'b c d'], '1fr 1fr 1fr', '10.5rem 6rem'],
        5: tall ? [['a b c', 'a d e'], '2fr 1fr 1fr', '7.75rem 7.75rem'] : [['a a b', 'a a c', 'd e e'], '1fr 1fr 1fr', '5.75rem 5.75rem 7rem'],
    }[n].reduce((made, value, i) => ({ ...made, [['areas', 'columns', 'rows'][i]]: value }), {});
}

/** A picture fills its frame only when its shape is within this factor of the frame's (Immich's rule); else it is fitted. */
export const FILL_WITHIN = 1.25;

/** Does a picture of `aspect` (width / height) fill a frame of `boxAspect`, cropped; false when either is not known. */
export function fillsFrame(aspect, boxAspect) {
    return Boolean(aspect && boxAspect) && Math.abs(Math.log(aspect / boxAspect)) <= Math.log(FILL_WITHIN);
}

/**
 * Where a full-bleed crop of a picture of `aspect` (width / height) in a box of `boxAspect` is centred, as CSS
 * object-position percentages [x, y], keeping the faces' middle (`focus`, shares of width and height) in the box;
 * the middle for a picture with no focus.
 */
export function cropOf(focus, aspect, boxAspect) {
    if (!focus || !aspect || !boxAspect) return [50, 50];
    const keptX = aspect > boxAspect ? boxAspect / aspect : 1;
    const keptY = aspect < boxAspect ? aspect / boxAspect : 1;
    const at = (middle, kept) => kept >= 1 ? 50 : Math.round(Math.min(1, Math.max(0, (middle - kept / 2) / (1 - kept))) * 1000) / 10;
    return [at(focus[0], keptX), at(focus[1], keptY)];
}

/** The ground of a picture fitted inside its frame: its three colours top to bottom (today-colours.js's palette). */
export function groundOf(colours) {
    return `linear-gradient(${colours.join(', ')})`;
}

/** The vignette over a picture: clear out to `edge` of the way to its farthest corner, the scrim at `strength` there. */
export function vignetteOf(treatment) {
    return { edge: 1 - treatment.vignette * 6, strength: treatment.vignette * 1.4 };
}

/**
 * The treatment as the CSS variables the pages' stylesheets read (web/common/today.css; the phone's in
 * web/tagpup/mobile.css): no stylesheet spells a blur, a shadow or a gradient of its own (decided #3944).
 */
export function cssOf(treatment) {
    const depth = treatment.depth > 0
        ? DEPTH_SHADOWS.map(([down, blur, share]) => `drop-shadow(0 ${down}px ${blur}px color-mix(in srgb, var(--scrim) `
            + `${Math.round(share * 100)}%, transparent))`).join(' ')
        : 'none';
    const vignette = vignetteOf(treatment);
    const edge = Math.round(vignette.edge * 100);
    return {
        '--today-tilt-on': treatment.tilt ? '1' : '0',
        '--today-depth': depth,
        '--today-vignette': `radial-gradient(circle farthest-corner at var(--focus-x, 50%) var(--focus-y, 50%), transparent ${edge}%, `
            + `color-mix(in srgb, var(--scrim) ${Math.round(vignette.strength * 100)}%, transparent) 100%)`,
        '--today-kb-from': String(KEN_BURNS.from),
        '--today-kb-to': String(treatment.kenBurns ? KEN_BURNS.to : KEN_BURNS.from),
        '--today-kb-time': `${KEN_BURNS.seconds}s`,
        '--today-pad': `${FRAME_PAD[treatment.frame][0] * 100}cqw`,
        '--today-paper': `color-mix(in srgb, var(--on-scrim) ${100 - PAPER_TINT * 100}%, var(--accent))`,
        '--today-tape': `color-mix(in srgb, var(--accent) ${TAPE.accent * 100}%, transparent)`,
        '--today-tape-top': `${TAPE.top * 100}cqw`,
        '--today-tape-width': `${TAPE.width * 100}cqw`,
        '--today-tape-height': `${TAPE.height * 100}cqw`,
        '--today-tape-turn': String(TAPE.turn),
        '--today-tape-edge': `polygon(${TAPE.edge.map(([x, y]) => `${x}% ${y}%`).join(', ')})`,
        '--today-slide': `${SLIDE_MS}ms`,
        '--today-veil-story': `blur(${VEIL_PX.story}px)`,
        '--today-shade': 'drop-shadow(0 1px 2px var(--scrim))',
        '--today-foot': 'linear-gradient(transparent, color-mix(in srgb, var(--scrim) 80%, transparent))',
    };
}
