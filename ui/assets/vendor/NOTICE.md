# Vendored libraries

Bundled into the app (not loaded from a CDN) so the deployed app has no third-party runtime dependency.

| File | Library | Version | Licence |
|---|---|---|---|
| gsap.min.js, ScrollTrigger.min.js, SplitText.min.js | GSAP (GreenSock) | 3.15.1 | Standard "no charge" licence, https://gsap.com/standard-license |
| lenis.min.js | Lenis (darkroom.engineering) | 1.3.30 | MIT, see LENIS-LICENSE.txt |

`../atlas.json` is derived from Natural Earth via the `world-atlas` npm package (public domain),
projected with Lambert azimuthal equal-area centred on 6°E 50°N.
To update a library: `npm pack <name>@<version>`, then copy the file from its `dist/` folder here.
