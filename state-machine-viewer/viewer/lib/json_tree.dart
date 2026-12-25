import 'package:material_ui/material_ui.dart';

/// Generic JSON tree: renders any JSON shape without knowing what
/// the fields mean. Objects and arrays expand/collapse; scalars are
/// colored by type. Used for conversation context, history results,
/// and anything else the state manager returns.
class JsonTreeView extends StatelessWidget {
  const JsonTreeView({super.key, required this.value});

  final dynamic value;

  @override
  Widget build(BuildContext context) {
    return _JsonNode(label: null, value: value, depth: 0);
  }
}

class _JsonNode extends StatefulWidget {
  const _JsonNode({
    required this.label,
    required this.value,
    required this.depth,
    this.markerColor,
    this.strikethrough = false,
  });

  final String? label;
  final dynamic value;
  final int depth;

  /// Colored dot shown before the label (used by the diff view).
  final Color? markerColor;
  final bool strikethrough;

  @override
  State<_JsonNode> createState() => _JsonNodeState();
}

class _JsonNodeState extends State<_JsonNode> {
  // Dua level pertama terbuka bawaan: panel context
  // langsung terbaca tanpa klik satu-satu.
  late bool _expanded = widget.depth < 2;

  bool get _isBranch => widget.value is Map || widget.value is List;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final indent = EdgeInsets.only(left: widget.depth * 16.0);

    if (!_isBranch) {
      return Padding(
        padding: indent,
        child: _leafRow(theme),
      );
    }

    final entries = _entries();
    return Padding(
      padding: indent,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          InkWell(
            onTap: () => setState(() => _expanded = !_expanded),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (widget.markerColor != null) ...[
                  _dot(widget.markerColor!),
                  const SizedBox(width: 6),
                ],
                Icon(
                  _expanded ? Icons.expand_more : Icons.chevron_right,
                  size: 18,
                ),
                if (widget.label != null)
                  Text(
                    '${widget.label}: ',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                Text(
                  widget.value is Map
                      ? '{${entries.length}}'
                      : '[${entries.length}]',
                  style: TextStyle(color: theme.colorScheme.outline),
                ),
              ],
            ),
          ),
          if (_expanded)
            for (final entry in entries)
              _JsonNode(
                label: entry.key,
                value: entry.value,
                depth: widget.depth + 1,
              ),
        ],
      ),
    );
  }

  List<MapEntry<String, dynamic>> _entries() {
    final value = widget.value;
    if (value is Map) {
      return value.entries
          .map((e) => MapEntry('${e.key}', e.value))
          .toList();
    }
    final list = value as List;
    return [
      for (var i = 0; i < list.length; i++) MapEntry('$i', list[i]),
    ];
  }

  Widget _leafRow(ThemeData theme) {
    final value = widget.value;
    final Color color;
    final String text;
    if (value == null) {
      color = theme.colorScheme.outline;
      text = 'null';
    } else if (value is bool) {
      color = Colors.purple;
      text = '$value';
    } else if (value is num) {
      color = Colors.blue;
      text = '$value';
    } else {
      color = Colors.green.shade800;
      text = '"$value"';
    }

    final style = TextStyle(
      color: color,
      decoration:
          widget.strikethrough ? TextDecoration.lineThrough : null,
    );

    return Row(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (widget.markerColor != null) ...[
          Padding(
            padding: const EdgeInsets.only(top: 5),
            child: _dot(widget.markerColor!),
          ),
          const SizedBox(width: 6),
        ],
        if (widget.label != null)
          Text(
            '${widget.label}: ',
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
        Flexible(child: SelectableText(text, style: style)),
      ],
    );
  }

  Widget _dot(Color color) {
    return Container(
      width: 8,
      height: 8,
      decoration: BoxDecoration(color: color, shape: BoxShape.circle),
    );
  }
}

/// Generic diff between two JSON values (context_before vs
/// context_after): added keys get a green dot, changed keys orange,
/// removed keys red with strikethrough. Nested objects are compared
/// recursively; anything else is compared by equality.
class JsonDiffView extends StatelessWidget {
  const JsonDiffView({super.key, required this.before, required this.after});

  final dynamic before;
  final dynamic after;

  @override
  Widget build(BuildContext context) {
    return _diffNode(null, before, after, 0);
  }

  Widget _diffNode(
    String? label,
    dynamic beforeValue,
    dynamic afterValue,
    int depth,
  ) {
    if (beforeValue is Map && afterValue is Map) {
      final keys = <String>{
        ...beforeValue.keys.map((k) => '$k'),
        ...afterValue.keys.map((k) => '$k'),
      }.toList()
        ..sort();
      return Padding(
        padding: EdgeInsets.only(left: depth * 16.0),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (label != null)
              Text(
                '$label:',
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
            for (final key in keys)
              _diffChild(key, beforeValue, afterValue, depth),
          ],
        ),
      );
    }

    final changed = !_deepEquals(beforeValue, afterValue);
    return _JsonNode(
      label: label,
      value: afterValue,
      depth: depth,
      markerColor: changed ? Colors.orange : null,
    );
  }

  Widget _diffChild(
    String key,
    Map<dynamic, dynamic> beforeMap,
    Map<dynamic, dynamic> afterMap,
    int depth,
  ) {
    final inBefore = beforeMap.containsKey(key);
    final inAfter = afterMap.containsKey(key);

    if (inBefore && !inAfter) {
      return _JsonNode(
        label: key,
        value: beforeMap[key],
        depth: depth + 1,
        markerColor: Colors.red,
        strikethrough: true,
      );
    }
    if (!inBefore && inAfter) {
      return _JsonNode(
        label: key,
        value: afterMap[key],
        depth: depth + 1,
        markerColor: Colors.green,
      );
    }
    return _diffNode(key, beforeMap[key], afterMap[key], depth + 1);
  }

  bool _deepEquals(dynamic a, dynamic b) {
    if (a is Map && b is Map) {
      if (a.length != b.length) return false;
      for (final key in a.keys) {
        if (!b.containsKey(key) || !_deepEquals(a[key], b[key])) {
          return false;
        }
      }
      return true;
    }
    if (a is List && b is List) {
      if (a.length != b.length) return false;
      for (var i = 0; i < a.length; i++) {
        if (!_deepEquals(a[i], b[i])) return false;
      }
      return true;
    }
    return a == b;
  }
}
