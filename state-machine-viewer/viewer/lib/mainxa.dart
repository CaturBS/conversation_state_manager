import 'dart:async';

import 'package:flutter/semantics.dart';
import 'package:material_ui/material_ui.dart';
import 'package:state_machine_viewer/api.dart';
import 'package:state_machine_viewer/models/history_entry.dart';
import 'package:state_machine_viewer/models/state_meta.dart';

void main(){
  WidgetsFlutterBinding.ensureInitialized();
  SemanticsBinding.instance.ensureSemantics();
  runApp(ViewerApp());
}

final themeModeNotifier = ValueNotifier<ThemeMode>(ThemeMode.light);

class ViewerApp extends StatelessWidget {
  const ViewerApp({super.key});
  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<ThemeMode>(
      valueListenable: themeModeNotifier,
      builder: (context, mode, _) => MaterialApp(
        title: 'Demo Chatbot KRK',
        theme: ThemeData(
          colorScheme:
          ColorScheme.fromSeed(seedColor: Color.fromARGB(1, 154, 167, 196)),
          useMaterial3: true,
        ),
        darkTheme: ThemeData(
          colorScheme: ColorScheme.fromSeed(
            seedColor: Colors.teal,
            brightness: Brightness.dark,
          ),
          useMaterial3: true,
        ),
        themeMode: mode,
        home: ViewerPage(),
      ),
    );
  }
}

class ConversationData{
  String conversationId;
  List<HistoryEntry> history;
  List<StateMeta> states;
  List<Map<String, dynamic>> conversationItems;
  ConversationData({required this.conversationId, this.history=const [], this.states = const [], this.conversationItems = const []});
}

class ViewerPage extends StatelessWidget {
  ViewerPage({super.key});
  Set<Map<String, ConversationData>> _conversationDataMap = Set();

  final ApiClient _api = ApiClient();
  StreamSubscription<Map<String, dynamic>>? _eventSubscription;

  @override
  Widget build(BuildContext context) {
    // TODO: implement build
    throw UnimplementedError();
  }

}