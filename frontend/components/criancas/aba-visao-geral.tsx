"use client";

import { useState } from "react";

import { FormularioCrianca, type DadosCrianca } from "@/components/criancas/formulario-crianca";
import type { CriancaVersionada, PerfilVersionado } from "@/components/criancas/perfil-crianca";
import { PerfilClinicoSecoes } from "@/components/criancas/perfil-clinico";
import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Definicoes } from "@/components/ui/definicoes";
import { Cartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { Selo } from "@/components/ui/selo";
import type { CriancaResponsavel, Esquemas } from "@/lib/api/tipos";
import type { Recurso } from "@/lib/api/use-recurso";
import type { PerfilSessao } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";
import { editaCadastro, vePerfilClinico } from "@/lib/criancas";
import { formatarData, hojeIso, NOME_SEXO, textoIdade } from "@/lib/formatos";

type Acao = "editar" | "encerrar" | "reativar" | "arquivar" | null;

/** Visão geral: cadastro (todos da equipe) e perfil clínico (só profissional da equipe). */
export function AbaVisaoGeral({
  id,
  perfil,
  crianca,
  responsaveis,
  perfilClinico,
}: {
  id: string;
  perfil: PerfilSessao | null;
  crianca: Recurso<CriancaVersionada>;
  responsaveis: readonly CriancaResponsavel[];
  perfilClinico: Recurso<PerfilVersionado> | null;
}) {
  const { cliente } = useSessao();
  const [acao, setAcao] = useState<Acao>(null);
  const [aviso, setAviso] = useState<string>();
  const [encerramento, setEncerramento] = useState({ data: hojeIso(), motivo: "" });
  const [erroEncerrar, setErroEncerrar] = useState<string>();
  const atual = crianca.dados;
  if (!atual) return null;
  const dados = atual.dados;
  const podeEditar = editaCadastro(perfil);

  async function atualizar(corpo: Esquemas["CriancaAtualizacao"], mensagem: string) {
    const resposta = await cliente.comVersao("patch", "/criancas/{id}", {
      caminho: { id },
      corpo,
      versao: crianca.dados?.versao,
    });
    crianca.definir(resposta);
    setAcao(null);
    setAviso(mensagem);
  }

  return (
    <div className="grid gap-6">
      <p role="status" className="sr-only">
        {aviso}
      </p>
      <Cartao asChild>
        <section aria-labelledby="titulo-cadastro">
          <header className="mb-4 flex flex-wrap items-baseline justify-between gap-4">
            <h2 id="titulo-cadastro" className="m-0 text-[1.125rem]">
              Cadastro
            </h2>
            {podeEditar ? (
              <div className="flex flex-wrap gap-2">
                <Botao variante="secundario" tamanho="pequeno" onClick={() => setAcao("editar")}>
                  Editar cadastro
                </Botao>
                {dados.status === "ativa" ? (
                  <Botao
                    variante="secundario"
                    tamanho="pequeno"
                    onClick={() => setAcao("encerrar")}
                  >
                    Encerrar atendimento
                  </Botao>
                ) : (
                  <>
                    <Botao
                      variante="secundario"
                      tamanho="pequeno"
                      onClick={() => setAcao("reativar")}
                    >
                      Retomar atendimento
                    </Botao>
                    {dados.arquivada ? null : (
                      <Botao
                        variante="secundario"
                        tamanho="pequeno"
                        onClick={() => setAcao("arquivar")}
                      >
                        Arquivar
                      </Botao>
                    )}
                  </>
                )}
              </div>
            ) : null}
          </header>
          <Definicoes
            itens={[
              ["Nome completo", dados.nome],
              ["Nome preferido", dados.nome_preferido || "—"],
              [
                "Nascimento",
                `${formatarData(dados.data_nascimento)} (${textoIdade(dados.idade_anos)})`,
              ],
              ["Sexo", (dados.sexo && NOME_SEXO[dados.sexo]) || "Não informado"],
              ["CPF", dados.cpf_final ?? "Não informado"],
              ["Início do atendimento", formatarData(dados.data_inicio_atendimento)],
              [
                "Situação",
                dados.status === "ativa" ? (
                  <Selo variante="ok">Em atendimento</Selo>
                ) : (
                  <span className="inline-flex flex-wrap gap-2">
                    <Selo variante="neutro">
                      Encerrado em {formatarData(dados.data_encerramento)}
                    </Selo>
                    {dados.arquivada ? <Selo variante="neutro">Arquivada</Selo> : null}
                  </span>
                ),
              ],
            ]}
          />
        </section>
      </Cartao>

      {perfilClinico && vePerfilClinico(perfil) ? (
        <PerfilClinicoSecoes id={id} recurso={perfilClinico} responsaveis={responsaveis} />
      ) : (
        <Aviso variante="neutro" icone="cadeado" titulo="Perfil clínico">
          <p>
            Diagnósticos, comunicação, sensibilidades, interesses, adaptações e histórico de
            desenvolvimento são vistos só pelos profissionais da equipe desta criança.
          </p>
        </Aviso>
      )}

      <Dialogo
        aberto={acao === "editar"}
        titulo="Editar cadastro"
        aoFechar={() => setAcao(null)}
        className="max-w-[48rem]"
      >
        <FormularioCrianca
          inicial={dados}
          rotuloEnviar="Salvar cadastro"
          aoEnviar={(corpo: DadosCrianca) => atualizar(corpo, "Cadastro atualizado.")}
          aoCancelar={() => setAcao(null)}
        />
      </Dialogo>

      <DialogoConfirmacao
        aberto={acao === "encerrar"}
        titulo="Encerrar atendimento"
        descricao="A criança sai da lista de atendimento ativo. Os registros continuam guardados pelo prazo legal."
        rotuloConfirmar="Encerrar atendimento"
        aoFechar={() => {
          setAcao(null);
          setErroEncerrar(undefined);
        }}
        aoConfirmar={async () => {
          if (!encerramento.data) {
            setErroEncerrar("Informe a data de encerramento.");
            return;
          }
          setErroEncerrar(undefined);
          await atualizar(
            {
              status: "inativa",
              data_encerramento: encerramento.data,
              ...(encerramento.motivo.trim()
                ? { motivo_encerramento: encerramento.motivo.trim() }
                : {}),
            },
            "Atendimento encerrado.",
          );
        }}
      >
        <Campo
          rotulo="Data de encerramento"
          type="date"
          value={encerramento.data}
          onChange={(e) => setEncerramento((v) => ({ ...v, data: e.target.value }))}
          erro={erroEncerrar}
        />
        <AreaTexto
          rotulo="Motivo (opcional)"
          maxLength={1000}
          value={encerramento.motivo}
          onChange={(e) => setEncerramento((v) => ({ ...v, motivo: e.target.value }))}
        />
      </DialogoConfirmacao>

      <DialogoConfirmacao
        aberto={acao === "reativar"}
        titulo="Retomar atendimento"
        descricao={`${dados.nome} volta para a lista de crianças em atendimento.`}
        rotuloConfirmar="Retomar atendimento"
        aoFechar={() => setAcao(null)}
        aoConfirmar={() => atualizar({ status: "ativa" }, "Atendimento retomado.")}
      />

      <DialogoConfirmacao
        aberto={acao === "arquivar"}
        titulo="Arquivar cadastro"
        descricao="O cadastro sai das buscas do dia a dia. Os dados continuam guardados pelo prazo legal de retenção."
        rotuloConfirmar="Arquivar"
        aoFechar={() => setAcao(null)}
        aoConfirmar={() => atualizar({ arquivada: true }, "Cadastro arquivado.")}
      />
    </div>
  );
}
