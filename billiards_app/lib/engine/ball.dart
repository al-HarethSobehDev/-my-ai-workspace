import 'vec2.dart';

/// A ball on the board. Id 0 is the cue ball; 1..15 are object balls
/// (pool), or reds 1..15 + colours 16..21 (snooker).
class Ball {
  final int id;
  Vec2 pos;
  Vec2 vel;
  bool onTable;

  Ball({
    required this.id,
    required this.pos,
    this.vel = Vec2.zero,
    this.onTable = true,
  });

  Ball copy() => Ball(id: id, pos: pos, vel: vel, onTable: onTable);

  Map<String, dynamic> toMap() =>
      {'id': id, 'x': pos.x, 'y': pos.y, 'on': onTable};

  factory Ball.fromMap(Map<String, dynamic> m) => Ball(
        id: (m['id'] as num).toInt(),
        pos: Vec2((m['x'] as num).toDouble(), (m['y'] as num).toDouble()),
        onTable: m['on'] as bool,
      );
}
