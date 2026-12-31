import 'package:material_ui/material_ui.dart';
import 'package:graphview/GraphView.dart';
import 'package:state_machine_viewer/state_diagram.dart';
import 'package:state_machine_viewer/models/state_meta.dart';


class ExpandableSubGraphView extends StatelessWidget {
  final List<StateMeta> states;

  ExpandableSubGraphView({
    super.key,
    required this.states,
  });

  final SugiyamaConfiguration _config = SugiyamaConfiguration()
    ..nodeSeparation = 30
    ..levelSeparation = 50
    ..orientation = SugiyamaConfiguration.ORIENTATION_TOP_BOTTOM;

  // Melacak parent ID mana saja yang sedang di-expand
  final ValueNotifier<Set<String>> _expandedParents = ValueNotifier<Set<String>>({});

  void _toggleParent(String parentId) {
    final next = Set<String>.from(_expandedParents.value);
    if (next.contains(parentId)) {
      next.remove(parentId);
    } else {
      next.add(parentId);
    }
    _expandedParents.value = next;
  }

  /// Membangun Graph dari List<StateMeta> berdasarkan parent yang sedang expanded
  _BuiltGraphData _buildGraphData(Set<String> expandedIds) {
    final graph = Graph()..isTree = false;
    final stateMap = {for (final s in states) s.id: s};

    // Kelompokkan child berdasarkan parent ID
    final Map<String, List<StateMeta>> childrenByParent = {};
    for (final s in states) {
      if (s.parent != null && s.parent!.isNotEmpty) {
        childrenByParent.putIfAbsent(s.parent!, () => []).add(s);
      }
    }

    // Helper: menentukan ID node yang tampil di layar (jika parent collapsed, arahkan ke parent)
    String? resolveVisibleId(String rawId) {
      final meta = stateMap[rawId];
      if (meta == null) return null;

      final parentId = meta.parent;
      if (parentId != null && parentId.isNotEmpty && !expandedIds.contains(parentId)) {
        return parentId;
      }
      return rawId;
    }

    // Kumpulkan semua ID yang harus dirender saat ini
    final Set<String> visibleIds = {};
    for (final s in states) {
      final resolved = resolveVisibleId(s.id);
      if (resolved != null) {
        visibleIds.add(resolved);
      }
    }

    // Daftarkan semua Node ke Graph (penting jika ada node tanpa edge)
    final Map<String, Node> nodeObjects = {
      for (final id in visibleIds) id: Node.Id(id),
    };
    for (final node in nodeObjects.values) {
      graph.addNode(node);
    }

    // Hindari duplikasi edge saat beberapa child collapsed ke parent yang sama
    final Set<String> addedEdges = {};
    void addUniqueEdge(String fromId, String toId) {
      if (fromId == toId) return; // Abaikan self-loop internal saat collapsed
      final edgeKey = '$fromId->$toId';
      if (addedEdges.add(edgeKey) &&
          nodeObjects.containsKey(fromId) &&
          nodeObjects.containsKey(toId)) {
        graph.addEdge(nodeObjects[fromId]!, nodeObjects[toId]!);
      }
    }

    // 1. Jika parent di-expand, hubungkan parent ke child-nya agar terstruktur dalam layer
    for (final parentId in expandedIds) {
      final children = childrenByParent[parentId] ?? [];
      for (final child in children) {
        addUniqueEdge(parentId, child.id);
      }
    }

    // 2. Petakan semua transisi possibleNextStates
    for (final s in states) {
      final fromVisible = resolveVisibleId(s.id);
      if (fromVisible == null) continue;

      for (final nextId in s.possibleNextStates) {
        final toVisible = resolveVisibleId(nextId);
        if (toVisible == null) continue;

        addUniqueEdge(fromVisible, toVisible);
      }
    }

    return _BuiltGraphData(
      graph: graph,
      stateMap: stateMap,
      childrenByParent: childrenByParent,
    );
  }

  @override
  Widget build(BuildContext context) {
    return InteractiveViewer(
      constrained: false,
      boundaryMargin: const EdgeInsets.all(100),
      minScale: 0.2,
      maxScale: 2.5,
      child: ValueListenableBuilder<Set<String>>(
        valueListenable: _expandedParents,
        builder: (context, expandedIds, _) {
          final data = _buildGraphData(expandedIds);
          final stateKey = (expandedIds.toList()..sort()).join(',');

          return GraphView.builder(
            key: ValueKey<String>(stateKey),
            graph: data.graph,
            algorithm: SugiyamaAlgorithm(_config),
            builder: (Node node) {
              final id = node.key?.value as String;
              final meta = data.stateMap[id]!;
              final children = data.childrenByParent[id] ?? [];
              final hasChildren = children.isNotEmpty;
              final isExpanded = expandedIds.contains(id);

              return _buildNodeCard(
                meta: meta,
                childCount: children.length,
                hasChildren: hasChildren,
                isExpanded: isExpanded,
              );
            },
          );
        },
      ),
    );
  }

  Widget _buildNodeCard({
    required StateMeta meta,
    required int childCount,
    required bool hasChildren,
    required bool isExpanded,
  }) {
    final isChild = meta.parent != null && meta.parent!.isNotEmpty;

    final Color borderColor = meta.isInitial
        ? Colors.green
        : hasChildren
        ? Colors.indigo
        : isChild
        ? Colors.teal
        : Colors.grey.shade500;

    final Color bgColor = meta.isInitial
        ? Colors.green.shade50
        : hasChildren
        ? (isExpanded ? Colors.indigo.shade100 : Colors.indigo.shade50)
        : isChild
        ? Colors.teal.shade50
        : Colors.white;

    return InkWell(
      onTap: hasChildren ? () => _toggleParent(meta.id) : null,
      borderRadius: BorderRadius.circular(8),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        decoration: BoxDecoration(
          color: bgColor,
          border: Border.all(color: borderColor, width: meta.isInitial ? 2 : 1.5),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (meta.isInitial) ...[
              const Icon(Icons.play_circle_fill, size: 16, color: Colors.green),
              const SizedBox(width: 6),
            ],
            Text(
              meta.name,
              style: TextStyle(
                fontWeight: FontWeight.w600,
                color: hasChildren ? Colors.indigo.shade900 : Colors.black87,
              ),
            ),
            if (hasChildren) ...[
              const SizedBox(width: 6),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: Colors.indigo.withValues(alpha: 0.15),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  '$childCount',
                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold),
                ),
              ),
              const SizedBox(width: 4),
              Icon(
                isExpanded ? Icons.unfold_less : Icons.unfold_more,
                size: 18,
                color: Colors.indigo,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _BuiltGraphData {
  final Graph graph;
  final Map<String, StateMeta> stateMap;
  final Map<String, List<StateMeta>> childrenByParent;

  _BuiltGraphData({
    required this.graph,
    required this.stateMap,
    required this.childrenByParent,
  });
}
