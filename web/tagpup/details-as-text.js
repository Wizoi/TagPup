// TagPup's page: the open photo's Date taken, title and caption as words, for whom may not change them (web/common/me.js:
// no `contribute`, a viewer at the remote door). No field and no placeholder: plain text, and a detail the photo leaves
// empty is not shown, with its label; Title / Caption not at all when the photo holds neither. For whom may change them
// the fields are as they were, and these words are not shown (the fields' markup names `contribute`, which me.js hides
// otherwise). Drawn with each photo shown (photo.js showPhoto) and again when what the person may do is known.
import { can } from './common/me.js';
import { samePath } from './common/paths.js';
import { whenSaid } from './format.js';
import { state } from './state.js';
import { detailCaptionText, detailTakenFact, detailTakenText, detailTitleText, detailWords } from './elements.js';

/** `photo`'s details as words while the person may not change them; null for no photo. */
export function showDetailsAsText(photo) {
    const asText = !can('contribute');
    const taken = asText && photo ? whenSaid(photo.taken) : '';
    const title = asText && photo ? photo.title || '' : '';
    const caption = asText && photo ? photo.caption || '' : '';
    detailTakenText.textContent = taken;
    detailTitleText.textContent = title;
    detailCaptionText.textContent = caption;
    detailTakenText.classList.toggle('hidden', !asText);
    detailTitleText.classList.toggle('hidden', !title);
    detailCaptionText.classList.toggle('hidden', !caption);
    detailTakenFact.classList.toggle('hidden', asText && !taken);
    detailWords.classList.toggle('hidden', asText && !title && !caption);
}

/** The words drawn again when /api/me answers (or answers anew after a refusal): a role known after the photo was. */
export function wireDetailsAsText() {
    document.addEventListener('tagpup:me', () => {
        const path = state.activePhotoPath;
        showDetailsAsText(path ? state.folderPhotos.find(p => samePath(p.path, path)) || null : null);
    });
}
