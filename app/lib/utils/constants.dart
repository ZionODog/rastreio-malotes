/// Endereço da API. Troque sem mexer no código:
/// flutter run --dart-define=API_URL=https://minha-api.exemplo.com
///
/// O padrão, 10.0.2.2, é como o emulador Android enxerga o seu computador.
const String apiUrl = String.fromEnvironment(
  'API_URL',
  defaultValue: 'http://10.0.2.2:5000',
);
