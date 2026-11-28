# Santa Cruz Modern — fewer steps, more clarity

Seven-language static app showcase at https://bsc.apps.bluegrain.org/.
Spanish is the default; English, German, French, Russian, Ukrainian and Portuguese
have direct URLs and matching privacy pages. Native fictional screenshots and a
feature tour show SMS autofill, remembered biometric access, searchable history
and recipients, separate currencies, native PDFs, QR requests and clear reviews.

The private Android source is https://github.com/bluegrain-private/bsc. APKs and checksums
are public versioned Release assets, excluded from website history. The live
edition is independent and experimental: bank authorization, current compatibility
and owner-account validation remain unresolved. No Google Play submission.

## Build and preview

Requires Python 3.11+, FFmpeg and FFprobe; HTML generation uses the Python standard
library. Optional voice generation uses `requirements-media.txt`. Approved
media is canonical in `docs/media/`; HTML generation preserves it. Preview
images use reviewed frames from the final video masters, pinned in `src/poster-
frames.json`; `python3 scripts/refresh-posters.py` reproduces them. After a
video edit, review and update its frame selection before refreshing. The
checker rejects stale frame pins, and preview URLs include the image hash so
browsers discard old thumbnails.

```sh
python3 scripts/build.py
python3 scripts/check.py
python3 -m http.server 8765 --bind 127.0.0.1 --directory docs
```

Routes are `/<language>/`, `/<language>/download/` and `/<language>/privacy/`;
`/` renders Spanish. All landing-page download actions lead to the separate
edition-choice page. The unofficial APK link follows the bank-independence,
security and liability disclosures and the illustrated Android installation guide.
Chapter anchors stay shareable and persist when changing languages. The language selector
remains available while scrolling. JPG previews appear before playback; chapter
previews load lazily. Video players and caption tracks stay in inert templates
until a visitor clicks Play, so browsing chapters requests no video data. Native
controls, playback speed, seven caption tracks, transcripts and keyboard-accessible
screenshot dialogs are available. Each video displays its file size. Without
JavaScript the JPG links open MP4s directly and all chapter content remains readable.
Playback uses the selected page language's pre-rendered narration; other language
videos are not requested. Speech generation never runs in a visitor's browser.

The site has no banking login, credential collection, analytics or backend.

## Copy and media context

- `src/ux-copy.json` and `src/UX-COPY.md`: localized hero, six concrete benefits,
  SMS spotlight, task-focused chapter intros and ordered main-video cues.
- `src/download-copy.json` and `src/DOWNLOAD-COPY.md`: seven-language edition
  choices, developer-attributed publication rationale, security/risk notices and
  six installation steps with Android download, installer and source-permission
  screenshots.
- `src/content.json` and `src/CONTENT.md`: edition/download, support, installation
  and privacy copy. Original-app feature absences are not inferred or invented.
- `src/narration-actions.json`: canonical seven-language spoken actions, with
  per-phrase context and explicit event anchors for every final video.
- `src/captions.json`, `src/scenario-captions.json`, `src/scene-captions.json` and
  `src/CAPTIONS.md`: localized scene and reading-hold cues, with scope/context.
  `src/transcripts.json` is generated from the actual timed cues.
- `src/video-scripts.json` and [VIDEO-SCRIPTS.md](VIDEO-SCRIPTS.md): scripts written
  before recording. `src/overview-cuts.json` resolves authored anchors against
  actual recorded events.
- `docs/privacy/app/`: complete APK privacy notices exported from the app's seven
  language resources. Website privacy separately describes static hosting/links.

Videos show fictional identities, synthetic documents and fake bank transports.
Android approval results and biometrics are clearly identified synthetic callbacks,
not personal-session recordings or proof of live access. Advanced walkthroughs do
not imply every feature is in the simpler downloadable demo. Translation checks
and visual review do not certify native-speaker or independent legal review.

## Capture and reproduce videos

Use the private source's `DISTRIBUTION.md` and capture preparation/recording tools.
Recording helpers exist only in disposable QA checkouts. Production banking
screens retain screenshot protection. Select emulator serials explicitly and
never target a connected personal phone.

Revision 4 starts non-authentication videos inside the feature. Quiet fixture
sign-in happens before `scene-start` and is excluded from the export/gallery.
Metadata and static checks reject login input events outside authentication/setup.
Financial feature videos use native fake-bank SMS flows; no typed offline demo
code substitutes for SMS autofill. The first SMS walkthrough shows an empty field, the actual automatic-fill
callback, a readable filled state and continuation. Later transfer/payment
variants omit the repeated wait/autofill footage and resume on the filled code
before their own explicit Verify tap; each variant retains its review,
confirmation and actual bank result. SMS-only
login can continue after approved one-message sharing; financial and combined-
question flows retain explicit Verify. Assistance is enabled except initial
pre-choice onboarding and the explicit settings off/on demonstration.

Source capture pauses are intentional: opening 5 s, navigation 3.5 s, SMS empty 3 s and filled
5.5 s, review/receipt 8 s, important consent/uncertain outcomes 10–12 s. The native
UI stays at normal speed. Presentation exports shorten idle holds and remove explicitly reviewed repeated
steps, failed setup and unavailable controls in `src/editorial-cuts.json`. Retained native actions keep their
touch markers and readable SMS/review states. Original events and reasoned
exclusions remain in the event provenance. A synthetic bank-response delay makes the automatic
login transition legible without changing production timing. The main tour leads
with complete SMS-login and financial-fill/Verify sequences, then useful native
interactions across all 13 groups; its total stays between 90 and 120 seconds.
Complex chapter videos may exceed 120 seconds for readable multi-case coverage.

```sh
python3 scripts/process-media.py --captures /absolute/private/revision4-raw
python3 scripts/build.py
python3 scripts/check.py
```

Only passing `complete.json` scenarios matching the current script revision/hash
are accepted. Later capture directories override the same chapter/scenario pair,
allowing retakes. Failed attempts and raw recordings stay outside Git. Fast fixture
rehearsals are explicitly rejected as publication media. Partial `--chapter`
encoding runs sequentially because it updates shared manifests. `--captions-only`
refreshes timed tracks/transcripts without re-encoding video. The overview builds
only after every chapter matches the current script and expected scene count.

Canonical video is H.264 MP4, 540×1200, 15 fps, YUV420p and fast-start. The public
players use seven localized versions with AAC mono narration. Every media
file stays below 100 MB; the complete deployment stays below 250 MB. Actual native
tap/swipe events retain coordinates and timestamps. An expanding contrasting ring
lasts one second; native frame calibration aligns the persistent final overlay so
markers survive window changes. No taps are invented. Spotlight SMS images are
selected from the actual empty/filled hold frames. Media URLs include content
hashes so browsers request retaken footage.

To reproduce the shorter narrated presentation from its original capture export:

```sh
python3 -m venv /tmp/bsc-pages-narration
/tmp/bsc-pages-narration/bin/pip install -r requirements-media.txt
/tmp/bsc-pages-narration/bin/python scripts/narrate-media.py
python3 scripts/build.py
python3 -m unittest discover -s scripts/tests
python3 scripts/check.py
```

The default source is the unedited media at `91f22e0`. Content-addressed speech
clips remain in ignored `media-work/narration/`; reruns reuse them and always edit
the original frames. `--chapter overview` renders one preview. For new captures,
rebuild all original media, commit the source export, and pass that commit with
`--source-ref`. Partial raw/caption regeneration over narrated exports is blocked
because it would mix timelines. Voice selection, free alternatives and editing
rules are recorded in [VIDEO-SCRIPTS.md](VIDEO-SCRIPTS.md#narrated-presentation).

`docs/media/provenance.json` records the final capture source, script and exact
QA APK digests. The release APK source commit is recorded separately when the
update changes only recording tooling. Visual review covers every chapter and
all overview excerpts, especially the complete leading SMS transitions.

## Verify in browsers

Use an isolated development environment and installed Chromium:

```sh
python3 -m venv /tmp/bsc-pages-qa
/tmp/bsc-pages-qa/bin/pip install -r requirements-dev.txt
/tmp/bsc-pages-qa/bin/python scripts/browser-check.py \
  --browser /absolute/path/to/chromium --output /tmp/bsc-pages-browser-results
```

Checks cover all seven languages at 390, 820 and 1440 px: responsive layout,
keyboard dialogs/focus, task anchors, no video/caption requests before Play,
keyboard-started playback, speed selection before playback, the user-started tour,
single-player playback, JPG/MP4 links without JavaScript, every rendered transcript
against its canonical ordered actions, privacy and versioned downloads. At 820 px,
all 98 localized players decode video and audio with the selected page language’s
native captions; each complete caption sequence matches its transcript and an
actual playing cue is checked. Use
`--url https://bsc.apps.bluegrain.org/` for anonymous public verification.
Static checks additionally verify all local assets, 14 silent videos, 98 timed
caption tracks, actual SMS events in the leading tour segments, login exclusions,
source metadata and file budgets. See [VERIFICATION.md](VERIFICATION.md).

## Publish signed releases

The private Android repository owns building, signing and upgrade verification.
Its website-publication workflow imports the exact promoted signed APK and a
sanitized public manifest into this repository. There is no Google Play upload.
The live package and retained distribution certificate stay unchanged. Every
advertised APK, including the historical demo, must pass `apksigner verify` and
actual Android manifest identity checks before any release or deployment write.
A matching file hash alone does not satisfy the signing gate.

The public handoff contains exactly four files: the live APK, `RELEASE-NOTES.md`,
`release-manifest.json` and `SHA256SUMS`. The manifest pins package, version, source,
certificate and both payload hashes. The private signing key, configuration files,
signed upgrade instrumentation and private reports remain outside this repository
and its public Release assets. The banking APK itself necessarily contains its
explicitly configured client integration; it must not contain personal credentials.

For a reviewed local handoff, first import the sanitized, manifest-pinned payload:

```sh
python3 scripts/import-release.py --directory /private/public-payload \
  --manifest-sha256 APPROVED_PUBLIC_MANIFEST_SHA256 \
  --privacy-directory /private/exported-privacy
python3 scripts/check.py
python3 -m unittest discover -s scripts/tests
```

The importer retains the demo's own version/tag/hash and preserves the genuine
historical screenshot and walkthrough provenance. Commit verified metadata,
release notes, privacy exports and generated `docs/` before publication:

```sh
python3 scripts/publish.py --apk-directory /private/public-payload --dry-run
python3 scripts/publish.py --apk-directory /private/public-payload
```

Add `--stable` for the same stable channel as the private source release. The dry
run performs signature, package, version, byte and remote-conflict checks without
writing a tag, release, asset, branch or Pages build. Publication verifies existing
assets before recovery, never overwrites conflicting bytes, and makes assets
public before pushing the new download links. A retry can reuse an identical
release from an earlier website commit without moving its immutable tag.

A website-only change retains all advertised APK releases and their tags:

```sh
python3 scripts/publish.py --website-only --apk-directory /private/apks --dry-run
python3 scripts/publish.py --website-only --apk-directory /private/apks
```

Missing historical APKs are downloaded from their pinned public release into a
temporary directory and checked against the certificate and exact metadata. No
APK is committed into website Git history. `--verify-only` resumes anonymous
site/download verification without publication or deployment writes. `--receipt`
can retain the verified app source, website commit, immutable tag and download
identities in a local JSON file outside the handoff directory.

## Custom domain

The canonical origin is `https://bsc.apps.bluegrain.org/`, with language routes
at its root. The generator writes `docs/CNAME`, canonical/alternate URLs, robots
and sitemap from this reviewed origin. GitHub Pages must use `main:/docs`, legacy
branch deployment and custom domain `bsc.apps.bluegrain.org` before publication.
The publisher checks these settings before writing new public assets.

At the DNS provider, configure a CNAME for `bsc.apps.bluegrain.org` pointing to
`bluegrain-private.github.io`, without a repository path. Enable GitHub Pages
HTTPS enforcement after its certificate becomes available. The publisher verifies
all deployed documents and signed APK downloads anonymously over HTTPS.

`src/release.json` pins the current live release and certificate.
`src/downloads.json` pins each edition's package, version, tag, filename, size and
SHA-256. Installation illustrations and walkthrough metadata retain their original
capture version and source; a new APK does not relabel historical media.
