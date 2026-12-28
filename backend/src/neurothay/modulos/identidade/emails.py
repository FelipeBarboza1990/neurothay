"""Modelos dos e-mails do módulo de identidade (pt-BR, texto simples + HTML simples).

Sem dado sensível além do link: nada de nome de criança, perfil clínico ou senha.
"""

from html import escape

from neurothay.nucleo.email import Mensagem

_NOMES_PERFIL = {
    "gestor": "gestão",
    "recepcao": "recepção",
    "profissional": "profissional",
    "responsavel": "responsável (portal da família)",
}


def _html(paragrafos: list[str], link: str, rotulo: str) -> str:
    corpo = "".join(f"<p>{escape(p)}</p>" for p in paragrafos)
    return (
        '<!doctype html><html lang="pt-BR"><body style="font-family:sans-serif;'
        'color:#1f2937;line-height:1.5">'
        f'{corpo}<p><a href="{escape(link, quote=True)}">{escape(rotulo)}</a></p>'
        f'<p style="color:#6b7280;font-size:12px">Se o botão não funcionar, copie o endereço:'
        f"<br>{escape(link)}</p></body></html>"
    )


def email_convite(para: str, clinica_nome: str, perfil: str, link: str, horas: int) -> Mensagem:
    acesso = _NOMES_PERFIL.get(perfil, perfil)
    paragrafos = [
        "Olá!",
        f"Você foi convidado(a) para acessar o NeuroThay da {clinica_nome} com o perfil {acesso}.",
        f"O convite vale por {horas} horas e só pode ser usado uma vez.",
        "Se você não esperava este convite, ignore esta mensagem.",
    ]
    return Mensagem(
        para=para,
        assunto=f"Convite para o NeuroThay - {clinica_nome}",
        texto="\n\n".join([*paragrafos, f"Aceitar o convite: {link}"]) + "\n",
        html=_html(paragrafos, link, "Aceitar o convite"),
    )


def email_redefinicao_senha(para: str, link: str, minutos: int) -> Mensagem:
    paragrafos = [
        "Olá!",
        "Recebemos um pedido para redefinir a senha da sua conta no NeuroThay.",
        f"O link vale por {minutos} minutos e só pode ser usado uma vez. Ao trocar a senha, "
        "todas as sessões abertas são encerradas.",
        "Se você não fez esse pedido, ignore esta mensagem: sua senha continua a mesma.",
    ]
    return Mensagem(
        para=para,
        assunto="Redefinição de senha do NeuroThay",
        texto="\n\n".join([*paragrafos, f"Redefinir a senha: {link}"]) + "\n",
        html=_html(paragrafos, link, "Redefinir a senha"),
    )
