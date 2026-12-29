"use client";

import Link from "next/link";
import { useCallback } from "react";

import { type Atalho, ListaAtalhos } from "@/components/portal/atalhos";
import { BaixarRelatorio } from "@/components/portal/baixar-relatorio";
import { CabecalhoPortal, ComCrianca } from "@/components/portal/contexto-crianca";
import { type CriancaPortal, nomeCurto, textoDiaHora } from "@/components/portal/textos";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Icone } from "@/components/ui/icone";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData, formatarDataHora, NOME_PROFISSAO } from "@/lib/formatos";

const plural = (n: number, um: string, varios: string) => (n === 1 ? um : varios);

/** Início do portal (protótipo portal/inicio.html): próxima sessão, novidades e último relatório. */
export function TelaInicioPortal() {
  const { sessao } = useSessao();
  const usuario = sessao.estado === "autenticado" ? sessao.usuario : undefined;
  const clinica = usuario?.contextos.find(
    (c) => sessao.estado === "autenticado" && c.clinica_id === sessao.clinicaId,
  );
  const primeiroNome = usuario?.nome.split(/\s+/)[0];

  return (
    <ComCrianca>
      {(crianca) => (
        <>
          <CabecalhoPortal
            titulo={primeiroNome ? `Olá, ${primeiroNome}` : "Olá"}
            subtitulo={`Acompanhamento de ${crianca.nome}${clinica ? ` na ${clinica.clinica_nome}` : ""}`}
          />
          <ResumoInicio crianca={crianca} />
        </>
      )}
    </ComCrianca>
  );
}

function ResumoInicio({ crianca }: { crianca: CriancaPortal }) {
  const { cliente } = useSessao();
  const inicio = useRecurso(
    useCallback(
      (signal: AbortSignal) =>
        cliente.get("/portal/criancas/{id}/inicio", { caminho: { id: crianca.id }, signal }),
      [cliente, crianca.id],
    ),
  );
  const relatorios = useRecurso(
    useCallback(
      (signal: AbortSignal) =>
        cliente
          .get("/portal/criancas/{id}/relatorios", { caminho: { id: crianca.id }, signal })
          .then((r) => r.dados),
      [cliente, crianca.id],
    ),
  );

  if (inicio.erro) {
    return (
      <Aviso variante="atencao" role="alert">
        <p>{inicio.erro}</p>
      </Aviso>
    );
  }
  const dados = inicio.dados;
  if (!dados) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando as novidades…
      </p>
    );
  }

  const nome = nomeCurto(crianca);
  const proxima = dados.proxima_sessao;
  const novidades = dados.novidades;
  const atalhos: Atalho[] = [];
  const relatoriosNovos = novidades.relatorios_novos ?? 0;
  const atividadesNovas = novidades.atividades_novas ?? 0;
  const comunicadosNaoLidos = novidades.comunicados_nao_lidos ?? 0;
  if (relatoriosNovos > 0) {
    atalhos.push({
      href: "/portal/relatorios",
      icone: "documento",
      titulo: plural(relatoriosNovos, "Relatório liberado", "Relatórios liberados"),
      detalhe: `${relatoriosNovos} ${plural(relatoriosNovos, "novo", "novos")}`,
    });
  }
  if (atividadesNovas > 0) {
    atalhos.push({
      href: "/portal/atividades",
      icone: "tarefas",
      titulo: plural(atividadesNovas, "Nova atividade para casa", "Novas atividades para casa"),
      detalhe: `${atividadesNovas} ${plural(atividadesNovas, "nova", "novas")}`,
    });
  }
  if (comunicadosNaoLidos > 0) {
    atalhos.push({
      href: "/portal/comunicados",
      icone: "mensagem",
      titulo: "Comunicados da clínica",
      detalhe: `${comunicadosNaoLidos} ${plural(comunicadosNaoLidos, "não lido", "não lidos")}`,
    });
  }
  const ultimo = relatorios.dados?.[0];

  return (
    <>
      {(dados.consentimentos_pendentes ?? 0) > 0 ? (
        <Aviso variante="atencao" titulo="Termo de consentimento pendente">
          <p>Há um termo esperando a sua resposta. Fale com a recepção da clínica.</p>
        </Aviso>
      ) : null}
      <Cartao asChild className="border-acento/30 bg-acento-suave p-[1.15rem]">
        <section aria-labelledby="titulo-proxima">
          <h2 id="titulo-proxima" className="text-pequeno font-semibold">
            Próxima sessão
          </h2>
          {proxima ? (
            <>
              <p className="mt-1 text-[1.25rem] font-forte">{textoDiaHora(proxima.inicio)}</p>
              <p>
                {NOME_PROFISSAO[proxima.profissao] ?? proxima.profissao} com{" "}
                {proxima.profissional_nome}
              </p>
            </>
          ) : (
            <p className="mt-1">Nenhuma sessão marcada para {nome} por enquanto.</p>
          )}
          <Botao asChild variante="secundario" className="mt-3">
            <Link href="/portal/agenda">
              <Icone nome="agenda" />
              Ver agenda
            </Link>
          </Botao>
        </section>
      </Cartao>

      <Botao asChild bloco>
        <Link href="/portal/observacoes">
          <Icone nome="registrar" />
          Registrar uma observação
        </Link>
      </Botao>

      <section aria-labelledby="titulo-novidades" className="grid gap-3">
        <h2 id="titulo-novidades" className="m-0 text-[1.25rem]">
          Novidades
        </h2>
        {atalhos.length === 0 ? (
          <EstadoVazio icone="check">Nenhuma novidade nos últimos 30 dias.</EstadoVazio>
        ) : (
          <ListaAtalhos itens={atalhos} />
        )}
      </section>

      <Cartao asChild className="p-[1.15rem]">
        <section aria-labelledby="titulo-ultimo-relatorio">
          <TituloCartao id="titulo-ultimo-relatorio">Último relatório liberado</TituloCartao>
          {ultimo ? (
            <div className="grid gap-2">
              <p>
                <span className="font-semibold">{ultimo.titulo}</span>
                <br />
                <span className="text-pequeno text-texto-suave">
                  {formatarData(ultimo.periodo_inicio)} a {formatarData(ultimo.periodo_fim)}
                  {ultimo.liberado_em
                    ? ` · liberado em ${formatarDataHora(ultimo.liberado_em).slice(0, 10)}`
                    : ""}
                </span>
              </p>
              <BaixarRelatorio relatorio={ultimo} />
            </div>
          ) : relatorios.carregando ? (
            <p role="status" className="text-texto-suave">
              Carregando…
            </p>
          ) : (
            <p className="text-texto-suave">
              Quando a equipe liberar um relatório de {nome}, ele aparece aqui.
            </p>
          )}
        </section>
      </Cartao>
    </>
  );
}
