import 'package:material_ui/material_ui.dart';
import 'package:state_machine_viewer/widgets/state_context_diff_viewer.dart';

/// Panel kecil di bawah diagram: info state terpilih pada
/// giliran chat terpilih (default giliran terakhir).
class StateInfoPanel extends StatelessWidget {
  const StateInfoPanel({
    super.key,
    required this.stateId,
    required this.status,
    this.chatReceivedAt,
    this.startedAt,
    this.completedAt,
    this.contextChanges = const {},
    this.contextBefore = const {},
    this.contextAfter = const {},
  });

  final String stateId;
  final String status;
  final DateTime? chatReceivedAt;
  final DateTime? startedAt;
  final DateTime? completedAt;
  final Map<String, (dynamic, dynamic)> contextChanges;
  final Map<String, (dynamic, dynamic)> contextBefore;
  final Map<String, (dynamic, dynamic)> contextAfter;

  String _time(DateTime? value) {
    if (value == null) return '-';
    final local = value.toLocal();
    String two(int n) => n.toString().padLeft(2, '0');
    final ms = local.millisecond.toString().padLeft(3, '0');
    return '${two(local.hour)}:${two(local.minute)}:${two(local.second)}.$ms';
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final duration = (startedAt != null && completedAt != null)
        ? completedAt!.difference(startedAt!).inMilliseconds
        : null;
    return Card(
      child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                '$stateId  $status${duration == null ? '' : '  ${duration}ms'}',
                style: theme.textTheme.titleSmall,
              ),
              const SizedBox(height: 8),
              Text('Chat diterima server: ${_time(chatReceivedAt)}'),
              Text('State mulai: ${_time(startedAt)}'),
              Text('State selesai: ${_time(completedAt)}'),

              // StateContextDiffList(previousContext: contextBefore, currentContext: contextAfter),
              // if (contextChanges.isNotEmpty) ...[
              //   const SizedBox(height: 8),
              //   Text('Perubahan context', style: theme.textTheme.labelLarge),
              //   // for (final entry in contextChanges.entries)
              //   // Text('${entry.key}: ${entry.value.$1 ?? '-'} → ${entry.value.$2 ?? '-'}'),
              //   //   Text('${entry.key}: ${entry.value.$1 ?? '-'} → ${entry.value.$2 ?? '-'}', maxLines: 3,),
              // ],
            ],
          ),
      ),
    );
  }
}

void diff(String path, dynamic a, dynamic b, Map<String, (dynamic, dynamic)> out) {
  if (a is Map && b is Map) {
    for (final key in {...a.keys, ...b.keys}) {
      diff(path.isEmpty ? '$key' : '$path.$key', a[key], b[key], out);
    }
  } else if ('$a' != '$b') {
    out[path] = (a, b);
  }
}

Map<K, (dynamic oldVal, dynamic newVal)> diffMaps<K>(
    Map<K, dynamic> oldMap,
    Map<K, dynamic> newMap,
    ) {
  final keys = {...oldMap.keys, ...newMap.keys};
  final changes = <K, (dynamic, dynamic)>{};

  for (final k in keys) {
    final hasOld = oldMap.containsKey(k);
    final hasNew = newMap.containsKey(k);
    if (!hasOld || !hasNew || oldMap[k] != newMap[k]) {
      changes[k] = (hasOld ? oldMap[k] : null, hasNew ? newMap[k] : null);
    }
  }
  return changes;
}
