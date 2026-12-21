import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'app.dart';
import 'services/store_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // Reads the native config (google-services.json / GoogleService-Info.plist)
  // added by `flutterfire configure`.
  await Firebase.initializeApp();

  runApp(
    ChangeNotifierProvider(
      create: (_) => StoreService()..init(),
      child: const BilliardsApp(),
    ),
  );
}
