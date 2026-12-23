import os
import re as regex
import secrets
from functools import wraps
from zoneinfo import ZoneInfo

import click
from dotenv import load_dotenv
from flask import Flask, g, jsonify, request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import create_engine, insert, or_, select, update
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

from db import agora, historico, localidades, malotes, metadata, users
from status import CRIADO, ENTREGUE, proximo_status

VALIDADE_TOKEN = 8 * 60 * 60  # um turno de trabalho
SENHA_MINIMA = 8
FUSO = ZoneInfo("America/Sao_Paulo")
# Conferido quando o RE não existe, para o tempo de resposta não revelar isso.
HASH_FALSO = generate_password_hash(secrets.token_hex(16))


class ErroApi(Exception):
    def __init__(self, mensagem: str, status: int = 400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


def codigo_rastreio(malote_id: int) -> str:
    return f"ML{malote_id:06d}"


def campos(*nomes: str) -> list[str]:
    """Lê textos obrigatórios do JSON da requisição."""
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        raise ErroApi("Envie um JSON válido.")
    valores = []
    for nome in nomes:
        valor = dados.get(nome)
        if not isinstance(valor, str) or not valor.strip():
            raise ErroApi(f"O campo '{nome}' é obrigatório.")
        valores.append(valor if nome == "password" else valor.strip())
    return valores


def create_app(config: dict | None = None) -> Flask:
    load_dotenv()
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY"),
        DATABASE_URL=os.getenv("DATABASE_URL", "sqlite:///malotes.db"),
    )
    app.config.update(config or {})
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Defina SECRET_KEY no .env (veja o .env.example).")

    engine = app.config.get("ENGINE") or create_engine(
        app.config["DATABASE_URL"], pool_pre_ping=True
    )
    app.extensions["engine"] = engine
    metadata.create_all(engine)
    assinador = URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="login")

    # --- Erros: detalhes internos ficam no log, nunca na resposta ---
    @app.errorhandler(ErroApi)
    def _erro_api(erro):
        return jsonify(error=erro.mensagem), erro.status

    @app.errorhandler(HTTPException)
    def _erro_http(erro):
        return jsonify(error=erro.name), erro.code

    @app.errorhandler(Exception)
    def _erro_inesperado(erro):
        app.logger.exception("Erro não tratado")
        return jsonify(error="Erro interno."), 500

    # --- Autenticação ---
    def exige_login(admin: bool = False):
        def decorador(funcao):
            @wraps(funcao)
            def interno(*args, **kwargs):
                esquema, _, token = request.headers.get("Authorization", "").partition(" ")
                if esquema != "Bearer":
                    raise ErroApi("Faça login.", 401)
                try:
                    re = assinador.loads(token, max_age=VALIDADE_TOKEN)
                except BadSignature:
                    raise ErroApi("Sessão inválida ou expirada.", 401)
                # Lê do banco a cada chamada: remover alguém corta o acesso na hora.
                with engine.connect() as conn:
                    usuario = conn.execute(
                        select(users).where(users.c.re == re)
                    ).mappings().first()
                if usuario is None:
                    raise ErroApi("Sessão inválida ou expirada.", 401)
                if admin and not usuario["is_admin"]:
                    raise ErroApi("Apenas administradores.", 403)
                g.usuario = usuario
                return funcao(*args, **kwargs)
            return interno
        return decorador

    def inserir_usuario(re, senha, local, admin):
        if len(senha) < SENHA_MINIMA:
            raise ErroApi(f"A senha precisa ter ao menos {SENHA_MINIMA} caracteres.")
        with engine.begin() as conn:
            if conn.scalar(select(localidades.c.nome).where(localidades.c.nome == local)) is None:
                raise ErroApi("Localidade não cadastrada.")
            if conn.scalar(select(users.c.re).where(users.c.re == re)) is not None:
                raise ErroApi("Já existe um usuário com este RE.", 409)
            try:
                conn.execute(insert(users).values(
                    re=re, password_hash=generate_password_hash(senha),
                    location=local, is_admin=admin,
                ))
            except IntegrityError:
                raise ErroApi("Já existe um usuário com este RE.", 409)

    @app.post("/login")
    def login():
        re, senha = campos("re", "password")
        with engine.connect() as conn:
            usuario = conn.execute(select(users).where(users.c.re == re)).mappings().first()
        hash_salvo = usuario["password_hash"] if usuario else HASH_FALSO
        if not check_password_hash(hash_salvo, senha) or usuario is None:
            raise ErroApi("Credenciais inválidas.", 401)
        return jsonify(
            token=assinador.dumps(re),
            user={"re": re, "location": usuario["location"], "is_admin": usuario["is_admin"]},
        )

    @app.post("/register")
    @exige_login(admin=True)
    def register():
        re, senha, local = campos("re", "password", "location")
        inserir_usuario(re, senha, local, admin=False)
        return jsonify(message="Usuário criado com sucesso!"), 201

    # --- Malotes ---
    @app.get("/localidades")
    @exige_login()
    def listar_localidades():
        with engine.connect() as conn:
            return jsonify(list(conn.scalars(select(localidades.c.nome).order_by(localidades.c.nome))))

    @app.post("/malotes")
    @exige_login()
    def criar_malote():
        nome, destinatario, destino = campos("nome", "destinatario", "destino")
        # Origem e autor vêm da sessão: o cliente não pode se passar por outra pessoa.
        dados = {
            "nome": nome, "destinatario": destinatario, "destino": destino,
            "origem": g.usuario["location"], "codigo_qr": secrets.token_hex(16),
        }
        with engine.begin() as conn:
            if conn.scalar(select(localidades.c.nome).where(localidades.c.nome == destino)) is None:
                raise ErroApi("Destino não cadastrado.")
            malote_id = conn.execute(insert(malotes).values(
                **dados, status=CRIADO, created_by_re=g.usuario["re"],
            )).inserted_primary_key[0]
            conn.execute(insert(historico).values(
                malote_id=malote_id, status=CRIADO, localizacao=dados["origem"],
                usuario_re=g.usuario["re"], timestamp=agora(),
            ))
        return jsonify(malote={**dados, "id": malote_id, "barcode": codigo_rastreio(malote_id)}), 201

    def filtro_codigo(codigo: str):
        achado = regex.fullmatch(r"ML(\d{6,9})", codigo.upper())
        return malotes.c.id == int(achado[1]) if achado else malotes.c.codigo_qr == codigo

    @app.post("/malotes/atualizar")
    @exige_login()
    def atualizar_malote():
        (codigo,) = campos("codigo")
        with engine.begin() as conn:
            malote = conn.execute(select(malotes).where(filtro_codigo(codigo))).mappings().first()
            if malote is None:
                raise ErroApi("Malote não encontrado.", 404)
            rota_direta = conn.scalar(select(localidades.c.nome).where(
                localidades.c.nome.in_([malote["origem"], malote["destino"]]),
                localidades.c.centro_distribuicao.is_(True),
            ).limit(1)) is not None
            novo = proximo_status(malote["status"], rota_direta)
            if novo is None:
                raise ErroApi("Este malote já foi entregue.", 409)
            # Só grava se ninguém mudou o status entre a leitura e a escrita.
            gravadas = conn.execute(update(malotes).where(
                malotes.c.id == malote["id"], malotes.c.status == malote["status"],
            ).values(status=novo)).rowcount
            if gravadas != 1:
                raise ErroApi("O malote foi atualizado por outra pessoa. Tente de novo.", 409)
            conn.execute(insert(historico).values(
                malote_id=malote["id"], status=novo, localizacao=g.usuario["location"],
                usuario_re=g.usuario["re"], timestamp=agora(),
            ))
        return jsonify(message=f"Novo status: {novo}", novo_status=novo)

    @app.get("/malotes")
    @exige_login()
    def listar_malotes():
        consulta = select(malotes).order_by(malotes.c.id.desc()).limit(200)
        busca = request.args.get("search", "").strip()
        if busca:
            consulta = consulta.where(or_(
                malotes.c.nome.contains(busca, autoescape=True), filtro_codigo(busca),
            ))
        else:
            consulta = consulta.where(malotes.c.status != ENTREGUE)
        with engine.connect() as conn:
            linhas = conn.execute(consulta).mappings().all()
        return jsonify([{
            "id": m["id"], "nome": m["nome"], "status": m["status"],
            "destino": m["destino"], "barcode": codigo_rastreio(m["id"]),
        } for m in linhas])

    @app.get("/malotes/<codigo>/historico")
    @exige_login()
    def ver_historico(codigo):
        with engine.connect() as conn:
            malote_id = conn.scalar(select(malotes.c.id).where(filtro_codigo(codigo)))
            if malote_id is None:
                raise ErroApi("Malote não encontrado.", 404)
            eventos = conn.execute(select(historico).where(
                historico.c.malote_id == malote_id
            ).order_by(historico.c.id)).mappings().all()

        def local(data):  # SQLite e MySQL devolvem a data sem fuso; gravamos em UTC.
            data = data if data.tzinfo else data.replace(tzinfo=ZoneInfo("UTC"))
            return data.astimezone(FUSO).strftime("%d/%m/%Y %H:%M:%S")

        return jsonify([{
            "status": e["status"], "localizacao": e["localizacao"], "timestamp": local(e["timestamp"]),
        } for e in eventos])

    # --- Comandos de terminal ---
    @app.cli.command("criar-localidade")
    @click.argument("nome")
    @click.option("--cd", is_flag=True, help="Marca como centro de distribuição.")
    def criar_localidade(nome, cd):
        with engine.begin() as conn:
            conn.execute(insert(localidades).values(nome=nome, centro_distribuicao=cd))
        click.echo(f"Localidade '{nome}' criada.")

    @app.cli.command("criar-admin")
    @click.argument("re")
    @click.argument("localidade")
    @click.password_option()
    def criar_admin(re, localidade, password):
        try:
            inserir_usuario(re, password, localidade, admin=True)
        except ErroApi as erro:
            raise click.ClickException(erro.mensagem)
        click.echo(f"Administrador '{re}' criado.")

    return app
