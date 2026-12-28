"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";

import { SelecaoProfissional, UUID } from "@/components/equipe/selecao-profissional";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import { ErroApi, errosPorCampo, mensagemDeErro } from "@/lib/api/erros";
import type { Convite, Esquemas, Perfil, Vinculo } from "@/lib/api/tipos";
import { usePaginado } from "@/lib/api/use-paginado";
import { NOME_PERFIL } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";

const FORMATO_DATA = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "America/Sao_Paulo",
});

const SITUACAO_VINCULO: Record<
  Vinculo["status"],
  { rotulo: string; variante: "ok" | "atencao" | "neutro" }
> = {
  ativo: { rotulo: "Ativo", variante: "ok" },
  suspenso: { rotulo: "Suspenso", variante: "atencao" },
  encerrado: { rotulo: "Encerrado", variante: "neutro" },
};

/** Tela Equipe do gestor: convidar, convites pendentes e vínculos da equipe. */
export function TelaEquipe() {
  const { cliente } = useSessao();
  const [convites, setConvites] = useState<readonly Convite[]>();
  const [erroConvites, setErroConvites] = useState<string>();

  useEffect(() => {
    const controle = new AbortController();
    cliente
      .get("/convites", { signal: controle.signal })
      .then(({ dados }) => setConvites(dados))
      .catch((erro: unknown) => {
        if (!controle.signal.aborted) setErroConvites(mensagemDeErro(erro));
      });
    return () => controle.abort();
  }, [cliente]);

  return (
    <div className="grid gap-6">
      <div>
        <h1>Equipe</h1>
        <p className="mt-1 text-texto-suave">
          Convide pessoas para a clínica e controle quem tem acesso. Suspender um vínculo encerra na
          hora as sessões daquela pessoa nesta clínica.
        </p>
      </div>
      <FormularioConvidar
        aoConvidar={(convite) => setConvites((atuais) => [convite, ...(atuais ?? [])])}
      />
      <ConvitesPendentes
        convites={convites}
        erro={erroConvites}
        aoRevogar={(id) => setConvites((atuais) => atuais?.filter((c) => c.id !== id))}
      />
      <Funcionarios />
    </div>
  );
}

type ErrosConvidar = Partial<
  Record<"email" | "perfil" | "profissional_id" | "responsavel_id", string>
>;

function FormularioConvidar({ aoConvidar }: { aoConvidar: (convite: Convite) => void }) {
  const { cliente } = useSessao();
  const [perfil, setPerfil] = useState<Perfil>("profissional");
  const [erros, setErros] = useState<ErrosConvidar>({});
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [sucesso, setSucesso] = useState<string>();
  const [enviando, setEnviando] = useState(false);
  // Recria a escolha de profissional depois de cada convite (o formulário volta ao início).
  const [convitesEnviados, setConvitesEnviados] = useState(0);
  const campoCadastro =
    perfil === "profissional"
      ? "profissional_id"
      : perfil === "responsavel"
        ? "responsavel_id"
        : null;

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const formulario = evento.currentTarget;
    const dados = new FormData(formulario);
    const email = String(dados.get("email") ?? "").trim();
    const cadastro = String(dados.get("cadastro") ?? "").trim();
    const novosErros: ErrosConvidar = {};
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      novosErros.email = email
        ? "Informe um e-mail válido, como nome@exemplo.com."
        : "Informe o e-mail.";
    }
    if (campoCadastro && !UUID.test(cadastro)) {
      novosErros[campoCadastro] = cadastro
        ? "O identificador tem o formato 0f8fad5b-d9cb-469f-a165-70867728950e."
        : campoCadastro === "profissional_id"
          ? "Escolha o profissional."
          : "Informe o identificador do cadastro.";
    }
    setErros(novosErros);
    setErroEnvio(undefined);
    setSucesso(undefined);
    if (Object.keys(novosErros).length > 0) return;

    const corpo: Esquemas["ConviteEntrada"] = { email, perfil };
    if (campoCadastro) corpo[campoCadastro] = cadastro;
    setEnviando(true);
    try {
      const convite = await cliente.post("/convites", { corpo });
      aoConvidar(convite);
      setSucesso(
        `Convite enviado para ${convite.email}. O link vale por 72 horas e pode ser usado uma vez.`,
      );
      formulario.reset();
      setConvitesEnviados((n) => n + 1);
      setPerfil("profissional");
    } catch (erro) {
      const porCampo = errosPorCampo(erro);
      if (Object.keys(porCampo).length > 0) setErros(porCampo);
      else if (erro instanceof ErroApi && erro.status === 409) {
        setErroEnvio(
          erro.detalhe ?? "Já existe um convite pendente ou um vínculo ativo para este e-mail.",
        );
      } else setErroEnvio(mensagemDeErro(erro));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-convidar">
        <TituloCartao id="titulo-convidar">Convidar</TituloCartao>
        <form noValidate onSubmit={enviar} className="grid items-start gap-5 desktop:grid-cols-2">
          <Campo
            name="email"
            rotulo="E-mail"
            type="email"
            autoComplete="off"
            required
            erro={erros.email}
          />
          <Selecao
            name="perfil"
            rotulo="Perfil"
            value={perfil}
            onChange={(evento) => {
              setPerfil(evento.target.value as Perfil);
              setErros({});
            }}
            erro={erros.perfil}
          >
            {(["gestor", "recepcao", "profissional", "responsavel"] as const).map((opcao) => (
              <option key={opcao} value={opcao}>
                {NOME_PERFIL[opcao]}
              </option>
            ))}
          </Selecao>
          {campoCadastro === "profissional_id" ? (
            <div className="desktop:col-span-2">
              <SelecaoProfissional
                key={convitesEnviados}
                name="cadastro"
                erro={erros.profissional_id}
              />
            </div>
          ) : campoCadastro ? (
            <Campo
              key={campoCadastro}
              name="cadastro"
              rotulo="Identificador do cadastro do responsável"
              ajuda="O cadastro do responsável na clínica precisa existir antes do convite; o acesso fica ligado a ele."
              autoComplete="off"
              spellCheck={false}
              required
              erro={erros[campoCadastro]}
              className="font-mono"
            />
          ) : null}
          <div className="grid content-end gap-3 desktop:col-span-2">
            {erroEnvio ? (
              <Aviso variante="atencao" role="alert">
                <p>{erroEnvio}</p>
              </Aviso>
            ) : null}
            {sucesso ? (
              <Aviso variante="ok" role="status">
                <p>{sucesso}</p>
              </Aviso>
            ) : null}
            <Botao type="submit" disabled={enviando} className="w-fit">
              {enviando ? "Enviando…" : "Enviar convite"}
            </Botao>
          </div>
        </form>
      </section>
    </Cartao>
  );
}

function ConvitesPendentes({
  convites,
  erro,
  aoRevogar,
}: {
  convites: readonly Convite[] | undefined;
  erro: string | undefined;
  aoRevogar: (id: string) => void;
}) {
  const { cliente } = useSessao();
  const [confirmando, setConfirmando] = useState<string | null>(null);
  const [erroAcao, setErroAcao] = useState<string>();
  // Momento da abertura da tela, para marcar convites vencidos.
  const [agora] = useState(() => Date.now());
  const [aviso, setAviso] = useState<string>();
  const pendentes = convites?.filter((c) => !c.aceito_em && !c.revogado_em) ?? [];

  async function revogar(convite: Convite) {
    setErroAcao(undefined);
    try {
      await cliente.post("/convites/{id}/revogar", { caminho: { id: convite.id } });
      aoRevogar(convite.id);
      setAviso(`Convite para ${convite.email} revogado.`);
    } catch (falha) {
      setErroAcao(mensagemDeErro(falha));
    } finally {
      setConfirmando(null);
    }
  }

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-convites">
        <TituloCartao id="titulo-convites">Convites pendentes</TituloCartao>
        <div className="grid gap-3">
          {erro ? (
            <Aviso variante="atencao" role="alert">
              <p>{erro}</p>
            </Aviso>
          ) : null}
          {erroAcao ? (
            <Aviso variante="atencao" role="alert">
              <p>{erroAcao}</p>
            </Aviso>
          ) : null}
          <p role="status" className="sr-only">
            {aviso}
          </p>
          {!convites && !erro ? <p className="text-texto-suave">Carregando convites…</p> : null}
          {convites && pendentes.length === 0 ? (
            <p className="text-texto-suave">Nenhum convite pendente.</p>
          ) : null}
          {pendentes.length > 0 ? (
            <Tabela rotulo="Convites pendentes">
              <thead>
                <tr>
                  <Th>E-mail</Th>
                  <Th>Perfil</Th>
                  <Th>Validade</Th>
                  <Th>
                    <span className="sr-only">Ações</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {pendentes.map((convite) => {
                  const expirado = new Date(convite.expira_em).getTime() < agora;
                  return (
                    <tr key={convite.id}>
                      <Td>{convite.email}</Td>
                      <Td>{NOME_PERFIL[convite.perfil]}</Td>
                      <Td>
                        {expirado ? (
                          <Selo variante="neutro">Expirado</Selo>
                        ) : (
                          `até ${FORMATO_DATA.format(new Date(convite.expira_em))}`
                        )}
                      </Td>
                      <Td className="text-right whitespace-nowrap">
                        {expirado ? null : confirmando === convite.id ? (
                          <span className="inline-flex flex-wrap justify-end gap-2">
                            <Botao tamanho="pequeno" onClick={() => revogar(convite)}>
                              Confirmar revogação
                            </Botao>
                            <Botao
                              tamanho="pequeno"
                              variante="secundario"
                              onClick={() => setConfirmando(null)}
                            >
                              Cancelar
                            </Botao>
                          </span>
                        ) : (
                          <Botao
                            tamanho="pequeno"
                            variante="secundario"
                            onClick={() => setConfirmando(convite.id)}
                          >
                            Revogar <span className="sr-only">convite para {convite.email}</span>
                          </Botao>
                        )}
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </Tabela>
          ) : null}
        </div>
      </section>
    </Cartao>
  );
}

function Funcionarios() {
  const { cliente, sessao } = useSessao();
  const idProprio = sessao.estado === "autenticado" ? sessao.usuario.id : null;
  const buscar = useCallback(
    (cursor: string | undefined, signal: AbortSignal) =>
      cliente.get("/funcionarios", { consulta: { limite: 25, cursor }, signal }),
    [cliente],
  );
  const lista = usePaginado<Vinculo>(buscar);
  const [confirmando, setConfirmando] = useState<string | null>(null);
  const [erroAcao, setErroAcao] = useState<string>();
  const [aviso, setAviso] = useState<string>();

  async function alterar(vinculo: Vinculo, status: "ativo" | "suspenso") {
    setErroAcao(undefined);
    try {
      const atualizado = await cliente.patch("/vinculos/{id}", {
        caminho: { id: vinculo.id },
        corpo: { status },
      });
      lista.atualizarItem(atualizado);
      setAviso(
        status === "suspenso"
          ? `Acesso de ${vinculo.nome} suspenso.`
          : `Acesso de ${vinculo.nome} reativado.`,
      );
    } catch (falha) {
      // Conflitos trazem o motivo em `detail` (último gestor ativo, por exemplo).
      setErroAcao(
        falha instanceof ErroApi && falha.status === 409 && falha.detalhe
          ? falha.detalhe
          : mensagemDeErro(falha),
      );
    } finally {
      setConfirmando(null);
    }
  }

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-funcionarios">
        <TituloCartao id="titulo-funcionarios">Pessoas da equipe</TituloCartao>
        <div className="grid gap-3">
          {lista.erro ? (
            <Aviso variante="atencao" role="alert">
              <p>{lista.erro}</p>
            </Aviso>
          ) : null}
          {erroAcao ? (
            <Aviso variante="atencao" role="alert">
              <p>{erroAcao}</p>
            </Aviso>
          ) : null}
          <p role="status" className="sr-only">
            {aviso}
          </p>
          {lista.itens.length > 0 ? (
            <Tabela rotulo="Pessoas da equipe">
              <thead>
                <tr>
                  <Th>Nome</Th>
                  <Th>Perfil</Th>
                  <Th>Verificação em 2 etapas</Th>
                  <Th>Situação</Th>
                  <Th>
                    <span className="sr-only">Ações</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {lista.itens.map((vinculo) => {
                  const situacao = SITUACAO_VINCULO[vinculo.status];
                  const proprio = vinculo.usuario_id === idProprio;
                  return (
                    <tr key={vinculo.id}>
                      <Td>
                        <span className="block font-semibold">
                          {vinculo.nome}
                          {proprio ? (
                            <span className="font-normal text-texto-suave"> (você)</span>
                          ) : null}
                        </span>
                        <span className="block text-pequeno text-texto-suave">{vinculo.email}</span>
                      </Td>
                      <Td>{NOME_PERFIL[vinculo.perfil]}</Td>
                      <Td>
                        {vinculo.dois_fatores_ativo ? (
                          <Selo variante="ok" icone="check">
                            Ativa
                          </Selo>
                        ) : (
                          <Selo variante="atencao">Pendente</Selo>
                        )}
                      </Td>
                      <Td>
                        <Selo variante={situacao.variante}>{situacao.rotulo}</Selo>
                      </Td>
                      <Td className="text-right whitespace-nowrap">
                        {proprio || vinculo.status === "encerrado" ? null : confirmando ===
                          vinculo.id ? (
                          <span className="inline-flex flex-wrap justify-end gap-2">
                            <Botao tamanho="pequeno" onClick={() => alterar(vinculo, "suspenso")}>
                              Confirmar suspensão
                            </Botao>
                            <Botao
                              tamanho="pequeno"
                              variante="secundario"
                              onClick={() => setConfirmando(null)}
                            >
                              Cancelar
                            </Botao>
                          </span>
                        ) : vinculo.status === "ativo" ? (
                          <Botao
                            tamanho="pequeno"
                            variante="secundario"
                            onClick={() => setConfirmando(vinculo.id)}
                          >
                            Suspender <span className="sr-only">acesso de {vinculo.nome}</span>
                          </Botao>
                        ) : (
                          <Botao
                            tamanho="pequeno"
                            variante="secundario"
                            onClick={() => alterar(vinculo, "ativo")}
                          >
                            Reativar <span className="sr-only">acesso de {vinculo.nome}</span>
                          </Botao>
                        )}
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </Tabela>
          ) : null}
          {lista.carregando ? (
            <p role="status" className="text-texto-suave">
              Carregando a equipe…
            </p>
          ) : null}
          {!lista.carregando && !lista.erro && lista.itens.length === 0 ? (
            <p className="text-texto-suave">Ninguém na equipe ainda.</p>
          ) : null}
          {lista.temMais && !lista.carregando ? (
            <Botao variante="secundario" className="w-fit" onClick={lista.carregarMais}>
              Carregar mais
            </Botao>
          ) : null}
        </div>
      </section>
    </Cartao>
  );
}
