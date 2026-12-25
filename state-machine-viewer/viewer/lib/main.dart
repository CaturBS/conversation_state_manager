import 'dart:async';

import 'package:flutter/semantics.dart';
import 'package:material_ui/material_ui.dart';
import 'package:state_machine_viewer/dag_view.dart';
import 'package:state_machine_viewer/expandable_sub_graph_view.dart';
import 'package:state_machine_viewer/json_tree.dart';
import 'package:state_machine_viewer/state_diagram.dart';
import 'package:state_machine_viewer/state_meta.dart';
import 'package:state_machine_viewer/subsystem_graph.dart';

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
        title: 'State Machine Viewer',
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: Colors.teal),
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

class _ViewerPageState extends State<ViewerPage> {
  final ApiClient _api = ApiClient();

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
  List<Map<String, dynamic>> _history = [];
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
          for (final c
              in (result.asMap['conversations'] as List? ?? []))
            c as Map<String, dynamic>,
        ];
        _hasMore = result.asMap['has_more'] == true;
      }
    });
  }

  Widget _makeScroll(Widget contentWidget){
    ScrollController _rawScrollBallController = ScrollController();
    return Padding(
      padding: EdgeInsets.all(10),
      child: RawScrollbar(
          controller: _rawScrollBallController,
          thickness: 12,
          thumbVisibility: true,
          trackVisibility: true,
          thumbColor: Theme.of(context).colorScheme.tertiary,
          trackColor: Theme.of(context).colorScheme.tertiaryContainer,
          child: SingleChildScrollView(
            child: contentWidget,
          )
      ),
    );
  }

  void _refreshAll() async{
    final statesResult = await _api.getStates();
    final conversationsResult = await _api.listConversations(
        q: _searchQuery.trim());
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
          in (conversationsResult.asMap['conversations'] as List? ??
              []))
            c as Map<String, dynamic>,
        ];
        _hasMore =
            conversationsResult.asMap['has_more'] == true;
        _conversationListIsLoaded = true;
      }

      if (coordinatorResult.ok) {
        _coordinator = coordinatorResult.asMap;
      }
    });
  }

  void _setConversationId(String conversationId) async{
    if (_streamId != null) {
      await _api.setActiveConversation(_streamId!, conversationId);
      setState(() {
        _selectedConversationId = conversationId;
      });
      _refreshConversation();
    }
  }

  void _refreshConversation() async {
    if (_selectedConversationId == null) {
      setState(() {
        _conversationInfo = null;
        _messages = [];
        _history = [];
      });
      return;
    };
    setState(() => _chatLoading = true);
    ApiResult conversationResult = await _api.getConversation(_selectedConversationId!);
    ApiResult messageResult = await _api.getMessages(_selectedConversationId!);
    ApiResult historyResult = await _api.getHistory(_selectedConversationId!);
    ApiResult listApi = await _api.listApiCalls(
      conversationId: _selectedConversationId,
    );
    ApiResult chatResult = await _api.getChat(_selectedConversationId!);
    print(listApi.asMap);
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
            h as Map<String, dynamic>,

        ];
      }
      if (chatResult.ok) {
        _chatItems = [
          for (final item in (chatResult.asMap['items'] as List? ?? []))
            item as Map<String, dynamic>,
        ];
      }
      if (_conversationInfo?['context'] is Map<String, dynamic>) {
        _latestContext =
            _conversationInfo!['context'] as Map<String, dynamic>;
      }
      if (listApi.ok) {
        _apiCalls = [
          for (final ap in (listApi.asMap['api_calls'] as List? ?? []))
            ap as Map<String, dynamic>,
        ];
      }
    });
    _isBusyChangeConversation =false;
  }

  void _addConversation() async {
    final result = await _api.createConversation();
    if (!mounted || !result.ok) return;
    final conversationId =
        result.asMap['conversation_id'] as String?;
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
    _refreshConversation();
    return null;
  }

  int get _suggestedChatId {
    var last = 0;
    for (final item in _chatItems) {
      final chatId = item['chat_id'];
      if (chatId is int && chatId > last) last = chatId;
    }
    return last + 1;
  }

  String get _selectedTitle {
    for (final conversation in _conversations) {
      if (conversation['conversation_id'] ==
          _selectedConversationId) {
        return '${conversation['title'] ?? 'Conversation'}';
      }
    }
    return 'Conversation baru';
  }

  void _openViewerStream() {
    _eventSubscription?.cancel();
    _eventSubscription = _api.viewerStream()
      .listen(
        (event){
          if (!mounted) return;
          switch (event['_event']){
            case 'stream_opened':
              _streamId = event['stream_id'] as String?;
            case 'conversation_list_snapshot':
            case 'conversation_list_changed':
              _refreshAll();
            case 'state_execution':
              if (event['conversation_id'] == _selectedConversationId){
                _refreshConversation();
              }
            case 'active_snapshot':
              if (event['conversation_id'] == _selectedConversationId) {
                setState(() {
                  if (event['context'] is Map<String, dynamic>) {
                    _latestContext =
                        event['context'] as Map<String, dynamic>;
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
                    _latestContext =
                        event['context'] as Map<String, dynamic>;
                  }
                  _lastReplyText = event['text'] as String?;
                });
                _refreshConversation();
              }
            case 'active_conversation_changed':
          }
        },
        onError:(_){
          Future.delayed(const Duration(seconds: 2), () {
            if (mounted) _openViewerStream();
          });
        },
        onDone: (){
          Future.delayed(const Duration(seconds: 2), () {
            if (mounted) _openViewerStream();
          });
        }
      );
  }
  @override
  void dispose() {
    super.dispose();
  }



  // -- UI -------------------------------------------------------------

  @override
  Widget build(BuildContext context) {
    // final size = MediaQuery.sizeOf(context);
    // final double screenWidth = size.width;
    return Scaffold(
      appBar: AppBar(
        title: const Text('State Machine Viewer'),
        actions: [
          if (_selectedConversationId != null)
          TextButton.icon(
            onPressed: () =>
                setState(() => _showDiagram = !_showDiagram),
            icon: Icon(_showDiagram
                ? Icons.account_tree
                : Icons.account_tree_outlined),
            label: Text(
                _showDiagram ? 'Sembunyikan diagram' : 'Diagram'),
          ),
          if (_selectedConversationId != null)
          TextButton.icon(
            onPressed: () =>
                setState(() => _showContext = !_showContext),
            icon: Icon(_showContext
                ? Icons.data_object
                : Icons.data_object_outlined),
            label: Text(
                _showContext ? 'Sembunyikan context' : 'Context'),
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
            onPressed: (){},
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
                    onPressed: (){},
                    child: const Text('Coba lagi'),
                  ),
                ],
              ),
            Expanded(
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final total = constraints.maxWidth;
                  final chatWidth = _showDiagram && _showContext
                      ? total /3
                      : _showDiagram
                          ? total *2/ 5
                          : _showContext
                              ? total *4/5
                              : total;
                  return Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  AnimatedContainer(
                    duration: const Duration(milliseconds: 250),
                    width: chatWidth,
                    child: Padding(
                      padding: EdgeInsets.all(8),
                      child: IndexedStack(
                        index: _showChat &&
                                _selectedConversationId != null
                            ? 1
                            : 0,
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
                            padding: const EdgeInsets.symmetric(
                                vertical: 8),
                            child: TextField(
                              decoration: const InputDecoration(
                                prefixIcon: Icon(Icons.search),
                                hintText:
                                    'Cari judul, state, status…',
                                border: OutlineInputBorder(),
                                isDense: true,
                              ),
                              onChanged: (v) {
                                _searchQuery = v;
                                _refreshAll();
                              },
                            ),
                          ),
                          if (_conversationListIsLoaded == false) CircularProgressIndicator(),
                          if (_conversations.length==0) Text("No conversations data"),
                          if (_conversations.length>0)
                            Expanded(
                              child: ListView.builder(
                                    controller: _listScroll,
                                    itemCount: _conversations.length +
                                        (_loadingMore ? 3 : 0),
                                    itemBuilder: (ctx,idx){
                                      if (idx >=
                                          _conversations.length) {
                                        return const _ListShimmerRow();
                                      }
                                      var conversationDetail = _conversations[idx];
                                      bool isSelected = false;
                                      if (_selectedConversationId != null) {
                                        isSelected = _selectedConversationId == conversationDetail['conversation_id'];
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
                                            trailing: Chip(label: Text('${conversationDetail['status'] ?? '-'}')),
                                            selected: isSelected,
                                            selectedTileColor: Theme.of(context).colorScheme.primaryContainer,
                                            onTap: () async {
                                              setState(() {
                                                _isBusyChangeConversation = true;
                                                _selectedConversationId = conversationDetail['conversation_id'];
                                                _showChat = true;
                                              });
                                              _setConversationId(conversationDetail['conversation_id']);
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
                          if (_selectedConversationId != null)
                            ChatPanel(
                              title: _selectedTitle,
                              items: _chatItems,
                              suggestedChatId: _suggestedChatId,
                              onBack: () {
                                setState(() {
                                  _showChat = false;
                                });
                              },
                              onSend: _sendChatMessage,
                              loading: _chatLoading,
                            )
                          else
                            const SizedBox.shrink(),
                        ],
                      ),
                    ),
                  ),

                  Expanded(
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        if (_showDiagram &&
                            _selectedConversationId != null)
                        Expanded(
                          flex:2,
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.start,
                            children: [
                              Expanded(
                                child: _selectedConversationId == null
                                    ? Center(
                                        child: Column(
                                          mainAxisSize:
                                              MainAxisSize.min,
                                          children: [
                                            Icon(
                                              Icons.forum_outlined,
                                              size: 48,
                                              color: Theme.of(context)
                                                  .colorScheme
                                                  .onSurfaceVariant,
                                            ),
                                            const SizedBox(height: 12),
                                            const Text(
                                              'Pilih conversation di kiri, '
                                              'atau tambah baru untuk mulai.',
                                            ),
                                            const SizedBox(height: 4),
                                            Text(
                                              'Diagram state dan context '
                                              'terakhir muncul di sini.',
                                              style: TextStyle(
                                                color: Theme.of(context)
                                                    .colorScheme
                                                    .onSurfaceVariant,
                                              ),
                                            ),
                                          ],
                                        ),
                                      )
                                    : !_showDiagram
                                        ? Center(
                                            child: Column(
                                              mainAxisSize:
                                                  MainAxisSize.min,
                                              children: [
                                                Icon(
                                                  Icons
                                                      .account_tree_outlined,
                                                  size: 48,
                                                  color: Theme.of(
                                                          context)
                                                      .colorScheme
                                                      .onSurfaceVariant,
                                                ),
                                                const SizedBox(
                                                    height: 12),
                                                const Text(
                                                    'Diagram disembunyikan.'),
                                                const SizedBox(
                                                    height: 8),
                                                FilledButton.tonalIcon(
                                                  onPressed: () =>
                                                      setState(() =>
                                                          _showDiagram =
                                                              true),
                                                  icon: const Icon(Icons
                                                      .visibility),
                                                  label: const Text(
                                                      'Tampilkan diagram'),
                                                ),
                                              ],
                                            ),
                                          )
                                        : _states != null &&
                                                _states.length > 0
                                            ? _makeStateDiagram(
                                                _states, _history)
                                            : const Column(
                                                children: [
                                                  _ListShimmerRow(),
                                                  _ListShimmerRow(),
                                                  _ListShimmerRow(),
                                                ],
                                              ),
                              ),
                        // SizedBox(
                        //   height: 400,
                        //   child: Padding(
                        //     padding: EdgeInsets.all(20),
                        //       child: Row(
                        //         children: [
                        //
                        //           Expanded(
                        //             flex: 1,
                        //             child: _conversationInfo==null || _isBusyChangeConversation?
                        //             Text("Conversation Info"):
                        //             _makeScroll(
                        //               JsonTreeView(
                        //                 value: _conversationInfo,
                        //               ),
                        //             ),
                        //           ),
                        //
                        //           Expanded(
                        //             flex: 1,
                        //             child: _conversationInfo==null || _isBusyChangeConversation?Text("Messsage"):_makeScroll(JsonTreeView(value: _messages)),
                        //           ),
                        //
                        //           Expanded(
                        //             flex: 1,
                        //             child: _conversationInfo==null || _isBusyChangeConversation?Text("Api Calls"):_makeScroll(JsonTreeView(value: _history)),
                        //           ),
                        //         ],
                        //       ),
                        //     ),
                        //   ),


                        // Expanded(
                        //   child: ListView.builder(
                        //     physics: NeverScrollableScrollPhysics(),
                        //     shrinkWrap: true,
                        //     itemCount: _states.length,
                        //     itemBuilder: (context,index){
                        //       return Text(_states[index].id + " -> "+_states[index].possibleNextStates.toString());
                        //     },
                        //   ),
                        // ),
                            ],
                          ),
                        ),
                        if (_selectedConversationId != null &&
                            _showContext)
                          GestureDetector(
                            behavior: HitTestBehavior.translucent,
                            onHorizontalDragUpdate: (details) {
                              setState(() {
                                _contextWidth =
                                    (_contextWidth - details.delta.dx)
                                        .clamp(280, 560);
                              });
                            },
                            child: Container(
                              width: 8,
                              color: Theme.of(context)
                                  .colorScheme
                                  .outlineVariant,
                            ),
                          ),
                        if (_selectedConversationId != null &&
                            _showContext)
                          SizedBox(
                            width: _contextWidth,
                            child: Padding(
                              padding: EdgeInsets.all(8),
                              child: ContextPanel(
                                contextData: _latestContext,
                                lastReplyText: _lastReplyText,
                                currentStateId:
                                _conversationInfo?[
                                'current_state_id']
                                as String?,
                                onCollapse: () => setState(
                                        () => _showContext = false),
                              ),
                            ),
                          ),
                      ],
                    ),
                  )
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

  Widget _makeStateDiagram(List<StateMeta> states, List<Map<String, dynamic>> history) {
    final data = StateDiagramData.fromHistory(history);
    return LayoutBuilder(
      builder: (context, constraints) => ClipRect(
        clipBehavior: Clip.hardEdge,
        child: SizedBox(
          width: constraints.maxWidth,
          height: constraints.maxHeight,
          child: StateDiagram(
      states: states,
      currentStateId: data.currentStateId,
      visitedStateIds: data.visitedStateIds,
      executions: data.executions,
          ),
        ),
      ),
    );
  }

}

/// Baris shimmer di bawah daftar saat halaman berikutnya dimuat.
class _ListShimmerRow extends StatefulWidget {
  const _ListShimmerRow();

  @override
  State<_ListShimmerRow> createState() => _ListShimmerRowState();
}

class _ListShimmerRowState extends State<_ListShimmerRow>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller =
      AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 900),
  )..repeat(reverse: true);

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final base = Theme.of(context)
        .colorScheme
        .surfaceContainerHighest;
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, child) => Opacity(
        opacity: 0.35 + 0.4 * _controller.value,
        child: child,
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(
            horizontal: 16, vertical: 10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              height: 14,
              width: 220,
              decoration: BoxDecoration(
                color: base,
                borderRadius: BorderRadius.circular(6),
              ),
            ),
            const SizedBox(height: 8),
            Container(
              height: 11,
              width: 140,
              decoration: BoxDecoration(
                color: base,
                borderRadius: BorderRadius.circular(6),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
