"""Carga de dados fictícios para desenvolvimento e testes (duas clínicas, todas as tabelas).

Tudo aqui é inventado: nomes no formato do protótipo ("Lucas F."), e-mails no domínio
reservado ``.example``, sem CPF. As colunas ``*_cifrado`` recebem um marcador legível
(``SEED_FICTICIO``), não texto cifrado: a cifra por clínica chega com ``nucleo/cifra.py``.
O relatório liberado aponta para um documento cujo arquivo não existe no armazenamento.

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
dados já existem é pulada inteira, e cada clínica é gravada em uma única transação.
"""

import base64
import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal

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
from neurothay.nucleo.banco import sessao_clinica
from neurothay.nucleo.modelos import ChaveIdempotencia
from neurothay.nucleo.seguranca import CifraTotp, Senhas

_ESPACO = uuid.UUID("6f1d3c2a-5b4e-4f00-9a7c-000000005eed")
_FUSO = timezone(timedelta(hours=-3))  # America/Sao_Paulo, sem horário de verão desde 2019
MARCADOR = b"SEED_FICTICIO: "


def id_seed(*partes: str) -> uuid.UUID:
    """UUID estável para um registro da carga (o mesmo em toda execução)."""
    return uuid.uuid5(_ESPACO, "/".join(partes))


def _sha256(conteudo: str) -> bytes:
    return hashlib.sha256(conteudo.encode()).digest()


def _falso_cifrado(conteudo: str) -> bytes:
    return MARCADOR + conteudo.encode()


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
class CriancaSeed:
    chave: str
    nome: str
    nascimento: date
    sexo: str


@dataclass(frozen=True)
class ClinicaSeed:
    chave: str
    nome: str
    dominio: str
    gestor: PessoaSeed
    recepcao: PessoaSeed
    # O primeiro profissional atende na série semanal; o segundo, em escala (sessão avulsa).
    profissionais: tuple[ProfissionalSeed, ...]
    # A primeira criança recebe o prontuário completo; as demais, cadastro e equipe.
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
            CriancaSeed("helena", "Helena M.", date(2020, 2, 3), "feminino"),
            CriancaSeed("sofia", "Sofia A.", date(2018, 11, 21), "feminino"),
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
            CriancaSeed("miguel", "Miguel T.", date(2019, 1, 30), "masculino"),
            CriancaSeed("alice", "Alice B.", date(2021, 7, 12), "feminino"),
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


async def _carregar_clinica(sessao: AsyncSession, c: ClinicaSeed) -> None:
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
        TermoConsentimento(
            id=i("termo", "atendimento"),
            clinica_id=cid,
            finalidade="atendimento_e_prontuario",
            versao="1.0",
            texto="Termo fictício de consentimento para atendimento e prontuário (seed).",
            texto_sha256=_sha256("Termo fictício de consentimento (seed)."),
            publicado_em=_instante(date(2026, 1, 5), 9),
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
                data_inicio_atendimento=date(2026, 6, 1),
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
            for r, _ in c.responsaveis
        ),
    )

    # Família, consentimento, perfil clínico e equipe da criança.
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
        PerfilCrianca(
            id=i("perfil", principal.chave),
            clinica_id=cid,
            crianca_id=crianca,
            nivel_suporte=2,
            nivel_suporte_fonte="informado_por_responsavel",
            comunicacao_tipo="verbal",
            comunicacao_descricao="Frases curtas de 2 a 3 palavras; usa cartões com figuras.",
            recursos_comunicacao=["cartões com figuras", "gestos"],
            atualizado_por_usuario_id=gestor_u,
        ),
        SensibilidadeSensorial(
            id=i("sensibilidade", "auditiva"),
            clinica_id=cid,
            crianca_id=crianca,
            sistema="auditivo",
            tipo_resposta="hiper_responsivo",
            descricao="Sons altos e repentinos (secador de mãos, liquidificador).",
            o_que_ajuda="Fone abafador; avisar antes.",
            destaque=True,
        ),
        SensibilidadeSensorial(
            id=i("sensibilidade", "proprioceptiva"),
            clinica_id=cid,
            crianca_id=crianca,
            sistema="proprioceptivo",
            tipo_resposta="busca_sensorial",
            descricao="Busca pressão profunda (abraço apertado, cobertor pesado).",
        ),
        Interesse(
            id=i("interesse", "dinossauros"),
            clinica_id=cid,
            crianca_id=crianca,
            descricao="Dinossauros",
        ),
        Interesse(
            id=i("interesse", "trens"), clinica_id=cid, crianca_id=crianca, descricao="Trens"
        ),
        NecessidadeAdaptacao(
            id=i("necessidade", "rotina"),
            clinica_id=cid,
            crianca_id=crianca,
            descricao="Rotina visual no início de cada sessão, com 3 a 4 figuras.",
        ),
    )
    await _gravar(
        sessao,
        Consentimento(
            id=i("consentimento", legal.chave),
            clinica_id=cid,
            crianca_id=crianca,
            responsavel_id=i("responsavel", legal.chave),
            termo_id=i("termo", "atendimento"),
            finalidade="atendimento_e_prontuario",
            meio="aceite_eletronico",
            concedido_em=_instante(date(2026, 1, 12), 10),
            registrado_por_usuario_id=gestor_u,
        ),
        Diagnostico(
            id=i("diagnostico", "tea"),
            clinica_id=cid,
            crianca_id=crianca,
            descricao="Transtorno do espectro autista (laudo externo fictício)",
            cid_versao="CID-11",
            cid_codigo="6A02",
            fonte="informado_por_responsavel",
            informado_por_responsavel_id=i("responsavel", legal.chave),
            data_diagnostico=date(2023, 4, 10),
            criado_por_usuario_id=gestor_u,
        ),
    )

    await _carregar_plano(sessao, c, cid, crianca, p_serie, p_escala, gestor_u)
    await _carregar_agenda_e_sessoes(sessao, c, cid, crianca, p_serie, p_escala, gestor_u)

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
            texto_cifrado=_falso_cifrado("Pediu 'água, por favor' sozinho no almoço."),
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
            conteudo_sugerido_cifrado=_falso_cifrado("Sugestão fictícia pendente de revisão."),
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
            conteudo_cifrado=_falso_cifrado("Relatório fictício."),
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
        await _gravar(sessao, pedir, vestir)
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
            texto_cifrado=_falso_cifrado("Pediu pausa com o cartão duas vezes sem dica."),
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
) -> dict[str, bool]:
    """Carrega as duas clínicas; devolve, por clínica, se ela foi gravada agora.

    ``cifra`` precisa ser a mesma da API (``NEUROTHAY_CHAVE_TOTP``; sem ela, a chave de
    desenvolvimento), senão os segredos TOTP gravados não se decifram no login.
    """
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
                await _carregar_clinica(sessao, c)
            await _carregar_recepcao(sessao, c)
            await _carregar_multiclinica(sessao, c)
            gravadas[c.nome] = existe is None
    return gravadas
