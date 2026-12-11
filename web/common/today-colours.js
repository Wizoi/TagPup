/**
 * The hero's colours and its blurred fill, made in the browser from the 300 px thumbnail the page already holds
 * (docs/plans/on-this-day.md: nothing stored, no migration). Three colours, the averages of the picture's top, middle and
 * bottom thirds, each darkened until white words over it read 4.5:1 (the stage's words sit on them); and the fill, the
 * picture drawn a few pixels across, which the page scales up to the stage's size: the scaling is the blur (no CSS blur,
 * which re-blurs on every frame something under it moves). They are data of the photo, not colours of the page.
 *
 * No DOM of a page here: the canvas is made by `makeCanvas` (the desktop page's document; the phone's, cut 6; the
 * export's own, cut 7).
 */

/** The fill is drawn this many pixels on its long side. */
export const FILL_PX = 24;

/** [r, g, b] averages of the top, middle and bottom thirds of RGBA `data` of `width` x `height`. */
export function bandsOf(data, width, height) {
    const sums = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]];
    for (let y = 0; y < height; y++) {
        const band = sums[Math.min(2, Math.floor((y * 3) / height))];
        for (let x = 0; x < width; x++) {
            const at = (y * width + x) * 4;
            band[0] += data[at]; band[1] += data[at + 1]; band[2] += data[at + 2]; band[3] += 1;
        }
    }
    return sums.map(([r, g, b, n]) => (n ? [r / n, g / n, b / n].map(Math.round) : [0, 0, 0]));
}

function luminance(rgb) {
    const [r, g, b] = rgb.map((value) => {
        const c = value / 255;
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** How white words read over `rgb`: the contrast ratio. */
export function contrastWithWhite(rgb) {
    return 1.05 / (luminance(rgb) + 0.05);
}

/** `rgb` darkened, its hue kept, until white words over it read at least 4.5:1. */
export function darkenedForWords(rgb) {
    let shade = rgb;
    for (let k = 1; contrastWithWhite(shade) < 4.5 && k <= 20; k++) shade = rgb.map((value) => Math.round(value * (1 - k * 0.05)));
    return shade;
}

/** `rgb` as CSS. */
export function cssColour([r, g, b]) {
    return `rgb(${r} ${g} ${b})`;
}

/**
 * { colours: three CSS colours, top to bottom, fill: a data URL } of a loaded `image` (an <img> or an ImageBitmap):
 * asked once it has loaded, so it has a size.
 */
export function paletteOf(image, makeCanvas) {
    const width = image.naturalWidth || image.width, height = image.naturalHeight || image.height;
    const scale = FILL_PX / Math.max(width, height);
    const canvas = makeCanvas();
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    const context = canvas.getContext('2d');
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
    return {
        colours: bandsOf(pixels.data, canvas.width, canvas.height).map(darkenedForWords).map(cssColour),
        fill: canvas.toDataURL('image/png'),
    };
}
