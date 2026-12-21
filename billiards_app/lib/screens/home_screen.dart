import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/material.dart';

import '../engine/game_type.dart';
import '../services/auth_service.dart';
import '../services/match_service.dart';
import '../services/profile_service.dart';
import 'game_screen.dart';
import 'shop_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  GameType _type = GameType.eightBall;
  bool _busy = false;

  late final String _uid = FirebaseAuth.instance.currentUser!.uid;
  late final String _displayName =
      FirebaseAuth.instance.currentUser?.displayName ?? 'Player';
  late final Stream<UserProfile?> _profile = ProfileService.watch(_uid);

  void _open(Widget screen) {
    Navigator.of(context).push(MaterialPageRoute(builder: (_) => screen));
  }

  Future<void> _playOnline() async {
    setState(() => _busy = true);
    try {
      final id = await MatchService.findOrCreate(_type, _uid, _displayName);
      if (!mounted) return;
      _open(GameScreen.online(type: _type, matchId: id));
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Could not start an online match: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Billiards'),
        actions: [
          IconButton(
            icon: const Icon(Icons.storefront),
            tooltip: 'Shop',
            onPressed: () => _open(const ShopScreen()),
          ),
          IconButton(
            icon: const Icon(Icons.logout),
            tooltip: 'Sign out',
            onPressed: () => AuthService.instance.signOut(),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          StreamBuilder<UserProfile?>(
            stream: _profile,
            builder: (context, snap) {
              final p = snap.data;
              return Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        p?.name ?? _displayName,
                        style: theme.textTheme.titleLarge,
                      ),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          _stat(Icons.monetization_on, '${p?.coins ?? '-'}', 'coins', Colors.amber),
                          _stat(Icons.emoji_events, '${p?.wins ?? '-'}', 'wins', Colors.green),
                          _stat(Icons.close, '${p?.losses ?? '-'}', 'losses', Colors.redAccent),
                        ],
                      ),
                    ],
                  ),
                ),
              );
            },
          ),
          const SizedBox(height: 20),
          Text('Game', style: theme.textTheme.titleSmall),
          const SizedBox(height: 8),
          SegmentedButton<GameType>(
            segments: [
              for (final t in GameType.values)
                ButtonSegment(value: t, label: Text(t.label)),
            ],
            selected: {_type},
            onSelectionChanged: (s) => setState(() => _type = s.first),
          ),
          const SizedBox(height: 24),
          FilledButton.icon(
            icon: const Icon(Icons.public),
            label: const Text('Play online'),
            onPressed: _busy ? null : _playOnline,
          ),
          const SizedBox(height: 12),
          FilledButton.tonalIcon(
            icon: const Icon(Icons.smart_toy),
            label: const Text('Play vs computer'),
            onPressed: () => _open(GameScreen.ai(type: _type)),
          ),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            icon: const Icon(Icons.group),
            label: const Text('Local 2 players (same device)'),
            onPressed: () => _open(GameScreen.local(type: _type)),
          ),
          if (_busy)
            const Padding(
              padding: EdgeInsets.only(top: 16),
              child: Center(child: CircularProgressIndicator()),
            ),
        ],
      ),
    );
  }

  Widget _stat(IconData icon, String value, String label, Color color) {
    return Expanded(
      child: Column(
        children: [
          Icon(icon, color: color),
          Text(value, style: Theme.of(context).textTheme.titleMedium),
          Text(label, style: Theme.of(context).textTheme.bodySmall),
        ],
      ),
    );
  }
}
