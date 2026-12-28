import 'package:material_ui/material_ui.dart';

/// Panel chat satu conversation, menggantikan daftar conversation
/// di panel kiri. Tombol back kembali ke daftar.
///
/// Isi transcript dari GET /conversations/{id}/chat (pesan user +
/// reply bot per chat_id). Reply baru masuk lewat event
/// reply_sent di stream viewer; halaman induk yang memuat ulang
/// transcript-nya lalu meneruskannya ke sini.
class ChatPanel extends StatefulWidget {
  const ChatPanel({
    super.key,
    required this.title,
    required this.items,
    required this.suggestedChatId,
    required this.onBack,
    required this.onSend,
    this.onRetry,
    this.loading = false,
  });

  final String title;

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

  @override
  State<ChatPanel> createState() => _ChatPanelState();
}

class _ChatPanelState extends State<ChatPanel> {
  final TextEditingController _textController =
      TextEditingController();
  final TextEditingController _chatIdController =
      TextEditingController();
  final ScrollController _scrollController = ScrollController();
  bool _sending = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _chatIdController.text = '${widget.suggestedChatId}';
  }

  @override
  void didUpdateWidget(ChatPanel oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.suggestedChatId != oldWidget.suggestedChatId) {
      _chatIdController.text = '${widget.suggestedChatId}';
    }
    if (widget.items.length != oldWidget.items.length) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (_scrollController.hasClients) {
          _scrollController.jumpTo(
            _scrollController.position.maxScrollExtent,
          );
        }
      });
    }
  }

  @override
  void dispose() {
    _textController.dispose();
    _chatIdController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final text = _textController.text.trim();
    final chatId = int.tryParse(_chatIdController.text.trim());
    if (text.isEmpty || chatId == null || _sending) return;
    setState(() {
      _sending = true;
      _error = null;
    });
    final error = await widget.onSend(chatId, text);
    if (!mounted) return;
    setState(() {
      _sending = false;
      _error = error;
      if (error == null) _textController.clear();
    });
  }

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            IconButton(
              tooltip: 'Kembali ke daftar conversation',
              onPressed: widget.onBack,
              icon: const Icon(Icons.arrow_back),
            ),
            Expanded(
              child: Text(
                widget.title,
                maxLines: 2,
                softWrap: true,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.bold,
                ),
              ),
            ),
            if (widget.onRetry != null)
              FilledButton.tonalIcon(
                onPressed: () async {
                  final error = await widget.onRetry!();
                  if (!mounted) return;
                  setState(() => _error = error);
                },
                icon: const Icon(Icons.refresh),
                label: const Text('Coba lagi'),
              ),
          ],
        ),
        const Divider(),
        Expanded(
          child: widget.loading && widget.items.isEmpty
              ? const _ChatShimmer()
              : widget.items.isEmpty
                  ? const Center(
                      child:
                          Text('Belum ada pesan. Kirim pesan pertama.'),
                    )
              : ListView.builder(
                  controller: _scrollController,
                  padding: const EdgeInsets.fromLTRB(12, 28, 12, 12),
                  itemCount: widget.items.length,
                  itemBuilder: (context, index) {
                    final item = widget.items[index];
                    final isUser = item['sender'] == 'user';
                    return Align(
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
                        decoration: BoxDecoration(
                          color: isUser
                              ? colors.primaryContainer
                              : colors.surfaceContainerHighest,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: _messageText(context, '${item['text'] ?? ''}', isUser),
                      ),
                    );
                  },
                ),
        ),
        if (widget.items.isNotEmpty &&
            widget.items.last['sender'] == 'user')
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
                  onPressed: _sending ? null : _send,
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
                  controller: _chatIdController,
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
                  controller: _textController,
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
