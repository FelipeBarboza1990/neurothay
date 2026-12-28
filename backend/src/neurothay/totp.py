"""Código TOTP atual de um usuário fictício dos seeds (SÓ desenvolvimento).

Uso: ``uv run python -m neurothay.totp renata@clinica-alfa.example``

Não lê o banco: o segredo dos usuários fictícios é derivado do e-mail
(:func:`neurothay.seeds.carga.segredo_totp_seed`). Recusa ``NEUROTHAY_AMBIENTE=producao`` e
qualquer e-mail que não seja de um usuário dos seeds.
"""

import os
import sys
import time

import pyotp

from neurothay.seeds.carga import segredo_totp_seed, usuarios_seed


def main(argumentos: list[str] | None = None) -> int:
    argumentos = sys.argv[1:] if argumentos is None else argumentos
    if os.environ.get("NEUROTHAY_AMBIENTE", "local") == "producao":
        sys.stderr.write("Os códigos dos usuários fictícios não existem em produção.\n")
        return 2
    if len(argumentos) != 1:
        sys.stderr.write("Uso: python -m neurothay.totp <email de um usuário dos seeds>\n")
        return 2
    email = argumentos[0].strip().lower()
    usuario = next((u for u in usuarios_seed() if u.email == email), None)
    if usuario is None or not usuario.dois_fatores:
        sys.stderr.write("E-mail não é de um usuário fictício com 2FA (veja os seeds).\n")
        return 2
    segredo = segredo_totp_seed(email)
    totp = pyotp.TOTP(segredo)
    restante = totp.interval - int(time.time()) % totp.interval
    sys.stdout.write(f"{totp.now()}\n")
    sys.stderr.write(f"segredo {segredo}; vale por mais {restante} s\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
