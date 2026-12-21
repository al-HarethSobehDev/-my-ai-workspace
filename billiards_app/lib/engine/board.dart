import 'vec2.dart';

/// Table geometry in board units (playing area 1000 x 500).
class Board {
  Board._();

  static const double width = 1000;
  static const double height = 500;
  static const double ballRadius = 10;
  static const double cornerPocketRadius = 24;
  static const double sidePocketRadius = 21;
  static const double cushionRestitution = 0.75;
  static const double ballRestitution = 0.95;

  /// Constant rolling deceleration in units/s^2.
  static const double friction = 450;
  static const double maxSpeed = 1300;

  /// Below this speed a ball is considered stopped.
  static const double minSpeed = 3;

  static const double headX = 250;
  static const double footX = 750;
  static const double pinkX = 750;
  static const double centerY = 250;

  /// Pocket centres: 0..2 top row (left, middle, right), 3..5 bottom row.
  static const List<Vec2> pockets = [
    Vec2(0, 0),
    Vec2(500, 0),
    Vec2(1000, 0),
    Vec2(0, 500),
    Vec2(500, 500),
    Vec2(1000, 500),
  ];

  static bool isCornerPocket(int i) => i == 0 || i == 2 || i == 3 || i == 5;

  static double pocketRadius(int i) =>
      isCornerPocket(i) ? cornerPocketRadius : sidePocketRadius;
}
