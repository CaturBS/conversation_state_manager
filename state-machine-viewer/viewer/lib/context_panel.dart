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
                    child: Chip(
                      label: Text(
                        currentStateId!,
                        overflow: TextOverflow.ellipsis,
                      ),
                      visualDensity: VisualDensity.compact,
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
                child: JsonTreeView(value: contextData),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
