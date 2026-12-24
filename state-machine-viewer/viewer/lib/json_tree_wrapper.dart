import 'dart:convert';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
// Import file tempat JsonTreeView & JsonDiffView Anda berada

class JsonTreeMaterialWrapper extends StatelessWidget {
  const JsonTreeMaterialWrapper({
    super.key,
    required this.child,
    this.rawJsonForCopy,
    this.title,
    this.maxHeight = 400,
    this.padding = const EdgeInsets.all(12),
  });

  /// Isi dengan JsonTreeView(value: ...) atau JsonDiffView(before: ..., after: ...)
  final Widget child;

  /// Opsional: kirim data JSON (Map/List/String) jika ingin menampilkan tombol salin
  final dynamic rawJsonForCopy;
  final String? title;
  final double maxHeight;
  final EdgeInsetsGeometry padding;

  String get _formattedJson {
    if (rawJsonForCopy is String) {
      try {
        return const JsonEncoder.withIndent('  ')
            .convert(jsonDecode(rawJsonForCopy as String));
      } catch (_) {
        return rawJsonForCopy as String;
      }
    }
    return const JsonEncoder.withIndent('  ').convert(rawJsonForCopy);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;

    return Material(
      color: colorScheme.surfaceContainerLowest,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: colorScheme.outlineVariant),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (title != null || rawJsonForCopy != null) ...[
            Container(
              color: colorScheme.surfaceContainerHighest,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              child: Row(
                children: [
                  Icon(Icons.data_object, size: 16, color: colorScheme.primary),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      title ?? 'JSON',
                      style: theme.textTheme.labelLarge?.copyWith(
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                  if (rawJsonForCopy != null)
                    IconButton(
                      tooltip: 'Salin JSON',
                      icon: const Icon(Icons.copy, size: 16),
                      onPressed: () {
                        Clipboard.setData(ClipboardData(text: _formattedJson));
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(
                            content: Text('JSON disalin'),
                            duration: Duration(seconds: 2),
                          ),
                        );
                      },
                    ),
                ],
              ),
            ),
            const Divider(height: 1),
          ],
          ConstrainedBox(
            constraints: BoxConstraints(maxHeight: maxHeight),
            child: SingleChildScrollView(
              padding: padding,
              child: SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                // IntrinsicWidth mencegah Flexible(SelectableText) error di dalam Row(mainAxisSize.min)
                child: IntrinsicWidth(child: child),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
