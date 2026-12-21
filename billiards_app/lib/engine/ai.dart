import 'ball.dart';
import 'board.dart';
import 'game_state.dart';
import 'game_type.dart';
import 'rules.dart';
import 'vec2.dart';

/// Computer opponent. It only aims at balls that are legal to hit this turn,
/// tries ghost-ball aims toward the three nearest pockets (plus a direct aim)
/// with a couple of powers, simulates each option with the real physics and
/// keeps the best outcome. Pure function, so it can run in an isolate.
class Ai {
  Ai._();

  static const List<double> _powers = [0.45, 0.8];
  static const int _pocketsPerTarget = 3;

  /// Returns the cue-ball velocity for the current player's shot.
  static Vec2 chooseShot(GameState s) {
    final me = s.turn;
    final cue = s.cue.pos;

    final aims = <Vec2>[];
    for (final t in _legalTargets(s)) {
      final direct = t.pos - cue;
      if (direct.length > 0) aims.add(direct.normalized);

      final pockets = [...Board.pockets]
        ..sort((a, b) => a.distanceTo(t.pos).compareTo(b.distanceTo(t.pos)));
      for (final p in pockets.take(_pocketsPerTarget)) {
        final toPocket = p - t.pos;
        if (toPocket.length == 0) continue;
        // Ghost ball: the point the cue must touch to send the target at p.
        final ghost = t.pos - toPocket.normalized * (2 * Board.ballRadius);
        final aim = ghost - cue;
        if (aim.length > 0) aims.add(aim.normalized);
      }
    }

    Vec2? best;
    var bestScore = double.negativeInfinity;
    for (final dir in aims) {
      for (final power in _powers) {
        final v = dir * (power * Board.maxSpeed);
        final result = Rules.takeShot(s, v);
        final score = _score(s, result.state, me);
        if (score > bestScore) {
          bestScore = score;
          best = v;
        }
      }
    }
    return best ?? Vec2.zero;
  }

  /// Object balls the current player is allowed to hit first.
  static List<Ball> _legalTargets(GameState s) {
    final me = s.turn;
    final objs = s.objectsOnTable;
    switch (s.type) {
      case GameType.eightBall:
        final group = s.groups[me];
        if (group == null) return objs.where((b) => b.id != 8).toList();
        final own = objs.where((b) => groupOf8(b.id) == group).toList();
        return own.isNotEmpty ? own : objs.where((b) => b.id == 8).toList();
      case GameType.nineBall:
        if (objs.isEmpty) return const [];
        return [objs.reduce((a, b) => a.id < b.id ? a : b)];
      case GameType.snooker:
        final reds = objs.where((b) => isRed(b.id)).toList();
        final colors = objs.where((b) => isSnookerColor(b.id)).toList()
          ..sort((a, b) => a.id.compareTo(b.id));
        final primary = s.redPhase ? reds : colors;
        if (reds.isEmpty) return colors.isEmpty ? const [] : [colors.first];
        return primary.isNotEmpty ? primary : objs;
    }
  }

  static double _score(GameState before, GameState after, int me) {
    if (after.over) {
      if (after.winner == me) return 1e9;
      if (after.winner == null) return 0;
      return -1e9;
    }
    final foul = after.ballInHand && after.turn != me;
    var sc = 0.0;
    if (foul) sc -= 500;
    final myGain = after.scores[me] - before.scores[me];
    final oppGain = after.scores[1 - me] - before.scores[1 - me];
    sc += myGain * 100 - oppGain * 100;
    if (after.turn == me && !foul) sc += 300;
    final potted = before.objectsOnTable.length - after.objectsOnTable.length;
    sc += potted * 40;
    return sc;
  }
}
