"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { DetalheAgendamento } from "@/components/agenda/detalhe-agendamento";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Selo } from "@/components/ui/selo";
import { meuProfissionalId, podeAlterar, STATUS_AGENDAMENTO } from "@/lib/agenda";
import { useSalas } from "@/lib/api/catalogos";
import type { Agendamento, MeuDia } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData, hojeIso } from "@/lib/formatos";
import {
  dataNaClinica,
  dataPorExtenso,
  duracaoMinutos,
  horaNaClinica,
  minutosNoDia,
  somarDias,
} from "@/lib/tempo";

function saudacao(minutos: number): string {
  if (minutos < 12 * 60) return "Bom dia";
  if (minutos < 18 * 60) return "Boa tarde";
  return "Boa noite";
}

/** "Hoje, 09:00", "Ontem, 16:00" ou "05/03, 10:00". */
function quando(instante: string, hoje: string): string {
  const dia = dataNaClinica(instante);
  const prefixo =
    dia === hoje ? "Hoje" : dia === somarDias(hoje, -1) ? "Ontem" : formatarData(dia).slice(0, 5);
  return `${prefixo}, ${horaNaClinica(instante)}`;
}

/** Meu dia (protótipo meu-dia.html): sessões de hoje, registros pendentes e revisões de plano. */
export function TelaMeuDia() {
  const { cliente, sessao } = useSessao();
  const proprio = meuProfissionalId(sessao);
  const nome = sessao.estado === "autenticado" ? sessao.usuario.nome.split(" ")[0] : "";
  const [agora] = useState(() => new Date());
  const hoje = hojeIso();
  const painel = useRecurso<MeuDia>(
    useCallback((signal: AbortSignal) => cliente.get("/painel/meu-dia", { signal }), [cliente]),
  );
  const salas = useSalas();
  const [aberto, setAberto] = useState<Agendamento | null>(null);
  const [aviso, setAviso] = useState<string>();
  const hojeLista = painel.dados?.atendimentos_hoje ?? [];
  const ativas = hojeLista.filter((a) => a.status !== "cancelado").length;
  const salasDoDia = [...new Set(hojeLista.flatMap((a) => (a.sala ? [a.sala.nome] : [])))];

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <div>
        <h1>
          {saudacao(minutosNoDia(agora))}
          {nome ? `, ${nome}` : ""}
        </h1>
        <p className="mt-1 text-texto-suave">
          {dataPorExtenso(hoje)}
          {painel.dados ? ` · ${ativas === 1 ? "1 sessão hoje" : `${ativas} sessões hoje`}` : ""}
        </p>
      </div>
      {painel.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{painel.erro}</p>
        </Aviso>
      ) : null}
      {aviso ? (
        <Aviso variante="ok" role="status">
          <p>{aviso}</p>
        </Aviso>
      ) : null}
      {painel.carregando && !painel.dados ? (
        <p role="status" className="text-texto-suave">
          Carregando o seu dia…
        </p>
      ) : null}
      {painel.dados ? (
        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-6 desktop:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <Cartao asChild>
            <section aria-labelledby="titulo-hoje">
              <TituloCartao id="titulo-hoje" className="mb-1">
                Sessões de hoje
              </TituloCartao>
              <p className="mb-4 text-pequeno text-texto-suave">
                {salasDoDia.length === 1
                  ? `Todas na ${salasDoDia[0]}`
                  : salasDoDia.length > 1
                    ? `Salas: ${salasDoDia.join(", ")}`
                    : "Sem sala definida"}
              </p>
              {hojeLista.length === 0 ? (
                <EstadoVazio icone="agenda">Nenhuma sessão agendada para hoje.</EstadoVazio>
              ) : (
                <ol className="m-0 grid list-none gap-0 p-0">
                  {hojeLista.map((a) => {
                    const status = STATUS_AGENDAMENTO[a.status];
                    return (
                      <li
                        key={a.id}
                        className="grid grid-cols-[4.5rem_minmax(0,1fr)] items-start gap-x-3 gap-y-2 border-b border-borda py-3 last:border-b-0 desktop:grid-cols-[4.5rem_minmax(0,1fr)_auto]"
                      >
                        <span className="font-forte tabular-nums">
                          {horaNaClinica(a.inicio)}
                          <small className="block font-normal text-texto-suave">
                            {duracaoMinutos(a.inicio, a.fim)} min
                          </small>
                        </span>
                        <span>
                          <Link href={`/criancas/${a.crianca.id}`} className="font-semibold">
                            {a.crianca.nome}
                          </Link>
                          <span className="block text-pequeno text-texto-suave">
                            {a.sala?.nome ?? "Sem sala"}
                            {a.status === "falta"
                              ? a.falta_justificada
                                ? " · falta justificada"
                                : " · falta sem justificativa"
                              : ""}
                          </span>
                        </span>
                        <span className="col-start-2 flex flex-wrap items-center gap-2 desktop:col-start-3 desktop:justify-end">
                          <Selo variante={status.variante} icone={status.icone}>
                            {status.rotulo}
                          </Selo>
                          {podeAlterar("profissional", a, proprio) ? (
                            <Botao
                              tamanho="pequeno"
                              variante="secundario"
                              onClick={() => setAberto(a)}
                            >
                              Abrir <span className="sr-only">sessão de {a.crianca.nome}</span>
                            </Botao>
                          ) : null}
                          {a.profissional.id === proprio &&
                          !a.tem_sessao &&
                          a.status !== "falta" &&
                          a.status !== "cancelado" &&
                          new Date(a.inicio).getTime() <= agora.getTime() ? (
                            <Botao tamanho="pequeno" asChild>
                              <Link href={`/registrar-sessao?agendamento=${a.id}`}>
                                Registrar{" "}
                                <span className="sr-only">sessão de {a.crianca.nome}</span>
                              </Link>
                            </Botao>
                          ) : null}
                        </span>
                      </li>
                    );
                  })}
                </ol>
              )}
            </section>
          </Cartao>

          <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
            <Cartao asChild>
              <section aria-labelledby="titulo-pendencias">
                <TituloCartao id="titulo-pendencias" className="mb-1">
                  Registros pendentes
                </TituloCartao>
                <p className="mb-4 text-pequeno text-texto-suave">
                  {painel.dados.sessoes_pendentes.length === 1
                    ? "1 sessão"
                    : `${painel.dados.sessoes_pendentes.length} sessões`}
                </p>
                {painel.dados.sessoes_pendentes.length === 0 ? (
                  <p className="text-texto-suave">Nenhum registro pendente.</p>
                ) : (
                  <ul className="m-0 grid list-none gap-3 p-0">
                    {painel.dados.sessoes_pendentes.map((a) => (
                      <li key={a.id} className="flex items-center justify-between gap-3">
                        <span>
                          <span className="font-semibold">{a.crianca.nome}</span>
                          <span className="block text-pequeno text-texto-suave">
                            {quando(a.inicio, hoje)}
                          </span>
                        </span>
                        <Botao tamanho="pequeno" asChild>
                          <Link href={`/registrar-sessao?agendamento=${a.id}`}>
                            {a.tem_sessao ? "Continuar" : "Registrar"}{" "}
                            <span className="sr-only">
                              sessão de {a.crianca.nome} de {quando(a.inicio, hoje)}
                            </span>
                          </Link>
                        </Botao>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </Cartao>
            <Cartao asChild>
              <section aria-labelledby="titulo-revisoes">
                <TituloCartao id="titulo-revisoes">Revisões de plano</TituloCartao>
                {painel.dados.planos_revisao_vencida.length === 0 ? (
                  <p className="text-texto-suave">Nenhuma revisão vencida.</p>
                ) : (
                  <ul className="m-0 grid list-none gap-3 p-0">
                    {painel.dados.planos_revisao_vencida.map((p) => (
                      <li key={p.plano_id ?? p.crianca_id} className="grid gap-1">
                        <span className="flex items-center justify-between gap-2">
                          <span className="font-semibold">{p.crianca_nome}</span>
                          <Selo variante="atencao" icone="alerta">
                            Vencida
                          </Selo>
                        </span>
                        <span className="text-pequeno text-texto-suave">
                          Revisão prevista para {formatarData(p.data_proxima_revisao)}.{" "}
                          {p.crianca_id ? (
                            <Link href={`/criancas/${p.crianca_id}`}>Abrir a criança</Link>
                          ) : null}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </Cartao>
          </div>
        </div>
      ) : null}

      <Dialogo
        aberto={aberto !== null}
        titulo={aberto ? `Sessão de ${aberto.crianca.nome}` : "Sessão"}
        aoFechar={() => setAberto(null)}
        className="max-w-[40rem]"
      >
        {aberto ? (
          <DetalheAgendamento
            key={aberto.id}
            agendamento={aberto}
            podeAlterar={podeAlterar("profissional", aberto, proprio)}
            podeEncerrarSerie={false}
            podeTrocarProfissional={false}
            profissionais={[]}
            salas={salas.dados ?? []}
            conhecidos={hojeLista}
            agora={agora}
            aoMudar={(_, mensagem) => {
              setAberto(null);
              setAviso(mensagem);
              painel.recarregar();
            }}
            aoFechar={() => setAberto(null)}
          />
        ) : null}
      </Dialogo>
    </div>
  );
}
