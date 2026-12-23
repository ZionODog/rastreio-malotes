# Rastreio de Malotes

Rastreio de malotes entre unidades de uma empresa, com etiqueta em QR Code e histórico de cada movimentação. App em Flutter e API em Flask.

> Versão pública, revista e sem marca, de um projeto que desenvolvi. Nomes, unidades e dados são fictícios.

## Fluxo do malote

```mermaid
stateDiagram-v2
    [*] --> Criado
    Criado --> IndoParaCD: rota comum
    Criado --> IndoParaDestino: origem ou destino é um CD
    IndoParaCD --> NoCD
    NoCD --> IndoParaDestino
    IndoParaDestino --> Entregue
    Entregue --> [*]
```

A regra fica isolada em [`backend/status.py`](backend/status.py), sem Flask nem banco.

## Decisões técnicas

- **Identidade vem da sessão.** Autor e origem saem do token, nunca do JSON enviado. Um cliente adulterado não registra movimentação em nome de outra pessoa.
- **Duas leituras ao mesmo tempo.** O `UPDATE` só vale se o status ainda for o que foi lido. Quem chega depois recebe 409, e o malote não pula etapas.
- **Usuário relido a cada chamada.** Custa uma consulta, mas remover alguém corta o acesso na hora.
- **SQLite ou MySQL.** SQLAlchemy Core, escolhido por `DATABASE_URL`.
- **Só administradores cadastram usuários.** O primeiro nasce pelo terminal.

## Como rodar

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Linux e macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env        # Linux e macOS: cp
```

Preencha `SECRET_KEY` no `.env` (o próprio arquivo mostra como gerar) e crie os primeiros registros:

```bash
flask criar-localidade "Unidade A"
flask criar-localidade "CD Central" --cd
flask criar-admin 1001 "Unidade A"
flask run
```

App, com o emulador Android aberto:

```bash
cd app
flutter pub get
flutter run --dart-define=API_URL=http://10.0.2.2:5000
```

Testes: `pytest`, dentro de `backend`.

## Limitações

- O código é digitado no app; ainda não há leitura pela câmera.
- Não há limite de tentativas de login nem HTTPS. Em produção, isso fica no proxy, com um servidor WSGI no lugar do `flask run`.
- As telas do app não têm testes automatizados.
