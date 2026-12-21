import 'ball.dart';
import 'board.dart';
import 'vec2.dart';

/// Events produced by one shot.
class ShotEvents {
  /// Ball ids in the order they fell into pockets.
  final List<int> pocketed = [];

  /// First object ball the cue ball touched (null if none).
  int? firstHit;
}

/// Deterministic fixed-step 2D billiards physics.
class Physics {
  Physics._();

  static const double dt = 1 / 240;
  static const int maxSteps = 240 * 30;

  /// Record one animation frame every N physics steps (240/2 = 120 fps).
  static const int recordEvery = 2;

  /// Runs the shot until every ball stops. Mutates [balls] in place.
  /// If [frames] is given, ball positions are appended for playback
  /// (null entries mean the ball is off the table).
  static ShotEvents simulate(List<Ball> balls, {List<List<Vec2?>>? frames}) {
    final ev = ShotEvents();
    if (frames != null) frames.add(_snapshot(balls));
    for (var step = 1; step <= maxSteps; step++) {
      _integrate(balls);
      _collideBalls(balls, ev);
      _cushions(balls);
      _pockets(balls, ev);
      if (frames != null && step % recordEvery == 0) {
        frames.add(_snapshot(balls));
      }
      if (!balls.any((b) => b.onTable && b.vel.length > Board.minSpeed)) break;
    }
    for (final b in balls) {
      b.vel = Vec2.zero;
    }
    if (frames != null) frames.add(_snapshot(balls));
    return ev;
  }

  static List<Vec2?> _snapshot(List<Ball> balls) =>
      [for (final b in balls) b.onTable ? b.pos : null];

  static void _integrate(List<Ball> balls) {
    for (final b in balls) {
      if (!b.onTable) continue;
      final sp = b.vel.length;
      if (sp > 0) {
        final ns = sp - Board.friction * dt;
        b.vel = ns > 0 ? b.vel * (ns / sp) : Vec2.zero;
      }
      b.pos = b.pos + b.vel * dt;
    }
  }

  static void _collideBalls(List<Ball> balls, ShotEvents ev) {
    const minDist = Board.ballRadius * 2;
    for (var i = 0; i < balls.length; i++) {
      final a = balls[i];
      if (!a.onTable) continue;
      for (var k = i + 1; k < balls.length; k++) {
        final b = balls[k];
        if (!b.onTable) continue;
        final d = a.pos - b.pos; // normal points from b to a
        final dist = d.length;
        if (dist >= minDist || dist == 0) continue;
        final n = d / dist;
        final overlap = minDist - dist;
        a.pos = a.pos + n * (overlap / 2);
        b.pos = b.pos - n * (overlap / 2);

        if (ev.firstHit == null && (a.id == 0 || b.id == 0)) {
          ev.firstHit = a.id == 0 ? b.id : a.id;
        }

        final vn = (a.vel - b.vel).dot(n);
        if (vn >= 0) continue; // already separating
        final impulse = (1 + Board.ballRestitution) * vn / 2;
        a.vel = a.vel - n * impulse;
        b.vel = b.vel + n * impulse;
      }
    }
  }

  static void _cushions(List<Ball> balls) {
    const r = Board.ballRadius;
    const e = Board.cushionRestitution;
    for (final b in balls) {
      if (!b.onTable) continue;
      var x = b.pos.x;
      var y = b.pos.y;
      var vx = b.vel.x;
      var vy = b.vel.y;
      if (x < r) {
        x = r;
        vx = vx.abs() * e;
      } else if (x > Board.width - r) {
        x = Board.width - r;
        vx = -vx.abs() * e;
      }
      if (y < r) {
        y = r;
        vy = vy.abs() * e;
      } else if (y > Board.height - r) {
        y = Board.height - r;
        vy = -vy.abs() * e;
      }
      b.pos = Vec2(x, y);
      b.vel = Vec2(vx, vy);
    }
  }

  static void _pockets(List<Ball> balls, ShotEvents ev) {
    for (final b in balls) {
      if (!b.onTable) continue;
      for (var i = 0; i < Board.pockets.length; i++) {
        if (b.pos.distanceTo(Board.pockets[i]) < Board.pocketRadius(i)) {
          b.onTable = false;
          b.vel = Vec2.zero;
          ev.pocketed.add(b.id);
          break;
        }
      }
    }
  }
}
