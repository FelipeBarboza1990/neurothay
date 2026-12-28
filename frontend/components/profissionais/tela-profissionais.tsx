"use client";

import { useCallback, useState, type FormEvent } from "react";

import {
  conselho,
  profissao,
  SelecaoProfissional,
  UUID,
} from "@/components/equipe/selecao-profissional";
import { EditorDisponibilidade } from "@/components/profissionais/editor-disponibilidade";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Icone } from "@/components/ui/icone";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import { meuProfissionalId } from "@/lib/agenda";
import { useSalas } from "@/lib/api/catalogos";
import type { Profissao, Profissional, ProfissionalEntrada } from "@/lib/api/tipos";
import { usePaginado } from "@/lib/api/use-paginado";
import { useSessao } from "@/lib/autenticacao/sessao";
import { NOME_PROFISSAO } from "@/lib/formatos";
import { semVazios, textoDe, validarEmail, validarNome } from "@/lib/validacao";

type Janela =
  | { tipo: "novo" }
  | { tipo: "editar"; profissional: Profissional }
  | { tipo: "criado"; profissional: Profissional }
  | { tipo: "convidar"; profissional: Profissional }
  | { tipo: "horarios"; profissional: Profissional };

/**
 * Profissionais da clínica: o gestor cadastra, edita e convida; gestor e recepção editam os
 * horários de atendimento de todos; o profissional vê a lista e edita só os próprios horários.
 */
export function TelaProfissionais() {
  const { cliente, sessao } = useSessao();
  const perfil = sessao.estado === "autenticado" ? sessao.perfil : null;
  const gestor = perfil === "gestor";
  const proprio = meuProfissionalId(sessao);
  const [status, setStatus] = useState<"ativo" | "inativo" | "">("ativo");
  const [janela, setJanela] = useState<Janela | null>(null);
  const [aviso, setAviso] = useState<string>();
  const salas = useSalas();
  const buscar = useCallback(
    (cursor: string | undefined, signal: AbortSignal) =>
      cliente.get("/profissionais", {
        consulta: { limite: 50, cursor, status: status || undefined },
        signal,
      }),
    [cliente, status],
  );
  const lista = usePaginado<Profissional>(buscar);
  const editaHorarios = (p: Profissional) =>
    perfil === "gestor" || perfil === "recepcao" || p.id === proprio;
  const fechar = () => setJanela(null);

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1>Profissionais</h1>
          <p className="mt-1 text-texto-suave">
            {gestor
              ? "Cadastre os profissionais, os horários de atendimento e convide cada um para o sistema."
              : "Profissionais da clínica e os horários de atendimento de cada um."}
          </p>
        </div>
        {gestor ? (
          <Botao onClick={() => setJanela({ tipo: "novo" })}>
            <Icone nome="mais" />
            Novo profissional
          </Botao>
        ) : null}
      </div>

      {aviso ? (
        <Aviso variante="ok" role="status">
          <p>{aviso}</p>
        </Aviso>
      ) : null}

      <Cartao className="grid gap-4">
        <div className="max-w-[16rem]">
          <Selecao
            rotulo="Situação"
            value={status}
            onChange={(e) => setStatus(e.target.value as typeof status)}
          >
            <option value="ativo">Ativos</option>
            <option value="inativo">Inativos</option>
            <option value="">Todos</option>
          </Selecao>
        </div>
        {lista.erro ? (
          <Aviso variante="atencao" role="alert">
            <p>{lista.erro}</p>
          </Aviso>
        ) : null}
        {lista.itens.length > 0 ? (
          <Tabela rotulo="Profissionais">
            <thead>
              <tr>
                <Th>Nome</Th>
                <Th>Profissão</Th>
                <Th>Conselho</Th>
                <Th>Acesso ao sistema</Th>
                <Th>
                  <span className="sr-only">Ações</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {lista.itens.map((p) => (
                <tr key={p.id}>
                  <Td>
                    <span className="block font-semibold">
                      {p.nome}
                      {p.id === proprio ? (
                        <span className="font-normal text-texto-suave"> (você)</span>
                      ) : null}
                    </span>
                    <span className="block text-pequeno text-texto-suave">{p.email}</span>
                    {p.status === "inativo" ? <Selo variante="neutro">Inativo</Selo> : null}
                  </Td>
                  <Td>{profissao(p)}</Td>
                  <Td>{conselho(p) || "—"}</Td>
                  <Td>
                    {p.conta_ativa ? (
                      <Selo variante="ok" icone="check">
                        Conta ativa
                      </Selo>
                    ) : (
                      <Selo variante="atencao">Sem acesso</Selo>
                    )}
                  </Td>
                  <Td className="text-right">
                    <span className="inline-flex flex-wrap justify-end gap-2">
                      <Botao
                        tamanho="pequeno"
                        variante="secundario"
                        onClick={() => setJanela({ tipo: "horarios", profissional: p })}
                      >
                        Horários <span className="sr-only">de {p.nome}</span>
                      </Botao>
                      {gestor ? (
                        <Botao
                          tamanho="pequeno"
                          variante="secundario"
                          onClick={() => setJanela({ tipo: "editar", profissional: p })}
                        >
                          Editar <span className="sr-only">{p.nome}</span>
                        </Botao>
                      ) : null}
                      {gestor && !p.conta_ativa && p.status === "ativo" ? (
                        <Botao
                          tamanho="pequeno"
                          variante="secundario"
                          onClick={() => setJanela({ tipo: "convidar", profissional: p })}
                        >
                          Convidar <span className="sr-only">{p.nome}</span>
                        </Botao>
                      ) : null}
                    </span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        ) : null}
        {lista.carregando ? (
          <p role="status" className="text-texto-suave">
            Carregando os profissionais…
          </p>
        ) : null}
        {!lista.carregando && !lista.erro && lista.itens.length === 0 ? (
          <p className="text-texto-suave">Nenhum profissional nesta situação.</p>
        ) : null}
        {lista.temMais && !lista.carregando ? (
          <Botao variante="secundario" className="w-fit" onClick={lista.carregarMais}>
            Carregar mais
          </Botao>
        ) : null}
      </Cartao>

      <Dialogo
        aberto={janela?.tipo === "novo" || janela?.tipo === "editar"}
        titulo={
          janela?.tipo === "editar" ? `Editar ${janela.profissional.nome}` : "Novo profissional"
        }
        aoFechar={fechar}
        className="max-w-[44rem]"
      >
        {janela?.tipo === "novo" || janela?.tipo === "editar" ? (
          <FormularioProfissional
            atual={janela.tipo === "editar" ? janela.profissional : undefined}
            aoSalvar={(p) => {
              if (janela.tipo === "novo") {
                lista.recarregar();
                setJanela({ tipo: "criado", profissional: p });
              } else {
                lista.atualizarItem(p);
                setAviso(`Cadastro de ${p.nome} atualizado.`);
                fechar();
              }
            }}
            aoCancelar={fechar}
          />
        ) : null}
      </Dialogo>

      <Dialogo
        aberto={janela?.tipo === "criado" || janela?.tipo === "convidar"}
        titulo={janela?.tipo === "criado" ? "Profissional cadastrado" : "Convidar para o sistema"}
        aoFechar={fechar}
        className="max-w-[40rem]"
      >
        {janela?.tipo === "criado" || janela?.tipo === "convidar" ? (
          <ConvidarProfissional
            key={janela.tipo}
            profissional={janela.profissional}
            recemCriado={janela.tipo === "criado"}
            aoConvidar={(email) => {
              setAviso(
                `Convite enviado para ${email}. O link vale por 72 horas e pode ser usado uma vez.`,
              );
              fechar();
            }}
            aoFechar={fechar}
          />
        ) : null}
      </Dialogo>

      <Dialogo
        aberto={janela?.tipo === "horarios"}
        titulo={
          janela?.tipo === "horarios" ? `Horários de ${janela.profissional.nome}` : "Horários"
        }
        descricao="Faixas semanais em que o profissional atende. A ocupação da agenda é calculada sobre elas."
        aoFechar={fechar}
        className="max-w-[44rem]"
      >
        {janela?.tipo === "horarios" ? (
          <>
            <EditorDisponibilidade
              profissional={janela.profissional}
              salas={salas.dados ?? []}
              podeEditar={editaHorarios(janela.profissional)}
            />
            <div className="flex justify-end">
              <Botao variante="secundario" onClick={fechar}>
                Fechar
              </Botao>
            </div>
          </>
        ) : null}
      </Dialogo>
    </div>
  );
}

type CamposProfissional =
  | "nome"
  | "email"
  | "profissao"
  | "profissao_descricao"
  | "conselho_sigla"
  | "conselho_numero"
  | "conselho_uf"
  | "status";

/** Cadastro e edição do profissional (gestor). */
function FormularioProfissional({
  atual,
  aoSalvar,
  aoCancelar,
}: {
  atual?: Profissional;
  aoSalvar: (profissional: Profissional) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<CamposProfissional>();
  const [escolhida, setEscolhida] = useState<Profissao | "">(atual?.profissao ?? "");

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const campos = new FormData(evento.currentTarget);
    const valores = {
      nome: textoDe(campos, "nome"),
      email: textoDe(campos, "email"),
      profissao_descricao: textoDe(campos, "profissao_descricao"),
      conselho_sigla: textoDe(campos, "conselho_sigla"),
      conselho_numero: textoDe(campos, "conselho_numero"),
      conselho_uf: textoDe(campos, "conselho_uf").toUpperCase(),
    };
    const locais = {
      nome: validarNome(valores.nome),
      email: validarEmail(valores.email, true),
      profissao: escolhida ? undefined : "Escolha a profissão.",
      profissao_descricao:
        escolhida === "outra" && !valores.profissao_descricao ? "Descreva a profissão." : undefined,
      conselho_numero:
        valores.conselho_sigla && !valores.conselho_numero ? "Informe o número." : undefined,
      conselho_uf:
        valores.conselho_uf && !/^[A-Z]{2}$/.test(valores.conselho_uf)
          ? "Use a sigla do estado, como SP."
          : undefined,
    };
    await executar(locais, async () => {
      const corpo: ProfissionalEntrada = {
        ...semVazios(valores),
        profissao: escolhida as Profissao,
      };
      if (atual) {
        corpo.status = textoDe(campos, "status") as "ativo" | "inativo";
        aoSalvar(await cliente.patch("/profissionais/{id}", { caminho: { id: atual.id }, corpo }));
      } else {
        aoSalvar(await cliente.post("/profissionais", { corpo }));
      }
    });
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <div className="grid gap-4 desktop:grid-cols-2">
        <Campo
          name="nome"
          rotulo="Nome completo"
          autoComplete="off"
          defaultValue={atual?.nome}
          required
          erro={erros.nome}
        />
        <Campo
          name="email"
          type="email"
          rotulo="E-mail"
          autoComplete="off"
          defaultValue={atual?.email}
          ajuda="O convite para o sistema vai para este e-mail."
          required
          erro={erros.email}
        />
        <Selecao
          name="profissao"
          rotulo="Profissão"
          value={escolhida}
          onChange={(e) => setEscolhida(e.target.value as Profissao)}
          erro={erros.profissao}
        >
          <option value="">Selecione</option>
          {Object.entries(NOME_PROFISSAO).map(([valor, nome]) => (
            <option key={valor} value={valor}>
              {nome}
            </option>
          ))}
        </Selecao>
        <Campo
          name="profissao_descricao"
          rotulo={escolhida === "outra" ? "Qual profissão" : "Especialidade (opcional)"}
          autoComplete="off"
          defaultValue={atual?.profissao_descricao ?? ""}
          erro={erros.profissao_descricao}
        />
      </div>
      <fieldset className="grid gap-4 desktop:grid-cols-3">
        <legend className="mb-2 font-semibold">Conselho profissional (opcional)</legend>
        <Campo
          name="conselho_sigla"
          rotulo="Sigla"
          autoComplete="off"
          ajuda="Ex.: CRFa, CRP, CREFITO."
          defaultValue={atual?.conselho_sigla ?? ""}
          erro={erros.conselho_sigla}
        />
        <Campo
          name="conselho_numero"
          rotulo="Número"
          autoComplete="off"
          defaultValue={atual?.conselho_numero ?? ""}
          erro={erros.conselho_numero}
        />
        <Campo
          name="conselho_uf"
          rotulo="UF"
          autoComplete="off"
          maxLength={2}
          className="uppercase"
          defaultValue={atual?.conselho_uf ?? ""}
          erro={erros.conselho_uf}
        />
      </fieldset>
      {atual ? (
        <Selecao
          name="status"
          rotulo="Situação"
          defaultValue={atual.status}
          ajuda="Profissional inativo não aparece para novos agendamentos."
          erro={erros.status}
        >
          <option value="ativo">Ativo</option>
          <option value="inativo">Inativo</option>
        </Selecao>
      ) : null}
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo={atual ? "Salvar" : "Cadastrar"}
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

/**
 * Convite do profissional para o sistema (o mesmo `POST /convites` da tela Equipe), com o
 * profissional já escolhido na lista e o e-mail do cadastro.
 */
function ConvidarProfissional({
  profissional,
  recemCriado,
  aoConvidar,
  aoFechar,
}: {
  profissional: Profissional;
  recemCriado: boolean;
  aoConvidar: (email: string) => void;
  aoFechar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "email" | "profissional_id"
  >();

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const campos = new FormData(evento.currentTarget);
    const email = textoDe(campos, "email");
    const profissionalId = textoDe(campos, "profissional_id");
    const locais = {
      email: validarEmail(email, true),
      profissional_id: UUID.test(profissionalId) ? undefined : "Escolha o profissional.",
    };
    await executar(locais, async () => {
      const convite = await cliente.post("/convites", {
        corpo: { email, perfil: "profissional", profissional_id: profissionalId },
      });
      aoConvidar(convite.email);
    });
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      {recemCriado ? (
        <Aviso variante="ok" role="status">
          <p>
            Cadastro de {profissional.nome} criado. Para atender pelo sistema, envie o convite: a
            pessoa recebe um link por e-mail para criar a senha e ativar a verificação em duas
            etapas.
          </p>
        </Aviso>
      ) : null}
      <Campo
        name="email"
        type="email"
        rotulo="E-mail do convite"
        autoComplete="off"
        defaultValue={profissional.email}
        required
        erro={erros.email}
      />
      <SelecaoProfissional
        name="profissional_id"
        valorInicial={profissional.id}
        erro={erros.profissional_id}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Convidar para o sistema"
        aoCancelar={aoFechar}
      />
    </form>
  );
}
