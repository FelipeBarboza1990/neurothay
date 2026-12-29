"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { SecaoAtividades } from "@/components/atividades/secao-atividades";
import { AbaConsentimentos } from "@/components/criancas/aba-consentimentos";
import { AbaEquipe } from "@/components/criancas/aba-equipe";
import { AbaFamilia } from "@/components/criancas/aba-familia";
import { AbaVisaoGeral } from "@/components/criancas/aba-visao-geral";
import { ObservacoesResponsaveis } from "@/components/criancas/observacoes-responsaveis";
import { AbaEvolucao } from "@/components/evolucao/aba-evolucao";
import { AbaPlano } from "@/components/plano/aba-plano";
import { AbaRelatorios } from "@/components/relatorios/aba-relatorios";
import { AbaSessoes } from "@/components/sessoes/aba-sessoes";
import { Aba, Abas, ListaAbas, PainelAba } from "@/components/ui/abas";
import { Aviso } from "@/components/ui/aviso";
import { Icone } from "@/components/ui/icone";
import { ErroApi } from "@/lib/api/erros";
import type { Crianca, CriancaResponsavel, PerfilClinico } from "@/lib/api/tipos";
import { useRecurso, type Recurso } from "@/lib/api/use-recurso";
import type { PerfilSessao } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";
import { nomeComParentesco, vePerfilClinico, vinculoAtivo } from "@/lib/criancas";
import { formatarData, hojeIso, iniciais, textoIdade } from "@/lib/formatos";

export type CriancaVersionada = { dados: Crianca; versao: string | undefined };
export type PerfilVersionado = { dados: PerfilClinico; versao: string | undefined };

/** Abas de cadastro (todos os perfis da equipe da clínica). */
const ABAS_CADASTRO = ["visao", "familia", "consentimentos", "equipe"] as const;
/** Abas clínicas: só o profissional da equipe as vê (gestor e recepção nem recebem os dados). */
const ABAS_CLINICAS = ["plano", "evolucao", "sessoes", "relatorios"] as const;

/**
 * Perfil da criança (prototipo/crianca.html): cabeçalho fixo com nome, idade e responsável
 * legal (e, para o profissional da equipe, o alerta sensorial e "O que ajuda"), e as abas.
 * Gestor e recepção nunca recebem nem desenham dados clínicos.
 */
export function PerfilCrianca({ id, abaInicial }: { id: string; abaInicial?: string | undefined }) {
  const { cliente, sessao } = useSessao();
  const perfil = sessao.estado === "autenticado" ? sessao.perfil : null;
  const clinico = vePerfilClinico(perfil);

  const crianca = useRecurso<CriancaVersionada>(
    useCallback(
      (signal: AbortSignal) =>
        cliente.comVersao("get", "/criancas/{id}", { caminho: { id }, signal }),
      [cliente, id],
    ),
  );
  const responsaveis = useRecurso<readonly CriancaResponsavel[]>(
    useCallback(
      (signal: AbortSignal) =>
        cliente
          .get("/criancas/{id}/responsaveis", { caminho: { id }, signal })
          .then(({ dados }) => dados),
      [cliente, id],
    ),
  );
  const buscarPerfil = useCallback(
    (signal: AbortSignal) =>
      cliente.comVersao("get", "/criancas/{id}/perfil-clinico", { caminho: { id }, signal }),
    [cliente, id],
  );
  const perfilClinico = useRecurso<PerfilVersionado>(clinico ? buscarPerfil : null);

  if (crianca.carregando && !crianca.dados) {
    return (
      <p role="status" className="text-texto-suave">
        Carregando o perfil…
      </p>
    );
  }
  if (!crianca.dados) {
    return <SemAcesso falha={crianca.falha} mensagem={crianca.erro} perfil={perfil} />;
  }

  return (
    <ConteudoPerfil
      id={id}
      perfil={perfil}
      crianca={crianca}
      dados={crianca.dados.dados}
      responsaveis={responsaveis}
      perfilClinico={clinico ? perfilClinico : null}
      abaInicial={abaInicial}
    />
  );
}

function SemAcesso({
  falha,
  mensagem,
  perfil,
}: {
  falha: unknown;
  mensagem: string | undefined;
  perfil: PerfilSessao | null;
}) {
  const foraDaEquipe = falha instanceof ErroApi && falha.codigo === "fora_da_equipe";
  const naoEncontrada = falha instanceof ErroApi && falha.status === 404;
  return (
    <div className="grid gap-4">
      <h1>{foraDaEquipe ? "Sem acesso a esta criança" : "Perfil indisponível"}</h1>
      <Aviso variante="atencao" role="alert">
        <p>
          {foraDaEquipe
            ? "Você não faz parte da equipe de atendimento desta criança. A gestão da clínica faz a inclusão na equipe."
            : naoEncontrada
              ? "Não encontramos esta criança na clínica."
              : mensagem}
        </p>
      </Aviso>
      <Link href="/pacientes" className="w-fit">
        {perfil === "profissional" ? "Voltar para Minhas crianças" : "Voltar para Pacientes"}
      </Link>
    </div>
  );
}

function ConteudoPerfil({
  id,
  perfil,
  crianca,
  dados,
  responsaveis,
  perfilClinico,
  abaInicial,
}: {
  id: string;
  perfil: PerfilSessao | null;
  crianca: Recurso<CriancaVersionada>;
  dados: Crianca;
  responsaveis: Recurso<readonly CriancaResponsavel[]>;
  perfilClinico: Recurso<PerfilVersionado> | null;
  /** Aba aberta ao chegar (`?aba=sessoes`), se o perfil puder vê-la. */
  abaInicial: string | undefined;
}) {
  const permitidas: readonly string[] = perfilClinico
    ? [...ABAS_CADASTRO, ...ABAS_CLINICAS]
    : ABAS_CADASTRO;
  const [aba, setAba] = useState(
    abaInicial && permitidas.includes(abaInicial) ? abaInicial : "visao",
  );
  const hoje = hojeIso();
  const ativos = (responsaveis.dados ?? []).filter((v) => vinculoAtivo(v, hoje));
  const legais = ativos.filter((v) => v.representante_legal);
  const nomeExibido = dados.nome_preferido || dados.nome;
  const sensorial = perfilClinico?.dados?.dados.sensibilidades.filter((s) => s.destaque) ?? [];
  const ajudas = sensorial.map((s) => s.o_que_ajuda?.trim().replace(/[.;]+$/, "")).filter(Boolean);

  return (
    <div className="grid min-w-0 grid-cols-[minmax(0,1fr)]">
      <nav aria-label="Você está em" className="mb-3 text-[0.9375rem] text-texto-suave">
        <ol className="m-0 flex list-none flex-wrap gap-2 p-0">
          <li>
            <Link href="/pacientes">
              {perfil === "profissional" ? "Minhas crianças" : "Pacientes"}
            </Link>
          </li>
          <li aria-current="page" className="before:mr-2 before:content-['/']">
            {nomeExibido}
          </li>
        </ol>
      </nav>

      <Abas value={aba} onValueChange={setAba} className="min-w-0">
        <div className="sticky top-[61px] z-10 -mx-4 border-b border-borda bg-fundo px-4 pt-3 desktop:top-0 desktop:-mx-10 desktop:px-10">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-4">
              <span
                aria-hidden="true"
                className="inline-grid size-10 flex-none place-items-center rounded-full bg-acento-suave text-[0.9375rem] font-bold text-acento-forte desktop:size-14 desktop:text-[1.25rem]"
              >
                {iniciais(dados.nome)}
              </span>
              <div>
                <h1 className="m-0 text-[1.375rem] desktop:text-[1.625rem]">{nomeExibido}</h1>
                <span className="hidden text-[0.9375rem] text-texto-suave desktop:inline">
                  {textoIdade(dados.idade_anos)} · nascimento em{" "}
                  {formatarData(dados.data_nascimento)}
                  {legais.length > 0
                    ? ` · Responsável legal: ${legais.map(nomeComParentesco).join(", ")}`
                    : responsaveis.dados
                      ? " · Sem responsável legal cadastrado"
                      : ""}
                </span>
                <span className="block text-[0.9375rem] text-texto-suave desktop:hidden">
                  {textoIdade(dados.idade_anos)}
                </span>
              </div>
            </div>
            {dados.status === "inativa" ? (
              <span className="rounded-full bg-neutro-suave px-3 py-1 text-pequeno font-semibold text-texto-suave">
                Atendimento encerrado em {formatarData(dados.data_encerramento)}
              </span>
            ) : null}
          </div>
          {perfilClinico && sensorial.length > 0 ? (
            <section
              aria-label="Resumo sensorial"
              className="mt-[0.6rem] flex flex-wrap items-center gap-x-3 gap-y-2 rounded-controle bg-atencao-suave px-3 py-2 text-[0.9375rem] desktop:mt-[0.9rem] desktop:px-[0.9rem] desktop:py-[0.6rem]"
            >
              <span className="inline-flex items-center gap-[0.4rem] font-bold text-atencao">
                <Icone nome="alerta" />
                Atenção sensorial:
              </span>
              <ul className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 p-0">
                {sensorial.map((item, indice) => (
                  <li
                    key={item.id}
                    className={
                      indice > 0
                        ? "before:mr-2 before:font-bold before:text-atencao before:content-['·']"
                        : undefined
                    }
                  >
                    {item.descricao}
                  </li>
                ))}
              </ul>
              {ajudas.length > 0 ? (
                <span className="hidden text-texto desktop:inline">
                  <b>O que ajuda:</b> {ajudas.join("; ")}
                </span>
              ) : null}
            </section>
          ) : null}
          <ListaAbas aria-label="Seções do perfil" className="mt-3">
            <Aba value="visao">Visão geral</Aba>
            <Aba value="familia">Família</Aba>
            <Aba value="consentimentos">Consentimentos</Aba>
            <Aba value="equipe">Equipe</Aba>
            {perfilClinico ? (
              <>
                <Aba value="plano">Plano terapêutico</Aba>
                <Aba value="evolucao">Evolução</Aba>
                <Aba value="sessoes">Sessões</Aba>
                <Aba value="relatorios">Relatórios</Aba>
              </>
            ) : null}
          </ListaAbas>
        </div>

        <PainelAba value="visao">
          <AbaVisaoGeral
            id={id}
            perfil={perfil}
            crianca={crianca}
            responsaveis={responsaveis.dados ?? []}
            perfilClinico={perfilClinico}
          />
        </PainelAba>
        <PainelAba value="familia">
          <AbaFamilia id={id} perfil={perfil} responsaveis={responsaveis} />
          {perfilClinico ? (
            <div className="mt-6 grid gap-6 desktop:grid-cols-2">
              <ObservacoesResponsaveis criancaId={id} />
              <SecaoAtividades criancaId={id} />
            </div>
          ) : null}
        </PainelAba>
        <PainelAba value="consentimentos">
          <AbaConsentimentos id={id} perfil={perfil} responsaveis={responsaveis.dados ?? []} />
        </PainelAba>
        <PainelAba value="equipe">
          <AbaEquipe id={id} perfil={perfil} />
        </PainelAba>
        {perfilClinico ? (
          <>
            <PainelAba value="plano">
              <AbaPlano criancaId={id} nomeCrianca={nomeExibido} />
            </PainelAba>
            <PainelAba value="evolucao">
              <AbaEvolucao criancaId={id} />
            </PainelAba>
            <PainelAba value="sessoes">
              <AbaSessoes criancaId={id} />
            </PainelAba>
            <PainelAba value="relatorios">
              <AbaRelatorios criancaId={id} responsaveis={responsaveis.dados ?? []} />
            </PainelAba>
          </>
        ) : null}
      </Abas>
    </div>
  );
}
