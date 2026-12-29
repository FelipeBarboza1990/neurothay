"""Carga de dados fictícios para desenvolvimento e testes (duas clínicas, todas as tabelas).

Tudo aqui é inventado: nomes no formato do protótipo ("Lucas F."), e-mails no domínio
reservado ``.example``, sem CPF. As colunas ``*_cifrado`` são cifradas de verdade, com a
chave de campos da API (:class:`~neurothay.nucleo.cifra.CifraCampos`; sem
``NEUROTHAY_CHAVE_CAMPOS``, a de desenvolvimento). Os termos assinados
digitalizados apontam para arquivos que não existem no armazenamento; o PDF do relatório
liberado é gerado de verdade quando há armazenamento (``seeds/relatorios.py``).

Como grava:

* clínicas como ``neurothay_plataforma`` e usuários e credenciais como ``neurothay_auth``
  (``SET LOCAL ROLE`` na conexão administrativa, ``INSERT ... ON CONFLICT DO NOTHING``); o
  operador da plataforma direto pela conexão administrativa (em produção quem cadastra
  operadores é a infraestrutura: nenhum papel da aplicação tem ``INSERT`` nessa tabela);
* todo o resto pela engine da API (login membro de ``neurothay_app``) dentro de
  :func:`~neurothay.nucleo.banco.sessao_clinica`: a carga passa pelas mesmas políticas de RLS,
  privilégios e gatilhos que a aplicação.

**Acesso de demonstração (só desenvolvimento):** todos os usuários entram com
:data:`SENHA_DEV`; equipe e operador já têm 2FA ativo com o segredo TOTP determinístico de
:func:`segredo_totp_seed` (``python -m neurothay.totp <email>`` mostra o código atual). Lista
em ``docs/12_ambiente_local.md``.

Determinística (UUIDv5 a partir de nomes fixos, datas fixas) e idempotente: a clínica cujos
dados já existem é pulada inteira, e cada clínica é gravada em uma única transação. A única
exceção é a agenda relativa à data da carga (:func:`_carregar_agenda_relativa`: semana passada,
atual e próxima), completada a cada execução com ``ON CONFLICT DO NOTHING``.
"""

import base64
import hashlib
import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from neurothay.modelos import Base, tabelas_de_clinica
from neurothay.modulos.agenda.modelos import Agendamento, Disponibilidade, SerieAgendamento
from neurothay.modulos.auditoria.modelos import SolicitacaoTitular
from neurothay.modulos.clinica.modelos import Area, Clinica, Habilidade, Sala, TermoConsentimento
from neurothay.modulos.ia.modelos import IaSugestao
from neurothay.modulos.identidade.modelos import (
    Convite,
    CredencialUsuario,
    OperadorPlataforma,
    Usuario,
    Vinculo,
)
from neurothay.modulos.pessoas.modelos import (
    Consentimento,
    Crianca,
    CriancaResponsavel,
    Diagnostico,
    EquipeCrianca,
    Interesse,
    NecessidadeAdaptacao,
    PerfilCrianca,
    Profissional,
    Responsavel,
    SensibilidadeSensorial,
)
from neurothay.modulos.plano.modelos import (
    Estrategia,
    Objetivo,
    ObjetivoHabilidade,
    PlanoAdaptacao,
    PlanoFrequencia,
    PlanoTerapeutico,
)
from neurothay.modulos.portal.modelos import (
    AtividadeCasa,
    Comunicado,
    ComunicadoDestinatario,
    ObservacaoResponsavel,
)
from neurothay.modulos.relatorios.modelos import Documento, Relatorio
from neurothay.modulos.sessoes.modelos import ObservacaoProfissional, Sessao, SessaoObjetivo
from neurothay.nucleo.armazenamento import Armazenamento
from neurothay.nucleo.banco import sessao_clinica
from neurothay.nucleo.cifra import CifraCampos
from neurothay.nucleo.modelos import ChaveIdempotencia
from neurothay.nucleo.seguranca import CifraTotp, Senhas

_ESPACO = uuid.UUID("6f1d3c2a-5b4e-4f00-9a7c-000000005eed")
FUSO_CLINICAS = "America/Sao_Paulo"
_FUSO = timezone(timedelta(hours=-3))  # America/Sao_Paulo, sem horário de verão desde 2019
# Marcador das colunas *_cifrado gravadas por versões antigas da carga (texto legível): a
# carga troca esses valores pelo texto cifrado ao rodar de novo num banco antigo.
MARCADOR = b"SEED_FICTICIO: "
# Colunas cifradas que a carga preenche: (tabela, coluna).
COLUNAS_CIFRADAS: tuple[tuple[str, str], ...] = (
    ("perfil_crianca", "historico_desenvolvimento_cifrado"),
    ("observacoes_responsaveis", "texto_cifrado"),
    ("observacoes_profissionais", "texto_cifrado"),
    ("relatorios", "conteudo_cifrado"),
    ("ia_sugestoes", "conteudo_sugerido_cifrado"),
)


def id_seed(*partes: str) -> uuid.UUID:
    """UUID estável para um registro da carga (o mesmo em toda execução)."""
    return uuid.uuid5(_ESPACO, "/".join(partes))


def _sha256(conteudo: str) -> bytes:
    return hashlib.sha256(conteudo.encode()).digest()


@dataclass(frozen=True)
class Cifrador:
    """Cifra os textos fictícios de uma clínica como a API faz (mesma chave e AAD)."""

    cifra: CifraCampos
    clinica_id: uuid.UUID

    def __call__(self, tabela: str, coluna: str, registro_id: uuid.UUID, texto: str) -> bytes:
        return self.cifra.cifrar(
            self.clinica_id, texto, tabela=tabela, coluna=coluna, registro_id=registro_id
        )


def _instante(dia: date, hora: int, minuto: int = 0) -> datetime:
    return datetime.combine(dia, time(hora, minuto), tzinfo=_FUSO)


@dataclass(frozen=True)
class PessoaSeed:
    chave: str
    nome: str


@dataclass(frozen=True)
class ProfissionalSeed:
    chave: str
    nome: str
    profissao: str
    conselho_sigla: str | None
    conselho_numero: str | None


@dataclass(frozen=True)
class PerfilSeed:
    """Perfil clínico resumido das demais crianças (a primeira tem o perfil do protótipo)."""

    nivel_suporte: int | None
    comunicacao_tipo: str
    comunicacao_descricao: str
    sensibilidade: tuple[str, str, str, str]  # sistema, tipo_resposta, descrição, o que ajuda
    interesse: str
    adaptacao: str


@dataclass(frozen=True)
class CriancaSeed:
    chave: str
    nome: str
    nascimento: date
    sexo: str
    # Das demais crianças: a mãe (representante legal, sem conta no portal) e o perfil.
    mae: PessoaSeed | None = None
    perfil: PerfilSeed | None = None


@dataclass(frozen=True)
class ClinicaSeed:
    chave: str
    nome: str
    dominio: str
    gestor: PessoaSeed
    recepcao: PessoaSeed
    # O primeiro profissional atende na série semanal; o segundo, em escala (sessão avulsa).
    profissionais: tuple[ProfissionalSeed, ...]
    # A primeira criança recebe o prontuário completo; as demais, cadastro, família,
    # consentimento, perfil resumido e equipe.
    criancas: tuple[CriancaSeed, ...]
    # Responsáveis da primeira criança: (pessoa, parentesco); o primeiro é o representante legal.
    responsaveis: tuple[tuple[PessoaSeed, str], ...]


CLINICAS: tuple[ClinicaSeed, ...] = (
    ClinicaSeed(
        chave="alfa",
        nome="Clínica Exemplo Alfa",
        dominio="clinica-alfa.example",
        gestor=PessoaSeed("renata", "Renata Costa"),
        recepcao=PessoaSeed("lia", "Lia Martins"),
        profissionais=(
            ProfissionalSeed("ana", "Ana Souza", "fonoaudiologia", "CRFa", "2-00000"),
            ProfissionalSeed("bruno", "Bruno Lima", "terapia_ocupacional", "CREFITO", "00000-TO"),
            ProfissionalSeed("carla", "Carla Mendes", "psicologia", "CRP", "06/00000"),
            ProfissionalSeed("fabio", "Fábio Nunes", "analise_do_comportamento", "CRP", "06/00001"),
        ),
        criancas=(
            CriancaSeed("lucas", "Lucas F.", date(2019, 8, 14), "masculino"),
            CriancaSeed(
                "helena",
                "Helena M.",
                date(2020, 2, 3),
                "feminino",
                mae=PessoaSeed("claudia", "Cláudia M."),
                perfil=PerfilSeed(
                    nivel_suporte=1,
                    comunicacao_tipo="verbal",
                    comunicacao_descricao="Fala frases completas; evita contato visual prolongado.",
                    sensibilidade=(
                        "tatil",
                        "hiper_responsivo",
                        "Roupas com etiqueta e tecidos ásperos.",
                        "Roupas sem etiqueta; avisar antes de tocar.",
                    ),
                    interesse="Desenhar animais",
                    adaptacao="Combinar a sequência da sessão no começo, com 3 figuras.",
                ),
            ),
            CriancaSeed(
                "sofia",
                "Sofia A.",
                date(2018, 11, 21),
                "feminino",
                mae=PessoaSeed("roberta", "Roberta A."),
                perfil=PerfilSeed(
                    nivel_suporte=None,
                    comunicacao_tipo="nao_verbal",
                    comunicacao_descricao="Comunica por gestos e prancha de comunicação.",
                    sensibilidade=(
                        "vestibular",
                        "busca_sensorial",
                        "Procura balanço e giros.",
                        "Pausa no balanço entre as atividades.",
                    ),
                    interesse="Bolhas de sabão",
                    adaptacao="Prancha de comunicação sempre à vista.",
                ),
            ),
        ),
        responsaveis=(
            (PessoaSeed("mariana", "Mariana F."), "mae"),
            (PessoaSeed("paulo", "Paulo F."), "pai"),
        ),
    ),
    ClinicaSeed(
        chave="beta",
        nome="Clínica Exemplo Beta",
        dominio="clinica-beta.example",
        gestor=PessoaSeed("julia", "Júlia Prado"),
        recepcao=PessoaSeed("otavio", "Otávio Reis"),
        profissionais=(
            ProfissionalSeed("elisa", "Elisa Rocha", "fonoaudiologia", "CRFa", "2-00001"),
            ProfissionalSeed("diego", "Diego Alves", "fisioterapia", "CREFITO", "00001-F"),
            ProfissionalSeed("gabriela", "Gabriela P.", "psicopedagogia", None, None),
        ),
        criancas=(
            CriancaSeed("davi", "Davi R.", date(2020, 5, 9), "masculino"),
            CriancaSeed(
                "miguel",
                "Miguel T.",
                date(2019, 1, 30),
                "masculino",
                mae=PessoaSeed("sandra", "Sandra T."),
                perfil=PerfilSeed(
                    nivel_suporte=2,
                    comunicacao_tipo="verbal",
                    comunicacao_descricao="Palavras isoladas; repete frases de desenhos.",
                    sensibilidade=(
                        "auditivo",
                        "hiper_responsivo",
                        "Choro de outras crianças.",
                        "Fone abafador e sala afastada da recepção.",
                    ),
                    interesse="Carros",
                    adaptacao="Timer visual antes de trocar de atividade.",
                ),
            ),
            CriancaSeed(
                "alice",
                "Alice B.",
                date(2021, 7, 12),
                "feminino",
                mae=PessoaSeed("fernanda", "Fernanda B."),
                perfil=PerfilSeed(
                    nivel_suporte=None,
                    comunicacao_tipo="verbal",
                    comunicacao_descricao="Atraso de fala; usa frases de 2 palavras.",
                    sensibilidade=(
                        "gustativo",
                        "hiper_responsivo",
                        "Recusa alimentos pastosos.",
                        "Oferecer opções com textura firme.",
                    ),
                    interesse="Músicas com gestos",
                    adaptacao="Atividades curtas, de até 10 minutos.",
                ),
            ),
        ),
        responsaveis=((PessoaSeed("patricia", "Patrícia R."), "mae"),),
    ),
)


# Senha de todos os usuários fictícios. Só desenvolvimento: os seeds recusam produção.
SENHA_DEV = "NeuroThay-dev-2026!"
EMAIL_OPERADOR = "operador@neurothay.example"
# Equipe ainda sem 2FA, para exercitar o primeiro acesso (etapa configurar_segundo_fator).
SEM_2FA = frozenset({"carla@clinica-alfa.example"})
# Profissional da Alfa que também atende na Beta: dois contextos (tela de escolha).
MULTICLINICA = ("alfa", "fabio", "beta")
_ATIVACAO_2FA = datetime(2026, 6, 1, 12, tzinfo=UTC)


def _email(nome_chave: str, dominio: str) -> str:
    return f"{nome_chave}@{dominio}"


def segredo_totp_seed(email: str) -> str:
    """Segredo TOTP (base32, 32 caracteres) de um usuário fictício: derivado do e-mail."""
    resumo = hashlib.sha256(f"neurothay-seed-totp:{email}".encode()).digest()
    return base64.b32encode(resumo).decode()[:32]


@dataclass(frozen=True)
class UsuarioSeed:
    id: uuid.UUID
    email: str
    nome: str
    perfil: str  # gestor, recepcao, profissional, responsavel ou operador
    clinica: str | None

    @property
    def dois_fatores(self) -> bool:
        return self.perfil != "responsavel" and self.email not in SEM_2FA


def _usuarios(c: ClinicaSeed) -> list[UsuarioSeed]:
    pessoas = [
        (c.gestor, "gestor"),
        (c.recepcao, "recepcao"),
        *((PessoaSeed(p.chave, p.nome), "profissional") for p in c.profissionais),
        (c.responsaveis[0][0], "responsavel"),  # representante legal com acesso ao portal
    ]
    return [
        UsuarioSeed(
            id=id_seed(c.chave, "usuario", p.chave),
            email=_email(p.chave, c.dominio),
            nome=p.nome,
            perfil=perfil,
            clinica=c.nome,
        )
        for p, perfil in pessoas
    ]


def usuarios_seed() -> list[UsuarioSeed]:
    """Todos os usuários fictícios que podem entrar no sistema."""
    operador = UsuarioSeed(
        id=id_seed("plataforma", "usuario", "operador"),
        email=EMAIL_OPERADOR,
        nome="Operadora NeuroThay",
        perfil="operador",
        clinica=None,
    )
    return [*(u for c in CLINICAS for u in _usuarios(c)), operador]


async def _carregar_globais(engine_admin: AsyncEngine, senhas: Senhas, cifra: CifraTotp) -> None:
    """Clínicas (papel da plataforma), usuários e credenciais (papel de identidade)."""
    clinicas = [{"id": id_seed(c.chave, "clinica"), "nome": c.nome} for c in CLINICAS]
    usuarios = usuarios_seed()
    senha_hash = await senhas.gerar_hash(SENHA_DEV)
    credenciais = [
        {
            "usuario_id": u.id,
            "senha_hash": senha_hash,
            "totp_segredo_cifrado": (
                cifra.cifrar(segredo_totp_seed(u.email), u.id) if u.dois_fatores else None
            ),
            "totp_ativado_em": _ATIVACAO_2FA if u.dois_fatores else None,
        }
        for u in usuarios
    ]
    async with engine_admin.begin() as conexao:
        await conexao.execute(text("SET LOCAL ROLE neurothay_plataforma"))
        await conexao.execute(insert(Clinica).values(clinicas).on_conflict_do_nothing())
        await conexao.execute(text("SET LOCAL ROLE neurothay_auth"))
        await conexao.execute(
            insert(Usuario)
            .values([{"id": u.id, "email": u.email, "nome": u.nome} for u in usuarios])
            .on_conflict_do_nothing()
        )
        await conexao.execute(
            insert(CredencialUsuario).values(credenciais).on_conflict_do_nothing()
        )
        await conexao.execute(text("RESET ROLE"))
        await conexao.execute(
            insert(OperadorPlataforma)
            .values([{"usuario_id": u.id} for u in usuarios if u.perfil == "operador"])
            .on_conflict_do_nothing()
        )


async def _carregar_recepcao(sessao: AsyncSession, c: ClinicaSeed) -> None:
    """Vínculo da recepção (idempotente: também completa bancos carregados antes dela)."""
    await sessao.execute(
        insert(Vinculo)
        .values(
            id=id_seed(c.chave, "vinculo", "recepcao"),
            clinica_id=id_seed(c.chave, "clinica"),
            usuario_id=id_seed(c.chave, "usuario", c.recepcao.chave),
            perfil="recepcao",
        )
        .on_conflict_do_nothing()
    )


async def _carregar_multiclinica(sessao: AsyncSession, c: ClinicaSeed) -> None:
    """Cadastro e vínculo do profissional de outra clínica (idempotente)."""
    origem, chave, destino = MULTICLINICA
    if c.chave != destino:
        return
    clinica_origem = next(x for x in CLINICAS if x.chave == origem)
    pessoa = next(p for p in clinica_origem.profissionais if p.chave == chave)
    usuario_id = id_seed(origem, "usuario", chave)
    cid = id_seed(destino, "clinica")
    await sessao.execute(
        insert(Profissional)
        .values(
            id=id_seed(destino, "profissional", f"{origem}-{chave}"),
            clinica_id=cid,
            usuario_id=usuario_id,
            nome=pessoa.nome,
            email=_email(chave, clinica_origem.dominio),
            profissao=pessoa.profissao,
            conselho_sigla=pessoa.conselho_sigla,
            conselho_numero=pessoa.conselho_numero,
            conselho_uf="SP" if pessoa.conselho_sigla else None,
        )
        .on_conflict_do_nothing()
    )
    await sessao.execute(
        insert(Vinculo)
        .values(
            id=id_seed(destino, "vinculo", f"{origem}-{chave}"),
            clinica_id=cid,
            usuario_id=usuario_id,
            perfil="profissional",
        )
        .on_conflict_do_nothing()
    )


async def _gravar(sessao: AsyncSession, *objetos: Base) -> None:
    # Um flush por grupo, na ordem das chaves estrangeiras (os modelos não têm relationship()).
    sessao.add_all(objetos)
    await sessao.flush()


# Termos publicados em cada clínica: (chave do id, finalidade, texto fictício).
TERMOS: tuple[tuple[str, str, str], ...] = (
    (
        "atendimento",
        "atendimento_e_prontuario",
        "Termo fictício de consentimento (dados de demonstração). Autorizo a clínica a tratar "
        "os dados pessoais e de saúde da criança para o atendimento terapêutico e a guarda do "
        "prontuário. Posso revogar este consentimento a qualquer momento; o prontuário continua "
        "guardado pelo prazo legal.",
    ),
    (
        "portal",
        "portal_responsaveis",
        "Termo fictício de consentimento (dados de demonstração). Autorizo a clínica a "
        "disponibilizar no portal dos responsáveis a agenda, os relatórios liberados e as "
        "atividades para casa da criança. Posso revogar este consentimento a qualquer momento.",
    ),
)


def _perfil_principal(
    i: Callable[..., uuid.UUID],
    cid: uuid.UUID,
    crianca: uuid.UUID,
    autor: uuid.UUID,
    cif: Cifrador,
) -> list[Base]:
    """Perfil clínico da primeira criança, com os dados do protótipo (``crianca.html``)."""
    perfil_id = i("perfil", "principal")
    historico = {
        "gestacao_e_nascimento": "Gestação a termo, parto sem intercorrências (fictício).",
        "marcos": [
            {"marco": "Andou", "idade_meses": 15},
            {"marco": "Primeiras palavras", "idade_meses": 36},
            {"marco": "Desfralde diurno", "idade_meses": 48},
        ],
        "historico_escolar": "1º ano do ensino fundamental, com mediadora.",
        "atendimentos_anteriores": "Fonoaudiologia em outro serviço, de 2022 a 2024.",
    }
    sensibilidades = [
        (
            "auditiva",
            "auditivo",
            "hiper_responsivo",
            "Sons altos e repentinos (secador de mãos, liquidificador): tapa os ouvidos, "
            "pode se jogar no chão.",
            "Fone abafador; avisar antes.",
            True,
        ),
        (
            "visual",
            "visual",
            "hiper_responsivo",
            "Luz fluorescente forte: fecha os olhos, recusa a atividade.",
            "Sala 2 com luz reduzida.",
            True,
        ),
        (
            "tatil",
            "tatil",
            "hiper_responsivo",
            "Toque leve sem aviso: se afasta, chora.",
            "Avisar e tocar com firmeza.",
            True,
        ),
        (
            "proprioceptiva",
            "proprioceptivo",
            "busca_sensorial",
            "Busca pressão profunda (abraço apertado, cobertor pesado) e balanço.",
            "Pressão profunda nos ombros.",
            False,
        ),
    ]
    interesses = ["Dinossauros", "Trens", "Números e contagem", "Música infantil em volume baixo"]
    adaptacoes = [
        ("rotina", "Rotina visual no início de cada sessão, com 3 a 4 figuras.", None),
        ("timer", "Timer visual 2 minutos antes de trocar de atividade.", "Transições"),
        ("fone", "Fone abafador disponível na sala.", None),
        ("sala", "Atendimento na Sala 2 (luz reduzida, sem janela para a rua).", None),
        ("cadeira", "Cadeira com apoio para os pés nas atividades de mesa.", "Atividades de mesa"),
    ]
    return [
        PerfilCrianca(
            id=perfil_id,
            clinica_id=cid,
            crianca_id=crianca,
            nivel_suporte=2,
            nivel_suporte_fonte="informado_por_responsavel",
            comunicacao_tipo="verbal",
            comunicacao_descricao=(
                "Fala frases curtas, de 2 a 3 palavras, principalmente para pedir. Usa cartões "
                "com figuras para escolher atividades e para pedir pausa. Entende instruções "
                "simples com apoio visual."
            ),
            recursos_comunicacao=["cartões com figuras", "gestos"],
            historico_desenvolvimento_cifrado=cif(
                "perfil_crianca",
                "historico_desenvolvimento_cifrado",
                perfil_id,
                json.dumps(historico, ensure_ascii=False),
            ),
            atualizado_por_usuario_id=autor,
        ),
        *(
            SensibilidadeSensorial(
                id=i("sensibilidade", chave),
                clinica_id=cid,
                crianca_id=crianca,
                sistema=sistema,
                tipo_resposta=resposta,
                descricao=descricao,
                o_que_ajuda=ajuda,
                destaque=destaque,
            )
            for chave, sistema, resposta, descricao, ajuda, destaque in sensibilidades
        ),
        *(
            Interesse(id=i("interesse", nome), clinica_id=cid, crianca_id=crianca, descricao=nome)
            for nome in interesses
        ),
        Interesse(
            id=i("interesse", "massinha"),
            clinica_id=cid,
            crianca_id=crianca,
            descricao="Massinha",
            observacao="Usada como pausa entre tarefas.",
        ),
        *(
            NecessidadeAdaptacao(
                id=i("necessidade", chave),
                clinica_id=cid,
                crianca_id=crianca,
                descricao=descricao,
                contexto=contexto,
            )
            for chave, descricao, contexto in adaptacoes
        ),
    ]


def _perfil_resumido(
    i: Callable[..., uuid.UUID], cid: uuid.UUID, k: CriancaSeed, autor: uuid.UUID
) -> list[Base]:
    assert k.perfil is not None  # noqa: S101 - só as crianças com perfil resumido
    p = k.perfil
    crianca = i("crianca", k.chave)
    sistema, resposta, descricao, ajuda = p.sensibilidade
    return [
        PerfilCrianca(
            id=i("perfil", k.chave),
            clinica_id=cid,
            crianca_id=crianca,
            nivel_suporte=p.nivel_suporte,
            nivel_suporte_fonte="informado_por_responsavel" if p.nivel_suporte else None,
            comunicacao_tipo=p.comunicacao_tipo,
            comunicacao_descricao=p.comunicacao_descricao,
            atualizado_por_usuario_id=autor,
        ),
        SensibilidadeSensorial(
            id=i("sensibilidade", k.chave),
            clinica_id=cid,
            crianca_id=crianca,
            sistema=sistema,
            tipo_resposta=resposta,
            descricao=descricao,
            o_que_ajuda=ajuda,
            destaque=True,
        ),
        Interesse(
            id=i("interesse", k.chave), clinica_id=cid, crianca_id=crianca, descricao=p.interesse
        ),
        NecessidadeAdaptacao(
            id=i("necessidade", k.chave), clinica_id=cid, crianca_id=crianca, descricao=p.adaptacao
        ),
    ]


async def _carregar_clinica(sessao: AsyncSession, c: ClinicaSeed, cif: Cifrador) -> None:
    cid = id_seed(c.chave, "clinica")

    def i(*partes: str) -> uuid.UUID:
        return id_seed(c.chave, *partes)

    gestor_u = i("usuario", c.gestor.chave)
    principal = c.criancas[0]
    crianca = i("crianca", principal.chave)
    legal = c.responsaveis[0][0]
    prof_serie, prof_escala = c.profissionais[0], c.profissionais[1]
    p_serie, p_escala = i("profissional", prof_serie.chave), i("profissional", prof_escala.chave)
    agora = datetime.now(UTC)

    # Acesso e equipe da clínica.
    await _gravar(
        sessao,
        Vinculo(id=i("vinculo", "gestor"), clinica_id=cid, usuario_id=gestor_u, perfil="gestor"),
        *(
            Vinculo(
                id=i("vinculo", p.chave),
                clinica_id=cid,
                usuario_id=i("usuario", p.chave),
                perfil="profissional",
            )
            for p in c.profissionais
        ),
        Vinculo(
            id=i("vinculo", legal.chave),
            clinica_id=cid,
            usuario_id=i("usuario", legal.chave),
            perfil="responsavel",
        ),
        *(
            Profissional(
                id=i("profissional", p.chave),
                clinica_id=cid,
                usuario_id=i("usuario", p.chave),
                nome=p.nome,
                email=_email(p.chave, c.dominio),
                profissao=p.profissao,
                conselho_sigla=p.conselho_sigla,
                conselho_numero=p.conselho_numero,
                conselho_uf="SP" if p.conselho_sigla else None,
            )
            for p in c.profissionais
        ),
        Sala(id=i("sala", "1"), clinica_id=cid, nome="Sala 1"),
        Sala(id=i("sala", "2"), clinica_id=cid, nome="Sala 2 (luz reduzida)"),
        Area(id=i("area", "comunicacao"), clinica_id=cid, nome="Comunicação"),
        Area(id=i("area", "autonomia"), clinica_id=cid, nome="Autonomia"),
        Area(id=i("area", "interacao"), clinica_id=cid, nome="Interação social"),
        Area(id=i("area", "regulacao"), clinica_id=cid, nome="Regulação sensorial"),
        Area(id=i("area", "motricidade"), clinica_id=cid, nome="Motricidade"),
        *(
            TermoConsentimento(
                id=i("termo", chave),
                clinica_id=cid,
                finalidade=finalidade,
                versao="1.0",
                texto=texto,
                texto_sha256=_sha256(texto),
                publicado_em=_instante(date(2026, 1, 5), 9),
            )
            for chave, finalidade, texto in TERMOS
        ),
    )
    await _gravar(
        sessao,
        Habilidade(
            id=i("habilidade", "pedir"),
            clinica_id=cid,
            area_id=i("area", "comunicacao"),
            nome="Pedir ajuda ou pausa",
        ),
        Habilidade(
            id=i("habilidade", "vestir"),
            clinica_id=cid,
            area_id=i("area", "autonomia"),
            nome="Vestir-se",
        ),
        Habilidade(
            id=i("habilidade", "interagir"),
            clinica_id=cid,
            area_id=i("area", "interacao"),
            nome="Iniciar interação com colegas",
        ),
        Habilidade(
            id=i("habilidade", "esperar"),
            clinica_id=cid,
            area_id=i("area", "interacao"),
            nome="Esperar a vez",
            descricao="Aguardar a própria vez em jogos e conversas.",
        ),
        Habilidade(
            id=i("habilidade", "regular"),
            clinica_id=cid,
            area_id=i("area", "regulacao"),
            nome="Tolerar sons do ambiente",
        ),
        Habilidade(
            id=i("habilidade", "pinca"),
            clinica_id=cid,
            area_id=i("area", "motricidade"),
            nome="Movimento de pinça",
        ),
        Disponibilidade(
            id=i("disponibilidade", prof_serie.chave),
            clinica_id=cid,
            profissional_id=p_serie,
            dia_semana=2,
            hora_inicio=time(13),
            hora_fim=time(18),
            sala_id=i("sala", "2"),
            vigente_de=date(2026, 6, 1),
        ),
        *(
            Crianca(
                id=i("crianca", k.chave),
                clinica_id=cid,
                nome=k.nome,
                data_nascimento=k.nascimento,
                sexo=k.sexo,
                data_inicio_atendimento=date(2024, 8, 1) if k is principal else date(2026, 6, 1),
            )
            for k in c.criancas
        ),
        *(
            Responsavel(
                id=i("responsavel", r.chave),
                clinica_id=cid,
                usuario_id=i("usuario", r.chave) if r is legal else None,
                nome=r.nome,
                email=_email(r.chave, c.dominio),
            )
            for r in [*(r for r, _ in c.responsaveis), *(k.mae for k in c.criancas if k.mae)]
        ),
    )

    # Família, perfil clínico e equipe da criança.
    demais = [k for k in c.criancas if k.mae is not None and k.perfil is not None]
    await _gravar(
        sessao,
        *(
            CriancaResponsavel(
                id=i("crianca_responsavel", r.chave),
                clinica_id=cid,
                crianca_id=crianca,
                responsavel_id=i("responsavel", r.chave),
                parentesco=parentesco,
                representante_legal=r is legal,
                pode_acessar_portal=True,
                inicio=date(2026, 6, 1),
            )
            for r, parentesco in c.responsaveis
        ),
        *(
            CriancaResponsavel(
                id=i("crianca_responsavel", k.mae.chave),
                clinica_id=cid,
                crianca_id=i("crianca", k.chave),
                responsavel_id=i("responsavel", k.mae.chave),
                parentesco="mae",
                representante_legal=True,
                inicio=date(2026, 6, 1),
            )
            for k in demais
            if k.mae is not None
        ),
        *(
            EquipeCrianca(
                id=i("equipe", k.chave, p.chave),
                clinica_id=cid,
                crianca_id=i("crianca", k.chave),
                profissional_id=i("profissional", p.chave),
                inicio=date(2026, 6, 1),
            )
            for k in c.criancas
            for p in (c.profissionais if k is principal else c.profissionais[:1])
        ),
        *_perfil_principal(i, cid, crianca, gestor_u, cif),
        *(objeto for k in demais for objeto in _perfil_resumido(i, cid, k, gestor_u)),
        # Termos assinados digitalizados (evidência do consentimento registrado pela clínica).
        *(
            Documento(
                id=i("documento", "termo", k.chave),
                clinica_id=cid,
                crianca_id=i("crianca", k.chave),
                categoria="termo_consentimento",
                nome_arquivo=f"termo-consentimento-{k.chave}.pdf",
                chave_objeto=f"clinicas/{cid}/{i('documento', 'termo', k.chave)}",
                mime_tipo="application/pdf",
                tamanho_bytes=2048,
                sha256=_sha256(f"seed termo {k.chave}"),
                status="disponivel",
            )
            for k in c.criancas
            if k is principal or k in demais
        ),
    )
    representantes = [(principal, legal), *((k, k.mae) for k in demais if k.mae is not None)]
    await _gravar(
        sessao,
        *(
            Consentimento(
                id=i("consentimento", r.chave),
                clinica_id=cid,
                crianca_id=i("crianca", k.chave),
                responsavel_id=i("responsavel", r.chave),
                termo_id=i("termo", "atendimento"),
                finalidade="atendimento_e_prontuario",
                meio="assinatura_digitalizada",
                concedido_em=_instante(date(2026, 1, 12), 10),
                evidencia_documento_id=i("documento", "termo", k.chave),
                registrado_por_usuario_id=gestor_u,
            )
            for k, r in representantes
        ),
        Diagnostico(
            id=i("diagnostico", "tea"),
            clinica_id=cid,
            crianca_id=crianca,
            descricao="Transtorno do espectro autista (laudo externo fictício de 2023)",
            cid_versao="CID-11",
            cid_codigo="6A02",
            fonte="informado_por_responsavel",
            informado_por_responsavel_id=i("responsavel", legal.chave),
            data_diagnostico=date(2023, 4, 10),
            criado_por_usuario_id=gestor_u,
        ),
    )

    await _carregar_plano(sessao, c, cid, crianca, p_serie, p_escala, gestor_u)
    await _carregar_agenda_e_sessoes(sessao, c, cid, crianca, p_serie, p_escala, gestor_u, cif)

    # Portal, relatório, LGPD, idempotência e IA (fase 2).
    objetivo_pedir = i("objetivo", "v2", "pedir")
    documento = i("documento", "relatorio-dez")
    sessoes_ids = [str(i("sessao", str(n))) for n in range(4)]
    await _gravar(
        sessao,
        ObservacaoResponsavel(
            id=i("observacao_responsavel", "1"),
            clinica_id=cid,
            crianca_id=crianca,
            responsavel_id=i("responsavel", legal.chave),
            data_referencia=date(2026, 12, 13),
            texto_cifrado=cif(
                "observacoes_responsaveis",
                "texto_cifrado",
                i("observacao_responsavel", "1"),
                "Pediu 'água, por favor' sozinho no almoço.",
            ),
        ),
        AtividadeCasa(
            id=i("atividade_casa", "cartoes"),
            clinica_id=cid,
            crianca_id=crianca,
            profissional_id=p_serie,
            objetivo_id=objetivo_pedir,
            titulo="Cartões de ajuda e pausa em casa",
            instrucoes="Deixe os cartões à vista nas refeições; espere 5 segundos antes de ajudar.",
            frequencia_sugerida="todos os dias",
            status="publicada",
            publicada_em=_instante(date(2026, 12, 4), 18),
        ),
        Comunicado(
            id=i("comunicado", "recesso"),
            clinica_id=cid,
            autor_usuario_id=gestor_u,
            titulo="Recesso de fim de ano",
            corpo="A clínica não terá atendimentos entre 24/12 e 01/01 (aviso fictício).",
            alcance="todos_responsaveis",
            publicado_em=_instante(date(2026, 12, 10), 9),
        ),
        Documento(
            id=documento,
            clinica_id=cid,
            crianca_id=crianca,
            categoria="relatorio",
            nome_arquivo="relatorio-evolucao-dez-2026.pdf",
            chave_objeto=f"clinicas/{cid}/{documento}",
            mime_tipo="application/pdf",
            tamanho_bytes=1024,
            sha256=_sha256(f"seed {documento}"),
            status="disponivel",
        ),
        Convite(
            id=i("convite", "recepcao"),
            clinica_id=cid,
            email=_email("recepcao", c.dominio),
            perfil="recepcao",
            token_hash=_sha256(f"seed convite {cid}"),
            criado_por_usuario_id=gestor_u,
            expira_em=agora + timedelta(days=7),
        ),
        SolicitacaoTitular(
            id=i("solicitacao", "acesso"),
            clinica_id=cid,
            crianca_id=crianca,
            responsavel_id=i("responsavel", legal.chave),
            tipo="confirmacao_e_acesso",
            descricao="Pedido fictício de cópia dos dados.",
            prazo_resposta=date(2027, 1, 12),
        ),
        ChaveIdempotencia(
            id=i("idempotencia", "1"),
            clinica_id=cid,
            usuario_id=gestor_u,
            chave=f"seed-{c.chave}-0001",
            rota="POST /v1/comunicados",
            hash_requisicao=_sha256(f"seed idempotencia {cid}"),
            status_resposta=201,
            corpo_resposta={"id": str(i("comunicado", "recesso"))},
        ),
        IaSugestao(
            id=i("ia", "resumo"),
            clinica_id=cid,
            crianca_id=crianca,
            tipo="resumo_evolucao",
            solicitado_por_usuario_id=i("usuario", prof_serie.chave),
            referencias_entrada={"sessoes": sessoes_ids},
            provedor="ficticio",
            modelo="nenhum",
            versao_prompt="0",
            conteudo_sugerido_cifrado=cif(
                "ia_sugestoes",
                "conteudo_sugerido_cifrado",
                i("ia", "resumo"),
                "Sugestão fictícia pendente de revisão.",
            ),
        ),
    )
    await _gravar(
        sessao,
        ComunicadoDestinatario(
            id=i("destinatario", legal.chave),
            clinica_id=cid,
            comunicado_id=i("comunicado", "recesso"),
            responsavel_id=i("responsavel", legal.chave),
            crianca_id=crianca,
            lido_em=_instante(date(2026, 12, 10), 20),
        ),
        Relatorio(
            id=i("relatorio", "dez"),
            clinica_id=cid,
            crianca_id=crianca,
            autor_profissional_id=p_serie,
            titulo="Relatório de evolução: dezembro de 2026",
            periodo_inicio=date(2026, 12, 1),
            periodo_fim=date(2026, 12, 22),
            conteudo_cifrado=cif(
                "relatorios", "conteudo_cifrado", i("relatorio", "dez"), "Relatório fictício."
            ),
            status="liberado_responsaveis",
            finalizado_em=_instante(date(2026, 12, 22), 17),
            liberado_em=_instante(date(2026, 12, 23), 9),
            liberado_por_usuario_id=gestor_u,
            documento_id=documento,
        ),
    )


async def _carregar_plano(
    sessao: AsyncSession,
    c: ClinicaSeed,
    cid: uuid.UUID,
    crianca: uuid.UUID,
    p_serie: uuid.UUID,
    p_escala: uuid.UUID,
    gestor_u: uuid.UUID,
) -> None:
    """Plano versão 1 (substituído) e versão 2 (vigente), com os mesmos objetivos-base."""

    def i(*partes: str) -> uuid.UUID:
        return id_seed(c.chave, *partes)

    planos: list[PlanoTerapeutico] = []
    for versao, desde in ((1, date(2026, 6, 1)), (2, date(2026, 12, 1))):
        v = f"v{versao}"
        plano = PlanoTerapeutico(
            id=i("plano", v),
            clinica_id=cid,
            crianca_id=crianca,
            versao=versao,
            plano_anterior_id=i("plano", "v1") if versao == 2 else None,
            criado_por_usuario_id=gestor_u,
        )
        await _gravar(sessao, plano)
        pedir = Objetivo(
            id=i("objetivo", v, "pedir"),
            clinica_id=cid,
            plano_id=plano.id,
            crianca_id=crianca,
            objetivo_base_id=i("objetivo", "v1", "pedir"),
            area_id=i("area", "comunicacao"),
            horizonte="curto",
            descricao="Pedir ajuda ou pausa com cartão ou fala",
            criterio_alcance="80% das oportunidades em 3 sessões seguidas",
            tipo_medida="percentual",
            meta_valor=Decimal(80),
            profissional_responsavel_id=p_serie,
            visivel_responsaveis=True,
            ordem=1,
        )
        vestir = Objetivo(
            id=i("objetivo", v, "vestir"),
            clinica_id=cid,
            plano_id=plano.id,
            crianca_id=crianca,
            objetivo_base_id=i("objetivo", "v1", "vestir"),
            area_id=i("area", "autonomia"),
            horizonte="medio",
            descricao="Vestir camiseta com apoio mínimo",
            criterio_alcance="Nível 3 em 4 sessões seguidas",
            tipo_medida="escala",
            escala_min=0,
            escala_max=4,
            escala_rotulos={"0": "ajuda total", "4": "independente"},
            meta_valor=Decimal(3),
            profissional_responsavel_id=p_escala,
            ordem=2,
        )
        interagir = Objetivo(
            id=i("objetivo", v, "interagir"),
            clinica_id=cid,
            plano_id=plano.id,
            crianca_id=crianca,
            objetivo_base_id=i("objetivo", "v1", "interagir"),
            area_id=i("area", "interacao"),
            horizonte="medio",
            descricao="Iniciar interação com um colega durante a brincadeira",
            criterio_alcance="4 iniciativas por sessão em 4 sessões seguidas",
            tipo_medida="frequencia",
            meta_valor=Decimal(4),
            profissional_responsavel_id=p_serie,
            visivel_responsaveis=True,
            ordem=3,
        )
        objetivos = [pedir, vestir, interagir]
        # Habilidades dos objetivos novos (pedir e vestir são ligados logo abaixo).
        ligacoes = [("interagir", "interagir"), ("interagir", "esperar")]
        if versao == 2:
            # Objetivo novo na revisão de dezembro: a linha do gráfico começa no meio do período.
            objetivos.append(
                Objetivo(
                    id=i("objetivo", v, "regular"),
                    clinica_id=cid,
                    plano_id=plano.id,
                    crianca_id=crianca,
                    objetivo_base_id=i("objetivo", v, "regular"),
                    area_id=i("area", "regulacao"),
                    horizonte="longo",
                    descricao="Manter-se na atividade com sons do ambiente usando o abafador",
                    criterio_alcance="Nível 3 em 3 sessões seguidas, sem sair da sala",
                    tipo_medida="escala",
                    escala_min=0,
                    escala_max=4,
                    escala_rotulos={"0": "sai da atividade", "4": "permanece sem apoio"},
                    meta_valor=Decimal(3),
                    profissional_responsavel_id=p_escala,
                    ordem=4,
                )
            )
            ligacoes.append(("regular", "regular"))
        await _gravar(sessao, *objetivos)
        await _gravar(
            sessao,
            *(
                ObjetivoHabilidade(
                    id=i("objetivo_habilidade", v, objetivo, habilidade),
                    clinica_id=cid,
                    objetivo_id=i("objetivo", v, objetivo),
                    habilidade_id=i("habilidade", habilidade),
                )
                for objetivo, habilidade in ligacoes
            ),
        )
        await _gravar(
            sessao,
            ObjetivoHabilidade(
                id=i("objetivo_habilidade", v, "pedir"),
                clinica_id=cid,
                objetivo_id=pedir.id,
                habilidade_id=i("habilidade", "pedir"),
            ),
            ObjetivoHabilidade(
                id=i("objetivo_habilidade", v, "vestir"),
                clinica_id=cid,
                objetivo_id=vestir.id,
                habilidade_id=i("habilidade", "vestir"),
            ),
            Estrategia(
                id=i("estrategia", v, "pedir"),
                clinica_id=cid,
                plano_id=plano.id,
                objetivo_id=pedir.id,
                descricao="Cartões 'ajuda' e 'pausa' à vista; esperar 5 segundos antes da dica.",
            ),
            Estrategia(
                id=i("estrategia", v, "geral"),
                clinica_id=cid,
                plano_id=plano.id,
                descricao="Usar temas de interesse para abrir as atividades.",
            ),
            PlanoAdaptacao(
                id=i("adaptacao", v),
                clinica_id=cid,
                plano_id=plano.id,
                descricao="Timer visual 2 minutos antes de trocar de atividade.",
            ),
            PlanoFrequencia(
                id=i("frequencia", v, "serie"),
                clinica_id=cid,
                plano_id=plano.id,
                profissao=c.profissionais[0].profissao,
                profissional_id=p_serie,
                sessoes_por_semana=Decimal(2),
                duracao_minutos=45,
            ),
            PlanoFrequencia(
                id=i("frequencia", v, "escala"),
                clinica_id=cid,
                plano_id=plano.id,
                profissao=c.profissionais[1].profissao,
                profissional_id=p_escala,
                sessoes_por_semana=Decimal(1),
                duracao_minutos=45,
            ),
        )
        # Só a versão anterior sai de vigência antes de a nova entrar (um vigente por criança).
        if planos:
            planos[-1].status = "substituido"
            planos[-1].vigente_ate = desde - timedelta(days=1)
            await sessao.flush()
        plano.status = "vigente"
        plano.vigente_desde = desde
        plano.data_proxima_revisao = desde + timedelta(days=182)
        plano.revisado_por_profissional_id = p_serie
        plano.revisado_em = _instante(desde, 9)
        await sessao.flush()
        planos.append(plano)


async def _carregar_agenda_e_sessoes(
    sessao: AsyncSession,
    c: ClinicaSeed,
    cid: uuid.UUID,
    crianca: uuid.UUID,
    p_serie: uuid.UUID,
    p_escala: uuid.UUID,
    gestor_u: uuid.UUID,
    cif: Cifrador,
) -> None:
    """Série terça/quinta às 14h (realizadas, uma falta, futuras) e uma sessão avulsa."""

    def i(*partes: str) -> uuid.UUID:
        return id_seed(c.chave, *partes)

    serie = SerieAgendamento(
        id=i("serie", "terca-quinta"),
        clinica_id=cid,
        crianca_id=crianca,
        profissional_id=p_serie,
        sala_id=i("sala", "2"),
        dias_semana=[2, 4],
        hora_inicio=time(14),
        duracao_minutos=45,
        data_inicio=date(2026, 12, 1),
        gerada_ate=date(2027, 1, 7),
        criado_por_usuario_id=gestor_u,
    )
    await _gravar(sessao, serie)
    ocorrencias = [
        (date(2026, 12, 1), "realizado"),
        (date(2026, 12, 3), "realizado"),
        (date(2026, 12, 8), "realizado"),
        (date(2026, 12, 15), "falta"),
        (date(2027, 1, 5), "agendado"),
        (date(2027, 1, 7), "agendado"),
    ]
    agendamentos = [
        Agendamento(
            id=i("agendamento", dia.isoformat()),
            clinica_id=cid,
            crianca_id=crianca,
            profissional_id=p_serie,
            sala_id=i("sala", "2"),
            serie_id=serie.id,
            inicio=_instante(dia, 14),
            fim=_instante(dia, 14, 45),
            status=status,
            falta_justificada=True if status == "falta" else None,
            justificativa="Criança com febre (fictício)." if status == "falta" else None,
            criado_por_usuario_id=gestor_u,
        )
        for dia, status in ocorrencias
    ]
    avulso = Agendamento(
        id=i("agendamento", "avulso"),
        clinica_id=cid,
        crianca_id=crianca,
        profissional_id=p_escala,
        sala_id=i("sala", "1"),
        inicio=_instante(date(2026, 12, 2), 10),
        fim=_instante(date(2026, 12, 2), 10, 50),
        status="realizado",
        criado_por_usuario_id=gestor_u,
    )
    await _gravar(sessao, *agendamentos, avulso)

    realizados = [a for a in agendamentos if a.status == "realizado"]
    sessoes = [
        Sessao(
            id=i("sessao", str(n)),
            clinica_id=cid,
            agendamento_id=a.id,
            crianca_id=crianca,
            profissional_id=a.profissional_id,
            realizada_em=a.inicio,
            atividades=["cartões de pedido", "jogo com trens"],
            status="finalizada",
            finalizada_em=a.fim,
            criado_por_usuario_id=gestor_u,
        )
        for n, a in enumerate([*realizados, avulso])
    ]
    await _gravar(sessao, *sessoes)
    medidas: list[Base] = [
        SessaoObjetivo(
            id=i("medida", str(n)),
            clinica_id=cid,
            sessao_id=s.id,
            crianca_id=crianca,
            objetivo_id=i("objetivo", "v2", "pedir"),
            valor=Decimal(acertos * 10),
            acertos=acertos,
            tentativas=10,
        )
        for n, (s, acertos) in enumerate(zip(sessoes[:3], (4, 5, 6), strict=True))
    ]
    medidas.append(
        SessaoObjetivo(
            id=i("medida", "escala"),
            clinica_id=cid,
            sessao_id=sessoes[3].id,
            crianca_id=crianca,
            objetivo_id=i("objetivo", "v2", "vestir"),
            valor=Decimal("2.5"),
        )
    )
    medidas.append(
        ObservacaoProfissional(
            id=i("observacao_profissional", "1"),
            clinica_id=cid,
            crianca_id=crianca,
            profissional_id=p_serie,
            data_referencia=date(2026, 12, 8),
            texto_cifrado=cif(
                "observacoes_profissionais",
                "texto_cifrado",
                i("observacao_profissional", "1"),
                "Pediu pausa com o cartão duas vezes sem dica.",
            ),
        )
    )
    await _gravar(sessao, *medidas)


async def contar(engine_app: AsyncEngine, clinica_id: uuid.UUID) -> dict[str, int]:
    """Linhas de cada tabela de clínica que a API enxerga no contexto da clínica."""
    async with sessao_clinica(engine_app, clinica_id) as sessao:
        return {
            t.name: (await sessao.execute(select(func.count()).select_from(t))).scalar_one()
            for t in tabelas_de_clinica()
        }


async def carregar(
    engine_app: AsyncEngine,
    engine_admin: AsyncEngine,
    *,
    senhas: Senhas | None = None,
    cifra: CifraTotp | None = None,
    campos: CifraCampos | None = None,
    hoje: date | None = None,
    armazenamento: Armazenamento | None = None,
) -> dict[str, bool]:
    """Carrega as duas clínicas; devolve, por clínica, se ela foi gravada agora.

    ``cifra`` e ``campos`` precisam ser as mesmas da API (``NEUROTHAY_CHAVE_TOTP`` e
    ``NEUROTHAY_CHAVE_CAMPOS``; sem elas, as chaves de desenvolvimento), senão os segredos
    TOTP e os campos cifrados gravados não se decifram. Com ``armazenamento``, o PDF do
    relatório liberado é gerado e gravado nele (``seeds/relatorios.py``).
    """
    campos = campos or CifraCampos.de_desenvolvimento()
    await _carregar_globais(
        engine_admin,
        senhas or Senhas(memoria_kib=65536, iteracoes=3),
        cifra or CifraTotp.de_desenvolvimento(),
    )
    gravadas: dict[str, bool] = {}
    for c in CLINICAS:
        cid = id_seed(c.chave, "clinica")
        async with sessao_clinica(
            engine_app, cid, usuario_id=id_seed(c.chave, "usuario", c.gestor.chave)
        ) as sessao:
            existe = await sessao.scalar(
                select(Crianca.id).where(
                    Crianca.id == id_seed(c.chave, "crianca", c.criancas[0].chave)
                )
            )
            if existe is None:
                await _carregar_clinica(sessao, c, Cifrador(campos, cid))
            await _carregar_recepcao(sessao, c)
            await _carregar_multiclinica(sessao, c)
            dia_da_carga = hoje or datetime.now(ZoneInfo(FUSO_CLINICAS)).date()
            await _carregar_agenda_relativa(sessao, c, dia_da_carga)
            await _carregar_historico(sessao, c, dia_da_carga, Cifrador(campos, cid))
            await _carregar_portal(sessao, c, dia_da_carga)
            await _carregar_relatorios(sessao, c, dia_da_carga, campos, armazenamento)
            gravadas[c.nome] = existe is None
    await _migrar_marcadores(engine_admin, campos)
    return gravadas


async def _carregar_portal(sessao: AsyncSession, c: ClinicaSeed, hoje: date) -> None:
    from neurothay.seeds.portal import carregar_portal  # import tardio: o portal importa daqui

    await carregar_portal(sessao, c, hoje)


async def _carregar_relatorios(
    sessao: AsyncSession,
    c: ClinicaSeed,
    hoje: date,
    campos: CifraCampos,
    armazenamento: Armazenamento | None,
) -> None:
    from neurothay.seeds.relatorios import carregar_relatorios  # import tardio, como o portal

    await carregar_relatorios(sessao, c, hoje, campos, armazenamento)


async def _migrar_marcadores(engine_admin: AsyncEngine, campos: CifraCampos) -> None:
    """Banco carregado por uma versão antiga: troca o marcador legível pelo texto cifrado."""
    async with engine_admin.begin() as conexao:
        await conexao.execute(text("SET LOCAL search_path TO neurothay"))
        for tabela, coluna in COLUNAS_CIFRADAS:
            linhas = await conexao.execute(
                text(
                    f"SELECT id, clinica_id, {coluna} AS valor FROM neurothay.{tabela}"  # noqa: S608
                    f" WHERE substring({coluna} from 1 for :tamanho) = :marcador"
                ),
                {"tamanho": len(MARCADOR), "marcador": MARCADOR},
            )
            for linha in linhas.all():
                texto_claro = bytes(linha.valor)[len(MARCADOR) :].decode()
                cifrado = Cifrador(campos, linha.clinica_id)(tabela, coluna, linha.id, texto_claro)
                await conexao.execute(
                    text(f"UPDATE neurothay.{tabela} SET {coluna} = :valor WHERE id = :id"),  # noqa: S608
                    {"valor": cifrado, "id": linha.id},
                )


# ---- Agenda relativa à data da carga (dashboard e "Meu dia" com dados em qualquer data) ----

# Horários dos atendimentos avulsos da grade (10h e 14h ficam para a agenda fixa acima; 16h,
# para a série semanal relativa). Sábado só tem a manhã.
_HORAS_GRADE = (8, 9, 11, 15)
_DURACAO_GRADE = timedelta(minutes=50)
# Uma sala por profissional (na ordem de ClinicaSeed.profissionais): a grade nunca disputa sala.
_SALAS_EXTRAS = (("3", "Sala 3"), ("4", "Sala 4 (integração sensorial)"))
_SALA_DO_PROFISSIONAL = ("2", "1", "3", "4")
_SEM_SESSAO_DIAS = 2  # realizados dos últimos 2 dias ficam sem sessão: pendências do Meu dia


def _status_grade(dia: date, hoje: date, semente: int) -> tuple[str, bool | None, str | None]:
    """Status determinístico de um atendimento da grade: (status, falta_justificada,
    justificativa). Hoje e futuro: agendado."""
    if dia >= hoje:
        return "agendado", None, None
    sorteio = (semente + dia.toordinal()) % 10
    if sorteio == 0:
        return "falta", True, "Criança com virose (fictício)."
    if sorteio == 1:
        return "falta", False, None
    if sorteio == 2:
        return "cancelado", None, "Responsável pediu para remarcar (fictício)."
    return "realizado", None, None


def _agendamento_grade(
    id_: uuid.UUID,
    cid: uuid.UUID,
    crianca: uuid.UUID,
    profissional: uuid.UUID,
    sala: uuid.UUID,
    inicio: datetime,
    duracao: timedelta,
    hoje: date,
    semente: int,
    criado_por: uuid.UUID,
    serie: uuid.UUID | None = None,
) -> dict[str, object]:
    status, justificada, justificativa = _status_grade(inicio.date(), hoje, semente)
    fim = inicio + duracao
    return {
        "id": id_,
        "clinica_id": cid,
        "crianca_id": crianca,
        "profissional_id": profissional,
        "sala_id": sala,
        "serie_id": serie,
        "inicio": inicio,
        "fim": fim,
        "status": status,
        "falta_justificada": justificada,
        "justificativa": justificativa,
        "status_alterado_em": None if status == "agendado" else fim,
        "status_alterado_por_usuario_id": None if status == "agendado" else criado_por,
        "criado_por_usuario_id": criado_por,
    }


async def _carregar_agenda_relativa(sessao: AsyncSession, c: ClinicaSeed, hoje: date) -> None:
    """Salas extras, disponibilidade de cada profissional, plano com revisão vencida e uma
    agenda de três semanas (a passada, a atual e a próxima) em volta de ``hoje``.

    Determinística por data: o mesmo ``hoje`` gera as mesmas linhas (ids UUIDv5 da data e do
    horário), e ``ON CONFLICT DO NOTHING`` deixa rodar de novo; outro dia acrescenta as datas
    novas sem mexer nas que já existem (o status gravado na primeira carga fica).
    """
    cid = id_seed(c.chave, "clinica")

    def i(*partes: str) -> uuid.UUID:
        return id_seed(c.chave, *partes)

    gestor_u = i("usuario", c.gestor.chave)
    recepcao_u = i("usuario", c.recepcao.chave)
    profissionais = [i("profissional", p.chave) for p in c.profissionais]
    salas = [i("sala", chave) for chave in _SALA_DO_PROFISSIONAL[: len(profissionais)]]
    criancas = [i("crianca", k.chave) for k in c.criancas]

    await sessao.execute(
        insert(Sala)
        .values(
            [
                {"id": i("sala", chave), "clinica_id": cid, "nome": nome}
                for chave, nome in _SALAS_EXTRAS
            ]
        )
        .on_conflict_do_nothing()
    )
    # Manhã (8h-12h) de segunda a sábado e tarde (13h-18h) de segunda a sexta. A terça à tarde
    # do primeiro profissional já existe na carga fixa.
    faixas: list[dict[str, object]] = []
    for k, (p, sala) in enumerate(zip(profissionais, salas, strict=True)):
        for dow in range(1, 7):
            turnos = [("manha", time(8), time(12))]
            if dow <= 5 and not (k == 0 and dow == 2):
                turnos.append(("tarde", time(13), time(18)))
            faixas.extend(
                {
                    "id": i("disponibilidade", c.profissionais[k].chave, str(dow), turno),
                    "clinica_id": cid,
                    "profissional_id": p,
                    "dia_semana": dow,
                    "hora_inicio": inicio,
                    "hora_fim": fim,
                    "sala_id": sala,
                    "vigente_de": date(2026, 6, 1),
                }
                for turno, inicio, fim in turnos
            )
    await sessao.execute(insert(Disponibilidade).values(faixas).on_conflict_do_nothing())

    # Plano vigente da segunda criança com a revisão vencida (aparece no dashboard e no Meu dia
    # do primeiro profissional, que está na equipe dela).
    await sessao.execute(
        insert(PlanoTerapeutico)
        .values(
            id=i("plano", "revisao-vencida"),
            clinica_id=cid,
            crianca_id=criancas[1],
            versao=1,
            status="vigente",
            vigente_desde=date(2026, 6, 1),
            data_proxima_revisao=date(2026, 12, 1),
            revisado_por_profissional_id=profissionais[0],
            revisado_em=_instante(date(2026, 6, 1), 9),
            criado_por_usuario_id=gestor_u,
        )
        .on_conflict_do_nothing()
    )

    segunda = hoje - timedelta(days=hoje.weekday())
    dias = [
        segunda + timedelta(days=n)
        for n in range(-7, 14)
        if (segunda + timedelta(days=n)).weekday() < 6
    ]
    # Quadrado latino: hora = (criança + profissional + dia da semana) mod 4, então ninguém
    # tem dois atendimentos no mesmo horário. Só pares da equipe (a primeira criança tem todos
    # os profissionais; as demais, só o primeiro) e só em metade dos dias.
    linhas = []
    for dia in dias:
        wd = dia.weekday()
        for j, crianca in enumerate(criancas):
            for k, profissional in enumerate(profissionais):
                if (j > 0 and k > 0) or (wd + j + k) % 2:
                    continue
                hora = _HORAS_GRADE[(j + k + wd) % 4]
                if wd == 5 and hora > 12:
                    continue
                linhas.append(
                    _agendamento_grade(
                        i("agenda", dia.isoformat(), str(j), str(k)),
                        cid,
                        crianca,
                        profissional,
                        salas[k],
                        _instante(dia, hora),
                        _DURACAO_GRADE,
                        hoje,
                        j * 3 + k,
                        recepcao_u,
                    )
                )

    # Série semanal (segunda e quarta às 16h) da primeira criança com o terceiro profissional,
    # materializada até o fim da próxima semana; uma carga em outra semana estende o horizonte.
    serie_id = i("serie", "semanal")
    ate = segunda + timedelta(days=13)
    serie = await sessao.get(SerieAgendamento, serie_id)
    if serie is None:
        serie = SerieAgendamento(
            id=serie_id,
            clinica_id=cid,
            crianca_id=criancas[0],
            profissional_id=profissionais[2],
            sala_id=salas[2],
            dias_semana=[1, 3],
            hora_inicio=time(16),
            duracao_minutos=50,
            data_inicio=segunda - timedelta(days=14),
            gerada_ate=ate,
            criado_por_usuario_id=recepcao_u,
        )
        await _gravar(sessao, serie)
        inicio_serie = serie.data_inicio
    else:
        inicio_serie = (serie.gerada_ate or serie.data_inicio) + timedelta(days=1)
        serie.gerada_ate = max(serie.gerada_ate or ate, ate)
    dia = inicio_serie
    while dia <= ate:
        if dia.weekday() in {0, 2}:
            linhas.append(
                _agendamento_grade(
                    i("serie-semanal", dia.isoformat()),
                    cid,
                    criancas[0],
                    profissionais[2],
                    salas[2],
                    _instante(dia, 16),
                    timedelta(minutes=50),
                    hoje,
                    7,
                    recepcao_u,
                    serie_id,
                )
            )
        dia += timedelta(days=1)
    await sessao.flush()
    await sessao.execute(insert(Agendamento).values(linhas).on_conflict_do_nothing())

    # Sessão finalizada para os realizados até 2 dias atrás; os mais recentes ficam pendentes.
    limite = _instante(hoje - timedelta(days=_SEM_SESSAO_DIAS), 0)
    realizados = (
        await sessao.execute(
            select(
                Agendamento.id,
                Agendamento.crianca_id,
                Agendamento.profissional_id,
                Agendamento.inicio,
                Agendamento.fim,
            ).where(
                Agendamento.id.in_([linha["id"] for linha in linhas]),
                Agendamento.status == "realizado",
                Agendamento.inicio < limite,
            )
        )
    ).all()
    if realizados:
        await sessao.execute(
            insert(Sessao)
            .values(
                [
                    {
                        "id": id_seed(c.chave, "sessao", "agenda", str(a.id)),
                        "clinica_id": cid,
                        "agendamento_id": a.id,
                        "crianca_id": a.crianca_id,
                        "profissional_id": a.profissional_id,
                        "realizada_em": a.inicio,
                        "atividades": ["atividade fictícia da grade"],
                        "status": "finalizada",
                        "finalizada_em": a.fim,
                    }
                    for a in realizados
                ]
            )
            .on_conflict_do_nothing()
        )


# ---- Histórico de ~6 meses da primeira criança (painel de evolução com dados) ----

_HISTORICO_DIAS = 182
_HISTORICO_ATE = 8  # a última semana fica com a grade (e as pendências do Meu dia)
_V1_DESDE = date(2026, 6, 1)  # início do plano versão 1 (sem plano antes: sem sessão)
_V2_DESDE = date(2026, 12, 1)  # início da versão 2
# Dias da série fixa terça/quinta às 14h (_carregar_agenda_e_sessoes), que já tem sessões com
# medidas: o histórico não repete o dia (dois pontos no mesmo dia no gráfico).
_DIAS_SERIE_FIXA = frozenset(date(2026, 12, d) for d in (1, 3, 8, 15)) | {
    date(2027, 1, 5),
    date(2027, 1, 7),
}
_ATIVIDADES_HISTORICO = (
    ("cartões de pedido", "jogo de turnos com bola"),
    ("história com figuras", "jogo de memória"),
    ("circuito motor", "pareamento de cores"),
)
_OBSERVACOES_HISTORICO = (
    "Chegou tranquilo; usou o cartão de pausa uma vez sem dica (texto fictício).",
    "Aceitou trocar de atividade com o timer visual (texto fictício).",
    "Convidou um colega para o jogo na sala de espera (texto fictício).",
    "Mais tempo na atividade com o abafador; saiu da sala uma vez (texto fictício).",
    "Família relata uso dos cartões em casa (texto fictício).",
    "Pediu ajuda com a fala em duas situações (texto fictício).",
)


def _progresso(dia: date) -> float:
    """0 no início do plano, 1 sete meses depois: a medida melhora devagar."""
    return min(1.0, max(0.0, (dia - _V1_DESDE).days / 210))


def _oscilacao(dia: date, amplitude: int) -> int:
    """Variação determinística de -amplitude a +amplitude (sessões reais oscilam)."""
    return (dia.toordinal() * 7 % (2 * amplitude + 1)) - amplitude


def _medidas_historico(dia: date, profissional: int) -> list[tuple[str, Decimal, int | None]]:
    """(objetivo, valor, acertos) da sessão; o primeiro profissional mede pedir e interagir,
    o segundo, vestir e (a partir da versão 2) regular."""
    t = _progresso(dia)
    if profissional == 0:
        acertos = min(10, max(0, round(3 + 5 * t) + _oscilacao(dia, 1)))
        iniciativas = max(0, round(1 + 3 * t) + _oscilacao(dia, 1))
        return [
            ("pedir", Decimal(acertos * 10), acertos),
            ("interagir", Decimal(iniciativas), None),
        ]
    vestir = Decimal(min(4, max(0, round(1 + 2 * t + _oscilacao(dia, 1) / 2))))
    medidas: list[tuple[str, Decimal, int | None]] = [("vestir", vestir, None)]
    if dia >= _V2_DESDE:
        t2 = min(1.0, (dia - _V2_DESDE).days / 120)
        regular = Decimal(min(4, max(0, round(1 + 2 * t2) + _oscilacao(dia, 1))))
        medidas.append(("regular", regular, None))
    return medidas


async def _carregar_historico(
    sessao: AsyncSession, c: ClinicaSeed, hoje: date, cif: Cifrador
) -> None:
    """Atendimentos às 17h (terça com o primeiro profissional, quinta com o segundo) dos
    últimos ~6 meses, com falta e cancelamento de vez em quando, sessão finalizada com medidas
    nos realizados e uma observação do profissional por mês.

    Determinístico por data (ids UUIDv5 da data), com ``ON CONFLICT DO NOTHING``: rodar de novo
    não muda nada, e uma carga em outro dia só acrescenta as datas novas. Só a partir do início
    do plano versão 1; antes de 1º/12/2026 as medidas são dos objetivos da versão 1.

    Num banco carregado por uma versão anterior dos seeds (etapa 5 ou antes), o plano já
    publicado não tem os objetivos que entraram depois (``interagir`` e ``regular``) e não pode
    ganhá-los (o gatilho do plano fechado barra conteúdo fora do rascunho); as medidas desses
    objetivos são simplesmente puladas, e nada do que já existe no banco é alterado.
    """
    cid = id_seed(c.chave, "clinica")

    def i(*partes: str) -> uuid.UUID:
        return id_seed(c.chave, *partes)

    crianca = i("crianca", c.criancas[0].chave)
    profissionais = [i("profissional", p.chave) for p in c.profissionais[:2]]
    salas = [i("sala", chave) for chave in _SALA_DO_PROFISSIONAL[:2]]
    recepcao_u = i("usuario", c.recepcao.chave)
    inicio = max(_V1_DESDE, hoje - timedelta(days=_HISTORICO_DIAS))
    fim = hoje - timedelta(days=_HISTORICO_ATE)
    agendamentos: list[dict[str, object]] = []
    sessoes: list[dict[str, object]] = []
    medidas: list[dict[str, object]] = []
    observacoes: list[dict[str, object]] = []
    existentes = set(
        await sessao.scalars(select(Objetivo.id).where(Objetivo.crianca_id == crianca))
    )
    dia = inicio
    while dia <= fim:
        k = {1: 0, 3: 1}.get(dia.weekday())
        if k is None or dia in _DIAS_SERIE_FIXA:
            dia += timedelta(days=1)
            continue
        chave = dia.isoformat()
        comeca = _instante(dia, 17)
        termina = comeca + timedelta(minutes=45)
        sorteio = dia.toordinal() % 11
        status = "falta" if sorteio == 0 else "cancelado" if sorteio == 5 else "realizado"
        agendamentos.append(
            {
                "id": i("historico", chave),
                "clinica_id": cid,
                "crianca_id": crianca,
                "profissional_id": profissionais[k],
                "sala_id": salas[k],
                "inicio": comeca,
                "fim": termina,
                "status": status,
                "falta_justificada": (dia.day % 2 == 0) if status == "falta" else None,
                "justificativa": {
                    "falta": "Criança doente (fictício)." if dia.day % 2 == 0 else None,
                    "cancelado": "Feriado prolongado (fictício).",
                }.get(status),
                "status_alterado_em": termina,
                "status_alterado_por_usuario_id": recepcao_u,
                "criado_por_usuario_id": recepcao_u,
            }
        )
        if status == "realizado":
            sessao_id = i("sessao", "historico", chave)
            versao = "v2" if dia >= _V2_DESDE else "v1"
            sessoes.append(
                {
                    "id": sessao_id,
                    "clinica_id": cid,
                    "agendamento_id": i("historico", chave),
                    "crianca_id": crianca,
                    "profissional_id": profissionais[k],
                    "realizada_em": comeca,
                    "atividades": list(_ATIVIDADES_HISTORICO[dia.toordinal() % 3]),
                    "status": "finalizada",
                    "finalizada_em": termina,
                }
            )
            medidas.extend(
                {
                    "id": i("medida", "historico", chave, objetivo),
                    "clinica_id": cid,
                    "sessao_id": sessao_id,
                    "crianca_id": crianca,
                    "objetivo_id": i("objetivo", versao, objetivo),
                    "valor": valor,
                    "acertos": acertos,
                    "tentativas": None if acertos is None else 10,
                }
                for objetivo, valor, acertos in _medidas_historico(dia, k)
                if i("objetivo", versao, objetivo) in existentes
            )
            if dia.day <= 7:  # primeira semana do mês: uma observação de cada profissional
                observacao_id = i("observacao_profissional", "historico", chave)
                texto = _OBSERVACOES_HISTORICO[(dia.month + k) % len(_OBSERVACOES_HISTORICO)]
                observacoes.append(
                    {
                        "id": observacao_id,
                        "clinica_id": cid,
                        "crianca_id": crianca,
                        "profissional_id": profissionais[k],
                        "data_referencia": dia,
                        "texto_cifrado": cif(
                            "observacoes_profissionais", "texto_cifrado", observacao_id, texto
                        ),
                    }
                )
        dia += timedelta(days=1)
    for modelo, linhas in (
        (Agendamento, agendamentos),
        (Sessao, sessoes),
        (SessaoObjetivo, medidas),
        (ObservacaoProfissional, observacoes),
    ):
        if linhas:
            await sessao.execute(insert(modelo).values(linhas).on_conflict_do_nothing())
