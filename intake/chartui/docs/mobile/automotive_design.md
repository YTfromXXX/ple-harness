# Android Automotive OS and CarPlay: design memo (draft, 2026-12-27)

Status: requirements below come from a web search of the platforms' own pages on 2026-12-27 and are **not** a compliance review. Platform pages change and some of them disagree with each other (noted below); re-read the current page before any design is frozen. Nothing in this memo is built.

## 1. What the platforms allow (as found)
**Android Automotive OS (Google)**
- Apps are sorted by Google's car-app quality tiers (Car ready / Car optimized / Car differentiated). Criteria that matter here: while driving, video, games and browsers must hide their UI and stop audio (DD-2); an app's own activities may not provide functionality while driving except setup, settings and sign-in while parked (PE-1).
- Games, video, browsers and similar are **parked apps**: they must react to UX restrictions in code and pause when restrictions become active, reading `CarUxRestrictionsManager` / `isRequiresDistractionOptimization` rather than guessing from speed or gear.
- Driving-time UI is built from Car App Library templates (navigation, POI, IoT, weather, etc.). Only that library's `CarAppActivity` may be marked distraction-optimized; marking another activity is grounds for Play Store rejection.
**CarPlay (Apple)**
- An entitlement per app category is required and is requested from Apple; template use is limited by the category (an unsupported template raises an exception). Categories in the October 2026 guide include audio, communication, driving task, EV charging, parking, public safety, navigation, quick food ordering. The guide editions disagree on combining categories (October: not combinable except EV charging + fueling; June: audio and video combinable): follow the newest.
- Template depth is limited (5 for audio, communication, charging, parking, public safety, navigation; 2 or 3 for driving task and quick food ordering, depending on iOS version).

## 2. What that means for this project (my reading; to be confirmed)
1. A channel-zapping game, a Q&A about papers, or a 3D scene is a **parked** experience. On Android Automotive it fits as a parked app. On CarPlay I found **no category** it clearly belongs to (games and browsing are not among the listed categories), so a CarPlay version of the game itself is unlikely to be approvable; do not plan on it before asking Apple.
2. What can sensibly appear while driving is little: a read-only, template-based status (for example the door states of the 19 channels as a list, or luna-6's last short answer read aloud where the platform allows). Whether that qualifies for a CarPlay category at all is unknown; the Android side would need Car App Library templates.
3. No free-form text entry, no scrolling walls of text, no 3D scene while the vehicle moves. Door states map well to a short glanceable list (4 states, icon + word).
4. Anything that comes from a provider model stays out of the driving UI.

## 3. Architecture (one core, two shells)
- **Core** (shared, offline): luna-6 answers, hash-chained memory, Ed25519 verify, channel/door rules. Go library via gomobile for Android; Swift package for iOS. Both must reproduce `docs/mobile/conformance_vectors.json` byte for byte (tests required before any UI work).
- **Shell A, Android Automotive**: parked app (Activity: 2D channel dock, then 3D if the head unit's GPU allows) + a minimal Car App Library screen for the door-state list.
- **Shell B, iOS / CarPlay**: the phone app first (SwiftUI + Apollo iOS against `schema/apollo_book_rack.graphql`); the CarPlay scene only after Apple confirms a category.
- **Data**: offline core by default; an optional server the owner runs (authenticated) for the GraphQL endpoint. No provider key on any device. Mock values are labelled DEMO.
- **Capability ladder**: 3D -> 2D dock -> text list; same channels and door states at each level.

## 4. Content note
The artwork shared in this session (characters in revealing outfits) is not in the repository. Head-unit stores and CarPlay have their own content and review rules; use artwork you own or have licensed, keep it out of any screen that can appear while driving, and read each store's content policy before submission.

## 5. Next steps
1. Go and Swift ports of the core, each with the conformance vectors as a test (no UI needed).
2. Ask Apple (the CarPlay entitlement request page) whether any category fits a status/read-aloud feature; do not build the CarPlay scene before the answer.
3. Android: parked-app prototype that pauses on `isRequiresDistractionOptimization`, tested in the Android Automotive emulator.
4. Decide with the owner which head units (brands) matter: they ship different Android Automotive builds.

## Sources
- [Car app quality (Android Developers)](https://developer.android.com/docs/quality-guidelines/car-app-quality)
- [Android Automotive OS overview](https://developer.android.com/training/cars/platforms/automotive-os)
- [Parked apps for Android Automotive OS](https://developer.android.com/training/cars/parked/automotive-os)
- [Android for Cars App Library](https://developer.android.com/training/cars/apps/library)
- [CarPlay Developer Guide (Apple)](https://developer.apple.com/download/files/CarPlay-Developer-Guide.pdf)
- [CarPlay entitlements and categories (Apple)](https://developer.apple.com/carplay/)
