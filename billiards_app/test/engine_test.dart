import 'package:billiards_app/engine/ai.dart';
import 'package:billiards_app/engine/ball.dart';
import 'package:billiards_app/engine/board.dart';
import 'package:billiards_app/engine/game_state.dart';
import 'package:billiards_app/engine/game_type.dart';
import 'package:billiards_app/engine/layout.dart';
import 'package:billiards_app/engine/physics.dart';
import 'package:billiards_app/engine/rules.dart';
import 'package:billiards_app/engine/vec2.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('racks', () {
    test('8-ball has cue + 15 balls', () {
      expect(Layout.newGame(GameType.eightBall).length, 16);
    });

    test('9-ball has cue + 9 balls', () {
      expect(Layout.newGame(GameType.nineBall).length, 10);
    });

    test('snooker has cue + 15 reds + 6 colours', () {
      expect(Layout.newGame(GameType.snooker).length, 22);
    });
  });

  group('physics', () {
    test('ball driven straight into a side pocket is potted', () {
      // Object ball 1 sits in front of the side pocket at (500, 0).
      // Cue ball starts below it and is shot straight up the line.
      final balls = [
        Ball(id: 0, pos: const Vec2(500, 150), vel: const Vec2(0, -600)),
        Ball(id: 1, pos: const Vec2(500, 60)),
      ];
      final ev = Physics.simulate(balls);
      expect(ev.firstHit, 1);
      expect(ev.pocketed, contains(1));
    });

    test('balls never leave the playing area', () {
      final balls = [
        Ball(id: 0, pos: const Vec2(500, 250), vel: const Vec2(1300, 900)),
      ];
      Physics.simulate(balls);
      final p = balls.first.pos;
      expect(p.x, inInclusiveRange(0, Board.width));
      expect(p.y, inInclusiveRange(0, Board.height));
    });
  });

  group('rules', () {
    test('a shot that hits nothing is a foul and passes the turn', () {
      final start = GameState.newGame(GameType.eightBall);
      final r = Rules.takeShot(start, Vec2.zero);
      expect(r.foul, isTrue);
      expect(r.state.turn, 1);
      expect(r.state.ballInHand, isTrue);
    });

    test('9-ball: pocketing the 9 on a legal shot wins the game', () {
      // Only the 9-ball and the cue remain; cue sends 9 straight into the
      // side pocket.
      final balls = [
        Ball(id: 0, pos: const Vec2(500, 150)),
        Ball(id: 9, pos: const Vec2(500, 60)),
      ];
      final s = GameState(type: GameType.nineBall, balls: balls);
      final r = Rules.takeShot(s, const Vec2(0, -600));
      // Lowest ball on the table is 9, so the first hit is legal.
      expect(r.foul, isFalse);
      expect(r.state.over, isTrue);
      expect(r.state.winner, 0);
    });
  });

  group('computer opponent', () {
    test('finds and plays a straight-in pot in 9-ball', () {
      final balls = [
        Ball(id: 0, pos: const Vec2(500, 150)),
        Ball(id: 1, pos: const Vec2(500, 60)),
        Ball(id: 9, pos: const Vec2(800, 400)),
      ];
      final s = GameState(type: GameType.nineBall, balls: balls);
      final v = Ai.chooseShot(s);
      final r = Rules.takeShot(s, v);
      expect(r.foul, isFalse);
      expect(r.state.scores[0], greaterThanOrEqualTo(1));
    });
  });
}
