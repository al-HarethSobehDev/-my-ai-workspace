import 'dart:math' as math;

import 'board.dart';
import 'game_state.dart';
import 'game_type.dart';
import 'layout.dart';
import 'physics.dart';
import 'vec2.dart';

class ShotResult {
  /// State after the shot (rules applied, turn advanced if needed).
  final GameState state;
  final bool foul;

  /// Animation frames (empty unless requested with record: true).
  final List<List<Vec2?>> frames;

  const ShotResult({
    required this.state,
    required this.foul,
    required this.frames,
  });
}

class _Verdict {
  final bool foul;
  final bool keepTurn;
  final String reason;

  const _Verdict(this.foul, this.keepTurn, this.reason);
}

bool isRed(int id) => id >= 1 && id <= 15;
bool isSnookerColor(int id) => id >= 16 && id <= 21;
int snookerValue(int id) => isRed(id) ? 1 : const [2, 3, 4, 5, 6, 7][id - 16];

/// 8-ball group of a ball: solids 1-7, stripes 9-15, otherwise null.
String? groupOf8(int id) {
  if (id >= 1 && id <= 7) return 'solid';
  if (id >= 9 && id <= 15) return 'stripe';
  return null;
}

/// Applies one shot to a copy of [prev] and returns the new state.
/// Simplifications: no rail requirement for 8/9-ball; snooker fouls void the
/// whole shot's pots (all potted object balls are respotted) and award 4+
/// points to the opponent.
class Rules {
  Rules._();

  static ShotResult takeShot(GameState prev, Vec2 velocity,
      {bool record = false}) {
    final s = prev.copy();
    final me = s.turn;
    final opp = 1 - me;

    final onTableBefore = [for (final b in s.balls) if (b.onTable) b.id];
    final lowestBefore = onTableBefore
        .where((id) => id >= 1 && id <= 9)
        .fold<int?>(null, (m, id) => m == null || id < m ? id : m);

    final cue = s.cue;
    cue.vel = velocity;
    final frames = record ? <List<Vec2?>>[] : null;
    final ev = Physics.simulate(s.balls, frames: frames);

    final cuePotted = ev.pocketed.contains(0);
    if (cuePotted) {
      cue.onTable = true;
      cue.vel = Vec2.zero;
      cue.pos = Layout.freeSpot(s.balls, Layout.cueStart(s.type), ignoreId: 0);
    }

    s.ballInHand = false;
    s.shotCount += 1;

    final pocketed = ev.pocketed;
    final hit = ev.firstHit;

    final verdict = switch (s.type) {
      GameType.eightBall =>
        _eight(s, me, hit, pocketed, cuePotted, onTableBefore),
      GameType.nineBall => _nine(s, me, hit, pocketed, cuePotted, lowestBefore),
      GameType.snooker =>
        _snooker(s, me, hit, pocketed, cuePotted, onTableBefore),
    };

    if (!s.over) {
      if (verdict.foul) {
        s.turn = opp;
        s.ballInHand = true;
      } else if (!verdict.keepTurn) {
        s.turn = opp;
      }
    }
    s.message = verdict.reason;

    return ShotResult(
      state: s,
      foul: verdict.foul,
      frames: frames ?? <List<Vec2?>>[],
    );
  }

  // ---------------------------------------------------------------- 8-ball

  static _Verdict _eight(GameState s, int me, int? hit, List<int> pocketed,
      bool cuePotted, List<int> before) {
    final opp = 1 - me;
    final group = s.groups[me];

    final ownBefore =
        group == null ? 0 : before.where((id) => groupOf8(id) == group).length;
    final ownAfter = group == null
        ? 0
        : s.balls.where((b) => b.onTable && groupOf8(b.id) == group).length;

    final bool hitIllegal;
    if (hit == null) {
      hitIllegal = true;
    } else if (group == null) {
      hitIllegal = hit == 8;
    } else if (hit == 8) {
      hitIllegal = ownBefore > 0;
    } else {
      hitIllegal = groupOf8(hit) != group;
    }
    final foul = cuePotted || hitIllegal;

    if (pocketed.contains(8)) {
      s.over = true;
      final won = !foul && group != null && ownAfter == 0;
      s.winner = won ? me : opp;
      return _Verdict(
        foul,
        false,
        won
            ? 'Player wins by pocketing the 8-ball!'
            : 'Illegal 8-ball pot. Opponent wins.',
      );
    }

    // Open table: the first legal object ball potted sets the groups.
    if (!foul && group == null) {
      for (final id in pocketed) {
        final g = groupOf8(id);
        if (g != null) {
          s.groups[me] = g;
          s.groups[opp] = g == 'solid' ? 'stripe' : 'solid';
          break;
        }
      }
    }

    if (foul) {
      return _Verdict(
        true,
        false,
        cuePotted
            ? 'Foul: cue ball pocketed.'
            : hit == null
                ? 'Foul: no ball hit.'
                : 'Foul: wrong ball hit first.',
      );
    }

    final mine = s.groups[me];
    final potted = mine == null
        ? 0
        : pocketed.where((id) => groupOf8(id) == mine).length;
    s.scores[me] += potted;
    return _Verdict(
      false,
      potted > 0,
      potted > 0 ? 'Good pot, keep shooting.' : 'Turn passes.',
    );
  }

  // ---------------------------------------------------------------- 9-ball

  static _Verdict _nine(GameState s, int me, int? hit, List<int> pocketed,
      bool cuePotted, int? lowest) {
    final hitIllegal = hit == null || hit != lowest;
    final foul = cuePotted || hitIllegal;

    if (pocketed.contains(9)) {
      if (!foul) {
        s.over = true;
        s.winner = me;
        return const _Verdict(false, false, 'Player wins by pocketing the 9-ball!');
      }
      // 9-ball pocketed on a foul is spotted back.
      _respot(s, 9, const Vec2(Board.footX, Board.centerY));
    }

    if (foul) {
      return _Verdict(
        true,
        false,
        cuePotted
            ? 'Foul: cue ball pocketed.'
            : hit == null
                ? 'Foul: no ball hit.'
                : 'Foul: must hit the lowest-numbered ball first.',
      );
    }

    final potted = pocketed.where((id) => id != 0).length;
    s.scores[me] += potted;
    return _Verdict(
      false,
      potted > 0,
      potted > 0 ? 'Good pot, keep shooting.' : 'Turn passes.',
    );
  }

  // --------------------------------------------------------------- snooker

  static _Verdict _snooker(GameState s, int me, int? hit, List<int> pocketed,
      bool cuePotted, List<int> before) {
    final opp = 1 - me;
    final redsBefore = before.where(isRed).length;
    final colorsLeft = before.where(isSnookerColor).toList()..sort();

    final bool hitIllegal;
    if (hit == null) {
      hitIllegal = true;
    } else if (redsBefore > 0) {
      hitIllegal = s.redPhase ? !isRed(hit) : !isSnookerColor(hit);
    } else {
      hitIllegal = colorsLeft.isEmpty || hit != colorsLeft.first;
    }

    var redsLeft = redsBefore;
    var redPhase = s.redPhase;
    var pts = 0;
    var potFoul = false;
    final respotIds = <int>[];

    for (final id in pocketed) {
      if (id == 0) continue;
      if (isRed(id)) {
        if (redPhase && redsLeft > 0) {
          pts += 1;
          redsLeft -= 1;
          redPhase = false;
        } else {
          potFoul = true;
        }
      } else if (isSnookerColor(id)) {
        if (redsLeft > 0) {
          if (!redPhase) {
            pts += snookerValue(id);
            redPhase = true;
            respotIds.add(id);
          } else {
            potFoul = true;
          }
        } else if (colorsLeft.isNotEmpty && colorsLeft.first == id) {
          pts += snookerValue(id);
          colorsLeft.removeAt(0);
        } else {
          potFoul = true;
        }
      }
    }

    final foul = cuePotted || hitIllegal || potFoul;
    if (foul) {
      // Void the shot: respot everything potted.
      for (final id in pocketed) {
        if (id == 0) continue;
        _respot(
          s,
          id,
          isRed(id)
              ? const Vec2(Board.footX, Board.centerY)
              : Layout.snookerSpots[id]!,
        );
      }
      var penalty = 4;
      if (hit != null && hitIllegal) {
        penalty = math.max(penalty, snookerValue(hit));
      }
      s.scores[opp] += penalty;
      final why = cuePotted
          ? 'cue ball pocketed'
          : hit == null
              ? 'no ball hit'
              : hitIllegal
                  ? 'wrong ball first'
                  : 'illegal pot';
      return _Verdict(true, false, 'Foul: $why. Opponent gets $penalty points.');
    }

    for (final id in respotIds) {
      _respot(s, id, Layout.snookerSpots[id]!);
    }
    s.redPhase = redPhase;
    s.scores[me] += pts;

    final reds = s.balls.where((b) => b.onTable && isRed(b.id)).length;
    final colors =
        s.balls.where((b) => b.onTable && isSnookerColor(b.id)).length;
    if (reds == 0 && colors == 0) {
      s.over = true;
      if (s.scores[me] > s.scores[opp]) {
        s.winner = me;
      } else if (s.scores[opp] > s.scores[me]) {
        s.winner = opp;
      } else {
        s.winner = null;
      }
      return const _Verdict(false, false, 'Frame over.');
    }

    return _Verdict(
      false,
      pts > 0,
      pts > 0 ? 'Potted for $pts point(s).' : 'No pot. Turn passes.',
    );
  }

  static void _respot(GameState s, int id, Vec2 target) {
    final b = s.balls.firstWhere((x) => x.id == id);
    b.onTable = true;
    b.vel = Vec2.zero;
    b.pos = Layout.freeSpot(s.balls, target, ignoreId: id);
  }
}
