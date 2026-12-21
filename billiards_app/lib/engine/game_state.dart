import 'ball.dart';
import 'game_type.dart';
import 'layout.dart';

/// Full match state for a single frame/rack. Serialisable to Firestore.
class GameState {
  final GameType type;
  List<Ball> balls;

  /// Index (0 or 1) of the player to shoot.
  int turn;

  /// Pool: balls potted. Snooker: points.
  List<int> scores;

  /// 8-ball only: 'solid' / 'stripe' per player, null while table is open.
  List<String?> groups;

  /// True when the current player may place the cue ball anywhere.
  bool ballInHand;
  bool over;

  /// Winning player index, null if no winner (draw or not finished).
  int? winner;

  /// Snooker: true when the next legal pot must be a red.
  bool redPhase;
  String message;
  int shotCount;

  GameState({
    required this.type,
    required this.balls,
    this.turn = 0,
    List<int>? scores,
    List<String?>? groups,
    this.ballInHand = false,
    this.over = false,
    this.winner,
    this.redPhase = true,
    this.message = '',
    this.shotCount = 0,
  })  : scores = scores ?? [0, 0],
        groups = groups ?? [null, null];

  factory GameState.newGame(GameType type) => GameState(
        type: type,
        balls: Layout.newGame(type),
        ballInHand: true,
        message: 'Break shot: drag back from the cue ball to aim.',
      );

  GameState copy() => GameState(
        type: type,
        balls: balls.map((b) => b.copy()).toList(),
        turn: turn,
        scores: List<int>.of(scores),
        groups: List<String?>.of(groups),
        ballInHand: ballInHand,
        over: over,
        winner: winner,
        redPhase: redPhase,
        message: message,
        shotCount: shotCount,
      );

  Ball get cue => balls.firstWhere((b) => b.id == 0);

  /// Object balls (not the cue) still on the table.
  List<Ball> get objectsOnTable =>
      balls.where((b) => b.id != 0 && b.onTable).toList();

  Map<String, dynamic> toMap() => {
        'type': type.id,
        'balls': balls.map((b) => b.toMap()).toList(),
        'turn': turn,
        'scores': scores,
        'groups': groups,
        'ballInHand': ballInHand,
        'over': over,
        'winner': winner,
        'redPhase': redPhase,
        'message': message,
        'shotCount': shotCount,
      };

  factory GameState.fromMap(Map<String, dynamic> m) => GameState(
        type: gameTypeFromId(m['type'] as String),
        balls: (m['balls'] as List)
            .map((e) => Ball.fromMap(Map<String, dynamic>.from(e as Map)))
            .toList(),
        turn: (m['turn'] as num).toInt(),
        scores: (m['scores'] as List).map((e) => (e as num).toInt()).toList(),
        groups: (m['groups'] as List).map((e) => e as String?).toList(),
        ballInHand: m['ballInHand'] as bool,
        over: m['over'] as bool,
        winner: (m['winner'] as num?)?.toInt(),
        redPhase: m['redPhase'] as bool,
        message: (m['message'] as String?) ?? '',
        shotCount: (m['shotCount'] as num?)?.toInt() ?? 0,
      );
}
