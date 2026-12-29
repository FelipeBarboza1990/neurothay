"""E-mail de aviso do portal (pt-BR). Sem conteúdo do comunicado nem nome de criança: só o
aviso e o link para entrar no portal."""

from html import escape

from neurothay.nucleo.email import Mensagem


def email_comunicado(para: str, clinica_nome: str, link: str) -> Mensagem:
    paragrafos = [
        "Olá!",
        f"A {clinica_nome} publicou um novo comunicado no portal da família do NeuroThay.",
        "Entre no portal para ler.",
    ]
    corpo = "".join(f"<p>{escape(p)}</p>" for p in paragrafos)
    return Mensagem(
        para=para,
        assunto=f"Novo comunicado - {clinica_nome}",
        texto="\n\n".join([*paragrafos, f"Abrir o portal: {link}"]) + "\n",
        html=(
            '<!doctype html><html lang="pt-BR"><body style="font-family:sans-serif;'
            f'color:#1f2937;line-height:1.5">{corpo}'
            f'<p><a href="{escape(link, quote=True)}">Abrir o portal</a></p></body></html>'
        ),
    )
