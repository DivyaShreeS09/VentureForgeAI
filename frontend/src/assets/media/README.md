# Media assets

Put a file here under the exact name below and the page picks it up; no code changes. Until then
the page paints its own metal light trails, so nothing is broken or missing on screen. Everything
is served from this folder: no remote addresses.

`-dark` and `-light` are the two themes. A picture may also be supplied once without the suffix
and is then used in both. Pictures: `webp` (preferred), `avif`, `png` or `jpg`. Film: `webm`
(preferred), `mp4`, or both.

Rules for the pictures still to come: no text, letters, logos, watermarks, readable figures or
recognisable people or businesses. The pictures are atmosphere; they never stand in for a map, a chart, a design or a
real venture.

## The hero films

Two finished films supplied by the owner, shown by `HeroMedia` on the right of the landing hero:
Obsidian Gold in the dark theme, Celestial Platinum in the light one. All are 1920x1080, 24 fps,
15 s, silent.

| File | Codec | Size | Average bitrate |
|---|---|---:|---:|
| `hero-dark.webm` | VP9 | 7.9 MB | 4.2 Mbit/s |
| `hero-light.webm` | VP9 | 7.6 MB | 4.1 Mbit/s |
| `hero-dark.mp4` | H.264 High, fallback | 9.2 MB | 4.9 Mbit/s |
| `hero-light.mp4` | H.264 High, fallback | 9.2 MB | 4.9 Mbit/s |
| `hero-poster-dark.webp` / `hero-poster-light.webp` | WebP | 192 KB / 105 KB | |

- The sources (H.264, 21.8 MB and 14.2 MB, with sound) stay with the owner and are not in the
  repository.
- Made with FFmpeg. The last frame is held for one second and dissolves into the first second of the
  film, so the loop has no cut and the ending is complete. The colour matrix was converted from
  BT.601 to BT.709, which browsers expect. Nothing else was changed.
- The poster is the first frame of the finished file, which is also the closing one. It stands in
  while the film loads, when motion is reduced and when no film can play. Replace the poster together
  with its film.
- Only the current theme's film is requested. It rests off screen and in a hidden tab; a theme
  change carries on from the same moment. Pressing the film, or the keyboard on it, pauses all motion.
- The page fades the edges and rounds the corners (`.melt` in `landing.css`). The dark film's closing
  words begin 3% from the top, so a new film needs `--film-top` checked.

## Supplied by the owner, still open

Nothing here blocks the page: until a file arrives the sign-in page shows the emblem and the covers
show light trails.

| ID | File | Page and component | Purpose | Ratio, size | Transparent | Largest file |
|---|---|---|---|---|---|---|
| S1 | `sign-in-dark.webp` | Sign in, `SignInPage` | Left half of the page, text at the bottom | 4:5, 1280x1600 | No | 300 KB |
| S2 | `sign-in-light.webp` | Sign in, `SignInPage` | As S1, light theme | 4:5, 1280x1600 | No | 300 KB |
| C1 to C4 | `cover-1-dark.webp` ... `cover-4-dark.webp` | Home, My ventures, Blueprint, `VentureCover` | Abstract cover; a venture always gets the same one | 5:2, 1500x600 | No | 150 KB each |
| C5 to C8 | `cover-1-light.webp` ... `cover-4-light.webp` | As above | Light theme | 5:2, 1500x600 | No | 150 KB each |

## Made from the application

`preview-*-dark.webp` and `preview-*-light.webp` (1536x960) are screenshots of this application
with four fictional ventures, shown on the landing page by `Preview`: the part that matters first,
the whole screen when pressed. Canopy Garden Café (`location`, `space`, `procurement`), TerraTier
Indoor Garden (`product`), CareQueue Clinic Scheduling (`finance`, `software`), Huskform Compostable
Packaging (`launch`) and an empty `discovery`. The café has one design, one list of things to buy
and one finance plan, and they agree. Take them again when those screens change; do not replace
them with generated pictures.
