import 'package:graphview/GraphView.dart';
import 'package:material_ui/material_ui.dart';
import 'package:state_machine_viewer/circle_layout_algorithm.dart';
import 'package:state_machine_viewer/state_diagram.dart';
import 'package:state_machine_viewer/models/state_meta.dart';

class SubsystemGraph extends StatelessWidget{
  final List<StateMeta> states;
  const SubsystemGraph({
    super.key,
    required this.states,
  });

  Graph _makeGraph(){
    Graph result = Graph();
    Map<String, Node> nodeMap = {};
    for (StateMeta stateMeta in states){
      Node node = Node.Id(stateMeta.id);
      nodeMap.putIfAbsent(stateMeta.id, (){return node;});
    }
    int idx = 0;
    for (StateMeta stateMeta in states){
      idx++;
      Node? source = nodeMap[stateMeta.id];
      if (source != null) {
        for (String id in stateMeta.possibleNextStates){
          if (id != 'accept_message' && id != 'router_reply' ){
            Node? destination = nodeMap[id];
            if (destination != null) {
              result.addEdge(source!, destination!);
            }
          }
        }
      }
    }
    return result;
  }
  @override
  Widget build(BuildContext context) {
    final graph = Graph();
    Map<String, Node> nodeMap = {};
    Node? nodeStart;
    for (StateMeta stateMeta in states){
      if (stateMeta.id == "accept_message"){
        nodeStart = Node.Id(stateMeta.id);
        nodeMap.putIfAbsent(stateMeta.id, (){return nodeStart!;});
      } else {
        Node node = Node.Id(stateMeta.id);
        nodeMap.putIfAbsent(stateMeta.id, (){return node;});
      }
    }
    int idx = 0;
    for (StateMeta stateMeta in states){
      idx++;
      Node? source = nodeMap[stateMeta.id];
      if (source != null) {
        for (String id in stateMeta.possibleNextStates){
          if (id != 'accept_message' && id != 'router_reply' ){
            Node? destination = nodeMap[id];
            if (destination != null) {
              graph.addEdge(source!, destination!);
            }
          }
        }
      }
    }
    final algorithm = LeftAnchoredCircleAlgorithm(
      CircleLayoutConfiguration(
        radius: 160.0,
        reduceEdgeCrossing: true,
      ),
      null,
      targetNode: nodeStart!, // Node ini akan selalu berada di paling kiri
    );
    final configuration = SugiyamaConfiguration()
      ..nodeSeparation = 30
      ..levelSeparation = 60
      ..orientation = SugiyamaConfiguration.ORIENTATION_LEFT_RIGHT
      ..bendPointShape = CurvedBendPointShape(curveLength: 20);
    return InteractiveViewer(
      constrained: false,
      boundaryMargin: const EdgeInsets.all(300),
      minScale: 0.1,
      maxScale: 4.0,
      child: GraphView(
        graph: graph,
        algorithm: SugiyamaAlgorithm(configuration),
        paint: Paint()
          ..color = Colors.blueGrey
          ..strokeWidth = 1.5
          ..style = PaintingStyle.stroke,
        builder: (Node node) {
          final label = node.key!.value as String;
          return Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(8),
              border: Border.all(color: Colors.blueGrey.shade300),
            ),
            child: Text(label),
          );
        },
      ),
    );
  }
}