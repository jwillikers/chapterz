---
name: musicbrainz-audiobook-aliases
description: Add the usual aliases to an audiobook volume's MusicBrainz releases (m4b and mp3s) and its single-track m4b recording, copying the alias pattern of the series' earlier volumes. Use when the user asks to add "the usual aliases" for a volume, or to check or fill in missing aliases on audiobook releases or recordings.
---

# Audiobook aliases on MusicBrainz

Goal: the new volume's releases and m4b recording carry the same aliases as the earlier volumes, with only the volume number changed.

## 1. Find the entities

All reads use the web service (`https://musicbrainz.org/ws/2/...&fmt=json`) with a generic User-Agent. It rate-limits: wait ~2 s between requests and retry responses that are empty or contain `error`. An unretried failure looks like "no aliases".

- Search: `release?query=release:"<series>"&limit=100`. The search index lags, so a new release may be missing.
- Then list every release of the volume from its release group: `release/<mbid>?inc=release-groups`, `release?release-group=<rg mbid>`.
- The m4b recording is the only track of the `Libro.fm m4b` release: `release/<mbid>?inc=recordings`. Chapter recordings of the mp3 release don't get these aliases.

## 2. Copy the series pattern

Fetch `release/<mbid>?inc=aliases` and `recording/<mbid>?inc=aliases` for the new volume and the two or three before it. Compare name, sort name, type, locale and primary flag.

Example, *Adachi and Shimamura* (title `Adachi and Shimamura, Novel 12`), on both releases and the m4b recording:

| Alias | Type | Locale | Primary |
| --- | --- | --- | --- |
| `Adachi and Shimamura, Vol. 12` | Release name / Recording name | English | no |
| `Adachi and Shimamura (Light Novel) Vol. 12` | Search hint | none | no |

- Follow the most recent consistent volumes. Older ones can have one-offs (Novel 10 also has a `Volume 10` alias) or slips such as a wrong locale. Don't copy those; mention them to the user.
- If the volumes disagree or the series has no earlier aliases, show the proposed list and ask before editing.
- Skip aliases that already exist.

## 3. Add them

Aliases can't be added through the web service; use the user's logged-in browser (Claude in Chrome). Edits are public, and for this user they were applied immediately. A request to add the aliases for a volume covers exactly the aliases from step 2 on that volume; ask before anything more, such as fixing older volumes.

For each alias open `https://musicbrainz.org/<release|recording>/<mbid>/add-alias`. The name is prefilled with the title, so overwrite it. The form is React, so set fields through the native setter:

```js
const set = (n, v) => {
  const e = document.getElementById('id-edit-alias.' + n);
  const p = e.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(p, 'value').set.call(e, v);
  e.dispatchEvent(new Event('input', {bubbles: true}));
  e.dispatchEvent(new Event('change', {bubbles: true}));
};
// Release name / Recording name
set('type_id', '1'); set('name', NAME); set('sort_name', NAME); set('locale', 'en');
// Search hint: sort name, locale and dates are disabled
set('name', NAME); set('type_id', '2');
```

Type ids are `1` = Release name / Recording name and `2` = Search hint on both forms. Leave "primary alias" unticked unless the pattern has it. Take a screenshot of the first form of each kind before clicking **Enter edit**, then batch the rest with `browser_batch`. Success lands on the Aliases tab with a "Thank you, your edit…" banner. If the user isn't logged in, ask them to log in.

## 4. Verify and report

Re-fetch the aliases through the web service and compare them with the previous volume field by field. Report what was added to which entity, and anything odd in older volumes. Close the tab you opened.
