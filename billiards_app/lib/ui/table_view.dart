import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../engine/ball.dart';
import '../engine/board.dart';
import '../engine/game_type.dart';
import '../engine/rules.dart' show isRed;
import '../engine/vec2.dart';

/// Maps board units to screen pixels, keeping the 2:1 table aspect ratio.
class TableGeometry {
  static const double pad = 28;

  final double scale;
  final Offset origin;

  const TableGeometry._(this.scale, this.origin);

  factory TableGeometry.fit(Size size) {
    final s = math.min(
      (size.width - pad * 2) / Board.width,
      (size.height - pad * 2) / Board.height,
    );
    return TableGeometry._(
      s,
      Offset(
        (size.width - Board.width * s) / 2,
        (size.height - Board.height * s) / 2,
      ),
    );
  }

  Offset toScreen(Vec2 v) => origin + Offset(v.x * scale, v.y * scale);

  Vec2 toTable(Offset o) =>
      Vec2((o.dx - origin.dx) / scale, (o.dy - origin.dy) / scale);
}

/// The table itself. Reports pointer positions in board units; the owning
/// screen decides whether a drag is an aim or a cue-ball placement.
class TableView extends StatelessWidget {
  final List<Ball> balls;
  final GameType type;
  final Vec2? aimDir;
  final double power;
  final Color cueColor;
  final bool interactive;
  final bool ballInHand;
  final ValueChanged<Vec2> onPointer;
  final VoidCallback onRelease;
  final ValueChanged<Vec2> onTap;

  const TableView({
    super.key,
    required this.balls,
    required this.type,
    required this.onPointer,
    required this.onRelease,
    required this.onTap,
    this.aimDir,
    this.power = 0,
    this.cueColor = const Color(0xFFD7A86E),
    this.interactive = true,
    this.ballInHand = false,
  });

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(builder: (context, c) {
      final size = Size(c.maxWidth, c.maxHeight);
      final geo = TableGeometry.fit(size);
      return GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTapUp: interactive
            ? (TapUpDetails d) => onTap(geo.toTable(d.localPosition))
            : null,
        onPanStart: interactive
            ? (DragStartDetails d) => onPointer(geo.toTable(d.localPosition))
            : null,
        onPanUpdate: interactive
            ? (DragUpdateDetails d) => onPointer(geo.toTable(d.localPosition))
            : null,
        onPanEnd: interactive ? (DragEndDetails d) => onRelease() : null,
        child: CustomPaint(
          size: size,
          painter: TablePainter(
            balls: balls,
            geo: geo,
            type: type,
            aimDir: aimDir,
            power: power,
            cueColor: cueColor,
            ballInHand: ballInHand,
          ),
        ),
      );
    });
  }
}

class TablePainter extends CustomPainter {
  final List<Ball> balls;
  final TableGeometry geo;
  final GameType type;
  final Vec2? aimDir;
  final double power;
  final Color cueColor;
  final bool ballInHand;

  TablePainter({
    required this.balls,
    required this.geo,
    required this.type,
    required this.aimDir,
    required this.power,
    required this.cueColor,
    required this.ballInHand,
  });

  static const List<Color> _poolColors = [
    Color(0xFFFFFFFF), // cue (unused)
    Color(0xFFFFD500), // 1 yellow
    Color(0xFF1565C0), // 2 blue
    Color(0xFFD32F2F), // 3 red
    Color(0xFF6A1B9A), // 4 purple
    Color(0xFFEF6C00), // 5 orange
    Color(0xFF2E7D32), // 6 green
    Color(0xFF6D1B1B), // 7 maroon
    Color(0xFF111111), // 8 black
  ];

  static const List<Color> _snookerColorBalls = [
    Color(0xFFFFEB3B), // 16 yellow
    Color(0xFF2E7D32), // 17 green
    Color(0xFF6D4C41), // 18 brown
    Color(0xFF1565C0), // 19 blue
    Color(0xFFF48FB1), // 20 pink
    Color(0xFF111111), // 21 black
  ];

  Color _ballColor(int id) {
    if (type == GameType.snooker) {
      if (isRed(id)) return const Color(0xFFC62828);
      return _snookerColorBalls[id - 16];
    }
    if (id == 0) return const Color(0xFFFFFFFF);
    final base = id <= 8 ? id : id - 8;
    return _poolColors[base];
  }

  @override
  void paint(Canvas canvas, Size size) {
    final s = geo.scale;
    final origin = geo.toScreen(const Vec2(0, 0));
    final table = Rect.fromLTWH(
        origin.dx, origin.dy, Board.width * s, Board.height * s);

    // Rails and frame.
    canvas.drawRRect(
      RRect.fromRectAndRadius(table.inflate(24 * s), Radius.circular(30 * s)),
      Paint()..color = const Color(0xFF5D3A1A),
    );
    canvas.drawRRect(
      RRect.fromRectAndRadius(table.inflate(10 * s), Radius.circular(12 * s)),
      Paint()..color = const Color(0xFF3B2412),
    );

    // Cloth.
    canvas.drawRect(table, Paint()..color = const Color(0xFF13713D));

    // Head string and spots.
    final line = Paint()
      ..color = Colors.white24
      ..strokeWidth = 1.2;
    canvas.drawLine(
      geo.toScreen(const Vec2(Board.headX, 0)),
      geo.toScreen(const Vec2(Board.headX, Board.height)),
      line,
    );
    final spot = Paint()..color = Colors.white30;
    canvas.drawCircle(geo.toScreen(const Vec2(Board.headX, Board.centerY)), 2 * s, spot);
    canvas.drawCircle(geo.toScreen(const Vec2(Board.footX, Board.centerY)), 2 * s, spot);

    // Pockets.
    final pocketPaint = Paint()..color = Colors.black;
    for (var i = 0; i < Board.pockets.length; i++) {
      canvas.drawCircle(
        geo.toScreen(Board.pockets[i]),
        Board.pocketRadius(i) * s,
        pocketPaint,
      );
    }

    // Balls.
    for (final b in balls) {
      if (b.onTable) _drawBall(canvas, b);
    }

    // Cue stick and aim line.
    Ball? cue;
    for (final b in balls) {
      if (b.id == 0 && b.onTable) cue = b;
    }
    if (cue != null && ballInHand) {
      canvas.drawCircle(
        geo.toScreen(cue.pos),
        (Board.ballRadius + 4) * s,
        Paint()
          ..color = Colors.amberAccent
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2,
      );
    }
    final dir = aimDir;
    if (cue != null && dir != null && power > 0) {
      _drawAim(canvas, cue.pos, dir);
    }
  }

  void _drawBall(Canvas canvas, Ball b) {
    final s = geo.scale;
    final c = geo.toScreen(b.pos);
    final r = Board.ballRadius * s;
    final color = _ballColor(b.id);
    final isStripe = type != GameType.snooker && b.id >= 9 && b.id <= 15;

    // Shadow.
    canvas.drawCircle(c + Offset(r * 0.2, r * 0.3), r, Paint()..color = Colors.black38);

    if (isStripe) {
      canvas.drawCircle(c, r, Paint()..color = Colors.white);
      canvas.save();
      canvas.clipPath(Path()..addOval(Rect.fromCircle(center: c, radius: r)));
      canvas.drawRect(
        Rect.fromLTRB(c.dx - r, c.dy - r * 0.55, c.dx + r, c.dy + r * 0.55),
        Paint()..color = color,
      );
      canvas.restore();
    } else {
      canvas.drawCircle(c, r, Paint()..color = color);
    }

    // Highlight.
    canvas.drawCircle(
      c + Offset(-r * 0.3, -r * 0.3),
      r * 0.28,
      Paint()..color = Colors.white.withAlpha(110),
    );

    // Number disc (pool only).
    if (type != GameType.snooker && b.id != 0) {
      canvas.drawCircle(c, r * 0.45, Paint()..color = Colors.white);
      final tp = TextPainter(
        text: TextSpan(
          text: '${b.id}',
          style: TextStyle(
            color: Colors.black,
            fontSize: r * 0.6,
            fontWeight: FontWeight.bold,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      tp.paint(canvas, c - Offset(tp.width / 2, tp.height / 2));
    }
  }

  void _drawAim(Canvas canvas, Vec2 cuePos, Vec2 dir) {
    final s = geo.scale;
    final tip = cuePos - dir * (Board.ballRadius + 6 + 70 * power);
    final butt = tip - dir * 320;

    // Predicted line of the cue ball.
    canvas.drawLine(
      geo.toScreen(cuePos),
      geo.toScreen(cuePos + dir * 240),
      Paint()
        ..color = Colors.white54
        ..strokeWidth = 1.5,
    );

    // Stick.
    canvas.drawLine(
      geo.toScreen(tip),
      geo.toScreen(butt),
      Paint()
        ..color = cueColor
        ..strokeWidth = math.max(4.0, 6.0 * s)
        ..strokeCap = StrokeCap.round,
    );
    canvas.drawCircle(geo.toScreen(tip), 2.5, Paint()..color = Colors.lightBlue);
  }

  @override
  bool shouldRepaint(covariant TablePainter old) => true;
}
