# Billiards (Flutter)

A mobile billiards game for Android and iOS with:

- **Games:** 8-ball, 9-ball and a simplified snooker, each with a 2D physics engine (cushions, ball-ball collisions, pockets, friction).
- **Modes:** online realtime 1v1 (turn-based over Firestore), play vs computer (search-based AI using the same physics), and local pass-and-play.
- **Authentication:** Firebase Auth with email/password and guest (anonymous) sign-in.
- **Database:** Cloud Firestore for profiles (coins, wins, losses), online matches, and purchase records.
- **Monetization:** in-app purchases for coin packs (consumable) and a gold cue skin (non-consumable).

## Project layout

```
lib/
  main.dart              Firebase init + store provider
  app.dart               Auth gate (login vs home)
  engine/                Pure Dart game engine (no Flutter imports)
    vec2.dart, board.dart, ball.dart, layout.dart
    physics.dart         Fixed-step simulation, events, animation frames
    rules.dart           8-ball / 9-ball / snooker rules
    game_state.dart      Serialisable match state
    ai.dart              Computer opponent (ghost-ball aiming + simulation)
  services/
    auth_service.dart, profile_service.dart,
    match_service.dart   Online matches (transactions, versioned shots)
    store_service.dart   In-app purchases
  screens/               Auth, home, game, shop
  ui/table_view.dart     Table renderer and touch controls
test/engine_test.dart    Engine unit tests
firestore.rules          Firestore security rules
```

## Setup

You need Flutter 3.24+ (Dart 3.4+), a Firebase project, and (for purchases) a Google Play Console and/or App Store Connect account.

1. **Create platform folders.** This repo contains the Dart code only. Generate the Android/iOS scaffolding and keep our `lib/`:

   ```bash
   cd billiards_app
   flutter create --platforms=android,ios --org com.example --project-name billiards_app /tmp/billiards_scaffold
   cp -r /tmp/billiards_scaffold/android /tmp/billiards_scaffold/ios .
   flutter pub get
   ```

   Change `com.example` to your own reverse-domain package name.

2. **Connect Firebase.**

   ```bash
   dart pub global activate flutterfire_cli
   flutterfire configure
   ```

   This adds `google-services.json` (Android) and `GoogleService-Info.plist` (iOS). Set `minSdkVersion` to at least 23 in `android/app/build.gradle` if Firebase asks for it.

3. **Enable Firebase services** in the Firebase console:
   - Authentication → Sign-in method → enable **Email/Password** and **Anonymous**.
   - Firestore Database → create the database.
   - Deploy the rules: `firebase deploy --only firestore:rules` (or paste `firestore.rules` into the console).

4. **Create in-app products** (IDs must match `lib/services/store_service.dart`):

   | Product ID | Type | Grants |
   |---|---|---|
   | `billiards_coins_500` | Consumable | 500 coins |
   | `billiards_coins_2000` | Consumable | 2000 coins |
   | `billiards_skin_gold` | Non-consumable | Gold cue skin |

5. **Run:**

   ```bash
   flutter test
   flutter run
   ```

## Firestore data model

- `users/{uid}`: `displayName`, `coins`, `wins`, `losses`, `ownedSkins[]`, `equippedSkin`
- `users/{uid}/purchases/{purchaseId}`: idempotency record for purchases
- `matches/{id}`: `type`, `status` (`waiting|playing|finished|abandoned`), `players[]`, `names{}`, `state` (full game state), `version`, `lastShot` (velocity and pre-shot balls so the opponent can replay the shot), `recorded[]` (who has recorded the result)

Online shots are written in a transaction that checks `version`, so out-of-date devices can't apply a shot on top of a changed table.

## Known limitations (read before shipping)

- **Client-authoritative gameplay.** Each device simulates its own shots. A modified client could cheat. Before launch, move shot validation, result recording, and coin grants to Cloud Functions.
- **Purchases are granted on the client.** Verify receipts server-side (Play Developer API / App Store Server API) before granting coins or skins in production.
- **Snooker is simplified.** It covers reds/colours sequencing, points, fouls (shot voided, 4+ points to opponent), and the end of the frame. It does not implement the full rulebook (free ball, snookers, re-spotting the black on a tie, and so on).
- **8-ball and 9-ball** skip the "ball must hit a rail" rule and ball-in-hand restrictions beyond the basics.
- **No ads yet.** Ad integration (for example AdMob) needs an account and is a separate step.
- **English UI only.** All strings are inline in `lib/screens/`. Add Arabic (with RTL via `Directionality`/`localizationsDelegates`) as a follow-up if you want it.
- **Friends, leaderboards, and chat** are not included.
- The code was written without being compiled in this environment (no Flutter SDK available here). Run `flutter analyze` and `flutter test` first, and fix any small API drift from the pinned package versions.
