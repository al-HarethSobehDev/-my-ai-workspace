import 'ball.dart';
import 'board.dart';
import 'game_type.dart';
import 'vec2.dart';

/// Rack layouts and free-spot search.
class Layout {
  Layout._();

  static const double spacing = Board.ballRadius * 2 + 0.5;
  static const double rowGap = spacing * 0.8660254; // sqrt(3)/2

  /// Snooker colour spots (ids 16..21).
  static const Map<int, Vec2> snookerSpots = {
    16: Vec2(250, 125), // yellow
    17: Vec2(250, 375), // green
    18: Vec2(250, 250), // brown
    19: Vec2(500, 250), // blue
    20: Vec2(750, 250), // pink
    21: Vec2(900, 250), // black
  };

  static Vec2 cueStart(GameType t) => t == GameType.snooker
      ? const Vec2(180, Board.centerY)
      : const Vec2(Board.headX, Board.centerY);

  static List<Ball> newGame(GameType t) {
    final balls = <Ball>[Ball(id: 0, pos: cueStart(t))];
    switch (t) {
      case GameType.eightBall:
        balls.addAll(_triangle(
          const [
            [1],
            [9, 2],
            [3, 8, 14],
            [10, 5, 12, 6],
            [7, 4, 15, 11, 13],
          ],
          Board.footX,
          Board.centerY,
        ));
      case GameType.nineBall:
        balls.addAll(_triangle(
          const [
            [1],
            [2, 3],
            [4, 9, 5],
            [6, 7],
            [8],
          ],
          Board.footX,
          Board.centerY,
        ));
      case GameType.snooker:
        balls.addAll(_triangle(
          const [
            [1],
            [2, 3],
            [4, 5, 6],
            [7, 8, 9, 10],
            [11, 12, 13, 14, 15],
          ],
          // Apex red sits just in front of the pink spot.
          Board.pinkX + spacing,
          Board.centerY,
        ));
        for (final e in snookerSpots.entries) {
          balls.add(Ball(id: e.key, pos: e.value));
        }
    }
    return balls;
  }

  static List<Ball> _triangle(List<List<int>> rows, double x0, double y0) {
    final out = <Ball>[];
    for (var r = 0; r < rows.length; r++) {
      final row = rows[r];
      for (var k = 0; k < row.length; k++) {
        final y = y0 + (k - (row.length - 1) / 2) * spacing;
        out.add(Ball(id: row[k], pos: Vec2(x0 + r * rowGap, y)));
      }
    }
    return out;
  }

  /// True if a ball centred at [p] would not overlap anything and is on the
  /// playing surface (not inside a pocket).
  static bool isFree(List<Ball> balls, Vec2 p, {int ignoreId = -1}) {
    const r = Board.ballRadius;
    if (p.x < r || p.x > Board.width - r || p.y < r || p.y > Board.height - r) {
      return false;
    }
    for (final pk in Board.pockets) {
      if (p.distanceTo(pk) < Board.cornerPocketRadius + 6) return false;
    }
    for (final b in balls) {
      if (!b.onTable || b.id == ignoreId) continue;
      if (b.pos.distanceTo(p) < 2 * r + 0.5) return false;
    }
    return true;
  }

  /// Closest free point to [target], searching outward in square rings.
  static Vec2 freeSpot(List<Ball> balls, Vec2 target, {int ignoreId = -1}) {
    if (isFree(balls, target, ignoreId: ignoreId)) return target;
    for (var k = 1; k < 300; k++) {
      final o = k * 2.5;
      for (var i = -k; i <= k; i++) {
        final s = i * 2.5;
        final candidates = [
          Vec2(target.x + s, target.y + o),
          Vec2(target.x + s, target.y - o),
          Vec2(target.x + o, target.y + s),
          Vec2(target.x - o, target.y + s),
        ];
        for (final c in candidates) {
          if (isFree(balls, c, ignoreId: ignoreId)) return c;
        }
      }
    }
    return target;
  }
}
