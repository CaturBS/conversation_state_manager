import 'dart:convert';
import 'package:collection/collection.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

enum DiffStatus { added, removed, modified, unchanged }

class ContextDiffEntry {
  final String key;
  final dynamic beforeValue;
  final dynamic afterValue;
  final DiffStatus status;

  ContextDiffEntry({
    required this.key,
    this.beforeValue,
    this.afterValue,
    required this.status,
  });
}

class StateContextDiffList extends StatefulWidget {
  final Map<String, dynamic> previousContext;
  final Map<String, dynamic> currentContext;
  final double maxHeight;

  const StateContextDiffList({
    super.key,
    required this.previousContext,
    required this.currentContext,
    this.maxHeight = 500,
  });

  @override
  State<StateContextDiffList> createState() => _StateContextDiffListState();
}

class _StateContextDiffListState extends State<StateContextDiffList> {
  final ValueNotifier<bool> _showOnlyChanges = ValueNotifier<bool>(true);
  final _equality = const DeepCollectionEquality();

  List<ContextDiffEntry> _computeDiffs() {
    final allKeys = {
      ...widget.previousContext.keys,
      ...widget.currentContext.keys,
    };

    return allKeys.map((key) {
      final hasPrev = widget.previousContext.containsKey(key);
      final hasCurr = widget.currentContext.containsKey(key);
      final prevVal = widget.previousContext[key];
      final currVal = widget.currentContext[key];

      DiffStatus status;
      if (!hasPrev && hasCurr) {
        status = DiffStatus.added;
      } else if (hasPrev && !hasCurr) {
        status = DiffStatus.removed;
      } else if (!_equality.equals(prevVal, currVal)) {
        status = DiffStatus.modified;
      } else {
        status = DiffStatus.unchanged;
      }

      return ContextDiffEntry(
        key: key,
        beforeValue: prevVal,
        afterValue: currVal,
        status: status,
      );
    }).toList();
  }

  String _formatValue(dynamic value) {
    if (value == null) return 'null';
    if (value is Map || value is List) {
      return const JsonEncoder.withIndent('  ').convert(value);
    }
    return value.toString();
  }

  Color _statusColor(DiffStatus status) {
    switch (status) {
      case DiffStatus.added:
        return Colors.green;
      case DiffStatus.removed:
        return Colors.red;
      case DiffStatus.modified:
        return Colors.orange;
      case DiffStatus.unchanged:
        return Colors.grey;
    }
  }

  Widget _buildJsonBox({
    required String label,
    required String content,
    required Color accentColor,
  }) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: accentColor.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: accentColor.withValues(alpha: 0.3)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(
                label,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.bold,
                  color: accentColor,
                ),
              ),
              InkWell(
                onTap: () {
                  Clipboard.setData(ClipboardData(text: content));
                  ScaffoldMessenger.maybeOf(context)?.showSnackBar(
                    SnackBar(
                      content: Text('$label disalin ke clipboard'),
                      duration: const Duration(seconds: 1),
                    ),
                  );
                },
                child: Icon(Icons.copy, size: 14, color: accentColor),
              ),
            ],
          ),
          const SizedBox(height: 6),
          SelectableText(
            content,
            style: const TextStyle(
              fontFamily: 'monospace',
              fontSize: 12.5,
            ),
          ),
        ],
      ),
    );
  }

  @override
  void dispose() {
    _showOnlyChanges.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final allDiffs = _computeDiffs();
    final theme = Theme.of(context);

    return ConstrainedBox(
      constraints: BoxConstraints(maxHeight: widget.maxHeight),
      child: Material(
        color: theme.colorScheme.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
          side: BorderSide(color: theme.dividerColor),
        ),
        clipBehavior: Clip.antiAlias,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ValueListenableBuilder<bool>(
              valueListenable: _showOnlyChanges,
              builder: (context, onlyChanges, _) {
                return SwitchListTile(
                  dense: true,
                  title: const Text(
                    'Hanya tampilkan key yang berubah',
                    style: TextStyle(fontWeight: FontWeight.w600),
                  ),
                  value: onlyChanges,
                  onChanged: (val) => _showOnlyChanges.value = val,
                );
              },
            ),
            const Divider(height: 1),
            Flexible(
              child: ValueListenableBuilder<bool>(
                valueListenable: _showOnlyChanges,
                builder: (context, onlyChanges, _) {
                  final visibleDiffs = onlyChanges
                      ? allDiffs
                          .where((d) => d.status != DiffStatus.unchanged)
                          .toList()
                      : allDiffs;

                  if (visibleDiffs.isEmpty) {
                    return const Padding(
                      padding: EdgeInsets.all(16.0),
                      child: Text(
                        'Tidak ada perubahan context pada transisi ini.',
                      ),
                    );
                  }

                  return ListView.separated(
                    shrinkWrap: true,
                    padding: const EdgeInsets.all(12),
                    itemCount: visibleDiffs.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 10),
                    itemBuilder: (context, index) {
                      final entry = visibleDiffs[index];
                      final badgeColor = _statusColor(entry.status);

                      return Card(
                        elevation: 0,
                        color: theme.colorScheme.surfaceContainerLow,
                        margin: EdgeInsets.zero,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(8),
                          side: BorderSide(
                            color: theme.dividerColor.withValues(alpha: 0.5),
                          ),
                        ),
                        child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Expanded(
                                    child: Text(
                                      entry.key,
                                      style: const TextStyle(
                                        fontWeight: FontWeight.bold,
                                        fontSize: 15,
                                      ),
                                    ),
                                  ),
                                  Container(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 8,
                                      vertical: 3,
                                    ),
                                    decoration: BoxDecoration(
                                      color: badgeColor.withValues(alpha: 0.15),
                                      borderRadius: BorderRadius.circular(12),
                                    ),
                                    child: Text(
                                      entry.status.name.toUpperCase(),
                                      style: TextStyle(
                                        fontSize: 11,
                                        fontWeight: FontWeight.bold,
                                        color: badgeColor,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 10),
                              if (entry.status != DiffStatus.added)
                                _buildJsonBox(
                                  label: 'PREVIOUS STATE',
                                  content: _formatValue(entry.beforeValue),
                                  accentColor:
                                      entry.status == DiffStatus.unchanged
                                          ? Colors.grey
                                          : Colors.red,
                                ),
                              if (entry.status == DiffStatus.modified)
                                const Padding(
                                  padding: EdgeInsets.symmetric(vertical: 4),
                                  child: Center(
                                    child: Icon(
                                      Icons.arrow_downward,
                                      size: 16,
                                      color: Colors.grey,
                                    ),
                                  ),
                                ),
                              if (entry.status != DiffStatus.removed &&
                                  entry.status != DiffStatus.unchanged)
                                _buildJsonBox(
                                  label: 'CURRENT STATE',
                                  content: _formatValue(entry.afterValue),
                                  accentColor: Colors.green,
                                ),
                            ],
                          ),
                        ),
                      );
                    },
                  );
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}
