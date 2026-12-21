import 'package:cloud_firestore/cloud_firestore.dart';

import '../engine/ball.dart';
import '../engine/game_state.dart';
import '../engine/game_type.dart';
import '../engine/vec2.dart';

/// The last shot played in an online match, so the opponent can replay it.
class LastShot {
  final String by;
  final Vec2 velocity;
  final List<Ball> before;
  final int version;

  const LastShot({
    required this.by,
    required this.velocity,
    required this.before,
    required this.version,
  });

  factory LastShot.fromMap(Map<String, dynamic> m) => LastShot(
        by: m['by'] as String,
        velocity: Vec2((m['vx'] as num).toDouble(), (m['vy'] as num).toDouble()),
        before: (m['before'] as List)
            .map((e) => Ball.fromMap(Map<String, dynamic>.from(e as Map)))
            .toList(),
        version: (m['version'] as num).toInt(),
      );
}

/// A snapshot of matches/{id}.
class OnlineMatch {
  final String id;
  final String status; // waiting | playing | finished | abandoned
  final GameType type;
  final List<String> players;
  final Map<String, String> names;
  final GameState state;
  final int version;
  final LastShot? lastShot;

  const OnlineMatch({
    required this.id,
    required this.status,
    required this.type,
    required this.players,
    required this.names,
    required this.state,
    required this.version,
    required this.lastShot,
  });

  factory OnlineMatch.fromDoc(String id, Map<String, dynamic> d) {
    final ls = d['lastShot'];
    return OnlineMatch(
      id: id,
      status: d['status'] as String,
      type: gameTypeFromId(d['type'] as String),
      players: List<String>.from(d['players'] as List),
      names: Map<String, String>.from(d['names'] as Map),
      state: GameState.fromMap(Map<String, dynamic>.from(d['state'] as Map)),
      version: (d['version'] as num).toInt(),
      lastShot: ls is Map ? LastShot.fromMap(Map<String, dynamic>.from(ls)) : null,
    );
  }
}

/// Realtime online matches in Firestore (collection: matches).
///
/// Turn-based: each shot is written in a transaction that checks the version,
/// so two devices can never both apply a shot to the same position.
class MatchService {
  MatchService._();

  static final FirebaseFirestore _db = FirebaseFirestore.instance;

  static CollectionReference<Map<String, dynamic>> get _matches =>
      _db.collection('matches');

  /// Joins an open room of the same game type, or creates a new one.
  static Future<String> findOrCreate(
      GameType type, String uid, String name) async {
    final open = await _matches
        .where('status', isEqualTo: 'waiting')
        .where('type', isEqualTo: type.id)
        .limit(10)
        .get();

    for (final d in open.docs) {
      final players = List<String>.from(d.data()['players'] as List);
      if (players.contains(uid)) continue;
      final joined = await _tryJoin(d.reference, uid, name);
      if (joined) return d.id;
    }

    final ref = await _matches.add({
      'type': type.id,
      'status': 'waiting',
      'players': [uid],
      'names': {uid: name},
      'state': GameState.newGame(type).toMap(),
      'version': 0,
      'lastShot': null,
      'recorded': <String>[],
      'createdAt': FieldValue.serverTimestamp(),
      'updatedAt': FieldValue.serverTimestamp(),
    });
    return ref.id;
  }

  static Future<bool> _tryJoin(
      DocumentReference<Map<String, dynamic>> ref, String uid, String name) {
    return _db.runTransaction<bool>((tx) async {
      final snap = await tx.get(ref);
      final data = snap.data();
      if (data == null || data['status'] != 'waiting') return false;
      final players = List<String>.from(data['players'] as List);
      if (players.length >= 2 || players.contains(uid)) return false;
      players.add(uid);
      final names = Map<String, dynamic>.from(data['names'] as Map);
      names[uid] = name;
      tx.update(ref, {
        'players': players,
        'names': names,
        'status': 'playing',
        'updatedAt': FieldValue.serverTimestamp(),
      });
      return true;
    });
  }

  static Stream<OnlineMatch?> watch(String id) =>
      _matches.doc(id).snapshots().map(
            (s) => s.exists ? OnlineMatch.fromDoc(s.id, s.data()!) : null,
          );

  /// Writes the result of a shot. [before] is the placed position the shot
  /// was simulated from; [after] is the resulting state.
  static Future<void> submitShot({
    required String matchId,
    required String uid,
    required int expectedVersion,
    required GameState before,
    required GameState after,
    required Vec2 velocity,
  }) {
    final ref = _matches.doc(matchId);
    return _db.runTransaction((tx) async {
      final snap = await tx.get(ref);
      final data = snap.data();
      if (data == null) throw StateError('Match no longer exists.');
      final version = (data['version'] as num).toInt();
      if (version != expectedVersion) {
        throw StateError('Out of sync: the table changed. Please retry.');
      }
      if (data['status'] != 'playing') {
        throw StateError('This match is not active.');
      }
      final players = List<String>.from(data['players'] as List);
      final winnerUid = after.winner == null ? null : players[after.winner!];

      tx.update(ref, {
        'state': after.toMap(),
        'version': version + 1,
        'lastShot': {
          'by': uid,
          'vx': velocity.x,
          'vy': velocity.y,
          'before': before.balls.map((b) => b.toMap()).toList(),
          'version': version + 1,
        },
        'status': after.over ? 'finished' : 'playing',
        'winnerUid': winnerUid,
        'updatedAt': FieldValue.serverTimestamp(),
      });
    });
  }

  /// Each player records their own result once (guarded by the match's
  /// `recorded` list, updated in the same transaction).
  static Future<void> recordFinish({
    required String matchId,
    required String uid,
    required bool won,
  }) {
    final ref = _matches.doc(matchId);
    final userRef = _db.collection('users').doc(uid);
    final field = won ? 'wins' : 'losses';
    return _db.runTransaction((tx) async {
      final snap = await tx.get(ref);
      final recorded =
          List<String>.from((snap.data()?['recorded'] as List?) ?? const []);
      if (recorded.contains(uid)) return;
      recorded.add(uid);
      tx.update(ref, {'recorded': recorded});
      tx.update(userRef, {
        field: FieldValue.increment(1),
        'coins': FieldValue.increment(won ? 50 : 10),
      });
    });
  }

  static Future<void> leave(String matchId) => _matches.doc(matchId).update({
        'status': 'abandoned',
        'updatedAt': FieldValue.serverTimestamp(),
      });
}
