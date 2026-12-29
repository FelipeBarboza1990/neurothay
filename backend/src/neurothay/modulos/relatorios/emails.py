"""E-mail de aviso de relatório liberado (pt-BR, texto simples + HTML simples).

Sem conteúdo clínico nem nome da criança: só o aviso e o link do portal, onde o responsável
entra com a própria conta para ver o relatório.
"""

from html import escape

from neurothay.nucleo.email import Mensagem


def email_relatorio_liberado(para: str, clinica_nome: str, link: str) -> Mensagem:
    paragrafos = [
        "Olá!",
        f"A {clinica_nome} liberou um novo relatório de evolução para você no portal da família "
        "do NeuroThay.",
        "Para ver e baixar o relatório, entre no portal com o seu e-mail e senha.",
    ]
    corpo = "".join(f"<p>{escape(p)}</p>" for p in paragrafos)
    html = (
        '<!doctype html><html lang="pt-BR"><body style="font-family:sans-serif;'
        'color:#1f2937;line-height:1.5">'
        f'{corpo}<p><a href="{escape(link, quote=True)}">Abrir o portal</a></p>'
        f'<p style="color:#6b7280;font-size:12px">Se o botão não funcionar, copie o endereço:'
        f"<br>{escape(link)}</p></body></html>"
    )
    return Mensagem(
        para=para,
        assunto=f"Novo relatório disponível - {clinica_nome}",
        texto="\n\n".join([*paragrafos, f"Abrir o portal: {link}"]) + "\n",
        html=html,
    )
