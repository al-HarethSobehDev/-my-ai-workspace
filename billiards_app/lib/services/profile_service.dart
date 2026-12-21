import 'package:cloud_firestore/cloud_firestore.dart';

/// Public profile stored at users/{uid}.
class UserProfile {
  final String uid;
  final String name;
  final int coins;
  final int wins;
  final int losses;
  final List<String> ownedSkins;
  final String equippedSkin;

  const UserProfile({
    required this.uid,
    required this.name,
    required this.coins,
    required this.wins,
    required this.losses,
    required this.ownedSkins,
    required this.equippedSkin,
  });

  factory UserProfile.fromMap(String uid, Map<String, dynamic> m) =>
      UserProfile(
        uid: uid,
        name: (m['displayName'] as String?) ?? 'Player',
        coins: ((m['coins'] as num?) ?? 0).toInt(),
        wins: ((m['wins'] as num?) ?? 0).toInt(),
        losses: ((m['losses'] as num?) ?? 0).toInt(),
        ownedSkins: List<String>.from((m['ownedSkins'] as List?) ?? const []),
        equippedSkin: (m['equippedSkin'] as String?) ?? 'default',
      );
}

class ProfileService {
  ProfileService._();

  static const int startingCoins = 500;

  static DocumentReference<Map<String, dynamic>> _doc(String uid) =>
      FirebaseFirestore.instance.collection('users').doc(uid);

  static Stream<UserProfile?> watch(String uid) => _doc(uid).snapshots().map(
        (s) => s.exists ? UserProfile.fromMap(uid, s.data()!) : null,
      );

  /// Creates the profile document on first sign-in.
  static Future<void> ensure(String uid, String name) async {
    final ref = _doc(uid);
    final snap = await ref.get();
    if (snap.exists) return;
    await ref.set({
      'displayName': name,
      'coins': startingCoins,
      'wins': 0,
      'losses': 0,
      'ownedSkins': <String>[],
      'equippedSkin': 'default',
      'createdAt': FieldValue.serverTimestamp(),
    });
  }

  static Future<void> recordResult(
    String uid, {
    required bool won,
    required int coins,
  }) {
    final field = won ? 'wins' : 'losses';
    return _doc(uid).update({
      field: FieldValue.increment(1),
      'coins': FieldValue.increment(coins),
    });
  }

  static Future<void> equipSkin(String uid, String skinId) =>
      _doc(uid).update({'equippedSkin': skinId});
}
