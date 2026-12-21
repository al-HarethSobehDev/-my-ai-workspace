import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/material.dart';
import 'package:in_app_purchase/in_app_purchase.dart';
import 'package:provider/provider.dart';

import '../services/profile_service.dart';
import '../services/store_service.dart';

class ShopScreen extends StatelessWidget {
  const ShopScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final store = context.watch<StoreService>();
    final uid = FirebaseAuth.instance.currentUser?.uid ?? '';

    return Scaffold(
      appBar: AppBar(
        title: const Text('Shop'),
        actions: [
          TextButton(
            onPressed: () => store.restore(),
            child: const Text('Restore'),
          ),
        ],
      ),
      body: StreamBuilder<UserProfile?>(
        stream: ProfileService.watch(uid),
        builder: (context, snap) {
          final profile = snap.data;
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              if (profile != null)
                Card(
                  child: ListTile(
                    leading: const Icon(Icons.monetization_on, color: Colors.amber),
                    title: Text('${profile.coins} coins'),
                    subtitle: const Text('Earn coins by winning matches'),
                  ),
                ),
              const SizedBox(height: 12),
              if (!store.available)
                const Card(
                  child: ListTile(
                    title: Text('The store is not available on this device.'),
                  ),
                ),
              if (store.message != null)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 8),
                  child: Text(store.message!, textAlign: TextAlign.center),
                ),
              for (final p in store.products)
                _ProductTile(product: p, profile: profile),
              if (store.available && store.products.isEmpty)
                const Padding(
                  padding: EdgeInsets.all(16),
                  child: Text(
                    'No products loaded yet. Make sure the product IDs exist in '
                    'Google Play Console / App Store Connect.',
                    textAlign: TextAlign.center,
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}

class _ProductTile extends StatelessWidget {
  final ProductDetails product;
  final UserProfile? profile;

  const _ProductTile({required this.product, required this.profile});

  @override
  Widget build(BuildContext context) {
    final skinId = StoreService.skins[product.id];
    final isSkin = skinId != null;
    final owned =
        skinId != null && (profile?.ownedSkins.contains(skinId) ?? false);
    final equipped = owned && profile?.equippedSkin == skinId;
    final uid = FirebaseAuth.instance.currentUser?.uid ?? '';

    Widget trailing;
    if (skinId != null && owned) {
      trailing = OutlinedButton(
        onPressed: equipped
            ? null
            : () => ProfileService.equipSkin(uid, skinId),
        child: Text(equipped ? 'Equipped' : 'Equip'),
      );
    } else {
      trailing = FilledButton(
        onPressed: () => context.read<StoreService>().buy(product),
        child: Text(product.price),
      );
    }

    return Card(
      child: ListTile(
        leading: Icon(isSkin ? Icons.sports_golf : Icons.toll),
        title: Text(product.title),
        subtitle: Text(product.description),
        trailing: trailing,
      ),
    );
  }
}
