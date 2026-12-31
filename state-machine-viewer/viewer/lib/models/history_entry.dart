class HistoryEntry {
  const HistoryEntry({
    required this.id,
    required this.conversationId,
    required this.sequenceNo,
    required this.eventType,
    required this.origin,
    required this.status,
    this.stateId,
    this.nextStateId,
    this.sourceHistoryId,
    this.contextBefore,
    this.contextAfter,
    this.result,
    this.apiServiceName,
    this.eventData,
    this.startedAt,
    this.completedAt,
    this.createdAt,
  });

  final String id;
  final String conversationId;
  final int sequenceNo;
  final String eventType;
  final String origin;
  final String status;
  final String? stateId;
  final String? nextStateId;
  final String? sourceHistoryId;
  final Map<String, dynamic>? contextBefore;
  final Map<String, dynamic>? contextAfter;
  final dynamic result;
  final String? apiServiceName;
  final Map<String, dynamic>? eventData;
  final DateTime? startedAt;
  final DateTime? completedAt;
  final DateTime? createdAt;

  factory HistoryEntry.fromJson(Map<String, dynamic> json) {
    DateTime? parseDate(dynamic value) =>
        value == null ? null : DateTime.tryParse('$value');
    Map<String, dynamic>? parseMap(dynamic value) =>
        value is Map ? Map<String, dynamic>.from(value) : null;
    return HistoryEntry(
      id: '${json['id']}',
      conversationId: '${json['conversation_id']}',
      sequenceNo: (json['sequence_no'] as num?)?.toInt() ?? 0,
      eventType: '${json['event_type']}',
      origin: '${json['origin']}',
      status: '${json['status']}',
      stateId: json['state_id'] as String?,
      nextStateId: json['next_state_id'] as String?,
      sourceHistoryId: json['source_history_id'] as String?,
      contextBefore: parseMap(json['context_before']),
      contextAfter: parseMap(json['context_after']),
      result: json['result'],
      apiServiceName: json['api_service_name'] as String?,
      eventData: parseMap(json['event_data']),
      startedAt: parseDate(json['started_at']),
      completedAt: parseDate(json['completed_at']),
      createdAt: parseDate(json['created_at']),
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'conversation_id': conversationId,
        'sequence_no': sequenceNo,
        'event_type': eventType,
        'origin': origin,
        'status': status,
        'state_id': stateId,
        'next_state_id': nextStateId,
        'source_history_id': sourceHistoryId,
        'context_before': contextBefore,
        'context_after': contextAfter,
        'result': result,
        'api_service_name': apiServiceName,
        'event_data': eventData,
        'started_at': startedAt?.toIso8601String(),
        'completed_at': completedAt?.toIso8601String(),
        'created_at': createdAt?.toIso8601String(),
      };
}
