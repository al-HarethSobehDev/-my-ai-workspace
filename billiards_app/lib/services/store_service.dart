import 'dart:async';

import 'package:cloud_firestore/cloud_firestore.dart';
import 'package:firebase_auth/firebase_auth.dart';
import 'package:flutter/foundation.dart';
import 'package:in_app_purchase/in_app_purchase.dart';

/// In-app purchases: coin packs (consumable) and cue skins (non-consumable).
///
/// Product ids must be created in Google Play Console / App Store Connect.
/// NOTE: grants are applied on the client after the store reports a purchase.
/// For production, verify receipts on a server (e.g. Cloud Functions) before
/// granting coins or skins.
class StoreService extends ChangeNotifier {
  /// Consumable coin packs: product id -> coins granted.
  static const Map<String, int> coinPacks = {
    'billiards_coins_500': 500,
    'billiards_coins_2000': 2000,
  };

  /// Non-consumable skins: product id -> skin id.
  static const Map<String, String> skins = {
    'billiards_skin_gold': 'gold',
  };

  final InAppPurchase _iap = InAppPurchase.instance;
  StreamSubscription<List<PurchaseDetails>>? _sub;

  bool available = false;
  List<ProductDetails> products = [];
  String? message;

  Future<void> init() async {
    available = await _iap.isAvailable();
    if (available) {
      _sub = _iap.purchaseStream.listen(
        _onPurchases,
        onError: (Object e) {
          message = 'Store error: $e';
          notifyListeners();
        },
      );
      final resp =
          await _iap.queryProductDetails({...coinPacks.keys, ...skins.keys});
      products = [...resp.productDetails]
        ..sort((a, b) => a.rawPrice.compareTo(b.rawPrice));
      if (resp.notFoundIDs.isNotEmpty) {
        message = 'Not configured in the store: ${resp.notFoundIDs.join(', ')}';
      }
    }
    notifyListeners();
  }

  Future<void> buy(ProductDetails product) async {
    final param = PurchaseParam(productDetails: product);
    if (coinPacks.containsKey(product.id)) {
      await _iap.buyConsumable(purchaseParam: param, autoConsume: true);
    } else {
      await _iap.buyNonConsumable(purchaseParam: param);
    }
  }

  Future<void> restore() => _iap.restorePurchases();

  Future<void> _onPurchases(List<PurchaseDetails> updates) async {
    for (final p in updates) {
      switch (p.status) {
        case PurchaseStatus.pending:
          message = 'Purchase pending...';
        case PurchaseStatus.error:
          message = 'Purchase failed: ${p.error?.message ?? 'unknown error'}';
        case PurchaseStatus.canceled:
          message = 'Purchase canceled.';
        case PurchaseStatus.purchased:
        case PurchaseStatus.restored:
          await _grant(p);
          message = 'Thanks for your purchase!';
      }
      if (p.pendingCompletePurchase) {
        await _iap.completePurchase(p);
      }
    }
    notifyListeners();
  }

  /// Applies a purchase once. The purchases/{id} doc makes grants idempotent
  /// (restores and retries don't double-credit).
  Future<void> _grant(PurchaseDetails p) async {
    final uid = FirebaseAuth.instance.currentUser?.uid;
    if (uid == null) return;

    final db = FirebaseFirestore.instance;
    final userRef = db.collection('users').doc(uid);
    final purchaseId =
        p.purchaseID ?? '${p.productID}_${p.transactionDate ?? DateTime.now().millisecondsSinceEpoch}';
    final purchaseRef = userRef.collection('purchases').doc(purchaseId);

    final coins = coinPacks[p.productID];
    final skin = skins[p.productID];

    await db.runTransaction((tx) async {
      final existing = await tx.get(purchaseRef);
      if (existing.exists) return;
      tx.set(purchaseRef, {
        'productId': p.productID,
        'createdAt': FieldValue.serverTimestamp(),
      });
      if (coins != null) {
        tx.update(userRef, {'coins': FieldValue.increment(coins)});
      }
      if (skin != null) {
        tx.update(userRef, {
          'ownedSkins': FieldValue.arrayUnion([skin]),
        });
      }
    });
  }

  @override
  void dispose() {
    _sub?.cancel();
    super.dispose();
  }
}
