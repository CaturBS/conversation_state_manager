import 'dart:async';


import 'package:material_ui/material_ui.dart';
import 'package:state_machine_viewer/models/state_meta.dart';

import 'api.dart';
import 'json_tree.dart';
import 'state_diagram.dart';

// void main() {

class ViewerApp extends StatelessWidget {
  const ViewerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'State Machine Viewer',
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.teal),
        useMaterial3: true,
      ),
      home: const ViewerPage(),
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

  Timer? _pollTimer;
  StreamSubscription<Map<String, dynamic>>? _eventSubscription;

  /// Tetap selama halaman dibuka: server memakai ini untuk memutus
  /// stream conversation sebelumnya saat memilih conversation lain.
  final String _sessionId =
      'viewer-${DateTime.now().millisecondsSinceEpoch}';
  bool _busy = false;
  String? _error;
  DateTime? _lastRefresh;

  List<StateMeta> _states = [];
  List<Map<String, dynamic>> _conversations = [];
  Map<String, dynamic>? _coordinator;

  String? _selectedId;
  Map<String, dynamic>? _detail;
  List<Map<String, dynamic>> _messages = [];
  List<Map<String, dynamic>> _history = [];

  final TextEditingController _chatIdController =
      TextEditingController();
  final TextEditingController _messageController =
      TextEditingController();

  /// Last chat_id suggestion we put into the field. While the field
  /// still holds exactly this, polling may update the suggestion;
  /// once the user edits it, their value is left alone.
  String? _lastSuggestion;

  @override
  void initState() {
    super.initState();
    _refreshAll();
    _pollTimer = Timer.periodic(
      const Duration(seconds: 2),
      (_) => _refreshAll(),
    );
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _eventSubscription?.cancel();
    _chatIdController.dispose();
    _messageController.dispose();
    super.dispose();
  }

  // -- data ---------------------------------------------------------

  Future<void> _refreshAll() async {
    try {
      final statesResult = await _api.getStates();
      final conversationsResult = await _api.listConversations();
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
        }
        if (coordinatorResult.ok) {
          _coordinator = coordinatorResult.asMap;
        }
        _error = conversationsResult.ok
            ? null
            : conversationsResult.errorText;
        _lastRefresh = DateTime.now();
      });

      if (_selectedId != null) {
        await _refreshSelected();
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _error = 'Tidak bisa menghubungi state manager: $e');
    }
  }

  Future<void> _refreshSelected() async {
    final id = _selectedId;
    if (id == null) return;
    final detail = await _api.getConversation(id);
    final messages = await _api.getMessages(id);
    final history = await _api.getHistory(id);
    if (!mounted || _selectedId != id) return;

    setState(() {
      if (detail.ok) _detail = detail.asMap;
      if (messages.ok) {
        _messages = [
          for (final m in (messages.asMap['messages'] as List? ?? []))
            m as Map<String, dynamic>,
        ];
      }
      if (history.ok) {
        _history = [
          for (final h in (history.asMap['history'] as List? ?? []))
            h as Map<String, dynamic>,
        ];
      }
    });
    _applyChatIdSuggestion();
  }

  void _applyChatIdSuggestion() {
    final lastChatId = _detail?['last_chat_id'] as int?;
    final suggestion = '${(lastChatId ?? 0) + 1}';
    final current = _chatIdController.text;
    // Update only when the user has not diverged from our suggestion.
    if (current.isEmpty || current == _lastSuggestion) {
      _chatIdController.text = suggestion;
    }
    _lastSuggestion = suggestion;
  }

  /// Pantau jalannya state conversation terpilih lewat SSE.
  /// Setiap event state_execution memicu refresh detail, jadi
  /// monitor bergerak saat kejadian, bukan menunggu polling.
  void _watchSelected() {
    _eventSubscription?.cancel();
    final id = _selectedId;
    if (id == null) return;
    _eventSubscription =
        _api.conversationEvents(id, _sessionId).listen(
      (event) {
        if (!mounted || _selectedId != id) return;
        _refreshSelected();
      },
      onError: (_) {
        // Stream putus: polling 2 detik tetap jadi pengaman.
      },
    );
  }

  // -- actions --------------------------------------------------------

  Future<void> _runAction(
    Future<ApiResult> Function() action,
    String successMessage,
  ) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      final result = await action();
      if (!mounted) return;
      final messenger = ScaffoldMessenger.of(context);
      if (result.ok) {
        messenger.showSnackBar(
          SnackBar(content: Text(successMessage)),
        );
      } else {
        messenger.showSnackBar(
          SnackBar(
            content: Text(result.errorText),
            backgroundColor: Theme.of(context).colorScheme.error,
          ),
        );
      }
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Gagal: $e')),
      );
    } finally {
      if (mounted) setState(() => _busy = false);
      await _refreshAll();
    }
  }

  Future<void> _newConversation() async {
    await _runAction(() async {
      final result = await _api.createConversation();
      if (result.ok) {
        _selectedId = '${result.asMap['conversation_id']}';
        _detail = null;
        _messages = [];
        _history = [];
        _chatIdController.text = '1';
        _lastSuggestion = '1';
        _watchSelected();
      }
      return result;
    }, 'Conversation baru dibuat');
  }

  Future<void> _sendMessage() async {
    final id = _selectedId;
    final text = _messageController.text.trim();
    final chatId = int.tryParse(_chatIdController.text.trim());
    if (id == null || text.isEmpty) return;
    if (chatId == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('chat_id harus angka')),
      );
      return;
    }

    await _runAction(() async {
      final result = await _api.sendMessage(id, chatId, text);
      if (result.ok) {
        _messageController.clear();
        // Auto-increment: next suggestion is this chat_id + 1.
        _chatIdController.text = '${chatId + 1}';
        _lastSuggestion = '${chatId + 1}';
      }
      return result;
    }, 'Pesan terkirim (chat_id $chatId)');
  }

  // -- UI -------------------------------------------------------------

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('State Machine Viewer'),
        actions: [
          if (_lastRefresh != null)
            Center(
              child: Text(
                'refresh ${_timeOfDay(_lastRefresh!)}',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
          IconButton(
            tooltip: 'Refresh sekarang',
            onPressed: _refreshAll,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Column(
        children: [
          if (_error != null)
            MaterialBanner(
              content: Text(_error!),
              leading: const Icon(Icons.error_outline),
              actions: [
                TextButton(
                  onPressed: _refreshAll,
                  child: const Text('Coba lagi'),
                ),
              ],
            ),
          Expanded(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(width: 340, child: _conversationPanel()),
                const VerticalDivider(width: 1),
                Expanded(child: _detailPanel()),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _conversationPanel() {
    return Column(
      children: [
        ListTile(
          title: const Text(
            'Conversations',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
          trailing: FilledButton.tonalIcon(
            onPressed: _busy ? null : _newConversation,
            icon: const Icon(Icons.add),
            label: const Text('Baru'),
          ),
        ),
        Expanded(
          child: _conversations.isEmpty
              ? const Center(child: Text('Belum ada conversation'))
              : ListView.builder(
                  itemCount: _conversations.length,
                  itemBuilder: (context, index) {
                    final conversation = _conversations[index];
                    final id = '${conversation['conversation_id']}';
                    final status = conversation['status'] as String?;
                    return ListTile(
                      selected: id == _selectedId,
                      title: Text(
                        id.substring(0, 8),
                        style: const TextStyle(
                          fontFamily: 'monospace',
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      subtitle: Text(
                        '${conversation['current_state_id'] ?? '-'}'
                        ' · chat terakhir '
                        '${conversation['last_chat_id'] ?? '-'}',
                      ),
                      trailing: _StatusChip(status: status),
                      onTap: () {
                        setState(() {
                          _selectedId = id;
                          _detail = null;
                          _messages = [];
                          _history = [];
                          _chatIdController.clear();
                          _lastSuggestion = null;
                        });
                        _refreshSelected();
                        _watchSelected();
                      },
                    );
                  },
                ),
        ),
        if (_coordinator != null)
          Padding(
            padding: const EdgeInsets.all(12),
            child: Text(
              'Coordinator: worker '
              '${'${_coordinator!['worker_id']}'.substring(0, 8)}'
              ' · poll ${_coordinator!['poll_interval_seconds']}s'
              ' · running ${_coordinator!['running']}',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
      ],
    );
  }

  Widget _detailPanel() {
    final id = _selectedId;
    if (id == null) {
      return const Center(
        child: Text('Pilih conversation di sebelah kiri'),
      );
    }
    final detail = _detail;
    final visited = <String>{
      for (final item in _history)
        if (item['state_id'] != null) '${item['state_id']}',
    };

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Row(
          children: [
            Expanded(
              child: SelectableText(
                id,
                style: const TextStyle(
                  fontFamily: 'monospace',
                  fontWeight: FontWeight.bold,
                ),
              ),
            ),
            _StatusChip(status: detail?['status'] as String?),
          ],
        ),
        const SizedBox(height: 4),
        Text(
          'State: ${detail?['current_state_id'] ?? '-'}'
          ' · versi ${detail?['version'] ?? '-'}'
          ' · cursor ${detail?['waiting_cursor_message_id'] ?? '-'}',
          style: Theme.of(context).textTheme.bodySmall,
        ),
        const SizedBox(height: 16),
        // _card(
        //   title: 'Diagram state',
        //   child: SizedBox(
        //     height: 300,
        //     child: StateDiagram(
        //       states: _states,
        //       currentStateId: detail?['current_state_id'] as String?,
        //       visitedStateIds: visited,
        //     ),
        //   ),
        // ),
        _card(title: 'Kirim pesan tes', child: _sendPanel()),
        _card(
          title: 'Context',
          child: JsonTreeView(value: detail?['context'] ?? {}),
        ),
        _card(
          title: 'Pesan masuk (${_messages.length})',
          child: _messages.isEmpty
              ? const Text('Belum ada pesan')
              : Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    for (final message in _messages)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 3),
                        child: Text(
                          '#${message['chat_id']}'
                          ' (seq ${message['seq']})'
                          '  ${message['content']}',
                        ),
                      ),
                  ],
                ),
        ),
        _card(
          title: 'Riwayat langkah (${_history.length})',
          child: _history.isEmpty
              ? const Text('Belum ada langkah')
              : Column(
                  children: [
                    for (final item in _history) _historyTile(item),
                  ],
                ),
        ),
      ],
    );
  }

  Widget _sendPanel() {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 100,
          child: TextField(
            controller: _chatIdController,
            keyboardType: TextInputType.number,
            decoration: const InputDecoration(
              labelText: 'chat_id',
              helperText: 'saran: terakhir + 1',
              border: OutlineInputBorder(),
            ),
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: TextField(
            controller: _messageController,
            decoration: const InputDecoration(
              labelText: 'Isi pesan',
              border: OutlineInputBorder(),
            ),
            onSubmitted: (_) => _sendMessage(),
          ),
        ),
        const SizedBox(width: 12),
        FilledButton.icon(
          onPressed: _busy ? null : _sendMessage,
          icon: const Icon(Icons.send),
          label: const Text('Kirim'),
        ),
      ],
    );
  }

  Widget _historyTile(Map<String, dynamic> item) {
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: Text(
        '#${item['sequence_no']} ${item['state_id'] ?? '-'}'
        ' → ${item['next_state_id'] ?? '-'}',
        style: const TextStyle(fontWeight: FontWeight.w600),
      ),
      subtitle: Text(
        '${item['event_type']} · ${item['status'] ?? '-'}'
        ' · ${item['completed_at'] ?? item['started_at'] ?? ''}',
      ),
      children: [
        Align(
          alignment: Alignment.centerLeft,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Result',
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
              JsonTreeView(value: item['result']),
              const SizedBox(height: 8),
              ..._apiCallWidgets(item),
              const Text(
                'Perubahan context',
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
              JsonDiffView(
                before: item['context_before'] ?? {},
                after: item['context_after'] ?? {},
              ),
              const SizedBox(height: 8),
            ],
          ),
        ),
      ],
    );
  }

  /// Panggilan REST API yang dicatat interceptor selama step ini.
  List<Widget> _apiCallWidgets(Map<String, dynamic> item) {
    final eventData = item['event_data'];
    if (eventData is! Map) return const [];
    final call = eventData['api_call'];
    if (call is! Map) return const [];
    final calls = [call];
    return [
      const Text(
        'Panggilan REST API',
        style: TextStyle(fontWeight: FontWeight.bold),
      ),
      for (final raw in calls)
        if (raw is Map<String, dynamic>) ...[
          Text(
            '${raw['name']} · HTTP ${raw['status_code'] ?? '-'}'
            ' · ${raw['duration_ms'] ?? '-'} ms',
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
          Text('${raw['url']}'),
          const Text('Request'),
          JsonTreeView(value: raw['request']),
          const Text('Response'),
          JsonTreeView(value: raw['response'] ?? raw['error']),
          const SizedBox(height: 8),
        ],
    ];
  }

  Widget _card({required String title, required Widget child}) {
    return Card(
      margin: const EdgeInsets.only(bottom: 16),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 12),
            child,
          ],
        ),
      ),
    );
  }

  String _timeOfDay(DateTime time) {
    String two(int value) => value.toString().padLeft(2, '0');
    return '${two(time.hour)}:${two(time.minute)}:${two(time.second)}';
  }
}

class _StatusChip extends StatelessWidget {
  const _StatusChip({required this.status});

  final String? status;

  @override
  Widget build(BuildContext context) {
    final (label, color) = switch (status) {
      'RUNNING' => ('RUNNING', Colors.blue),
      'WAITING' => ('WAITING', Colors.orange),
      'COMPLETED' => ('COMPLETED', Colors.green),
      'FAILED' => ('FAILED', Colors.red),
      _ => ('BELUM ADA BARIS', Colors.grey),
    };
    return Chip(
      label: Text(label, style: const TextStyle(fontSize: 11)),
      backgroundColor: color.withValues(alpha: 0.15),
      side: BorderSide(color: color),
      visualDensity: VisualDensity.compact,
    );
  }
}
