"""Armazenamento de arquivos: driver local (token HMAC) e S3 (moto, sem rede)."""

import base64
import json
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from moto import mock_aws

from neurothay.nucleo.armazenamento import (
    ArmazenamentoLocal,
    ArmazenamentoS3,
    ObjetoNaoEncontrado,
    criar_armazenamento,
    nome_download,
    nova_chave,
)
from neurothay.nucleo.erros import ErroAplicacao
from tests.apoio import FabricaCliente, nova_config

CLINICA = uuid.UUID("00000000-0000-4000-8000-000000000001")


@pytest.fixture
def local(tmp_path: Path) -> ArmazenamentoLocal:
    return ArmazenamentoLocal(tmp_path, b"chave-de-teste", "http://api.teste/", 300)


def _token(url: str) -> str:
    return url.rsplit("/", 1)[1]


def test_chave_do_objeto_nunca_usa_o_nome_do_arquivo() -> None:
    chave = nova_chave(CLINICA)
    prefixo, clinica, objeto = chave.split("/")
    assert (prefixo, clinica) == ("clinicas", str(CLINICA))
    uuid.UUID(objeto)
    assert nome_download('Relatório "Lucas".pdf') == "Relat-rio--Lucas-.pdf"


@pytest.mark.anyio
async def test_local_grava_le_e_remove(local: ArmazenamentoLocal) -> None:
    chave = nova_chave(CLINICA)
    await local.gravar(chave, b"%PDF-1.7", tipo="application/pdf")
    assert await local.ler(chave) == b"%PDF-1.7"
    assert local.caminho(chave).is_relative_to(local.raiz)
    assert not list(local.caminho(chave).parent.glob("*.tmp"))  # gravação atômica
    await local.remover(chave)
    with pytest.raises(ObjetoNaoEncontrado):
        await local.ler(chave)
    with pytest.raises(ValueError, match="clinicas"):
        local.caminho("../../fora/da/pasta")


@pytest.mark.anyio
async def test_local_token_vale_so_para_o_objeto_e_ate_expirar(local: ArmazenamentoLocal) -> None:
    chave = nova_chave(CLINICA)
    await local.gravar(chave, b"%PDF-1.7", tipo="application/pdf")
    url = local.url_download(chave, nome_arquivo="relatorio.pdf", tipo="application/pdf")
    assert url.url.startswith("http://api.teste/v1/arquivos/")
    assert url.metodo == "GET"
    assert 290 <= url.expira_em.timestamp() - time.time() <= 300

    download = local.abrir(_token(url.url))
    assert (download.caminho, download.nome_arquivo, download.tipo) == (
        local.caminho(chave),
        "relatorio.pdf",
        "application/pdf",
    )
    # Expirado, de outra chave HMAC, adulterado ou lixo: sempre 404.
    with pytest.raises(ErroAplicacao) as erro:
        local.abrir(_token(url.url), agora=url.expira_em.timestamp())
    assert erro.value.status == 404
    outra = ArmazenamentoLocal(local.raiz, b"outra-chave", "http://api.teste", 300)
    carga_b64, assinatura = _token(url.url).split(".")
    carga = json.loads(base64.urlsafe_b64decode(carga_b64 + "=" * (-len(carga_b64) % 4)))
    carga["k"] = nova_chave(CLINICA)
    adulterada = base64.urlsafe_b64encode(json.dumps(carga).encode()).rstrip(b"=").decode()
    for token in (
        _token(outra.url_download(chave, nome_arquivo="a.pdf", tipo="application/pdf").url),
        f"{adulterada}.{assinatura}",
        f"{carga_b64}.{assinatura[:-2]}xx",
        "não-é-token",
        "%%%.%%%",
    ):
        with pytest.raises(ErroAplicacao):
            local.abrir(token)
    # Assinatura válida, mas o arquivo sumiu: 404.
    await local.remover(chave)
    with pytest.raises(ErroAplicacao):
        local.abrir(_token(url.url))


@pytest.mark.anyio
async def test_rota_de_download_so_existe_no_armazenamento_local(
    criar_cliente: FabricaCliente, tmp_path: Path
) -> None:
    async with criar_cliente(armazenamento_dir=tmp_path) as (app, cliente):
        armazenamento: ArmazenamentoLocal = app.state.armazenamento
        chave = nova_chave(CLINICA)
        await armazenamento.gravar(chave, b"%PDF-1.7 ok", tipo="application/pdf")
        url = armazenamento.url_download(chave, nome_arquivo="r.pdf", tipo="application/pdf")
        resposta = await cliente.get(f"/v1/arquivos/{_token(url.url)}")
        assert resposta.status_code == 200
        assert resposta.content == b"%PDF-1.7 ok"
        assert resposta.headers["content-disposition"] == 'attachment; filename="r.pdf"'
        assert (await cliente.get("/v1/arquivos/" + "x" * 40)).status_code == 404
    async with criar_cliente(armazenamento="s3", s3_bucket="b") as (_app, cliente):
        assert (await cliente.get(f"/v1/arquivos/{_token(url.url)}")).status_code == 404


@pytest.fixture
def s3() -> Iterator[ArmazenamentoS3]:
    config = nova_config(
        armazenamento="s3",
        s3_bucket="neurothay-teste",
        s3_regiao="us-east-1",
        s3_endpoint_publico="http://localhost:9000",
        s3_chave_acesso="teste",
        s3_chave_secreta="teste",
    )
    with mock_aws():
        armazenamento = criar_armazenamento(config, b"")
        assert isinstance(armazenamento, ArmazenamentoS3)
        armazenamento._cliente.create_bucket(Bucket="neurothay-teste")
        yield armazenamento


@pytest.mark.anyio
async def test_s3_grava_le_remove_e_assina(s3: ArmazenamentoS3) -> None:
    chave = nova_chave(CLINICA)
    await s3.gravar(chave, b"%PDF-1.7 s3", tipo="application/pdf")
    assert await s3.ler(chave) == b"%PDF-1.7 s3"

    url = s3.url_download(chave, nome_arquivo="relatorio.pdf", tipo="application/pdf")
    partes = urlsplit(url.url)
    consulta = parse_qs(partes.query)
    assert f"{partes.scheme}://{partes.netloc}" == "http://localhost:9000"  # endereço público
    assert partes.path == f"/neurothay-teste/{chave}"
    assert consulta["X-Amz-Expires"] == ["300"]
    assert consulta["response-content-disposition"] == ['attachment; filename="relatorio.pdf"']
    assert "X-Amz-Signature" in consulta

    await s3.remover(chave)
    with pytest.raises(ObjetoNaoEncontrado):
        await s3.ler(chave)


def test_configuracao_do_armazenamento() -> None:
    with pytest.raises(ValueError, match="NEUROTHAY_S3_BUCKET"):
        nova_config(armazenamento="s3")
    assert nova_config(armazenamento_dir="C:/x").pasta_arquivos == Path("C:/x")
