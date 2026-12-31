import 'package:material_ui/material_ui.dart';
import 'package:state_machine_viewer/models/history_entry.dart';
import 'package:state_machine_viewer/models/state_meta.dart';
import 'package:state_machine_viewer/state_diagram.dart';
import 'package:state_machine_viewer/widgets/list_shimmer_row.dart';

const _unset = Object();

class _ButtonSetState {
  bool showDiagram;
  bool showContext;
  _ButtonSetState({this.showDiagram=false, this.showContext=false});
  _ButtonSetState copyWith({bool? showDiagram, bool? showContext}){
    return _ButtonSetState(
      showDiagram: showDiagram ?? this.showDiagram,
      showContext: showContext ?? this.showContext,
    );
  }
}
class _DiagramData {
  List<HistoryEntry>? history;
  List<StateMeta>? states;
  int activeChatId;
  String diagramKey;
  _DiagramData({required this.history,required this.states, required this.activeChatId, required this.diagramKey});
  _DiagramData copyWith({Object? history, Object? states, int? activeChatId, String? diagramKey}){
    return _DiagramData(
      history: identical(history, _unset)?this.history:history as List<HistoryEntry>,
      states: identical(states, _unset)?this.states:states as List<StateMeta>,
      activeChatId: activeChatId ?? this.activeChatId,
      diagramKey: diagramKey ?? this.diagramKey,
    );
  }
}
class _ChatData {
  int? activeChatId;
  List<Map<String, dynamic>> items;
  bool loading;
  _ChatData({this.activeChatId, required this.items, this.loading = false});
  _ChatData copyWith({Object? activeChatId = _unset,List<Map<String,dynamic>>? items, bool? loading}){
    return _ChatData(
      activeChatId: identical(activeChatId, _unset)?this.activeChatId:activeChatId as int,
      items: items ?? this.items,
      loading: loading ?? this.loading,
    );
  }
}

class ChatPanel extends StatelessWidget {
  List<HistoryEntry> history;
  ChatPanel({
    super.key,
    required this.title,
    required this.items,
    required this.suggestedChatId,
    required this.onBack,
    required this.onSend,
    required this.history,
    required this.textController,
    required this.chatIdController,
    required this.states,
    required this.conversationId,
    required this.scrollController,
    this.onRetry,
    this.loading = false,
    this.onChatSelect,
  });

  ValueNotifier<_ChatData> _chatDataNotifier = ValueNotifier(_ChatData(activeChatId: -1, items: [],loading: true));
  ValueNotifier<_DiagramData> _diagramDataNotifier = ValueNotifier(_DiagramData(activeChatId: -1,history: null, states: null, diagramKey: "x"));
  ValueNotifier<_ButtonSetState> _buttonSetsStateNotifier = ValueNotifier(_ButtonSetState());
  void updateHistory(List<HistoryEntry> historyEntryList){
    history.clear();
    history.addAll(historyEntryList);
  }
  bool scrollHasInited = false;
  void updateMessage(List<Map<String, dynamic>> value) {
    print("receive update");
    _chatDataNotifier.value = _chatDataNotifier.value.copyWith(items: value);
    // scrollController.jumpTo(
    //   scrollController.position.maxScrollExtent,
    // );
    if (!scrollHasInited){
      scrollHasInited = scrollController.hasClients;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (scrollController.hasClients) {
          scrollController.jumpTo(
            scrollController.position.maxScrollExtent,
          );
        }
      });
    }
  }
  ValueChanged? onChatSelect;
  final String title;
  final String conversationId;
  List<StateMeta>? states;
  /// Item transcript: {chat_id, sender: user|bot, text}.
  final List<Map<String, dynamic>> items;
  /// chat_id usulan berikutnya (terakhir + 1). Tetap bisa diubah
  /// manual untuk simulasi kirim ulang / tidak urut.
  final int suggestedChatId;
  final VoidCallback onBack;
  /// Kirim pesan; kembalikan pesan error, atau null kalau berhasil.
  final Future<String?> Function(int chatId, String text) onSend;
  /// Retry manual; hanya diisi induk saat status FAILED.
  final Future<String?> Function()? onRetry;

  /// Transcript sedang dimuat: tampilkan shimmer, bukan
  /// tulisan "belum ada pesan".
  final bool loading;


  final TextEditingController textController;
  final TextEditingController chatIdController;
  final ScrollController scrollController;
  bool _sending = false;
  bool _showDiagram = false;
  bool _showContext =false;
  String? _error;

  int _activeChatId = -1;



  Future<void> _initChatData() async {
    _chatDataNotifier.value = _ChatData(items: items, loading: false, activeChatId: _activeChatId);
    print("$key ${items.length}");
  }
  Future<void> _send() async {
    final text = textController.text.trim();
    final chatId = int.tryParse(chatIdController.text.trim());
    if (text.isEmpty || chatId == null || _sending) return;
      _sending = true;
      _error = null;
    final error = await onSend(chatId, text);
      _sending = false;
      _error = error;
      if (error == null) textController.clear();
  }

  @override
  Widget build(BuildContext context) {
    _initChatData();
    final colors = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            IconButton(
              tooltip: 'Kembali ke daftar conversation',
              onPressed: onBack,
              icon: const Icon(Icons.arrow_back),
            ),
            Expanded(
              child: Text(
                title,
                maxLines: 2,
                softWrap: true,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ),
            if (onRetry != null)
              FilledButton.tonalIcon(
                onPressed: () async {
                  final error = await onRetry!();
                  // if (!mounted) return;
                  // setState(() => _error = error);
                },
                icon: const Icon(Icons.refresh),
                label: const Text('Coba lagi'),
              ),
              ValueListenableBuilder(
                valueListenable: _buttonSetsStateNotifier, 
                builder: (context, data, _){
                  return Row(
                    children: [
                      TextButton.icon(
                        onPressed: () {
                          if (data.showDiagram) {
                            _diagramDataNotifier.value = _DiagramData(history: null, states: null, activeChatId: _activeChatId, diagramKey: "x");
                            _buttonSetsStateNotifier.value = _buttonSetsStateNotifier.value.copyWith(showDiagram: false);
                          } else {
                            _diagramDataNotifier.value = _diagramDataNotifier.value.copyWith(history: history, states: states, diagramKey: "$conversationId-$_activeChatId");
                            _buttonSetsStateNotifier.value = _buttonSetsStateNotifier.value.copyWith(showDiagram: true);
                          }
                        },
                        icon: Icon(data.showDiagram
                            ? Icons.account_tree
                            : Icons.account_tree_outlined),
                        label: Text(data.showDiagram ? 'Sembunyikan diagram' : 'Diagram'),
                      ),
                      TextButton.icon(
                        onPressed: () {
                          _buttonSetsStateNotifier.value = _buttonSetsStateNotifier.value.copyWith(showContext: !data.showContext);
                        },
                        icon: Icon(data.showContext
                            ? Icons.data_object
                            : Icons.data_object_outlined),
                        label: Text(data.showContext ? 'Sembunyikan context' : 'Context'),
                      ),
                    ],
                  );
                },
              ),

          ],
        ),
        const Divider(),
        Expanded(
          child:
          Row(
                  children: [
                    Expanded(
                      flex: 1,
                      child: ValueListenableBuilder(
                        valueListenable: _chatDataNotifier,
                        builder: (context, chatItem, _){
                          if (chatItem.loading) {
                            return CircularProgressIndicator();
                          }
                          return ListView.builder(
                            key: ValueKey(DateTime.now().toString()),
                            controller: scrollController,
                            padding: const EdgeInsets.fromLTRB(12, 28, 12, 12),
                            itemCount: chatItem.items.length,
                            itemBuilder: (context, index) {
                              final item = chatItem.items[index];
                              final isUser = item['sender'] == 'user';
                              BoxDecoration boxDecoration = BoxDecoration(
                                color: isUser
                                    ? colors.primaryContainer
                                    : colors.surfaceContainerHighest,
                                borderRadius: BorderRadius.circular(12),
                              );
                              if (isUser && _activeChatId == item['chat_id']) {
                                boxDecoration = BoxDecoration(
                                  color: isUser
                                      ? colors.primaryContainer
                                      : colors.surfaceContainerHighest,
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(
                                    width: 1,
                                    color: colors.onPrimaryContainer,
                                  ),
                                  boxShadow: [
                                    BoxShadow(color: Colors.black26, blurRadius: 8, offset: Offset(0, 4)),
                                  ],
                                );
                              }
                              Widget result = Align(
                                alignment: isUser
                                    ? Alignment.centerRight
                                    : Alignment.centerLeft,
                                child: Container(
                                  margin: const EdgeInsets.symmetric(
                                    vertical: 4,
                                  ),
                                  padding: const EdgeInsets.all(10),
                                  constraints: const BoxConstraints(
                                    maxWidth: 360,
                                  ),
                                  decoration: boxDecoration,
                                  child: _messageText(context, '${item['text'] ?? ''}', isUser),
                                ),
                              );
                              if (isUser) {
                                Widget userResult = MouseRegion(
                                  cursor: SystemMouseCursors.click,
                                  child: GestureDetector(
                                    behavior: HitTestBehavior.opaque,
                                    onTap: (){
                                      if (item['chat_id'] == null) return;
                                      _activeChatId = _activeChatId != item['chat_id']?item['chat_id']:item['chat_id'];
                                      _chatDataNotifier.value = _chatDataNotifier.value.copyWith(activeChatId: _activeChatId);

                                      if (_buttonSetsStateNotifier.value.showDiagram) {
                                        _diagramDataNotifier.value = _diagramDataNotifier.value.copyWith(
                                          history: history,
                                          states: states,
                                          activeChatId: _activeChatId,
                                          diagramKey: "$conversationId-$_activeChatId"
                                        );
                                      }
                                      onChatSelect?.call(_activeChatId);
                                    },
                                    child: IgnorePointer(
                                      child: result,
                                    ),
                                  ),
                                );
                                if (_activeChatId == item['chat_id']) {
                                  return Stack(
                                    children: [
                                      userResult,
                                      Positioned(
                                        top: -2,
                                        right: -2,
                                        child: Icon(
                                          Icons.check_circle_outline,
                                          size: 22,
                                          color: Theme.of(context).colorScheme.primary,
                                        ),
                                      ),
                                    ],
                                  );
                                }
                                return userResult;
                              }
                              return result;
                            },
                          );
                        },
                      ),

                    ),
                        ValueListenableBuilder(
                          valueListenable: _diagramDataNotifier,
                          builder: (context,data,_){
                            if (data.states == null || data.history == null) {
                              return Container();
                            }
                            return Expanded(
                              flex: 2,
                              child: _makeStateDiagram(data.states!,data.history!, data.activeChatId, data.diagramKey),
                            );
                          },
                        ),



                  ],
                ),
        ),
        if (items.isNotEmpty &&
            items.last['sender'] == 'user')
          const Padding(
            padding: EdgeInsets.symmetric(horizontal: 12, vertical: 6),
            child: Row(
              children: [
                SizedBox(
                  width: 14,
                  height: 14,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
                SizedBox(width: 8),
                Text('Bot sedang memproses…'),
              ],
            ),
          ),
        if (_error != null)
          Padding(
            padding: const EdgeInsets.all(12),
            child: Row(
              children: [
                Expanded(
                  child: Text(
                    'Gagal mengirim: $_error',
                    style: TextStyle(color: colors.error),
                  ),
                ),
                TextButton.icon(
                  onPressed: _send,//_sending ? null : _send,
                  icon: const Icon(Icons.refresh, size: 16),
                  label: const Text('Kirim ulang'),
                ),
              ],
            ),
          ),
        Padding(
          padding: const EdgeInsets.all(12),
          child: Row(
            children: [
              SizedBox(
                width: 92,
                child: TextField(
                  controller: chatIdController,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: 'chat_id',
                    border: OutlineInputBorder(),
                  ),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: TextField(
                  controller: textController,
                  decoration: const InputDecoration(
                    labelText: 'Isi pesan',
                    border: OutlineInputBorder(),
                  ),
                  onSubmitted: (_) => _send(),
                ),
              ),
              const SizedBox(width: 8),
              FilledButton.icon(
                onPressed: _sending ? null : _send,
                icon: _sending
                    ? const SizedBox(
                  width: 16,
                  height: 16,
                  child: CircularProgressIndicator(
                    strokeWidth: 2,
                  ),
                )
                    : const Icon(Icons.send),
                label: Text(_sending ? 'Mengirim…' : 'Kirim'),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _makeStateDiagram(List<StateMeta> states, List<HistoryEntry> history, int selectedChatId, String diagramKey) {
    StateDiagram _stateDiagram = StateDiagram(
      key: ValueKey(diagramKey),
      states: states,
      history: history,
      selectedChatId: selectedChatId,
    );
    return LayoutBuilder(
      builder: (context, constraints) => ClipRect(
        clipBehavior: Clip.hardEdge,
        child: SizedBox(
          width: constraints.maxWidth,
          height: constraints.maxHeight,
          child: _stateDiagram,
        ),
      ),
    );
  }
}


/// Teks pesan bot: keterangan demo/engine dipisah jadi
/// paragraf sendiri bergaya subtitle warna sekunder,
/// bukan menempel di awal/akhir kalimat utama. Format
/// markdown sederhana dari backend (**[demo]**, **tebal**)
/// dibersihkan di sini karena bubble tidak merender markdown.
Widget _messageText(BuildContext context, String raw, bool isUser) {
  if (isUser) return SelectableText(raw);
  var text = raw.trim();
  String? note;
  String? versi;
  if (text.startsWith('**[demo]**')) {
    text = text.substring('**[demo]**'.length).trim();
    note = 'Demo — jawaban sementara.';
  }
  final versiAt = text.indexOf('_Versi ');
  if (versiAt >= 0) {
    final versiNote = text.substring(versiAt).replaceAll('_', '').trim();
    text = text.substring(0, versiAt).trim();
    versi = versiNote;
  }
  final demoAt = text.indexOf('_Demo —');
  if (demoAt >= 0) {
    final demoNote = text
        .substring(demoAt)
        .replaceAll('_', '')
        .trim();
    text = text.substring(0, demoAt).trim();
    note = note == null ? demoNote : '$note $demoNote';
  }
  final engineAt = text.indexOf('Jawaban persyaratan yang resmi');
  final rincianAt = text.indexOf('Rincian persyaratan resminya');
  final splitAt = engineAt >= 0 ? engineAt : rincianAt;
  if (splitAt > 0) {
    final engineNote = text.substring(splitAt).trim();
    text = text.substring(0, splitAt).trim();
    note = note == null ? engineNote : '$note $engineNote';
  }
  text = text.replaceAll('**', '');
  final theme = Theme.of(context);
  if (note == null && versi == null) return SelectableText(text);
  return Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    mainAxisSize: MainAxisSize.min,
    children: [
      SelectableText(text),
      const SizedBox(height: 8),
      if (note != null)
        SelectableText(
          note,
          style: theme.textTheme.bodySmall?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
            fontStyle: FontStyle.italic,
          ),
        ),
      if (versi != null) ...[
        const SizedBox(height: 6),
        Align(
          alignment: Alignment.bottomRight,
          child: Text(
            versi,
            style: theme.textTheme.labelSmall?.copyWith(
              color: theme.colorScheme.onSurfaceVariant.withValues(alpha: 0.45),
            ),
          ),
        ),
      ],
    ],
  );
}

/// Skeleton shimmer saat transcript dimuat: bubble-bubble
/// abu-abu berdenyut, tanpa paket tambahan.
class _ChatShimmer extends StatefulWidget {
  const _ChatShimmer();

  @override
  State<_ChatShimmer> createState() => _ChatShimmerState();
}

class _ChatShimmerState extends State<_ChatShimmer>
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

  Widget _bubble(bool right, double width) {
    final scheme = Theme.of(context).colorScheme;
    return Align(
      alignment:
      right ? Alignment.centerRight : Alignment.centerLeft,
      child: FadeTransition(
        opacity: Tween<double>(begin: 0.35, end: 0.9)
            .animate(_controller),
        child: Container(
          width: width,
          height: 44,
          margin: const EdgeInsets.symmetric(vertical: 6),
          decoration: BoxDecoration(
            color: scheme.surfaceContainerHighest,
            borderRadius: BorderRadius.circular(12),
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(12),
      child: Column(
        children: [
          _bubble(false, 220),
          _bubble(true, 160),
          _bubble(false, 260),
          _bubble(true, 120),
        ],
      ),
    );
  }
}
