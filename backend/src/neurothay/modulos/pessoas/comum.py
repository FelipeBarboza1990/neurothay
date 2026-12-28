"""Conversões e regras compartilhadas pelas rotas do cadastro da criança."""

import uuid
from datetime import date, datetime
from typing import Any, Final

from fastapi import Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from neurothay.modulos.pessoas.esquemas import Crianca, Responsavel
from neurothay.modulos.pessoas.modelos import Crianca as CriancaModelo
from neurothay.modulos.pessoas.modelos import Responsavel as ResponsavelModelo
from neurothay.nucleo.cifra import CifraCampos, cpf_final
from neurothay.nucleo.erros import ErroAplicacao, Respostas, documentar_problema

R4XX: Final[Respostas] = {"4XX": documentar_problema("Erro do cliente")}
SEM_VERSAO: Final = '"0"'


def idade_anos(nascimento: date, hoje: date) -> int:
    return (
        hoje.year - nascimento.year - ((hoje.month, hoje.day) < (nascimento.month, nascimento.day))
    )


def etag(atualizado_em: datetime | None) -> str:
    """Versão do recurso (cabeçalho ``ETag``): o instante da última alteração."""
    if atualizado_em is None:
        return SEM_VERSAO
    return f'"{int(atualizado_em.timestamp() * 1_000_000):x}"'


def conferir_if_match(request: Request, atual: str) -> None:
    """412 se o cliente mandou ``If-Match`` e o recurso mudou desde a leitura."""
    enviado = request.headers.get("if-match")
    if enviado is None or enviado.strip() == "*":
        return
    versoes = {v.strip().removeprefix("W/") for v in enviado.split(",")}
    if atual not in versoes:
        raise ErroAplicacao(412)


def decifrar_cpf(
    cifra: CifraCampos, clinica_id: uuid.UUID, tabela: str, registro_id: uuid.UUID, valor: bytes
) -> str:
    return cifra.decifrar(
        clinica_id, valor, tabela=tabela, coluna="cpf_cifrado", registro_id=registro_id
    )


def gravar_cpf(
    cifra: CifraCampos,
    alvo: CriancaModelo | ResponsavelModelo,
    tabela: str,
    cpf: str | None,
) -> None:
    if cpf is None:
        alvo.cpf_cifrado = None
        alvo.cpf_indice = None
        return
    alvo.cpf_cifrado = cifra.cifrar(
        alvo.clinica_id, cpf, tabela=tabela, coluna="cpf_cifrado", registro_id=alvo.id
    )
    alvo.cpf_indice = cifra.indice_cpf(alvo.clinica_id, cpf)


def crianca(c: CriancaModelo, cifra: CifraCampos, hoje: date) -> Crianca:
    cpf = (
        None
        if c.cpf_cifrado is None
        else cpf_final(decifrar_cpf(cifra, c.clinica_id, "criancas", c.id, c.cpf_cifrado))
    )
    return Crianca(
        id=c.id,
        nome=c.nome,
        nome_preferido=c.nome_preferido,
        data_nascimento=c.data_nascimento,
        idade_anos=idade_anos(c.data_nascimento, hoje),
        sexo=c.sexo,  # type: ignore[arg-type]
        cpf_final=cpf,
        status=c.status,  # type: ignore[arg-type]
        data_inicio_atendimento=c.data_inicio_atendimento,
        data_encerramento=c.data_encerramento,
        arquivada=c.arquivada_em is not None,
    )


def responsavel(r: ResponsavelModelo, cifra: CifraCampos) -> Responsavel:
    cpf = (
        None
        if r.cpf_cifrado is None
        else cpf_final(decifrar_cpf(cifra, r.clinica_id, "responsaveis", r.id, r.cpf_cifrado))
    )
    return Responsavel(
        id=r.id,
        nome=r.nome,
        email=r.email,
        telefone=r.telefone,
        cpf_final=cpf,
        tem_acesso_portal=r.usuario_id is not None,
    )


async def gravar(sessao: AsyncSession, conflito: str, *objetos: Any) -> None:
    """Flush num savepoint: violação de unicidade vira 409 com ``conflito`` como detalhe."""
    sessao.add_all(objetos)
    try:
        async with sessao.begin_nested():
            await sessao.flush()
    except IntegrityError as exc:
        raise ErroAplicacao(409, detalhe=conflito) from exc
    for objeto in objetos:
        await sessao.refresh(objeto)
