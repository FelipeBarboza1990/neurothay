"""Gera as chaves locais da API: ``uv run python -m neurothay.chaves [pasta]``.

Cria, na pasta (padrão ``.chaves/``, fora do Git por ``*.pem``), a chave Ed25519 que assina
os access tokens (``jwt-ed25519.pem``) e imprime as linhas para o ``.env``:

* ``NEUROTHAY_JWT_CHAVE_PRIVADA``: o PEM (com as quebras de linha como ``\\n``);
* ``NEUROTHAY_CHAVE_TOTP``: 32 bytes aleatórios em base64;
* ``NEUROTHAY_CHAVE_CAMPOS``: 32 bytes aleatórios em base64 (cifra de campos por clínica).

Em homologação e produção elas vêm do Secrets Manager; nunca reutilize as de
desenvolvimento.
"""

import base64
import os
import secrets
import sys
from pathlib import Path

from neurothay.nucleo.seguranca import gerar_chave_pem


def main(argumentos: list[str] | None = None) -> int:
    argumentos = sys.argv[1:] if argumentos is None else argumentos
    pasta = Path(argumentos[0] if argumentos else ".chaves")
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "jwt-ed25519.pem"
    if arquivo.exists():
        sys.stderr.write(f"{arquivo} já existe; apague-o para gerar outra chave.\n")
        return 2
    pem = gerar_chave_pem()
    descritor = os.open(arquivo, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descritor, "w", encoding="ascii") as saida:
        saida.write(pem)
    pem_linha = pem.strip().replace("\n", "\\n")
    sys.stdout.write(f'NEUROTHAY_JWT_CHAVE_PRIVADA="{pem_linha}"\n')
    sys.stdout.write(f"NEUROTHAY_CHAVE_TOTP={base64.b64encode(secrets.token_bytes(32)).decode()}\n")
    sys.stdout.write(
        f"NEUROTHAY_CHAVE_CAMPOS={base64.b64encode(secrets.token_bytes(32)).decode()}\n"
    )
    sys.stderr.write(f"chave gravada em {arquivo}\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
