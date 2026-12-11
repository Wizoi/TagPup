# v2 (2026-12-06): the owner's decisions, what changed, what is still open

The first version is kept beside this folder (`on-this-day/`) so the two can be compared. Everything below this section
is the v1 report, unchanged.

**The decisions (owner, 2026-12-06)**

1. **B and D are the lead.** A and C stay in the folder, folded under "Also explored" on `index.html`. Photos should pop:
   vignette, tilt, overlap. Of the presets, **Polaroid pile** and **Clean collage** are the best.
2. **The starting treatment** (what `treatments.html` opens on, the "Your start" preset): frame taped print, tilt 5°,
   depth 1, vignette 5%, colour as shot, no film grain, the hero full bleed (cropped), backdrop the hero's colours, no
   edge fade, Ken Burns on, parallax on, the wall a collage card a year. Calm is off, and starts on when the device asks
   for reduced motion.
3. **Share** uses the same treatment and lets the owner focus **one photo**, one year, or the day, week or month.
   **Frames** (polaroid, tape, rounded and the rest) are configurable in code, not in the UI: the frame picker is hidden,
   and comes back with `?frames=1` (or `#frames=1`) on the address.
4. **Navigation.** Desktop: Today (Home) is the **first** tab, left of Library, a house icon only; its page fills the rest
   of the window. Phone: Today is a tab, which is **a proposal, not confirmed**; the mock-up marks it so.
5. **A cloud** of people and tags (keywords) for the shown day, week or month. It is sized by over-representation
   against the whole library by default, with a switch to raw count. A filter shows one kind. A click opens the normal
   grid for that date range plus that item. **Galleries (folders) were dropped from the cloud by the owner
   (2026-12-06)**: the cloud is people and tags only. Names appear only in the owner's own view: never in a share.

**What changed in the mock-up**

- `treatments.html` (source `src/t.html`):
  - It opens on "Your start". The lead presets are Your start, Polaroid pile and Clean collage, the last two marked
    "best". Plain, Scrapbook and Cinema are under "More presets".
  - The frame picker is gone unless `frames=1`.
  - The bar carries the app's tabs: a house (Today, current), then Library and Organize. Those two are stubs that say
    what they would open.
  - The phone has a bottom tab bar: Today (house, dashed outline, a "proposal" badge), Library, Photos, Filter,
    Libraries. Inside the desktop's phone frame it sits under the story; at phone width it is the page's own tab bar.
  - **The cloud** sits under the stage, with Day / Week / Month (this changes the whole page), All / People / Tags, and
    Stand-out / Count.
    - The entries are distinguished by colour, icon and shape: amber pills with a person for people, indigo tags for
      keywords.
    - **Stand-out** is the lift (the item's share of the photos here over its share of all the library's photos),
      weighted by its photos here (count × log₂ lift). So a grandparent seen mostly at Christmas outranks someone in
      every photo of every month (December: 3.5×).
    - Each kind is sized against its own kind. An entry seen less than usual is faded. The small number is the lift,
      or the count.
    - A click opens a stub panel: the dates, the item's tag path, the count, a few of its photos, and "the normal
      Library grid, filtered".
  - **Share preview** (a bar switch, amber when on) shows the page as a shared view keeps it.
    - The cloud's entries become blank bars: no text in the page at all.
    - Captions say only the year, and the stage, story and wall headers drop the event titles. The lightbox drops the
      people.
  - **The share sheet** draws the preview with the treatment on screen, with a line saying which one.
    - One photo is a single print (frame, tilt, depth, vignette, colour) over its backdrop.
    - A year, day, week or month uses the wall's own layout, the first four years shown.
    - Captions say only the year. Clicking a print narrows the share to that photo.
- `src/core.js` and `src/core.css`, shared by all five pages:
  - The share sheet's focus: One photo / One year / The day / The week / The month, a strip to pick the photo, and a
    chip a year. A style can draw the preview itself.
  - "Share this photo…" in the lightbox.
  - People in the fictional data now come and go: a child born in 2008, another in 2013, a friend until 2016, and a
    grandparent mostly in July, August and December. This gives the cloud something to find. The random stream is
    consumed as before, so every other value is unchanged.
- `index.html`: B and D lead, then the two best presets and the new pieces; A and C are folded.
- Checks:
  - `src/errcheck.sh` loads every page in 31 states with an error catcher. It found no errors.
  - `src/names_check.py` confirms that the cloud and the stage text hold no names in Share preview, and that the share
    preview box holds none in the five share states checked (photo, year, day, week, and the week in Share preview).
  - `src/shoot-v2.sh` makes the `shots/v2-*.png` screenshots.

**Still open (not answered yet)**

- **Where Home sits on the phone.** The first bottom tab is a proposal. The alternatives are the Library tab's own first
  screen, or a card at the top of Photos.
- **The fallback for an event library.** A library that is one event (a wedding, a trip) has nothing on most dates.
  Should Home fall back to the nearest days, to that library's own "a year ago", or to another library's day?
- **The share audience, and what is never shared.**
  - Who receives a share: family only, or anyone with the file?
  - Is "no names, tags, folders, titles, location, camera, faces" the complete never-list?
  - May the owner ever add a caption of their own?
  - Is a photo tagged Private silently left out, or shown to the owner as left out?
- **Hiding in v1.** Can the owner hide a photo, a person or a whole date from Home (a bad day, someone who should not
  come back), and does v1 need it, or does Private cover it?

---

# Making the photos pop: hero treatments for the memory wall (B) and year stories (D)

Written 2026-12-06 to go with `treatments.html`. This page is a follow-up to `competitors.md`; that file's sources still
hold and are not repeated here.

Claims about other products cite a page fetched this session. For Immich, the source is code read on GitHub.
A claim with no page behind it is marked **(general knowledge)**.

The data in the mock-up is fictional and the pictures are generated. The mock-up draws them on a canvas only because it
has no real photos. Every treatment is CSS on an ordinary `<img>`, which is what the real pages would use.

---

## 1. What the products do (research)

### OneDrive Photos (Memories, "On this day", Moments)

- **"On this day" is a slideshow, not an album, since 2025.** A Microsoft Q&A answer (2025-08-13) says: "The new
  interface is a slideshow instead of showing the photo memories as an album". A "view memory" button returns to a grid.
  https://learn.microsoft.com/en-us/answers/a/12187828
- **The slideshow plays by itself, with music.** It auto-plays on mobile and web. Moving the mouse or tapping shows the
  controls, and a speaker at bottom left mutes the music.
  https://support.microsoft.com/en-us/onedrive/how-to-turn-off-onedrive-memories
- **The email.** A "Your memories from this day" email has an "Over the years" block and a "Check it out" button.
  Users complain that it "does not indicate which year a photo came from".
  https://techcommunity.microsoft.com/discussions/onedriveforbusiness/onedrive-photo-memory-email-template/4499127
  - TagPup should always say the year on every picture. Every preset here does.
- **Moments (October 2025)** "creates curated memories from your photos", alongside "Photo shuffle".
  https://techcommunity.microsoft.com/blog/OneDriveBlog/copilot--onedrive-intelligence-in-every-click-inspiration-in-every-memory/4458882
- **Windows 11 Photos (October 2026)** shows themed memories ("Peaceful Moments"), seasonal recaps and "On this day".
  Each one plays as a slideshow that can be saved as a video.
  https://blogs.windows.com/windowsexperience/2026/10/15/meet-the-new-photos-app-on-windows-11/
- **No public source describes the visual design.** Nothing describes OneDrive's collage geometry, corner radius, gaps,
  backdrop or how it picks a layout. The press coverage was blocked (403). The OneDrive event recap mentions
  "personalized collages" with no detail.
  https://www.hubsite365.com/en-ww/crm-pages/relive-your-favorite-memories-with-photos-in-onedrive-onedrive-copilot-event-d8f984b7-9e05-4b29-9d83-b8da0dcf99e6.htm
- **What "Clean collage" copies is unverified.** It follows the familiar OneDrive look: a large hero with the title
  over it, then rounded tiles with small even gaps, no tilt and no frames **(general knowledge, unverified)**.

### Apple Photos Memories

- **iOS 15 redesign:** "animated cards with adaptive titles", "multiple image collages for a more cinematic feel", and
  new transitions. A change of song or look applies live.
  https://www.macrumors.com/guide/ios-15-photos-app/
- **Memory Looks.** Twelve looks are applied to the whole memory. Each photo is analysed "to apply the correct amount of
  contrast and color adjustment for a consistent look".
  https://www.macrumors.com/how-to/use-memory-looks-photos-app/
  - The names (one source): Original, B&W Film, Noir Film, Bright, Fade, Contrast, Warm Bright, Warm Fade, Warm Contrast,
    Cool Bright, Cool Fade, Cool Contrast.
    https://nerdschalk.com/how-to-apply-a-memory-mix-on-ios-15-photos-on-iphone/
  - The mock-up's **Colour** control (Warm, Faded print, Black and white, Cinema, Duotone) is the same idea: one grade
    applied to the whole memory.
- **Key photo.** The title sits on a "Key Photo" that the user can change.
  https://support.apple.com/guide/photos/pht69f4420d8/10.0/mac/15.0
- **Not on a fetched page (general knowledge):**
  - Ken Burns pans on stills
  - 2-up and 3-up split frames
  - titles placed to avoid faces
  - subject lift (a cutout), used for Lock Screen depth, not in Memories

### Google Photos Memories

- **2019:** circles at the top of the grid, one per past year, tapped through like stories.
  https://techcrunch.com/2019/09/12/google-photos-adds-a-time-traveling-version-of-stories-plus-more-sharing-and-printing-options
- **Cinematic photos (2020):** depth is predicted, then a virtual camera does a "slow zooming in, smooth panning" move.
  This is a real 3D parallax.
  https://blog.google/products/photos/new-cinematic-photos-and-more-ways-relive-your-memories/
- **Collages (2020):** "scrapbook-like designs". The AI picks the layout and finds "similar colors" in the photos to
  accent the font and background. This is a colour-extracted backdrop.
  https://techcrunch.com/2020/12/15/google-photos-adds-3d-cinematic-photos-plus-new-memories-and-collages
- **2022 redesign:**
  - stills get "a subtle zoom that brings movement to your memories"
    https://blog.google/products/photos/new-look-for-memories-plus-collage-editor/
  - "Styles" put memories on "colorful backgrounds" with commissioned artwork
    https://techcrunch.com/2022/09/14/google-photos-redesigns-its-memories-feature-with-vertical-swiping-more-video-and-other-creative-tools
- **2025 Recap:** "fun graphics and cinematic effects", stat cards, then a carousel of collages.
  https://blog.google/products/photos/google-photos-2025-recap/
- **Blurred fill behind portrait photos:** not on a fetched page **(general knowledge)**.

### Immich (open source; the closest analogue; read in its code)

- **The memory lane card** (`MemoryCard.svelte`):
  - shape: 3:4 on a phone, 4:3 at `md`, 16:9 at `xl`
  - `rounded-xl`, `shadow-sm`, `object-cover`
  - a bottom gradient `from-black/40` with a white title
- **The web viewer** (`MemoryViewer.svelte`):
  - the current memory in a 70vw `rounded-2xl` black panel, `object-contain`: the whole photo on black, no blur
  - the previous and next memories at 20vw, at opacity 25%
  - one 2 px segment per photo; the photos cross-fade
- **The mobile card** (`memory_card.widget.dart`). This is the clearest rule found for the blurred fill:
  - the backdrop is a ThumbHash image, `BoxFit.cover`, under a 20% black overlay
  - with no ThumbHash, the full image under `ImageFilter.blur(sigma 30)`
  - the photo is drawn **`cover` if its aspect ratio is within ±25% of the screen's, otherwise `contain` over the blur**
- The code was read from the main branch with `gh api`. The memories job is "the same calendar date but in past years".
  https://pixelunion.eu/blog/2026/05/immich-memories/

### Windows Photos and Samsung Gallery

- **Windows Photos:**
  - Clipchamp's "auto compose" offers named video styles, suggests an aspect ratio, and picks the music and the font.
    https://clipchamp.com/ko/blog/ai-slideshow-videos-microsoft-photos-clipchamp/
  - The old Photos "automatic video" had themes that set a filter, music and title style **(general knowledge)**.
- **Samsung Gallery Stories:**
  - a story plays automatically with a default music-and-filter theme; filters run along the bottom; it saves as video
    https://www.samsung.com/us/support/answer/ANS10004859/
  - the highlight reel (removed in One UI 6)
    https://www.samsung.com/uk/support/mobile-devices/how-to-create-an-automatic-highlight-reel/

### Generic treatments

- **Colour-extracted background:**
  - Instagram: "IG will pull colors from your photo and create a gradient background" when a photo does not fit 9:16.
    https://www.kapwing.com/resources/how-to-change-the-background-color-on-an-instagram-story/
  - The iOS 16 full-screen music player: "The album art dictates the color of the background."
    https://www.macrumors.com/2022/07/11/ios-16-full-screen-music-player/
- **Blurred copy of the photo as the fill:** Immich mobile (above). Also common in TV and slideshow players
  **(general knowledge)**.
- **No product page found for these (general knowledge):** polaroid and tape (the "scrapbook" look), film borders,
  duotone, grain, vignette, cutout or subject lift.

### What this means for TagPup

1. **The patterns are shared.** Every product converges on the same few:
   - a key photo carrying the title over a dark bottom gradient
   - a slow zoom on stills
   - segmented progress and tap-through
   - one grade over the whole memory
   - a colour or blur fill when the photo's shape does not fit the frame
2. **Scrapbook looks** (frames, tilt, piles) are Google's collage "styles" territory: an option, not the default.
3. **Two rules are worth taking as they are:**
   - Immich's cover-or-contain rule (±25%)
   - Instagram's and Apple's colour-from-the-photo fill

---

## 2. Which treatments suit this data

The wall and stories show **burst-folded picks of 5 to 12 per year**. That is a median of 9 photos a date, about 11 years
holding photos for a date, and a busy day of about 450 photos across 20 or more years. The photos are mostly landscape
3:2, with portrait and square ones as well, and they are mostly of people.

| Treatment | Fits the data? | Why |
|---|---|---|
| **Blurred-fill backdrop** | Yes, the strongest single change | It removes the empty black around a portrait photo on the wide stage, and around a landscape photo on the phone. It costs one tiny image. |
| **Whole photo over a fill** (`fit`) | Yes, on the phone | A full-bleed 9:19.5 crop of a 3:2 photo keeps only about 31% of its width; the Cinema and Plain phone shots show one face of two. Use Immich's rule: cover within ±25% of the frame's shape, else contain over the fill. |
| **Focal point on the faces** | Yes, needed by every crop | Crops and vignettes centre on the faces (the faces' middle, or the biggest face when they spread wider than a tall crop holds). TagPup already has face boxes, so this is free. |
| **Vignette** | Yes, light (10-25%) | It is centred on the focal point, so it darkens away from the people. Above 50% it starts to read as a filter. |
| **Colour from the hero** | Yes | Three colours per photo, taken once at index time. They give each year its own tint at no runtime cost. |
| **Tilt** | As an option | 2-5° reads as "prints"; more reads as a mess. Rotated tiles also cannot pack edge to edge, so the gap has to grow with the tilt. |
| **Piles** | Yes, capped | Seven at most per year (the hero on top and six peeking), and twelve years before "More years". Five to twelve picks a year is exactly what a pile holds. |
| **Polaroid / taped print / white border** | As a preset | Each frame carries a caption (event and year). That fixes OneDrive's "which year?" complaint by itself. |
| **Film border** | Weak | Sprocket holes eat 18% of a small tile's height. Keep it for the hero only, if at all. |
| **Ken Burns** | Yes, on the hero only | Zoom towards the faces (`transform-origin` at the focal point), 16 s, never on wall tiles. |
| **Parallax** | Hero only, subtle | It needs layers (backdrop, peeking prints, hero) to mean anything. On a phone there is no hover, so it drifts or is off. |
| **Grain / grade** | One grade for the whole set | This follows Apple's Memory Looks. Never a different grade per photo. |
| **Duotone / black and white** | Rarely | Family photos are about faces and clothes; duotone flattens skin tones. |
| **Cutout / subject lift** | No | It needs a segmentation model per photo and GPU time. It is a feature in its own right, not a treatment. |

**The caps that keep a 400-photo day tidy.** The mock-up shows each one in the panel's note:

- **The mosaic** keeps B's budget of 60 tiles, shared out a few per year (`shareOut`). A year with more than 8 tiles
  tilts less: the tilt scales down to 40% at 18 tiles.
- **A pile** holds at most 7 prints, plus a "+N more" chip. At most 12 piles are shown before "More years".
- **A collage card** holds at most 5 photos. Its template is chosen by the count and the hero's shape, and the last tile
  says "+N". At most 12 cards are shown before "More years".
- **The hero stage** shows one photo a year, with two peeking behind it in "pile" mode, and at most 10 years in the
  rotation.

So the number of prints on screen is bounded by about 84 (7 × 12) whatever the day holds. A busy day differs from a
typical one only in its "+N" chips.

---

## 3. Performance

All of these were measured or reasoned on the mock-up. Where a cost is reasoned rather than timed, it says so.

- **Everything is CSS on `<img>`, with no per-photo canvas.** The mock-up's canvas exists only to invent pictures. In
  the app:
  - a frame is padding and a background
  - tilt is `transform`
  - depth is `box-shadow`
  - the vignette is one `radial-gradient` pseudo-element
  - the grade is a `filter` on the `<img>`
  - the tone layer is one `mix-blend-mode` pseudo-element
- **The blurred backdrop costs one image, not one blur.**
  - The fill is a ~30 px copy of the hero, scaled up, with `filter: blur(26px)` on one element. Chrome rasterises it once
    and moves it on the compositor.
  - In the app it would be a ThumbHash/BlurHash string (about 25 bytes), stored at index time and decoded to a data URL
    once per hero. This is what Immich does.
  - **Never** `backdrop-filter` over a big area, and never `filter: blur()` on each wall tile. A blur's cost grows with
    its radius times its area, and `backdrop-filter` re-blurs on every frame that something under it moves
    **(general knowledge)**.
- **Colour extraction happens at index time, not in the browser.** Three average colours per photo (top, middle, bottom
  bands) from the thumbnail the indexer already makes, stored as three hex values. The page only sets three CSS
  variables.
- **Only transform and opacity are animated.** Ken Burns is `transform: scale()` on the hero image. Parallax is
  `translate3d` on three layers. The phone drift is a CSS keyframe on those same layers. None of them is a per-frame
  JavaScript loop. The stage's pointer parallax sets two CSS variables at most once a frame (`requestAnimationFrame`),
  and only while the pointer moves.
- **Shadows on 60 tiles are cheap until they move.** A hover lift animates `transform`. The shadow change is one tile's
  repaint.
  - Depth 3 (three stacked shadows) on 84 pile prints is the heaviest static case. It is still one paint, and scrolling
    does not repaint it.
- **`mix-blend-mode` creates a blending group per element.** Duotone, cinema and faded put a blended layer on every
  tile (60 to 84), and grain uses one blended layer per surface (three in all).
  - On a weak phone GPU, 80 blend groups can drop scrolling below 60 fps. This is reasoned, not measured.
  - So the grade should apply to the hero and story only, or be baked, as the next section says.
- **Large images over a phone link.**
  - Wall tiles want the existing 400 px thumbnails.
  - The phone hero wants about 1080 px on the long side: 390 px CSS at 3x is 1170 device pixels. That is about
    150-250 KB as JPEG quality 80.
  - The desktop stage wants about 1600 px.
  - The two peeking prints use thumbnails.
  - Preload only the next hero, never the whole year.
  - Over Tailscale on a phone, ten heroes at 250 KB is 2.5 MB per story, which is acceptable. Full originals (4-8 MB
    each) are not.
- **The mock-up's own cost is not the app's.** It draws each picture on a canvas (a 1400 px hero takes about 10-30 ms).
  The app never does this.

## 4. Accessibility

- **Motion.**
  - `prefers-reduced-motion` turns **Calm** on by default. Calm removes Ken Burns, parallax, the drift, auto-advance,
    the enter animations and all tilt.
  - The core stylesheet also cuts every animation to 1 ms under reduced motion, whatever the switches say.
  - Parallax and continuous zoom are the classic vestibular triggers. They are kept slow (13-16 s) and small (at most
    16 px or 16% scale), and they never run on wall tiles.
- **Contrast.**
  - Titles sit on a dark scrim, whatever the photo: the `.shade` and `.veil` gradients.
  - On the paper backdrop in light mode, the ink flips to dark brown and the scrim is dropped, because white text on
    cream fails contrast.
  - The colour backdrop is darkened (each colour mixed with 22-50% black). That alone does not guarantee 4.5:1 for
    white text on a pale sky, which is why the titles always keep the scrim. Not measured per photo: the app should
    check each band against white at index time and darken it until the band passes.
- **The handwritten font** (Segoe Print, used for polaroid and tape captions and the scrapbook year) is decoration.
  The same words are in the image's `alt` and in the plain labels beside each pile.
- **Tilt and hover.**
  - A tilted print straightens and comes to the top on hover **and** on keyboard focus.
  - Every print can be focused, and Enter opens it.
  - Piles overlap, so a print under another is still reachable by Tab, and it rises when focused.
- **Grain** sits at 17% opacity, overlay blend. It adds texture without lowering the text's contrast.

---

## 5. A shared export: which treatments survive as baked pixels

A shared view is a collage JPEG or one single-file web page, with no names, no metadata and pixels re-made (see the
share sheet in the mock-ups). Every treatment must then be **reproducible as pixels**. Nothing can rely on the viewer's
browser running TagPup's CSS or JS against live data.

| Treatment | In a collage JPEG | In a single-file page | How to bake it |
|---|---|---|---|
| Frame (polaroid, white, tape, film, rounded) | Yes | Yes | Drawn shapes and padding; the caption drawn as text. |
| Tilt (fixed, seeded) | Yes | Yes | Rotate when compositing. Use the same seed so the export matches what was seen. |
| Overlap, pile, collage template | Yes | Yes | Composite at fixed positions. |
| Drop shadow, depth | Yes | Yes | Draw a blurred shadow once at export. |
| Vignette | Yes | Yes | A radial gradient multiplied onto the pixels. |
| Grade (warm, faded, mono, cinema, duotone) | Yes | Yes, if baked | Apply the same colour matrix and curve to the pixels. CSS `filter` and `mix-blend-mode` results differ slightly between browsers, so bake them; do not ship them. |
| Grain | Yes | Yes | Add noise to the pixels; one static noise layer. |
| Blurred-fill backdrop | Yes | Yes | Blur a small copy and draw it as the background. |
| Colour backdrop | Yes | Yes | Three colours as a gradient. |
| Edge fade into the backdrop | Yes | Yes | Alpha-blend with a mask at composite time. |
| Ken Burns | No | Only as CSS in the page, or a video | A still shows one frame. A page can carry a `@keyframes` zoom on a baked image, which is self-contained and needs no data. |
| Parallax (pointer, drift) | No | Only as CSS and the page's own small script, or a video | The layers must be shipped as separate baked images. |
| Hover straighten, lift | No | Yes, as CSS in the page | Static CSS on baked images needs no live data. |
| Auto-advance, tap-through | No | Yes, a small inline script | Same as D's player, with baked slides. |
| Focal-point crop | Yes | Yes | Crop at export using the face boxes; the face boxes themselves are never exported. |

- **Every still treatment bakes.** Frames, tilt, overlap, shadow, vignette, grade, grain, both backdrops and the edge
  fade are pixel operations. A Pillow or ffmpeg pipeline (general knowledge) reproduces them with no metadata.
- **Only motion needs a live page or a video.** That means Ken Burns, parallax, hover and auto-advance.
- **The single-file page keeps motion safely** if it ships baked images plus static CSS keyframes and a few lines of
  inline script, the same CSS as the mock-up. It needs no data, no names and no requests.
- **The CSS `filter` grades should not be shipped.** The export should bake them, so that the shared result looks the
  same in every browser and in a JPEG.
- **One rule for the export:** whatever the owner saw on the preset is what the export renders. The seeded tilt, the
  template choice and the pile positions are all deterministic from the photo ids, so they can be recomputed on the
  server.

---

## 6. Recommendation

1. **Polaroid pile.** The best for B and D together. The deck of three prints over a blurred copy of the hero gives
   depth at once, without hiding the photo. The pile wall shows five to twelve picks a year at a glance. The
   handwritten captions answer "which year?". The 7-per-pile cap keeps a 447-photo day as tidy as a 60-photo one, and it
   bakes cleanly into a collage JPEG.
2. **Clean collage.** The best everyday default, and the safest. It shows the whole photo over its own colours with
   edges fading, so a tall photo never gets cropped to a slice. There is no tilt, so nothing to straighten. The
   five-slot template a year follows the hero's shape. It looks most like what OneDrive and Immich ship, and it is the
   cheapest to render.
3. **Scrapbook.** The warmest, and the best one to share. Its paper backdrop is a choice of mood, though, and it reads
   less well in dark mode (dark kraft board).
4. **Cinema.** It looks striking on the desktop stage. On a phone, though, the full-bleed crop keeps a third of the
   width, the grade is heavy for family faces, and it is the least like the other two.

**A combination worth building first:** Clean collage's hero ("whole photo over a fill", by Immich's ±25% rule) with
Polaroid pile's wall as an option. The blurred backdrop and the focal-point vignette (10-15%) are the two changes that
make every preset pop, and both are nearly free.
