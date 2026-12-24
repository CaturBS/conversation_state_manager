import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:state_machine_viewer/dag_view.dart';
import 'package:state_machine_viewer/expandable_sub_graph_view.dart';
import 'package:state_machine_viewer/json_tree.dart';
import 'package:state_machine_viewer/state_diagram.dart';
import 'package:state_machine_viewer/state_meta.dart';
import 'package:state_machine_viewer/subsystem_graph.dart';

import 'api.dart';

void main() {
  runApp(const ViewerApp());
}

class ViewerApp extends StatelessWidget {
  const ViewerApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'State Machine Viewer',
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.teal),
        useMaterial3: true,
      ),
      home: const ViewerPage(),
    );
  }
}

class ViewerPage extends StatefulWidget {
  const ViewerPage({super.key});

  @override
  State<ViewerPage> createState() => _ViewerPageState();
}

class _ViewerPageState extends State<ViewerPage> {
  final ApiClient _api = ApiClient();

  StreamSubscription<Map<String, dynamic>>? _eventSubscription;

  /// ID sesi stream viewer dari event stream_opened. Dipakai REST
  /// pengatur conversation aktif; null sebelum stream tersambung.
  String? _streamId;
  bool _busy = false;
  String? _error;
  DateTime? _lastRefresh;
  List<Map<String, dynamic>> _conversations = [];
  bool _conversationListIsLoaded = false;
  List<StateMeta> _states = [];
  bool _isBusyChangeConversation = false;
  String? _selectedConversationId;
  Map<String, dynamic>? _coordinator;
  Map<String, dynamic>? _conversationInfo;

  List<Map<String, dynamic>> _messages = [];
  List<Map<String, dynamic>> _history = [];
  List<Map<String, dynamic>> _apiCalls = [];

  TextEditingController? _chatController;
  @override
  void initState() {
    super.initState();
    _openViewerStream();
    _refreshAll();
  }

  Widget _makeScroll(Widget contentWidget){
    ScrollController _rawScrollBallController = ScrollController();
    return Padding(
      padding: EdgeInsets.all(10),
      child: RawScrollbar(
          controller: _rawScrollBallController,
          thickness: 12,
          thumbVisibility: true,
          trackVisibility: true,
          thumbColor: Theme.of(context).colorScheme.tertiary,
          trackColor: Theme.of(context).colorScheme.tertiaryContainer,
          child: SingleChildScrollView(
            child: contentWidget,
          )
      ),
    );
  }
  void _refreshAll() async{
    final statesResult = await _api.getStates();
    final conversationsResult = await _api.listConversations();
    final coordinatorResult = await _api.coordinatorInfo();

    if (!mounted) return;
    setState(() {

      if (statesResult.ok) {
        _states = [
          for (final s in (statesResult.asMap['states'] as List? ?? []))
            StateMeta.fromJson(s as Map<String, dynamic>),
        ];
      }

      if (conversationsResult.ok) {
        _conversations = [
          for (final c
          in (conversationsResult.asMap['conversations'] as List? ??
              []))
            c as Map<String, dynamic>,
        ];
        _conversationListIsLoaded = true;
      }

      if (coordinatorResult.ok) {
        _coordinator = coordinatorResult.asMap;
      }
    });
  }

  void _setConversationId(String conversationId) async{
    if (_streamId != null) {
      await _api.setActiveConversation(_streamId!, conversationId);
      setState(() {
        _selectedConversationId = conversationId;
      });
      _refreshConversation();
    }
  }

  void _refreshConversation() async {
    if (_selectedConversationId == null) {
      setState(() {
        _conversationInfo = null;
        _messages = [];
        _history = [];
      });
      return;
    };
    ApiResult conversationResult = await _api.getConversation(_selectedConversationId!);
    ApiResult messageResult = await _api.getMessages(_selectedConversationId!);
    ApiResult historyResult = await _api.getHistory(_selectedConversationId!);
    ApiResult listApi = await _api.listApiCalls(
      conversationId: _selectedConversationId,
    );
    print(listApi.asMap);
    setState(() {
      if (conversationResult.ok) {
        _conversationInfo = conversationResult.asMap;
      }
      if (messageResult.ok) {
        _messages = [
          for (final m in (messageResult.asMap['messages'] as List? ?? []))
            m as Map<String, dynamic>,
        ];
      }
      if (historyResult.ok) {
        _history = [
          for (final h in (historyResult.asMap['history'] as List? ?? []))
            h as Map<String, dynamic>,

        ];
      }
      if (listApi.ok) {
        _apiCalls = [
          for (final ap in (listApi.asMap['api_calls'] as List? ?? []))
            ap as Map<String, dynamic>,
        ];
      }
    });
    _isBusyChangeConversation =false;
  }

  void _openViewerStream() {
    _eventSubscription?.cancel();
    _eventSubscription = _api.viewerStream()
      .listen(
        (event){
          if (!mounted) return;
          switch (event['_event']){
            case 'stream_opened':
              _streamId = event['stream_id'] as String?;
            case 'conversation_list_snapshot':
            case 'conversation_list_changed':
              _refreshAll();
            case 'state_execution':
              if (event['conversation_id'] == _selectedConversationId){
                _refreshConversation();
              }
            case 'active_conversation_changed':
          }
        },
        onError:(_){
          Future.delayed(const Duration(seconds: 2), () {
            if (mounted) _openViewerStream();
          });
        },
        onDone: (){
          Future.delayed(const Duration(seconds: 2), () {
            if (mounted) _openViewerStream();
          });
        }
      );
  }
  @override
  void dispose() {
    super.dispose();
  }



  // -- UI -------------------------------------------------------------

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('State Machine Viewer'),
        actions: [
          IconButton(
            tooltip: 'Refresh sekarang',
            onPressed: (){},
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: Center(
        child: Column(
          children: [
            if (_error != null)
              MaterialBanner(
                content: Text(_error!),
                leading: const Icon(Icons.error_outline),
                actions: [
                  TextButton(
                    onPressed: (){},
                    child: const Text('Coba lagi'),
                  ),
                ],
              ),
            Expanded(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(
                    width: 500,
                    child: Padding(
                      padding: EdgeInsets.all(2),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.start,
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                              "Conversations",
                            style: TextStyle(
                              fontSize: 22,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                          Divider(),
                          if (_conversationListIsLoaded == false) CircularProgressIndicator(),
                          if (_conversations.length==0) Text("No conversations data"),
                          if (_conversations.length>0)
                            Expanded(
                              child: _makeScroll(
                                ListView.builder(
                                    physics: NeverScrollableScrollPhysics(),
                                    shrinkWrap: true,
                                    itemCount: _conversations.length,
                                    itemBuilder: (ctx,idx){
                                      var conversationDetail = _conversations[idx];
                                      bool isSelected = false;
                                      if (_selectedConversationId != null) {
                                        isSelected = _selectedConversationId == conversationDetail['conversation_id'];
                                      }
                                      return Column(
                                        children: [
                                          ListTile(
                                            title: Text(
                                              conversationDetail['title'],
                                            ),
                                            subtitle: Column(
                                              children: [
                                                Row(
                                                  children: [
                                                    SizedBox(
                                                      width: 200,
                                                      height: 50,
                                                      child: Card(
                                                        child: Padding(
                                                          padding: EdgeInsets.all(10),
                                                          child: Text('state: ${conversationDetail['current_state_id']}'),
                                                        ),
                                                      ),
                                                    )
                                                  ],
                                                ),
                                                Text(
                                                  conversationDetail.toString(),
                                                  maxLines: 3,
                                                  style: TextStyle(
                                                    fontSize: 11,
                                                  ),
                                                ),
                                              ],
                                            ),
                                            trailing: Chip(label: Text(conversationDetail['status'])),
                                            selected: isSelected,
                                            selectedTileColor: Theme.of(context).colorScheme.primaryContainer,
                                            onTap: () async {
                                              setState(() {
                                                _isBusyChangeConversation = true;
                                                if (_selectedConversationId == conversationDetail['conversation_id']) {
                                                  _selectedConversationId = null;
                                                } else {
                                                  _selectedConversationId = conversationDetail['conversation_id'];
                                                }
                                              });
                                              _setConversationId(conversationDetail['conversation_id']);
                                            },
                                          ),
                                          Divider(),
                                        ],
                                      );
                                    },
                                  ),
                              ),
                            ),

                        ],
                      ),
                    ),
                  ),

                  Expanded(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.start,
                      children: [
                        Expanded(
                          child: _states!=null?(_states.length>0?_makeStateDiagram(_states,_history):Text('load state')):CircularProgressIndicator(),
                        ),
                        // SizedBox(
                        //   height: 400,
                        //   child: Padding(
                        //     padding: EdgeInsets.all(20),
                        //       child: Row(
                        //         children: [
                        //
                        //           Expanded(
                        //             flex: 1,
                        //             child: _conversationInfo==null || _isBusyChangeConversation?
                        //             Text("Conversation Info"):
                        //             _makeScroll(
                        //               JsonTreeView(
                        //                 value: _conversationInfo,
                        //               ),
                        //             ),
                        //           ),
                        //
                        //           Expanded(
                        //             flex: 1,
                        //             child: _conversationInfo==null || _isBusyChangeConversation?Text("Messsage"):_makeScroll(JsonTreeView(value: _messages)),
                        //           ),
                        //
                        //           Expanded(
                        //             flex: 1,
                        //             child: _conversationInfo==null || _isBusyChangeConversation?Text("Api Calls"):_makeScroll(JsonTreeView(value: _history)),
                        //           ),
                        //         ],
                        //       ),
                        //     ),
                        //   ),


                        // Expanded(
                        //   child: ListView.builder(
                        //     physics: NeverScrollableScrollPhysics(),
                        //     shrinkWrap: true,
                        //     itemCount: _states.length,
                        //     itemBuilder: (context,index){
                        //       return Text(_states[index].id + " -> "+_states[index].possibleNextStates.toString());
                        //     },
                        //   ),
                        // ),
                        Padding(
                          padding: EdgeInsets.all(10),
                          child: Card(
                            child: InkWell(
                              child: Row(
                                children: [
                                  Expanded(
                                    child: Card(
                                      child: TextField(
                                        controller: _chatController,
                                        decoration: const InputDecoration(
                                          labelText: 'Isi pesan',
                                          border: OutlineInputBorder(),
                                        ),
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 12),
                                  FilledButton.icon(
                                    onPressed: () async {

                                    },
                                    icon: const Icon(Icons.send),
                                    label: const Text('Kirim'),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  )
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _makeStateDiagram(List<StateMeta> states, List<Map<String, dynamic>> history) {
    final data = StateDiagramData.fromHistory(history);
    return StateDiagram(
      states: states,
      currentStateId: data.currentStateId,
      visitedStateIds: data.visitedStateIds,
      executions: data.executions,
    );
  }

}