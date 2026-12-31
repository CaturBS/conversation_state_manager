import 'package:material_ui/material_ui.dart';
import 'package:graphview/GraphView.dart';
import 'package:state_machine_viewer/models/history_entry.dart';
import 'package:state_machine_viewer/state_info_panel.dart';
import 'package:state_machine_viewer/widgets/state_context_diff_viewer.dart';

import 'models/state_meta.dart';

/// Satu panggilan state dari history, untuk panel jejak di bawah graph.
class StateExecution {
  StateExecution({required this.stateId, this.status});

  factory StateExecution.fromJson(Map<String, dynamic> json) {
    return StateExecution(
      stateId: '${json['state_id']}',
      status: json['status'] as String?,
    );
  }

  final String stateId;
  final String? status;
}

/// Diagram dua level: pertama kotak subsistem (parent), klik satu
/// kotak untuk melihat state anggotanya (child), tombol back untuk
/// kembali. Node interface digambar sebagai titik besar berlabel
/// subsistem tujuannya. Di bawah graph ada panel jejak panggilan
/// yang ringkas, nama state saja berurutan.
class StateDiagram extends StatefulWidget {
  StateDiagram({
    super.key,
    required this.states,
    required this.history,
    this.selectedChatId = -1,
  });

  List<HistoryEntry> history;
  final List<StateMeta> states;
  int selectedChatId;

  @override
  State<StateDiagram> createState() => _StateDiagramState();
}

class _StateDiagramState extends State<StateDiagram> {
  String? _selectedSubsystem;
  String? _highlightedStateId;
  Set<String> _subsystemVisited = {};
  double _zoom = 1.0;
  List<HistoryEntry>? _selectedHistoryInTurn;
  ValueNotifier<HistoryEntry?> _selectedHistoryItemNotifier = ValueNotifier(null);

  Map<String, StateMeta> get _byId => {for (final s in widget.states) s.id: s};

  List<String> get _subsystems {
    final seen = <String>{};
    for (final s in widget.states) {
      if (s.parent != null) seen.add(s.parent!);
    }
    return seen.toList()..sort();
  }

  void _setHistorySelected() async {
    List<HistoryEntry> selectedHistoryInTurn = [];
    if (widget.selectedChatId == -1) {
      for (int i=0; i< widget.history.length; i++){
        HistoryEntry entry = widget.history[i];
        if (entry.stateId == "accept_message" &&
            entry.status == "SUCCESS") {
          selectedHistoryInTurn.clear();
          if (i<widget.history.length-1){
            _subsystemVisited.clear();
          }
        }
        selectedHistoryInTurn.add(entry);
        String? parent = widget.states.where((el)=>el.id==entry.stateId).first.parent;
        if (parent!=null){
          _subsystemVisited.add(parent!);
        }
        // if (initStateFound == widget.selectedChatId - 1 && entry.stateId == "accept_message") {
        //   selectedHistoryInTurn!.add(entry);
        // }
      }

    } else {
      int initStateFound = 0;
      _subsystemVisited.clear();
      for (int i=0; i< widget.history.length; i++){
        HistoryEntry entry = widget.history[i]!;
        if (entry.stateId == "accept_message" &&
            entry.status == "SUCCESS") {
          initStateFound++;
        }
        // if (initStateFound == widget.selectedChatId - 1 && entry.stateId == "accept_message") {
        //   selectedHistoryInTurn!.add(entry);
        // }
        if (initStateFound == widget.selectedChatId) {
          selectedHistoryInTurn!.add(entry);
          String? parent = widget.states.where((el)=>el.id==entry.stateId).first.parent;
          _subsystemVisited.add(parent!);
        }
        if (initStateFound > widget.selectedChatId) {
          break;
        }
      }
    }
    setState(() {
      _selectedHistoryInTurn = selectedHistoryInTurn;
    });
  }

  @override
  void initState() {
    super.initState();
    _setHistorySelected();
  }


  @override
  Widget build(BuildContext context) {
    if (_selectedHistoryInTurn==null) {
      return CircularProgressIndicator();
    }
    return LayoutBuilder(
      builder: (context, constraints) {
        final safeMaxHeight = (constraints.maxHeight * 0.5).clamp(150.0, 600.0);
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (_selectedSubsystem != null)
              Row(
                children: [
                  IconButton(
                    icon: const Icon(Icons.arrow_back),
                    tooltip: 'Kembali ke subsistem',
                    onPressed: () => setState(() => _selectedSubsystem = null),
                  ),
                  Text(_selectedSubsystem!,
                      style: Theme.of(context).textTheme.titleMedium),
                ],
              ),
            Expanded(
              child: Stack(
                children: [
                  Positioned.fill(
                    child: Transform.scale(
                      scale: _zoom,
                      alignment: Alignment.topLeft,
                      child: _selectedSubsystem == null
                          ? _parentGraph()
                          : _childGraph(_selectedSubsystem!),
                    ),
                  ),
                  Positioned(
                    right: 8,
                    top: 8,
                    child: Card(
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          IconButton(
                            icon: const Icon(Icons.remove),
                            tooltip: 'Zoom out',
                            onPressed: () => setState(
                                  () => _zoom = (_zoom - 0.1).clamp(0.4, 2.0),
                            ),
                          ),
                          SizedBox(
                            width: 120,
                            child: Slider(
                              value: _zoom,
                              min: 0.4,
                              max: 2.0,
                              onChanged: (v) => setState(() => _zoom = v),
                            ),
                          ),
                          IconButton(
                            icon: const Icon(Icons.add),
                            tooltip: 'Zoom in',
                            onPressed: () => setState(
                                  () => _zoom = (_zoom + 0.1).clamp(0.4, 2.0),
                            ),
                          ),
                          IconButton(
                            icon: const Icon(Icons.fit_screen),
                            tooltip: 'Reset zoom',
                            onPressed: () => setState(() => _zoom = 1.0),
                          ),
                        ],
                      ),
                    ),
                  ),
                  Positioned(
                    top: 8,
                    left: 8,
                    child: TweenAnimationBuilder<double>(
                      tween: Tween(begin: 0.5, end: 0),
                      duration: const Duration(seconds: 2),
                      builder: (context, opacity, child) =>
                          Opacity(opacity: opacity, child: child),
                      child: Text(
                        'New diagram loaded',
                        style: TextStyle(
                          fontSize: 18,
                          color: Theme.of(context).colorScheme.primary,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            ValueListenableBuilder(
              valueListenable: _selectedHistoryItemNotifier,
              builder: (context, entry, widget) {
                if (entry == null) return Container();
                return StateContextDiffList(
                  maxHeight: safeMaxHeight,
                  previousContext: entry.contextBefore!,
                  currentContext: entry.contextAfter!,
                );
              },
            ),
            // if (_highlightedStateId != null) Text(_highlightedStateId!),
            // _tracePanel(),
          ],
        );
      },
    );


  }

  Widget _parentGraph() {
    final graph = Graph()..isTree = false;
    final nodes = <String, Node>{};
    for (final sub in _subsystems) {
      nodes[sub] = Node.Id('sub:$sub');
      graph.addNode(nodes[sub]!);
    }
    final interfaces = <String>{};
    for (final s in widget.states) {
      if (!s.isInterface || s.interfaceTo == null) continue;
      final key = '${s.parent}->${s.interfaceTo}';
      if (!interfaces.add(key)) continue;
      final dot = Node.Id('iface:$key');
      graph.addNode(dot);
      if (nodes[s.parent] != null) graph.addEdge(nodes[s.parent]!, dot);
      if (nodes[s.interfaceTo] != null) {
        graph.addEdge(dot, nodes[s.interfaceTo]!);
      }
    }
    return _graphView(graph, (id) {
      if (id.startsWith('sub:')) return _subsystemBox(id.substring(4));
      return _interfaceDot(id.split('->').last);
    });
  }

  Widget _subsystemBox(String sub) {
    final visited = _subsystemVisited.any((el)=>el == sub);

    final count = widget.states.where((s) => s.parent == sub).length;
    final scheme = Theme.of(context).colorScheme;
    return InkWell(
      onTap: () => setState(() => _selectedSubsystem = sub),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: visited ? scheme.primaryContainer : scheme.surfaceContainerHighest,
          border: Border.all(
            color: visited ? scheme.primary : scheme.outline,
            width: visited ? 2 : 1,
          ),
          borderRadius: BorderRadius.circular(10),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              sub,
              style: TextStyle(
                fontWeight: FontWeight.bold,
                color: visited ? scheme.onPrimaryContainer : null,
              ),
            ),
            Text(
              '$count state',
              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: visited ? scheme.onPrimaryContainer : null,
                  ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _childGraph(String sub) {
    final members = widget.states.where((s) => s.parent == sub).toList();
    final graph = Graph()..isTree = false;
    final nodes = <String, Node>{};
    for (final s in members) {
      nodes[s.id] = Node.Id(s.id);
      graph.addNode(nodes[s.id]!);
    }
    for (final s in members) {
      for (final next in s.possibleNextStates) {
        if (nodes[next] != null) graph.addEdge(nodes[s.id]!, nodes[next]!);
      }
      if (s.isInterface && s.interfaceTo != null) {
        final dot = Node.Id('iface:${s.id}->${s.interfaceTo}');
        graph.addNode(dot);
        graph.addEdge(nodes[s.id]!, dot);
      }
    }
    return _graphView(graph, (id) {
      if (id.startsWith('iface:')) {
        return _interfaceDot(id.split('->').last);
      }
      return _stateBox(_byId[id]!);
    });
  }

  Widget _stateBox(StateMeta s) {
    bool active = false;
    bool visited = _selectedHistoryInTurn!.any((el){
      return el.stateId == s!.id!;
    });
    final highlighted = s.id == _highlightedStateId;
    final scheme = Theme.of(context).colorScheme;
    return InkWell(
      onTap: () {
        setState(() =>
            _highlightedStateId != s.id ? _highlightedStateId = s.id : null);
        if (widget.history == null) {
          _selectedHistoryItemNotifier.value = null;
          return;
        }
        HistoryEntry? selected = _selectedHistoryInTurn!.where((item)=>item.stateId==s.id).last;
        _selectedHistoryItemNotifier.value = selected;
      },
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        decoration: BoxDecoration(
          color: active
              ? scheme.primary
              : visited
                  ? scheme.secondaryContainer
                  : scheme.surfaceContainerHighest,
          border: Border.all(
            color: highlighted || active ? scheme.primary : scheme.outline,
            width: highlighted || active ? 2 : 1,
          ),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(
          s.id,
          style: TextStyle(
            color: active ? scheme.onPrimary : null,
            fontWeight: active ? FontWeight.bold : null,
          ),
        ),
      ),
    );
  }

  Widget _interfaceDot(String target) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 18,
          height: 18,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            color: Theme.of(context).colorScheme.primary,
          ),
        ),
        Text(target, style: Theme.of(context).textTheme.bodySmall),
      ],
    );
  }

  Widget _graphView(Graph graph, Widget Function(String id) builder) {
    final configuration = SugiyamaConfiguration()
      ..orientation = SugiyamaConfiguration.ORIENTATION_LEFT_RIGHT
      ..nodeSeparation = 12
      ..levelSeparation = 28;
    // GraphView sudah membawa InteractiveViewer-nya sendiri;
    // membungkusnya lagi membuat graph tergambar di luar layar.
    // ClipRect menahan lukisan graph supaya tidak meluber ke
    // panel context di kanan.
    return ClipRect(
      child: GraphView.builder(
        graph: graph,
        algorithm: SugiyamaAlgorithm(configuration),
        paint: Paint()
          ..color = Theme.of(context).colorScheme.outline
          ..strokeWidth = 1
          ..style = PaintingStyle.stroke,
        builder: (node) => builder(node.key!.value as String),
      ),
    );
  }

  // Widget _tracePanel() {
  //   if (widget.executions.isEmpty) return const SizedBox.shrink();
  //   return Container(
  //     padding: const EdgeInsets.all(8),
  //     child: ClipRect(
  //       child: SingleChildScrollView(
  //         scrollDirection: Axis.horizontal,
  //         child: Row(
  //           children: [
  //             for (var i = 0; i < widget.executions.length; i++) ...[
  //               if (i > 0) const Icon(Icons.arrow_forward, size: 14),
  //               Padding(
  //                 padding: const EdgeInsets.symmetric(horizontal: 2),
  //                 child: _traceChip(widget.executions[i],
  //                     last: i == widget.executions.length - 1),
  //               ),
  //             ],
  //             const SizedBox(width: 24),
  //           ],
  //         ),
  //       ),
  //     ),
  //   );
  // }
  //
  // Widget _traceChip(StateExecution e, {required bool last}) {
  //   final failed = e.status == 'FAILED';
  //   final scheme = Theme.of(context).colorScheme;
  //   return InkWell(
  //     onTap: () {
  //       final parent = _byId[e.stateId]?.parent;
  //       setState(() {
  //         _highlightedStateId = e.stateId;
  //         if (parent != null) _selectedSubsystem = parent;
  //       });
  //     },
  //     child: Container(
  //       padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
  //       decoration: BoxDecoration(
  //         color: failed
  //             ? scheme.errorContainer
  //             : last
  //                 ? scheme.primaryContainer
  //                 : scheme.surfaceContainerHighest,
  //         border: Border.all(
  //           color: failed
  //               ? scheme.error
  //               : last
  //                   ? scheme.primary
  //                   : scheme.outline,
  //           width: last ? 2 : 1,
  //         ),
  //         borderRadius: BorderRadius.circular(12),
  //       ),
  //       child: Text(e.stateId, style: Theme.of(context).textTheme.bodySmall),
  //     ),
  //   );
  // }
}

