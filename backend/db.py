"""Tabelas (SQLAlchemy Core). Funciona com SQLite e MySQL, conforme DATABASE_URL."""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, Column, DateTime, ForeignKey, Integer, MetaData, String, Table,
)


def agora() -> datetime:
    return datetime.now(timezone.utc)


metadata = MetaData()

users = Table(
    "users", metadata,
    Column("re", String(20), primary_key=True),
    Column("password_hash", String(255), nullable=False),
    Column("location", String(80), nullable=False),
    Column("is_admin", Boolean, nullable=False, default=False),
)

localidades = Table(
    "localidades", metadata,
    Column("nome", String(80), primary_key=True),
    Column("centro_distribuicao", Boolean, nullable=False, default=False),
)

malotes = Table(
    "malotes", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("codigo_qr", String(64), nullable=False, unique=True),
    Column("nome", String(120), nullable=False),
    Column("origem", ForeignKey("localidades.nome"), nullable=False),
    Column("destinatario", String(120), nullable=False),
    Column("destino", ForeignKey("localidades.nome"), nullable=False),
    Column("status", String(60), nullable=False),
    Column("created_by_re", ForeignKey("users.re"), nullable=False),
)

historico = Table(
    "malote_historico", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("malote_id", ForeignKey("malotes.id"), nullable=False, index=True),
    Column("status", String(60), nullable=False),
    Column("localizacao", String(80), nullable=False),
    Column("usuario_re", ForeignKey("users.re"), nullable=False),
    Column("timestamp", DateTime(timezone=True), nullable=False, default=agora),
)
