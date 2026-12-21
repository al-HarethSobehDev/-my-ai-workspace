import 'dart:async';
import 'dart:isolate';
import 'dart:math' as math;

import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/material.dart';

import '../engine/ai.dart';
import '../engine/ball.dart';
import '../engine/board.dart';
import '../engine/game_state.dart';
import '../engine/game_type.dart';
import '../engine/layout.dart';
import '../engine/physics.dart';
import '../engine/rules.dart';
import '../engine/vec2.dart';
import '../services/match_service.dart';
import '../services/profile_service.dart';
import '../ui/table_view.dart';

enum PlayMode { local, ai, online }

/// Plays one frame of a game in one of three modes.
class GameScreen extends StatefulWidget {
  final GameType type;
  final PlayMode mode;
  final String? matchId;

  const GameScreen.local({super.key, required this.type})
      : mode = PlayMode.local,
        matchId = null;

  const GameScreen.ai({super.key, required this.type})
      : mode = PlayMode.ai,
        matchId = null;

  const GameScreen.online({super.key, required this.type, required this.matchId})
      : mode = PlayMode.online;

  @override
  State<GameScreen> createState() => _GameScreenState();
}

class _GameScreenState extends State<GameScreen>
    with SingleTickerProviderStateMixin {
  late GameState _state;
  late final AnimationController _anim;

  // Animation playback.
  List<Ball> _animBase = const [];
  List<List<Vec2?>>? _frames;
  GameState? _pendingState; // local result applied when animation ends
  OnlineMatch? _pendingRemote; // remote update applied when animation ends

  // Input.
  Vec2? _aimDir;
  double _power = 0;
  bool _busy = false;
  bool _loaded = false;
  String? _error;

  // Results.
  bool _resultShown = false;
  bool _resultSent = false;

  // Online.
  OnlineMatch? _match;
  int _shownVersion = -1;
  StreamSubscription<OnlineMatch?>? _matchSub;

  // Cosmetics.
  Color _cueColor = const Color(0xFFD7A86E);
  StreamSubscription<UserProfile?>? _profileSub;

  final String? _uid = FirebaseAuth.instance.currentUser?.uid;

  @override
  void initState() {
    super.initState();
    _state = GameState.newGame(widget.type);
    _loaded = widget.mode != PlayMode.online;
    _anim = AnimationController(vsync: this)
      ..addListener(() => setState(() {}))
      ..addStatusListener((status) {
        if (status == AnimationStatus.completed) _finishAnimation();
      });

    final uid = _uid;
    if (uid != null) {
      _profileSub = ProfileService.watch(uid).listen((p) {
        if (!mounted || p == null) return;
        setState(() {
          _cueColor = p.equippedSkin == 'gold'
              ? const Color(0xFFFFD54F)
              : const Color(0xFFD7A86E);
        });
      });
    }

    if (widget.mode == PlayMode.online) {
      _matchSub = MatchService.watch(widget.matchId!).listen(
        _onMatch,
        onError: (Object e) {
          if (mounted) setState(() => _error = 'Connection problem: $e');
        },
      );
    }
  }

  @override
  void dispose() {
    _matchSub?.cancel();
    _profileSub?.cancel();
    _anim.dispose();
    super.dispose();
  }

  // ------------------------------------------------------------ identity

  int get _myIndex {
    if (widget.mode != PlayMode.online) return 0;
    final m = _match;
    if (m == null) return -1;
    return m.players.indexOf(_uid ?? '');
  }

  bool get _myTurn => switch (widget.mode) {
        PlayMode.local => true,
        PlayMode.ai => _state.turn == 0,
        PlayMode.online =>
          _match != null && _match!.status == 'playing' && _myIndex == _state.turn,
      };

  bool get _canInteract => _loaded && !_busy && !_state.over && _myTurn;

  List<String> get _names {
    if (widget.mode == PlayMode.local) return const ['Player 1', 'Player 2'];
    if (widget.mode == PlayMode.ai) return const ['You', 'Computer'];
    final m = _match;
    return [
      for (var i = 0; i < 2; i++)
        if (m != null && i < m.players.length)
          (m.names[m.players[i]] ?? 'Player')
        else
          'Waiting...',
    ];
  }

  // ----------------------------------------------------------- animation

  void _startAnimation(List<Ball> base, List<List<Vec2?>> frames) {
    _animBase = base;
    _frames = frames;
    final ms = _clampInt((frames.length * 1000 / 120).round(), 300, 20000);
    _anim.duration = Duration(milliseconds: ms);
    _aimDir = null;
    _power = 0;
    _busy = true;
    _anim.forward(from: 0);
    setState(() {});
  }

  static int _clampInt(int v, int lo, int hi) => v < lo ? lo : (v > hi ? hi : v);

  List<Ball> get _displayBalls {
    final frames = _frames;
    if (frames == null || frames.isEmpty) return _state.balls;
    final idx = _clampInt(
        (_anim.value * (frames.length - 1)).round(), 0, frames.length - 1);
    final f = frames[idx];
    return [
      for (var i = 0; i < _animBase.length; i++)
        Ball(
          id: _animBase[i].id,
          pos: f[i] ?? Vec2.zero,
          onTable: f[i] != null,
        ),
    ];
  }

  void _finishAnimation() {
    if (!mounted) return;
    final pending = _pendingState;
    final remote = _pendingRemote;
    _pendingState = null;
    _pendingRemote = null;
    setState(() {
      _frames = null;
      _busy = false;
      if (pending != null) _state = pending;
      if (remote != null) _applyRemoteNow(remote);
    });
    _afterStateChange();
  }

  // ------------------------------------------------------------- shooting

  void _onPointer(Vec2 p) {
    if (!_canInteract) return;
    final pull = _state.cue.pos - p;
    final len = pull.length;
    setState(() {
      _aimDir = len > 4 ? pull / len : null;
      _power = math.min(1.0, len / 220);
    });
  }

  void _onRelease() {
    final dir = _aimDir;
    if (dir == null || _power < 0.03 || !_canInteract) {
      setState(() {
        _aimDir = null;
        _power = 0;
      });
      return;
    }
    final v = dir * (_power * Board.maxSpeed);
    setState(() {
      _aimDir = null;
      _power = 0;
    });
    _shoot(v);
  }

  void _onTap(Vec2 p) {
    if (!_canInteract || !_state.ballInHand) return;
    if (!Layout.isFree(_state.balls, p, ignoreId: 0)) {
      setState(() => _error = 'Cannot place the cue ball there.');
      return;
    }
    setState(() {
      final s = _state.copy();
      s.cue.pos = p;
      _state = s;
      _error = null;
    });
  }

  void _shoot(Vec2 v) {
    if (widget.mode == PlayMode.online) {
      _shootOnline(v);
      return;
    }
    final result = Rules.takeShot(_state, v, record: true);
    _pendingState = result.state;
    _startAnimation(_state.balls, result.frames);
  }

  Future<void> _shootOnline(Vec2 v) async {
    final m = _match;
    final uid = _uid;
    if (m == null || uid == null) return;

    final before = _state;
    final result = Rules.takeShot(before, v, record: true);
    _pendingState = result.state;
    // Optimistic: animate immediately, then confirm with the server.
    _startAnimation(before.balls, result.frames);

    try {
      await MatchService.submitShot(
        matchId: m.id,
        uid: uid,
        expectedVersion: m.version,
        before: before,
        after: result.state,
        velocity: v,
      );
    } catch (e) {
      if (!mounted) return;
      _anim.stop();
      setState(() {
        _frames = null;
        _busy = false;
        _pendingState = null;
        _state = before;
        _error = '$e';
      });
    }
  }

  // ------------------------------------------------------------ computer

  Future<void> _aiTurn() async {
    setState(() => _busy = true);
    await Future<void>.delayed(const Duration(milliseconds: 500));
    if (!mounted || _state.over) return;

    final snap = _state.copy();
    if (snap.ballInHand) {
      snap.cue.pos = Layout.freeSpot(snap.balls, Layout.cueStart(snap.type),
          ignoreId: 0);
    }
    setState(() => _state = snap);

    // Heavy search runs off the UI isolate.
    final v = await Isolate.run(() => Ai.chooseShot(snap));
    if (!mounted || _state.over) return;
    _shoot(v);
  }

  // ------------------------------------------------------------- results

  void _afterStateChange() {
    if (!mounted) return;
    if (_state.over && !_resultShown) {
      _resultShown = true;
      _recordResult();
      _showGameOver();
      return;
    }
    if (widget.mode == PlayMode.ai && !_state.over && _state.turn == 1) {
      _aiTurn();
    }
  }

  Future<void> _recordResult() async {
    final w = _state.winner;
    final uid = _uid;
    if (w == null || uid == null || _resultSent) return;
    _resultSent = true;
    try {
      if (widget.mode == PlayMode.ai) {
        final won = w == 0;
        await ProfileService.recordResult(uid, won: won, coins: won ? 50 : 10);
      } else if (widget.mode == PlayMode.online && _match != null) {
        await MatchService.recordFinish(
          matchId: _match!.id,
          uid: uid,
          won: w == _myIndex,
        );
      }
    } catch (e) {
      if (mounted) setState(() => _error = 'Could not save result: $e');
    }
  }

  String _winnerTitle(int w) {
    switch (widget.mode) {
      case PlayMode.local:
        return 'Player ${w + 1} wins!';
      case PlayMode.ai:
        return w == 0 ? 'You win!' : 'Computer wins';
      case PlayMode.online:
        return w == _myIndex ? 'You win!' : 'You lost';
    }
  }

  void _showGameOver() {
    final w = _state.winner;
    showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => AlertDialog(
        title: Text(w == null ? 'Draw' : _winnerTitle(w)),
        content: Text('Final score: ${_state.scores[0]} - ${_state.scores[1]}'),
        actions: [
          FilledButton(
            onPressed: () {
              Navigator.of(ctx).pop();
              Navigator.of(context).pop();
            },
            child: const Text('Back to menu'),
          ),
        ],
      ),
    );
  }

  Future<void> _leave() async {
    final m = _match;
    if (m != null && (m.status == 'playing' || m.status == 'waiting')) {
      await MatchService.leave(m.id);
    }
    if (mounted) Navigator.of(context).pop();
  }

  // -------------------------------------------------------------- online

  void _onMatch(OnlineMatch? m) {
    if (!mounted) return;
    if (m == null) {
      setState(() => _error = 'This match no longer exists.');
      return;
    }
    _loaded = true;

    if (m.status == 'abandoned') {
      setState(() {
        _match = m;
        _error = 'The other player left the match.';
      });
      return;
    }
    if (_anim.isAnimating) {
      _pendingRemote = m;
      setState(() => _match = m);
      return;
    }
    if (m.version == _shownVersion) {
      setState(() => _match = m); // status-only change (e.g. someone joined)
      return;
    }
    final ls = m.lastShot;
    if (ls != null &&
        ls.by != _uid &&
        ls.version == m.version &&
        _shownVersion >= 0) {
      _replayRemoteShot(ls, m);
      return;
    }
    _applyRemote(m);
  }

  void _replayRemoteShot(LastShot ls, OnlineMatch m) {
    final balls = [for (final b in ls.before) b.copy()];
    balls.firstWhere((b) => b.id == 0).vel = ls.velocity;
    final frames = <List<Vec2?>>[];
    Physics.simulate(balls, frames: frames);
    _pendingRemote = m;
    _startAnimation(ls.before, frames);
  }

  void _applyRemoteNow(OnlineMatch m) {
    _match = m;
    _state = m.state;
    _shownVersion = m.version;
    _aimDir = null;
    _power = 0;
    _error = null;
  }

  void _applyRemote(OnlineMatch m) {
    setState(() => _applyRemoteNow(m));
    _afterStateChange();
  }

  // ----------------------------------------------------------------- UI

  String _modeLabel() => switch (widget.mode) {
        PlayMode.local => 'Local',
        PlayMode.ai => 'vs Computer',
        PlayMode.online => 'Online',
      };

  String _turnText(List<String> names) {
    final m = _match;
    if (m != null && m.status == 'waiting') return 'Waiting for an opponent...';
    if (_state.over) return 'Game over';
    if (widget.mode == PlayMode.ai && _state.turn == 1) {
      return 'Computer is thinking...';
    }
    if (_busy) return 'Shot in progress...';
    if (widget.mode == PlayMode.local) return "${names[_state.turn]}'s turn";
    if (_myTurn) return 'Your turn';
    return "${names[_state.turn]}'s turn";
  }

  String _hint() {
    if (_match?.status == 'waiting') {
      return 'Share the game: waiting for someone to join.';
    }
    if (_state.ballInHand && _myTurn) {
      return 'Tap the table to place the cue ball, then drag back to shoot.';
    }
    if (widget.type == GameType.eightBall) {
      final g = _state.groups[_state.turn];
      if (g == null) {
        return 'Open table: your first legal pot sets your group.';
      }
      return 'Your group: ${g == 'solid' ? 'solids (1-7)' : 'stripes (9-15)'}. '
          'Pot the 8-ball last.';
    }
    if (widget.type == GameType.nineBall) {
      return 'Always hit the lowest-numbered ball first. Pot the 9-ball to win.';
    }
    final reds = _state.balls.any((b) => b.onTable && b.id >= 1 && b.id <= 15);
    if (reds) {
      return _state.redPhase
          ? 'Pot a RED (1 point).'
          : 'Pot a COLOR (its value is the points).';
    }
    return 'Pot the colours in order, lowest value first.';
  }

  Widget _playerChip(String name, int i, ThemeData theme) {
    final active = _state.turn == i && !_state.over;
    final g = widget.type == GameType.eightBall ? _state.groups[i] : null;
    final groupLabel = g == null ? '' : ' (${g}s)';
    return Container(
      margin: const EdgeInsets.symmetric(horizontal: 4),
      padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 10),
      decoration: BoxDecoration(
        color: active
            ? theme.colorScheme.primaryContainer
            : theme.colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        children: [
          Text(
            '$name$groupLabel',
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontWeight: FontWeight.bold),
          ),
          Text('${_state.scores[i]}', style: theme.textTheme.titleLarge),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final names = _names;
    final leaveable = widget.mode == PlayMode.online;

    return Scaffold(
      appBar: AppBar(
        title: Text('${widget.type.label} - ${_modeLabel()}'),
        actions: [
          if (leaveable)
            IconButton(
              icon: const Icon(Icons.flag),
              tooltip: 'Leave match',
              onPressed: _leave,
            ),
        ],
      ),
      body: SafeArea(
        child: !_loaded
            ? const Center(child: CircularProgressIndicator())
            : Column(
                children: [
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    child: Row(
                      children: [
                        Expanded(child: _playerChip(names[0], 0, theme)),
                        Expanded(child: _playerChip(names[1], 1, theme)),
                      ],
                    ),
                  ),
                  Expanded(
                    child: Padding(
                      padding: const EdgeInsets.all(8),
                      child: TableView(
                        balls: _displayBalls,
                        type: widget.type,
                        aimDir: _aimDir,
                        power: _power,
                        cueColor: _cueColor,
                        interactive: _canInteract,
                        ballInHand: _state.ballInHand,
                        onPointer: _onPointer,
                        onRelease: _onRelease,
                        onTap: _onTap,
                      ),
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(
                          _turnText(names),
                          textAlign: TextAlign.center,
                          style: theme.textTheme.titleMedium,
                        ),
                        const SizedBox(height: 2),
                        Text(
                          _hint(),
                          textAlign: TextAlign.center,
                          style: theme.textTheme.bodySmall,
                        ),
                        if (_state.message.isNotEmpty)
                          Text(_state.message, textAlign: TextAlign.center),
                        if (_error != null)
                          Text(
                            _error!,
                            textAlign: TextAlign.center,
                            style: TextStyle(color: theme.colorScheme.error),
                          ),
                        const SizedBox(height: 6),
                        LinearProgressIndicator(value: _aimDir == null ? 0 : _power),
                      ],
                    ),
                  ),
                ],
              ),
      ),
    );
  }
}
