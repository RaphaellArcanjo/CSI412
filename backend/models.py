from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import relationship

try:
    from .database import Base
except ImportError:
    from database import Base


class Locacao(Base):
    __tablename__ = "locacoes"

    id = Column(Integer, primary_key=True, index=True)
    armario = Column(String(50), nullable=False)
    gaveta = Column(String(50), nullable=False)
    posicao = Column(String(50), nullable=False)

    ferramentas = relationship("FerramentaInsumo", back_populates="locacao")


class OrdemProducao(Base):
    __tablename__ = "ordens_producao"

    id = Column(Integer, primary_key=True, index=True)
    codigo_op = Column(String(50), unique=True, index=True, nullable=False)
    descricao = Column(String(255), nullable=True)

    ferramentas = relationship("FerramentaInsumo", back_populates="ordem_producao")


class Estacao(Base):
    __tablename__ = "estacoes"

    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(100), unique=True, index=True, nullable=False)
    setor = Column(String(100), nullable=True)

    ferramentas = relationship("FerramentaInsumo", back_populates="estacao")


class FerramentaInsumo(Base):
    __tablename__ = "ferramentas_insumos"

    id = Column(Integer, primary_key=True, index=True)
    codigo_kardex = Column(String(50), index=True, nullable=True)
    numero = Column(String(50), index=True, nullable=True)
    codigo_ve = Column(String(50), index=True, nullable=True)
    medida_oring = Column(String(100), index=True, nullable=True)
    descricao = Column(String(255), nullable=False)
    tipo_item = Column(String(50), nullable=True)
    status_disponibilidade = Column(
        String(50),
        nullable=False,
        default="Disponível",
    )
    motivo_segregacao = Column(Text, nullable=True)
    ultima_atualizacao = Column(
        DateTime,
        nullable=True,
        onupdate=func.now(),
    )

    locacao_id = Column(
        Integer,
        ForeignKey("locacoes.id", ondelete="SET NULL"),
        nullable=True,
    )
    ordem_producao_id = Column(
        Integer,
        ForeignKey("ordens_producao.id", ondelete="SET NULL"),
        nullable=True,
    )
    estacao_id = Column(
        Integer,
        ForeignKey("estacoes.id", ondelete="SET NULL"),
        nullable=True,
    )

    locacao = relationship("Locacao", back_populates="ferramentas")
    ordem_producao = relationship("OrdemProducao", back_populates="ferramentas")
    estacao = relationship("Estacao", back_populates="ferramentas")
    ficha_tecnica = relationship(
        "FichaTecnica",
        back_populates="ferramenta",
        uselist=False,
        cascade="all, delete-orphan",
    )
    divergencias = relationship(
        "RegistroDivergencia",
        back_populates="ferramenta",
        cascade="all, delete-orphan",
    )


class FichaTecnica(Base):
    __tablename__ = "fichas_tecnicas"

    id = Column(Integer, primary_key=True, index=True)
    ferramenta_id = Column(
        Integer,
        ForeignKey("ferramentas_insumos.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    quantidade_padrao = Column(Integer, nullable=False, default=1)
    especificacoes_medidas = Column(Text, nullable=True)
    url_imagem_ilustrativa = Column(String(500), nullable=True)
    observacoes_preparacao = Column(Text, nullable=True)
    observacoes_tecnicas = Column(Text, nullable=True)
    imagem_url = Column(String(500), nullable=True)

    ferramenta = relationship("FerramentaInsumo", back_populates="ficha_tecnica")


class Usuario(Base):
    __tablename__ = "usuarios"

    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(100), nullable=False)
    matricula = Column(String(50), unique=True, index=True, nullable=True)
    perfil = Column(String(50), nullable=True, default="Operador")

    divergencias = relationship("RegistroDivergencia", back_populates="usuario")


class RegistroDivergencia(Base):
    __tablename__ = "registros_divergencias"

    id = Column(Integer, primary_key=True, index=True)
    valor_anterior = Column(String(150), nullable=True)
    valor_novo = Column(String(150), nullable=False)
    observacao = Column(Text, nullable=True)
    data_resolucao = Column(
        DateTime,
        nullable=False,
        server_default=func.now(),
    )
    ferramenta_id = Column(
        Integer,
        ForeignKey("ferramentas_insumos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    usuario_id = Column(
        Integer,
        ForeignKey("usuarios.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    ferramenta = relationship("FerramentaInsumo", back_populates="divergencias")
    usuario = relationship("Usuario", back_populates="divergencias")
