import 'dart:convert';

import 'package:http/http.dart' as http;

import '../utils/constants.dart';

class ApiException implements Exception {
  final String message;
  const ApiException(this.message);

  @override
  String toString() => message;
}

class ApiService {
  static const _tempoLimite = Duration(seconds: 15);

  /// Token da sessão, só em memória: fechar o app encerra a sessão.
  static String? _token;

  static void sair() => _token = null;

  Map<String, String> get _headers => {
    'Content-Type': 'application/json; charset=UTF-8',
    if (_token != null) 'Authorization': 'Bearer $_token',
  };

  Uri _uri(String caminho, [Map<String, String>? parametros]) =>
      Uri.parse('$apiUrl$caminho').replace(queryParameters: parametros);

  Future<dynamic> _enviar(Future<http.Response> requisicao) async {
    final http.Response resposta;
    final dynamic dados;
    try {
      resposta = await requisicao.timeout(_tempoLimite);
      dados = jsonDecode(utf8.decode(resposta.bodyBytes));
    } catch (_) {
      throw const ApiException('Não foi possível falar com o servidor.');
    }
    if (resposta.statusCode >= 400) {
      final erro = dados is Map ? dados['error'] : null;
      throw ApiException(erro is String ? erro : 'Erro inesperado.');
    }
    return dados;
  }

  Future<dynamic> _get(String caminho, [Map<String, String>? parametros]) =>
      _enviar(http.get(_uri(caminho, parametros), headers: _headers));

  Future<dynamic> _post(String caminho, Map<String, dynamic> corpo) => _enviar(
    http.post(_uri(caminho), headers: _headers, body: jsonEncode(corpo)),
  );

  /// As telas esperam `success` com `data` ou `message`.
  Future<Map<String, dynamic>> _resultado(Future<dynamic> chamada) async {
    try {
      return {'success': true, 'data': await chamada};
    } on ApiException catch (e) {
      return {'success': false, 'message': e.message};
    }
  }

  Future<Map<String, dynamic>> login(String re, String password) async {
    final resultado = await _resultado(
      _post('/login', {'re': re, 'password': password}),
    );
    if (resultado['success']) _token = resultado['data']['token'];
    return resultado;
  }

  Future<Map<String, dynamic>> register(
    String re,
    String password,
    String location,
  ) => _resultado(
    _post('/register', {'re': re, 'password': password, 'location': location}),
  );

  Future<Map<String, dynamic>> addMalote(Map<String, String> maloteInfo) =>
      _resultado(_post('/malotes', maloteInfo));

  Future<Map<String, dynamic>> atualizarMalote(String codigo) =>
      _resultado(_post('/malotes/atualizar', {'codigo': codigo}));

  Future<List<String>> getLocalidades() async =>
      List<String>.from(await _get('/localidades'));

  Future<List<dynamic>> getMalotes({String? searchTerm}) async {
    final busca = searchTerm?.trim() ?? '';
    return await _get('/malotes', busca.isEmpty ? null : {'search': busca});
  }

  Future<List<dynamic>> getMaloteHistorico(String barcode) async =>
      await _get('/malotes/${Uri.encodeComponent(barcode)}/historico');
}
