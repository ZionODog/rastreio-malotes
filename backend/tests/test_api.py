import pytest
from sqlalchemy import create_engine, insert
from sqlalchemy.pool import StaticPool
from werkzeug.security import generate_password_hash

import app as modulo
from app import create_app
from db import localidades, users
from status import CRIADO, ENTREGUE, INDO_PARA_CD, INDO_PARA_DESTINO, NO_CD, proximo_status

SENHA = "senha-de-teste"


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    app = create_app({"SECRET_KEY": "teste", "ENGINE": engine})
    with engine.begin() as conn:
        conn.execute(insert(localidades), [
            {"nome": "Unidade A", "centro_distribuicao": False},
            {"nome": "Unidade B", "centro_distribuicao": False},
            {"nome": "CD Central", "centro_distribuicao": True},
        ])
        senha = generate_password_hash(SENHA)
        conn.execute(insert(users), [
            {"re": "1", "password_hash": senha, "location": "Unidade A", "is_admin": True},
            {"re": "2", "password_hash": senha, "location": "Unidade B", "is_admin": False},
        ])
    return app.test_client()


def entrar(client, re):
    resposta = client.post("/login", json={"re": re, "password": SENHA})
    assert resposta.status_code == 200
    return {"Authorization": f"Bearer {resposta.json['token']}"}


def novo_malote(client, cabecalho, destino="Unidade B", **extra):
    dados = {"nome": "Contratos", "destinatario": "Fulana", "destino": destino, **extra}
    return client.post("/malotes", json=dados, headers=cabecalho)


@pytest.mark.parametrize("metodo,rota", [
    ("get", "/localidades"), ("get", "/malotes"), ("post", "/malotes"),
    ("post", "/malotes/atualizar"), ("get", "/malotes/ML000001/historico"), ("post", "/register"),
])
def test_rotas_exigem_login(client, metodo, rota):
    assert getattr(client, metodo)(rota, json={}).status_code == 401
    falso = {"Authorization": "Bearer token-inventado"}
    assert getattr(client, metodo)(rota, json={}, headers=falso).status_code == 401


def test_login_recusa_senha_errada_e_usuario_inexistente(client):
    for re, senha in [("1", "errada"), ("999", SENHA)]:
        resposta = client.post("/login", json={"re": re, "password": senha})
        assert resposta.status_code == 401
        assert resposta.json["error"] == "Credenciais inválidas."


def test_token_expira(client, monkeypatch):
    cabecalho = entrar(client, "1")
    monkeypatch.setattr(modulo, "VALIDADE_TOKEN", -1)
    assert client.get("/malotes", headers=cabecalho).status_code == 401


def test_apenas_admin_cadastra(client):
    novo = {"re": "3", "password": SENHA, "location": "Unidade A"}
    assert client.post("/register", json=novo, headers=entrar(client, "2")).status_code == 403
    admin = entrar(client, "1")
    assert client.post("/register", json=novo, headers=admin).status_code == 201
    assert client.post("/register", json=novo, headers=admin).status_code == 409
    curta = {**novo, "re": "4", "password": "123"}
    assert client.post("/register", json=curta, headers=admin).status_code == 400


def test_autor_e_origem_vem_da_sessao(client):
    resposta = novo_malote(client, entrar(client, "2"), "Unidade A", origem="CD Central", created_by_re="1")
    assert resposta.status_code == 201
    assert resposta.json["malote"]["origem"] == "Unidade B"


def test_fluxo_completo_passa_pelo_centro_de_distribuicao(client):
    cabecalho = entrar(client, "1")
    malote = novo_malote(client, cabecalho).json["malote"]
    vistos = []
    for codigo in [malote["barcode"], malote["codigo_qr"], malote["barcode"], malote["barcode"]]:
        r = client.post("/malotes/atualizar", json={"codigo": codigo}, headers=cabecalho)
        vistos.append(r.json["novo_status"])
    assert vistos == [INDO_PARA_CD, NO_CD, INDO_PARA_DESTINO, ENTREGUE]
    r = client.post("/malotes/atualizar", json={"codigo": malote["barcode"]}, headers=cabecalho)
    assert r.status_code == 409
    eventos = client.get(f"/malotes/{malote['barcode']}/historico", headers=cabecalho).json
    assert [e["status"] for e in eventos] == [CRIADO, *vistos]


def test_rota_direta_pula_o_centro_de_distribuicao(client):
    cabecalho = entrar(client, "1")
    codigo = novo_malote(client, cabecalho, "CD Central").json["malote"]["barcode"]
    r = client.post("/malotes/atualizar", json={"codigo": codigo}, headers=cabecalho)
    assert r.json["novo_status"] == INDO_PARA_DESTINO


def test_busca_trata_curinga_como_texto(client):
    cabecalho = entrar(client, "1")
    novo_malote(client, cabecalho)
    assert len(client.get("/malotes?search=Contra", headers=cabecalho).json) == 1
    assert client.get("/malotes?search=%25", headers=cabecalho).json == []


def test_erro_interno_nao_vaza_detalhes(client, monkeypatch):
    def quebra(*_):
        raise RuntimeError("segredo interno")
    cabecalho = entrar(client, "1")
    codigo = novo_malote(client, cabecalho).json["malote"]["barcode"]
    monkeypatch.setattr(modulo, "proximo_status", quebra)
    client.application.config["PROPAGATE_EXCEPTIONS"] = False
    r = client.post("/malotes/atualizar", json={"codigo": codigo}, headers=cabecalho)
    assert r.status_code == 500 and "segredo" not in r.get_data(as_text=True)


def test_status_desconhecido():
    with pytest.raises(ValueError):
        proximo_status("Perdido", False)
