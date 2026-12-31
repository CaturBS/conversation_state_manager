import 'dart:async';

import 'package:flutter/semantics.dart';
import 'package:listen/src/listen.dart';
import 'package:material_ui/material_ui.dart';
import 'package:state_machine_viewer/dag_view.dart';
import 'package:state_machine_viewer/expandable_sub_graph_view.dart';
import 'package:state_machine_viewer/json_tree.dart';
import 'package:state_machine_viewer/models/history_entry.dart';
import 'package:state_machine_viewer/state_diagram.dart';
import 'package:state_machine_viewer/models/state_meta.dart';
import 'package:state_machine_viewer/state_info_panel.dart';
import 'package:state_machine_viewer/subsystem_graph.dart';
import 'package:state_machine_viewer/widgets/list_shimmer_row.dart';
import 'package:state_machine_viewer/widgets/state_context_diff_viewer.dart';

import 'api.dart';
import 'chat_panel.dart';
import 'context_panel.dart';

void main() {
  // Paksa semantics tree menyala: Flutter web menggambar ke
  // canvas, jadi tanpa ini elemen viewer tidak terbaca
  // struktur aksesibilitas/otomasi browser sama sekali.
  WidgetsFlutterBinding.ensureInitialized();
  SemanticsBinding.instance.ensureSemantics();
  runApp(const ViewerApp());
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
        home: const ViewerPage(),
      ),
    );
  }
}

class ViewerPage extends StatefulWidget {
  const ViewerPage({super.key});

  @override
  State<ViewerPage> createState() => _ViewerPageState();
}

class _ConversationData {
  List<StateMeta>? states;
  List<HistoryEntry>? history;
  int selectedChatId;
  String title;
  List<Map<String, dynamic>> items;
  String conversationId;
  int updateCount;
  _ConversationData(
      {required this.states,
        required this.history,
        required this.selectedChatId,
        required this.title,
        required this.items,
        required this.conversationId,
        this.updateCount = 0,
      });
}
class _ViewerPageState extends State<ViewerPage> {
  final ApiClient _api = ApiClient();
  Map<String, _ConversationData> _conversationDataMap = {};

  void _keepConversationDataMap(String selectedConversationId) {
    const maxEntries = 5;
    while (_conversationDataMap.length > maxEntries) {
      String? oldestId;
      for (final id in _conversationDataMap.keys) {
        if (id != selectedConversationId) {
          oldestId = id;
          break;
        }
      }
      if (oldestId == null) break;
      _conversationDataMap.remove(oldestId);
    }
  }

  StreamSubscription<Map<String, dynamic>>? _eventSubscription;


  /// ID sesi stream viewer dari event stream_opened. Dipakai REST
  /// pengatur conversation aktif; null sebelum stream tersambung.
  String? _streamId;
  bool _busy = false;
  String? _error;
  DateTime? _lastRefresh;
  List<Map<String, dynamic>> _conversations = [];
  bool _conversationListIsLoaded = false;
  List<StateMeta> _states = [];
  bool _isBusyChangeConversation = false;
  String? _selectedConversationId;
  Map<String, dynamic>? _coordinator;
  Map<String, dynamic>? _conversationInfo;

  List<Map<String, dynamic>> _messages = [];
  List<HistoryEntry> _history = [];
  List<Map<String, dynamic>> _apiCalls = [];

  bool _showChat = false;
  bool _showContext = false;
  bool _showDiagram = false;
  bool _chatLoading = false;
  double _contextWidth = 350;
  String _searchQuery = '';

  final ScrollController _listScroll = ScrollController();
  bool _loadingMore = false;
  bool _hasMore = true;
  List<Map<String, dynamic>> _chatItems = [];
  Map<String, dynamic> _latestContext = {};
  String? _lastReplyText;
  ChatPanel? _chatPanel;

  int _selectedChatId = -1;

  final TextEditingController _textController = TextEditingController();
  final TextEditingController _chatIdController = TextEditingController();
  ValueNotifier<_ConversationData> _conversationDataNotifier = ValueNotifier(
  _ConversationData(
    items: [],
    title: "_selectedTitle",
    conversationId: "na",
    history: [],
    states: [],
    selectedChatId: -1,
  ));

  ValueNotifier<int> _stackNotifier = ValueNotifier(0);

  ScrollController _scrollController = ScrollController();
  ValueListenableBuilder<_ConversationData> _makeChatBuilder(){
    return ValueListenableBuilder<_ConversationData>(
      valueListenable: _conversationDataNotifier,
      builder: (context, data,_){
        if (data.conversationId == "NA"){
          return const Column(
            children: [
              ListShimmerRow(),
              ListShimmerRow(),
              Divider(),
              ListShimmerRow(),
              ListShimmerRow(),
              ListShimmerRow(),
              ListShimmerRow(),
              ListShimmerRow(),
              ListShimmerRow(),
              ListShimmerRow(),
            ],
          );
        }
        ChatPanel chatPanel = ChatPanel(
          key: ValueKey("${data.conversationId}_${data.updateCount}"),
          title: data.title,
          items: data.items,
          states: _states,
          textController: _textController,
          chatIdController: _chatIdController,
          suggestedChatId: _suggestedChatId,
          conversationId: data.conversationId ?? "na",
          scrollController: _scrollController,
          onBack: () {
            _stackNotifier.value = 0;
          },
          history: data.history!,
          onSend: _sendChatMessage,
          onChatSelect: (chatId){
            _selectedChatId=chatId;

          },
          onRetry:  () async {
            final result = await _api.retryConversation(
              _selectedConversationId!,
            );
            return result.ok ? null : result.errorText;
          },
        );
        _chatPanel = chatPanel;
        return chatPanel;
      },
    );
  }

  @override
  void initState() {
    super.initState();
    _listScroll.addListener(() {
      if (_listScroll.position.pixels >=
          _listScroll.position.maxScrollExtent - 200) {
        _loadMoreConversations();
      }
    });
    _openViewerStream();
    _refreshAll();
  }

  Future<void> _loadMoreConversations() async {
    if (_loadingMore || !_hasMore) return;
    setState(() => _loadingMore = true);
    final result = await _api.listConversations(
      offset: _conversations.length,
      q: _searchQuery.trim(),
    );
    if (!mounted) return;
    setState(() {
      _loadingMore = false;
      if (result.ok) {
        _conversations = [
          ..._conversations,
          for (final c in (result.asMap['conversations'] as List? ?? []))
            c as Map<String, dynamic>,
        ];
        _hasMore = result.asMap['has_more'] == true;
      }
    });
  }


  void _refreshAll() async {
    final statesResult = await _api.getStates();
    final conversationsResult =
        await _api.listConversations(q: _searchQuery.trim());
    final coordinatorResult = await _api.coordinatorInfo();

    if (!mounted) return;
    setState(() {
      if (statesResult.ok) {
        _states = [
          for (final s in (statesResult.asMap['states'] as List? ?? []))
            StateMeta.fromJson(s as Map<String, dynamic>),
        ];
      }

      if (conversationsResult.ok) {
        _conversations = [
          for (final c
              in (conversationsResult.asMap['conversations'] as List? ?? []))
            c as Map<String, dynamic>,
        ];
        _hasMore = conversationsResult.asMap['has_more'] == true;
        _conversationListIsLoaded = true;
      }

      if (coordinatorResult.ok) {
        _coordinator = coordinatorResult.asMap;
      }
    });
  }

  void _setConversationId(String? conversationId) async {
    if (conversationId == null) return;
    if (_streamId != null) {

      _ConversationData? conversationData = _conversationDataMap[conversationId];
      _conversationDataNotifier.value = conversationData ?? _ConversationData(
          states: [], history: [], selectedChatId: -1, title: 'title', items: [], conversationId: "NA");
      await _api.setActiveConversation(_streamId!, conversationId);
      setState(() {
        _selectedConversationId = conversationId;
      });
      await _refreshConversation(conversationId=conversationId);
      conversationData = _conversationDataMap![conversationId!]!;
      _conversationDataNotifier.value = conversationData;
    }
  }

  Future<void> _refreshConversation(String? conversationId, {bool updateChat = false}) async {
    if (conversationId == null) {
      setState(() {
        _conversationInfo = null;
        _messages = [];
        _history = [];
      });
      return;
    }
    ;
    setState(() => _chatLoading = true);
    ApiResult conversationResult =
        await _api.getConversation(_selectedConversationId!);
    ApiResult messageResult = await _api.getMessages(_selectedConversationId!);
    ApiResult historyResult = await _api.getHistory(_selectedConversationId!);
    ApiResult listApi = await _api.listApiCalls(
      conversationId: _selectedConversationId,
    );
    ApiResult chatResult = await _api.getChat(_selectedConversationId!);
    setState(() {
      _chatLoading = false;
      if (conversationResult.ok) {
        _conversationInfo = conversationResult.asMap;
      }
      if (messageResult.ok) {
        _messages = [
          for (final m in (messageResult.asMap['messages'] as List? ?? []))
            m as Map<String, dynamic>,
        ];
      }
      if (historyResult.ok) {
        _history = [
          for (final h in (historyResult.asMap['history'] as List? ?? []))
            HistoryEntry.fromJson(h as Map<String, dynamic>),
        ];
      }
      if (chatResult.ok) {
        _chatItems = [
          for (final item in (chatResult.asMap['items'] as List? ?? []))
            item as Map<String, dynamic>,
        ];
      }
      if (_conversationInfo?['context'] is Map<String, dynamic>) {
        _latestContext = _conversationInfo!['context'] as Map<String, dynamic>;
      }
      if (listApi.ok) {
        _apiCalls = [
          for (final ap in (listApi.asMap['api_calls'] as List? ?? []))
            ap as Map<String, dynamic>,
        ];
      }
      _selectedChatId = -1;
      _isBusyChangeConversation = false;
    });
    List<HistoryEntry> history = historyResult.ok?[
      for (final h in (historyResult.asMap['history'] as List? ?? []))
        HistoryEntry.fromJson(h as Map<String, dynamic>),
    ]:[];

    Map<String,dynamic>? convInfo =
        _conversations.where((el)=>el['conversation_id']==conversationId).firstOrNull;
    List<Map<String, dynamic>> chatItems = [
      for (final item in (chatResult.asMap['items'] as List? ?? []))
        item as Map<String, dynamic>,
    ];
    String title = convInfo != null ?convInfo['title']:'tanpa judul';
    _ConversationData old = _conversationDataMap[conversationId] ?? _ConversationData(
      conversationId: conversationId,
      states: _states,
      history: history,
      items: chatItems,
      selectedChatId: -1,
      title: title,
    );
    int updateCount = old.updateCount + 1;
    int selectedChatId = old.selectedChatId;
    _ConversationData newConversationData = _ConversationData(
      conversationId: conversationId,
      states: _states,
      history: history,
      items: chatItems,
      selectedChatId: selectedChatId,
      title: title,
      updateCount: updateCount,
    );


    _conversationDataMap[conversationId] = newConversationData;
    _keepConversationDataMap(conversationId);
    if (updateChat){
      _ConversationData conversationData = _conversationDataMap![conversationId!]!;
      _conversationDataNotifier.value = conversationData;
    }
  }

  void _addConversation() async {
    final result = await _api.createConversation();
    if (!mounted || !result.ok) return;
    final conversationId = result.asMap['conversation_id'] as String?;
    if (conversationId == null) return;
    setState(() {
      _selectedConversationId = conversationId;
      _showChat = true;
      _chatItems = [];
      _latestContext = {};
      _lastReplyText = null;
    });
    _setConversationId(conversationId);
    _refreshAll();
  }

  Future<String?> _sendChatMessage(int chatId, String text) async {
    if (_selectedConversationId == null) {
      return 'Belum ada conversation dipilih.';
    }
    final result = await _api.sendMessage(
      _selectedConversationId!,
      chatId,
      text,
    );
    if (!result.ok) return result.errorText;
    await _refreshConversation(_selectedConversationId, updateChat: false);

    _ConversationData conversationData = _conversationDataMap![_selectedConversationId!]!;
    int count = conversationData.updateCount+1;
    _ConversationData newConversationData = _ConversationData(
      states: conversationData.states,
      history: conversationData.history,
      selectedChatId: conversationData.selectedChatId,
      title: conversationData.title,
      items: conversationData.items,
      conversationId: conversationData.conversationId,
      updateCount: count,
    );
    _conversationDataMap[_selectedConversationId!] = newConversationData;
    _conversationDataNotifier.value = newConversationData;
  }

  int get _suggestedChatId {
    var last = 0;
    for (final item in _chatItems) {
      final chatId = item['chat_id'];
      if (chatId is int && chatId > last) last = chatId;
    }
    _chatIdController.text = (last +1).toString();
    return last + 1;
  }

  String get _selectedTitle {
    for (final conversation in _conversations) {
      if (conversation['conversation_id'] == _selectedConversationId) {
        return '${conversation['title'] ?? 'Conversation'}';
      }
    }
    return 'Conversation baru';
  }

  void _openViewerStream() {
    _eventSubscription?.cancel();
    _eventSubscription = _api.viewerStream().listen((event) {
      if (!mounted) return;
      switch (event['_event']) {
        case 'stream_opened':
          _streamId = event['stream_id'] as String?;
        case 'conversation_list_snapshot':
        case 'conversation_list_changed':
          _refreshAll();
        case 'state_execution':
          if (event['conversation_id'] == _selectedConversationId) {
            _refreshConversation(_selectedConversationId);
          }
        case 'active_snapshot':
          if (event['conversation_id'] == _selectedConversationId) {
            setState(() {
              if (event['context'] is Map<String, dynamic>) {
                _latestContext = event['context'] as Map<String, dynamic>;
              }
              final lastReply = event['last_reply'];
              if (lastReply is Map) {
                _lastReplyText = lastReply['text'] as String?;
              }
            });
          }
        case 'reply_sent':
          if (event['conversation_id'] == _selectedConversationId) {
            setState(() {
              if (event['context'] is Map<String, dynamic>) {
                _latestContext = event['context'] as Map<String, dynamic>;
              }
              _lastReplyText = event['text'] as String?;
            });
            _refreshConversation(_selectedConversationId, updateChat: true);
          }
        case 'active_conversation_changed':
      }
    }, onError: (_) {
      Future.delayed(const Duration(seconds: 2), () {
        if (mounted) _openViewerStream();
      });
    }, onDone: () {
      Future.delayed(const Duration(seconds: 2), () {
        if (mounted) _openViewerStream();
      });
    });
  }

  @override
  void dispose() {
    super.dispose();
    _chatIdController.dispose();
    _scrollController.dispose();
    _textController.dispose();
  }

  // -- UI -------------------------------------------------------------

  @override
  Widget build(BuildContext context) {
    // final size = MediaQuery.sizeOf(context);
    // final double screenWidth = size.width;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Demo Chatbot KRK'),
        actions: [
          TextButton.icon(
            onPressed: () {
              showDialog(context: context, builder: (context){
                ScrollController? _scroll1Ctrrl = ScrollController();
                return AlertDialog(
                  title: Text("History"),
                  content: SizedBox(
                    width: 1100,
                    height: 800,
                    child: SingleChildScrollView(
                      controller: _scroll1Ctrrl,
                      scrollDirection: Axis.vertical,
                      child: JsonTreeView(value: _history.map((el)=>el.toJson()).toList()),
                    ),
                  ),
                );
              });
            },
            icon: Icon(Icons.print),
            label: Text('Show History'),
          ),
          TextButton.icon(
            onPressed: () => setState(() => _showContext = !_showContext),
            icon: Icon(_showContext
                ? Icons.data_object
                : Icons.data_object_outlined),
            label: Text(_showContext ? 'Sembunyikan context' : 'Context'),
          ),
          IconButton(
            tooltip: 'Mode gelap/terang',
            onPressed: () {
              themeModeNotifier.value =
                  themeModeNotifier.value == ThemeMode.dark
                      ? ThemeMode.light
                      : ThemeMode.dark;
            },
            icon: const Icon(Icons.dark_mode_outlined),
          ),
          IconButton(
            tooltip: 'Refresh sekarang',
            onPressed: () {},
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          children: [
            if (_error != null)
              MaterialBanner(
                content: Text(_error!),
                leading: const Icon(Icons.error_outline),
                actions: [
                  TextButton(
                    onPressed: () {},
                    child: const Text('Coba lagi'),
                  ),
                ],
              ),
            Expanded(
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final total = constraints.maxWidth;
                  final chatWidth = _showContext
                              ? total * 4 / 5
                              : total;
                  return Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [

                      AnimatedContainer(
                        duration: const Duration(milliseconds: 250),
                        width: chatWidth,
                        child: Padding(
                          padding: EdgeInsets.all(8),
                          child: ValueListenableBuilder<int>(
                            valueListenable: _stackNotifier,
                            builder: (context, data, _){
                              return IndexedStack(
                                index: data,
                                children: [
                                  Column(
                                    mainAxisAlignment: MainAxisAlignment.start,
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Row(
                                        children: [
                                          Expanded(
                                            child: Text(
                                              "Conversations",
                                              style: TextStyle(
                                                fontSize: 22,
                                                fontWeight: FontWeight.bold,
                                              ),
                                            ),
                                          ),
                                          FilledButton.icon(
                                            onPressed: _addConversation,
                                            icon: const Icon(Icons.add),
                                            label: const Text(
                                              'Tambah',
                                            ),
                                          ),
                                        ],
                                      ),
                                      Divider(),
                                      Padding(
                                        padding:
                                        const EdgeInsets.symmetric(vertical: 8),
                                        child: TextField(
                                          decoration: const InputDecoration(
                                            prefixIcon: Icon(Icons.search),
                                            hintText: 'Cari judul, state, status…',
                                            border: OutlineInputBorder(),
                                            isDense: true,
                                          ),
                                          onChanged: (v) {
                                            _searchQuery = v;
                                            _refreshAll();
                                          },
                                        ),
                                      ),
                                      if (_conversationListIsLoaded == false)
                                        CircularProgressIndicator(),
                                      if (_conversations.length == 0)
                                        Text("No conversations data"),
                                      if (_conversations.length > 0)
                                        Expanded(
                                          child: ListView.builder(
                                            controller: _listScroll,
                                            itemCount: _conversations.length +
                                                (_loadingMore ? 3 : 0),
                                            itemBuilder: (ctx, idx) {
                                              if (idx >= _conversations.length) {
                                                return const ListShimmerRow();
                                              }
                                              var conversationDetail =
                                              _conversations[idx];
                                              bool isSelected = false;
                                              if (_selectedConversationId != null) {
                                                isSelected =
                                                    _selectedConversationId ==
                                                        conversationDetail[
                                                        'conversation_id'];
                                              }
                                              return Column(
                                                children: [
                                                  ListTile(
                                                    title: Text(
                                                      conversationDetail['title'] ??
                                                          '(tanpa judul)',
                                                      maxLines: 2,
                                                      softWrap: true,
                                                    ),
                                                    subtitle: Padding(
                                                      padding:
                                                      const EdgeInsets.only(
                                                          top: 4),
                                                      child: Text(
                                                        '${conversationDetail['current_state_id'] ?? '-'}'
                                                            ' · ${_relativeTime(conversationDetail['updated_at'])}',
                                                        style: TextStyle(
                                                          fontSize: 12,
                                                          color: Theme.of(context)
                                                              .colorScheme
                                                              .onSurfaceVariant,
                                                        ),
                                                      ),
                                                    ),
                                                    trailing: Chip(
                                                        label: Text(
                                                            '${conversationDetail['status'] ?? '-'}')),
                                                    selected: isSelected,
                                                    selectedTileColor:
                                                    Theme.of(context)
                                                        .colorScheme
                                                        .primaryContainer,
                                                    onTap: () async {
                                                      setState(() {
                                                        _isBusyChangeConversation =
                                                        true;
                                                        _selectedConversationId =
                                                        conversationDetail[
                                                        'conversation_id'];
                                                        _showChat = true;
                                                        _stackNotifier.value = 1;
                                                      });
                                                      _setConversationId(
                                                          conversationDetail[
                                                          'conversation_id']);
                                                    },
                                                  ),
                                                  Divider(),
                                                ],
                                              );
                                            },
                                          ),
                                        ),
                                    ],
                                  ),
                                  ValueListenableBuilder<_ConversationData>(
                                    valueListenable: _conversationDataNotifier,
                                    builder: (context, data,_){
                                      if (data.conversationId == "NA"){
                                        return const Column(
                                          children: [
                                            ListShimmerRow(),
                                            ListShimmerRow(),
                                            Divider(),
                                            ListShimmerRow(),
                                            ListShimmerRow(),
                                            ListShimmerRow(),
                                            ListShimmerRow(),
                                            ListShimmerRow(),
                                            ListShimmerRow(),
                                            ListShimmerRow(),
                                          ],
                                        );
                                      }
                                      ChatPanel chatPanel = ChatPanel(
                                        key: ValueKey("${data.conversationId}_${data.updateCount}"),
                                        title: data.title,
                                        items: data.items,
                                        states: _states,
                                        textController: _textController,
                                        chatIdController: _chatIdController,
                                        suggestedChatId: _suggestedChatId,
                                        conversationId: data.conversationId ?? "na",
                                        scrollController: _scrollController,
                                        onBack: () {
                                          _stackNotifier.value = 0;
                                        },
                                        history: data.history!,
                                        onSend: _sendChatMessage,
                                        onChatSelect: (chatId){
                                          _selectedChatId=chatId;

                                        },
                                        onRetry:  () async {
                                          final result = await _api.retryConversation(
                                            _selectedConversationId!,
                                          );
                                          return result.ok ? null : result.errorText;
                                        },
                                      );
                                      _chatPanel = chatPanel;
                                      return chatPanel;
                                    },
                                  ),
                                ],
                              );
                            },
                          ),
                        ),
                      ),
                    ],
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }

  String _relativeTime(dynamic iso) {
    final parsed = DateTime.tryParse('${iso ?? ''}');
    if (parsed == null) return '';
    final diff = DateTime.now().difference(parsed.toLocal());
    if (diff.inMinutes < 1) return 'baru saja';
    if (diff.inMinutes < 60) return '${diff.inMinutes} mnt lalu';
    if (diff.inHours < 24) return '${diff.inHours} jam lalu';
    return '${diff.inDays} hari lalu';
  }
}