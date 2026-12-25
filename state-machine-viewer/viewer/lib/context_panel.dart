import 'package:material_ui/material_ui.dart';

import 'json_tree.dart';

/// Panel context terakhir conversation aktif.
///
/// Diisi dari event stream viewer:
/// - `active_snapshot`: context + last_reply saat conversation
///   dipilih.
/// - `reply_sent`: setiap reply terkirim ke user, membawa teks
///   reply dan context terakhir conversation.
///
/// Ini pengganti reply debug di chat: context dilihat di viewer,
/// bubble user bersih.
class ContextPanel extends StatelessWidget {
  const ContextPanel({
    super.key,
    required this.contextData,
    this.lastReplyText,
    this.currentStateId,
    this.onCollapse,
  });

  /// Context terakhir conversation (Map dari event stream).
  final Map<String, dynamic> contextData;

  /// Teks reply terakhir yang terkirim ke user, kalau ada.
  final String? lastReplyText;

  /// State terakhir conversation, untuk judul panel.
  final String? currentStateId;

  /// Lipat panel; tombolnya di header panel sendiri.
  final VoidCallback? onCollapse;

  String _slotText(dynamic value) {
    if (value is Map) {
      if (value.isEmpty) return '-';
      return value.entries
          .map((e) => '${e.key}: ${e.value}')
          .join(', ');
    }
    if (value is List) {
      return value.isEmpty ? '-' : value.join(', ');
    }
    return '${value ?? '-'}';
  }

  Widget _summaryRow(
    BuildContext context,
    String label,
    String value,
  ) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 92,
            child: Text(
              label,
              style: TextStyle(
                fontSize: 12,
                color:
                    Theme.of(context).colorScheme.onSurfaceVariant,
              ),
            ),
          ),
          Expanded(
            child: SelectableText(
              value,
              style: const TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.data_object, size: 18),
                const SizedBox(width: 8),
                const Text(
                  'Context terakhir',
                  style: TextStyle(fontWeight: FontWeight.w600),
                ),
                if (currentStateId != null) ...[
                  const SizedBox(width: 8),
                  Flexible(
                    child: Text(
                      currentStateId!,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: 11,
                        color: Theme.of(context)
                            .colorScheme
                            .onSurfaceVariant,
                      ),
                    ),
                  ),
                ],
                const Spacer(),
                if (onCollapse != null)
                  IconButton(
                    icon: const Icon(Icons.chevron_right),
                    tooltip: 'Sembunyikan context',
                    onPressed: onCollapse,
                  ),
              ],
            ),
            if (contextData.isEmpty) ...[
              const SizedBox(height: 16),
              const _ContextShimmer(),
            ],
            if (lastReplyText != null &&
                lastReplyText!.isNotEmpty) ...[
              const SizedBox(height: 8),
              const Text(
                'Reply terakhir terkirim:',
                style: TextStyle(fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 4),
              SelectableText(lastReplyText!),
            ],
            if (contextData.isNotEmpty) ...[
              const SizedBox(height: 12),
              _summaryRow(
                context,
                'Intent',
                '${contextData['active_intent'] ?? (contextData['last_task'] as Map?)?['intent'] ?? (contextData['intent_classification'] as Map?)?['intent'] ?? '-'}',
              ),
              _summaryRow(
                context,
                'Action',
                '${(contextData['dialogue_act'] as Map?)?['action'] ?? '-'}',
              ),
              _summaryRow(
                context,
                'Slot terisi',
                _slotText((contextData['filled_slots'] as Map?)?.isNotEmpty == true ? contextData['filled_slots'] : (contextData['last_task'] as Map?)?['slots']),
              ),
              _summaryRow(
                context,
                'Slot kurang',
                _slotText(contextData['missing_slots']),
              ),
            ],
            const Divider(height: 24),
            Expanded(
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: SingleChildScrollView(
                  scrollDirection: Axis.vertical,
                  child: JsonTreeView(value: contextData),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}


/// Shimmer panel context selagi context belum siap ditampilkan.
class _ContextShimmer extends StatefulWidget {
  const _ContextShimmer();

  @override
  State<_ContextShimmer> createState() => _ContextShimmerState();
}

class _ContextShimmerState extends State<_ContextShimmer>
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
    Widget bar(double width) => Container(
          height: 13,
          width: width,
          margin: const EdgeInsets.only(bottom: 12),
          decoration: BoxDecoration(
            color: base,
            borderRadius: BorderRadius.circular(6),
          ),
        );
    return AnimatedBuilder(
      animation: _controller,
      builder: (context, child) => Opacity(
        opacity: 0.35 + 0.4 * _controller.value,
        child: child,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [bar(180), bar(260), bar(220), bar(300)],
      ),
    );
  }
}
