import 'package:graphview/GraphView.dart';
import 'package:listen/src/listen.dart';
import 'package:material_ui/material_ui.dart';
import 'package:state_machine_viewer/state_diagram.dart';
import 'package:state_machine_viewer/models/state_meta.dart';

class DagView extends StatelessWidget {
  final List<StateMeta> states;
  DagView({super.key, required this.states});

  final _graph = Graph();
  // Outer nodes
  final Node _startNode = Node.Id('start');
  final Node _endNode = Node.Id('end');

  // Collapsed summary node
  final Node _summaryNode = Node.Id('subgraph_summary');

  // Expanded subgraph internal nodes
  final Node _subA = Node.Id('sub_a');
  final Node _subB = Node.Id('sub_b');
  final Node _subC = Node.Id('sub_c');

  final ValueNotifier<bool> _isExpanded = ValueNotifier<bool>(false);

  void _initCollapsedGraph() {
    if (_graph.nodes.isNotEmpty) return;
    _graph.addEdge(_startNode, _summaryNode);
    _graph.addEdge(_summaryNode, _endNode);
  }
  Widget _buildSummaryCard(String nodeId) {
    _initCollapsedGraph();
    return InkWell(
      // onTap: _toggleSubgraph,
      borderRadius: BorderRadius.circular(8),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        decoration: BoxDecoration(
          color: Colors.indigo.shade50,
          border: Border.all(color: Colors.indigo, width: 1.5),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.unfold_more, size: 18, color: Colors.indigo),
            SizedBox(width: 6),
            Text(
              nodeId,
              style: TextStyle(fontWeight: FontWeight.w600, color: Colors.indigo),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final config = SugiyamaConfiguration()
      ..nodeSeparation = 30
      ..levelSeparation = 60
      ..orientation = SugiyamaConfiguration.ORIENTATION_LEFT_RIGHT
      ..bendPointShape = CurvedBendPointShape(curveLength: 20);
    return ValueListenableBuilder<bool>(
      valueListenable: _isExpanded,
      builder: (context, expanded, _) {
        _initCollapsedGraph();
        return InteractiveViewer(
          constrained: false,
          boundaryMargin: const EdgeInsets.all(200),
          minScale: 0.1,
          maxScale: 4.0,
          child: GraphView(
            graph: _graph,
            algorithm: SugiyamaAlgorithm(config),
            paint: Paint()
              ..color = Colors.blueGrey
              ..strokeWidth = 1.5
              ..style = PaintingStyle.stroke,
            builder: (Node node) {
              final label = node.key!.value as String;
              return _buildSummaryCard(label);
            },
          ),
        );
      }
    );
  }
}
