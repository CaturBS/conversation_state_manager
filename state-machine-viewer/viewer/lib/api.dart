import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

/// Result of one API call: HTTP status plus decoded JSON body
/// (a Map for objects, a List for arrays, or raw text).
class ApiResult {
  ApiResult(this.statusCode, this.body);

  final int statusCode;
  final dynamic body;

  bool get ok => statusCode >= 200 && statusCode < 300;

  Map<String, dynamic> get asMap =>
      body is Map<String, dynamic> ? body as Map<String, dynamic> : {};

  String get errorText {
    if (body is Map) {
      final map = body as Map;
      // State-manager ApiException shape: {"error": {"code", "message"}}
      // (e.g. 409 MESSAGE_ID_CONFLICT for a reused chat_id).
      final error = map['error'];
      if (error is Map && error['message'] != null) {
        return 'HTTP $statusCode ${error['code']}: ${error['message']}';
      }
      // FastAPI default shape (HTTPException, validation): {"detail": ...}
      if (map['detail'] != null) {
        return '${map['detail']}';
      }
    }
    return 'HTTP $statusCode: $body';
  }
}

/// Client for the state manager's viewer/debug API.
///
/// Same-origin by default: the Flutter build is served by FastAPI
/// under /viewer, so relative API paths resolve against the page
/// origin and no CORS is involved. For `flutter run` during
/// development, pass --dart-define=API_BASE_URL=http://localhost:8000.
class ApiClient {
  ApiClient({http.Client? client}) : _client = client ?? http.Client();

  final http.Client _client;

  static const String _definedBase =
  String.fromEnvironment('API_BASE_URL');

  Uri _uri(String path) {
    final base = _definedBase.isNotEmpty ? _definedBase : Uri.base.origin;
    return Uri.parse('$base$path');
  }

  Future<ApiResult> _get(String path) async {
    final response = await _client.get(_uri(path));
    return ApiResult(response.statusCode, _decode(response.body));
  }

  Future<ApiResult> _post(String path, [Object? jsonBody]) async {
    final response = await _client.post(
      _uri(path),
      headers: {'Content-Type': 'application/json'},
      body: jsonBody == null ? null : jsonEncode(jsonBody),
    );
    return ApiResult(response.statusCode, _decode(response.body));
  }

  dynamic _decode(String text) {
    if (text.isEmpty) return null;
    try {
      return jsonDecode(text);
    } catch (_) {
      return text;
    }
  }

  Future<ApiResult> getStates() => _get('/states');

  Future<ApiResult> listConversations({
    int limit = 30,
    int offset = 0,
    String q = '',
  }) =>
      _get('/conversations?limit=$limit&offset=$offset'
          '&q=${Uri.encodeQueryComponent(q)}');

  Future<ApiResult> createConversation() => _post('/conversations');

  Future<ApiResult> getConversation(String id) =>
      _get('/conversations/$id');

  Future<ApiResult> getMessages(String id) =>
      _get('/conversations/$id/messages');

  /// Transcript chat satu conversation: pesan user + reply bot
  /// tergabung per chat_id, untuk panel chat viewer.
  Future<ApiResult> getChat(String id) =>
      _get('/conversations/$id/chat');

  Future<ApiResult> getHistory(String id) =>
      _get('/conversations/$id/history?limit=100');

  Future<ApiResult> coordinatorInfo() => _get('/coordinator');

  /// Retry manual percakapan FAILED pending.
  Future<ApiResult> retryConversation(String id) =>
      _post('/conversations/$id/retry');

  /// Record panggilan service untuk halaman tersendiri.
  /// Filter opsional per service dan per conversation.
  Future<ApiResult> listApiCalls({
    int limit = 100,
    String? service,
    String? conversationId,
  }) {
    final params = <String>['limit=$limit'];
    if (service != null) params.add('service=$service');
    if (conversationId != null) {
      params.add('conversation_id=$conversationId');
    }
    return _get('/viewer/api-calls?${params.join('&')}');
  }

  /// Send a test message through the normal ingestion endpoint.
  /// chat_id is manual (the UI suggests last + 1, the user may edit),
  /// so retries and out-of-order sends can be simulated.
  Future<ApiResult> sendMessage(
      String conversationId,
      int chatId,
      String content,
      ) {
    return _post('/messages', {
      'conversation_id': conversationId,
      'chat_id': chatId,
      'content': content,
    });
  }

  /// SSE stream jalannya state untuk satu conversation.
  ///
  /// Server memutus stream sebelumnya bila session_id yang sama
  /// meminta conversation lain, jadi memilih conversation baru di
  /// viewer otomatis menghentikan stream yang lama di kedua sisi.
  Stream<Map<String, dynamic>> conversationEvents(
      String conversationId,
      String sessionId,
      ) async* {
    final request = http.Request(
      'GET',
      _uri(
        '/conversations/$conversationId/events'
            '?session_id=$sessionId',
      ),
    );
    request.headers['Accept'] = 'text/event-stream';
    final response = await _client.send(request);
    final lines = response.stream
        .transform(utf8.decoder)
        .transform(const LineSplitter());
    await for (final line in lines) {
      if (!line.startsWith('data:')) continue;
      final decoded = jsonDecode(line.substring(5).trim());
      if (decoded is Map<String, dynamic>) yield decoded;
    }
  }
}

extension ViewerStreamApi on ApiClient {
  /// Stream viewer satu arah: perubahan daftar conversation dan
  /// event conversation aktif dalam satu koneksi. Setiap event
  /// dikirim sebagai Map dengan kunci '_event' berisi nama event.
  Stream<Map<String, dynamic>> viewerStream() async* {
    final request = http.Request('GET', _uri('/viewer/stream'));
    request.headers['Accept'] = 'text/event-stream';
    final response = await _client.send(request);
    final lines = response.stream
        .transform(utf8.decoder)
        .transform(const LineSplitter());
    String eventName = 'message';
    await for (final line in lines) {
      if (line.startsWith('event:')) {
        eventName = line.substring(6).trim();
      } else if (line.startsWith('data:')) {
        final decoded = jsonDecode(line.substring(5).trim());
        if (decoded is Map<String, dynamic>) {
          yield {'_event': eventName, ...decoded};
        }
      }
    }
  }

  /// Atur conversation aktif untuk satu stream. Kirim null untuk
  /// melepas pilihan: stream kembali hanya membawa daftar.
  Future<ApiResult> setActiveConversation(
      String streamId,
      String? conversationId,
      ) {
    return _post(
      '/viewer/streams/$streamId/active-conversation',
      {'conversation_id': conversationId},
    );
  }
}
