"""Carrega os dados fictícios: ``uv run python -m neurothay.seeds``.

Precisa de duas URLs:

* ``NEUROTHAY_BANCO_URL``: o login da API (membro de ``neurothay_app``), por onde passam
  todos os dados de clínica, sob RLS;
* ``NEUROTHAY_BANCO_URL_MIGRACOES``: um login que possa assumir ``neurothay_plataforma`` e
  ``neurothay_auth`` (em desenvolvimento, o mesmo das migrações), para clínicas e usuários.

As demais variáveis da API (``NEUROTHAY_BANCO_URL_AUTH``, ``..._PLATAFORMA``) também são
lidas pela configuração; ``NEUROTHAY_CHAVE_TOTP`` e ``NEUROTHAY_CHAVE_CAMPOS``, se definidas,
cifram os segredos TOTP e os campos ``*_cifrado`` (têm de ser as mesmas da API). O PDF do
relatório liberado de demonstração vai para o armazenamento configurado
(``NEUROTHAY_ARMAZENAMENTO``; no Windows sem Docker, a pasta local) e precisa das bibliotecas
nativas do WeasyPrint. No fim, imprime os usuários de demonstração e os segredos TOTP.

Recusa rodar com ``NEUROTHAY_AMBIENTE=producao``.
"""

import asyncio
import os
import sys

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

from neurothay.config import Config
from neurothay.nucleo.armazenamento import criar_armazenamento
from neurothay.nucleo.banco import criar_engine
from neurothay.nucleo.cifra import CifraCampos
from neurothay.nucleo.seguranca import CifraTotp
from neurothay.seeds.carga import (
    CLINICAS,
    SENHA_DEV,
    carregar,
    contar,
    id_seed,
    segredo_totp_seed,
    usuarios_seed,
)


async def _executar(config: Config, url_admin: str) -> None:
    engine_app = criar_engine(config)
    engine_admin = create_async_engine(url_admin, poolclass=pool.NullPool)
    try:
        gravadas = await carregar(
            engine_app,
            engine_admin,
            cifra=CifraTotp.da_config(config),
            campos=CifraCampos.da_config(config),
            # Os seeds só gravam o PDF do relatório liberado; URLs de download são da API.
            armazenamento=criar_armazenamento(config, chave_hmac=os.urandom(32)),
        )
        for c in CLINICAS:
            situacao = "carregada" if gravadas[c.nome] else "já existia (pulada)"
            sys.stdout.write(f"{c.nome}: {situacao}\n")
            contagem = await contar(engine_app, id_seed(c.chave, "clinica"))
            for tabela, linhas in sorted(contagem.items()):
                sys.stdout.write(f"  {tabela:<28} {linhas:>4}\n")
        sys.stdout.write(
            f"\nUsuários de demonstração (senha de todos: {SENHA_DEV}); código TOTP atual:"
            " python -m neurothay.totp <email>\n"
        )
        for u in usuarios_seed():
            segredo = segredo_totp_seed(u.email) if u.dois_fatores else "(sem 2FA)"
            sys.stdout.write(f"  {u.perfil:<13} {u.email:<34} {segredo}\n")
    finally:
        await engine_app.dispose()
        await engine_admin.dispose()


def main() -> int:
    # Antes da Config: em produção ela exige segredos que os seeds nem usam.
    if os.environ.get("NEUROTHAY_AMBIENTE") == "producao":
        sys.stderr.write("Seeds fictícios não rodam em produção.\n")
        return 2
    config = Config()
    url_admin = os.environ.get("NEUROTHAY_BANCO_URL_MIGRACOES")
    if not url_admin:
        sys.stderr.write("Defina NEUROTHAY_BANCO_URL_MIGRACOES.\n")
        return 2
    # O psycopg assíncrono não funciona no ProactorEventLoop, padrão do asyncio no Windows.
    fabrica = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(_executar(config, url_admin), loop_factory=fabrica)
    return 0


if __name__ == "__main__":
    sys.exit(main())
