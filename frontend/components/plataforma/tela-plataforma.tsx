"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import { ErroApi, errosPorCampo, mensagemDeErro } from "@/lib/api/erros";
import type { Clinica } from "@/lib/api/tipos";
import { usePaginado } from "@/lib/api/use-paginado";
import { useSessao } from "@/lib/autenticacao/sessao";

type StatusClinica = Clinica["status"];

const SITUACAO: Record<StatusClinica, { rotulo: string; variante: "ok" | "atencao" | "neutro" }> = {
  ativa: { rotulo: "Ativa", variante: "ok" },
  suspensa: { rotulo: "Suspensa", variante: "atencao" },
  encerrada: { rotulo: "Encerrada", variante: "neutro" },
};

const ACAO_STATUS: Record<StatusClinica, string> = {
  ativa: "Reativar",
  suspensa: "Suspender",
  encerrada: "Encerrar",
};

const FORMATO_DATA = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeZone: "America/Sao_Paulo",
});

/** Tela do operador: clínicas clientes (criar com o convite do 1º gestor e mudar a situação). */
export function TelaPlataforma() {
  const { cliente } = useSessao();
  const buscar = useCallback(
    (cursor: string | undefined, signal: AbortSignal) =>
      cliente.get("/plataforma/clinicas", { consulta: { limite: 25, cursor }, signal }),
    [cliente],
  );
  const lista = usePaginado<Clinica>(buscar);
  const [selecionada, setSelecionada] = useState<Clinica | null>(null);

  return (
    <div className="grid gap-6">
      <div>
        <h1>Clínicas</h1>
        <p className="mt-1 text-texto-suave">
          Cada clínica é um ambiente isolado. A plataforma não tem acesso a dados de crianças.
        </p>
      </div>
      <FormularioNovaClinica aoCriar={lista.recarregar} />
      <Cartao asChild>
        <section aria-labelledby="titulo-clinicas">
          <TituloCartao id="titulo-clinicas">Clínicas clientes</TituloCartao>
          <div className="grid gap-3">
            {lista.erro ? (
              <Aviso variante="atencao" role="alert">
                <p>{lista.erro}</p>
              </Aviso>
            ) : null}
            {lista.itens.length > 0 ? (
              <Tabela rotulo="Clínicas clientes">
                <thead>
                  <tr>
                    <Th>Nome</Th>
                    <Th>Situação</Th>
                    <Th>Criada em</Th>
                    <Th>
                      <span className="sr-only">Ações</span>
                    </Th>
                  </tr>
                </thead>
                <tbody>
                  {lista.itens.map((clinica) => (
                    <tr key={clinica.id}>
                      <Td>
                        <span className="block font-semibold">{clinica.nome}</span>
                        {clinica.cnpj ? (
                          <span className="block text-pequeno text-texto-suave">
                            CNPJ {clinica.cnpj}
                          </span>
                        ) : null}
                      </Td>
                      <Td>
                        <Selo variante={SITUACAO[clinica.status].variante}>
                          {SITUACAO[clinica.status].rotulo}
                        </Selo>
                      </Td>
                      <Td>{FORMATO_DATA.format(new Date(clinica.criado_em))}</Td>
                      <Td className="text-right whitespace-nowrap">
                        {clinica.status === "encerrada" ? null : (
                          <Botao
                            tamanho="pequeno"
                            variante="secundario"
                            onClick={() => setSelecionada(clinica)}
                          >
                            Alterar situação <span className="sr-only">de {clinica.nome}</span>
                          </Botao>
                        )}
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Tabela>
            ) : null}
            {lista.carregando ? (
              <p role="status" className="text-texto-suave">
                Carregando clínicas…
              </p>
            ) : null}
            {!lista.carregando && !lista.erro && lista.itens.length === 0 ? (
              <p className="text-texto-suave">Nenhuma clínica cadastrada.</p>
            ) : null}
            {lista.temMais && !lista.carregando ? (
              <Botao variante="secundario" className="w-fit" onClick={lista.carregarMais}>
                Carregar mais
              </Botao>
            ) : null}
          </div>
        </section>
      </Cartao>
      {selecionada ? (
        <AlterarSituacao
          key={selecionada.id}
          clinica={selecionada}
          aoFechar={() => setSelecionada(null)}
          aoAlterar={(clinica) => {
            lista.atualizarItem(clinica);
            setSelecionada(null);
          }}
        />
      ) : null}
    </div>
  );
}

type ErrosClinica = Partial<Record<"nome" | "cnpj" | "razao_social" | "email_gestor", string>>;

function FormularioNovaClinica({ aoCriar }: { aoCriar: () => void }) {
  const { cliente } = useSessao();
  const [erros, setErros] = useState<ErrosClinica>({});
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [sucesso, setSucesso] = useState<string>();
  const [enviando, setEnviando] = useState(false);

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const formulario = evento.currentTarget;
    const dados = new FormData(formulario);
    const nome = String(dados.get("nome") ?? "").trim();
    const razaoSocial = String(dados.get("razao_social") ?? "").trim();
    const cnpj = String(dados.get("cnpj") ?? "").replace(/\D/g, "");
    const emailGestor = String(dados.get("email_gestor") ?? "").trim();
    const novosErros: ErrosClinica = {};
    if (nome.length < 2) novosErros.nome = "Informe o nome da clínica.";
    if (cnpj && cnpj.length !== 14) novosErros.cnpj = "O CNPJ tem 14 dígitos.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailGestor)) {
      novosErros.email_gestor = emailGestor
        ? "Informe um e-mail válido, como nome@exemplo.com."
        : "Informe o e-mail de quem vai gerir a clínica.";
    }
    setErros(novosErros);
    setErroEnvio(undefined);
    setSucesso(undefined);
    if (Object.keys(novosErros).length > 0) return;

    setEnviando(true);
    try {
      const clinica = await cliente.post("/plataforma/clinicas", {
        corpo: {
          nome,
          email_gestor: emailGestor,
          ...(razaoSocial ? { razao_social: razaoSocial } : {}),
          ...(cnpj ? { cnpj } : {}),
        },
      });
      setSucesso(
        `${clinica.nome} foi criada. O convite do primeiro gestor foi enviado para ${emailGestor}.`,
      );
      formulario.reset();
      aoCriar();
    } catch (erro) {
      const porCampo = errosPorCampo(erro);
      if (Object.keys(porCampo).length > 0) setErros(porCampo);
      else if (erro instanceof ErroApi && erro.status === 409) {
        setErroEnvio(erro.detalhe ?? "Já existe uma clínica com estes dados.");
      } else setErroEnvio(mensagemDeErro(erro));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-nova-clinica">
        <TituloCartao id="titulo-nova-clinica">Nova clínica</TituloCartao>
        <form noValidate onSubmit={enviar} className="grid items-start gap-5 desktop:grid-cols-2">
          <Campo name="nome" rotulo="Nome da clínica" required maxLength={200} erro={erros.nome} />
          <Campo
            name="email_gestor"
            rotulo="E-mail do primeiro gestor"
            type="email"
            autoComplete="off"
            required
            ajuda="Recebe o convite para criar a senha e configurar a clínica."
            erro={erros.email_gestor}
          />
          <Campo name="razao_social" rotulo="Razão social (opcional)" erro={erros.razao_social} />
          <Campo
            name="cnpj"
            rotulo="CNPJ (opcional)"
            inputMode="numeric"
            ajuda="Só os 14 números."
            erro={erros.cnpj}
          />
          <div className="grid gap-3 desktop:col-span-2">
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
              {enviando ? "Criando…" : "Criar clínica e convidar gestor"}
            </Botao>
          </div>
        </form>
      </section>
    </Cartao>
  );
}

function AlterarSituacao({
  clinica,
  aoFechar,
  aoAlterar,
}: {
  clinica: Clinica;
  aoFechar: () => void;
  aoAlterar: (clinica: Clinica) => void;
}) {
  const { cliente } = useSessao();
  const titulo = useRef<HTMLHeadingElement>(null);
  const opcoes = (["suspensa", "ativa", "encerrada"] as const).filter((s) => s !== clinica.status);
  const [erroMotivo, setErroMotivo] = useState<string>();
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    titulo.current?.focus();
  }, []);

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const status = String(dados.get("status")) as StatusClinica;
    const motivo = String(dados.get("motivo") ?? "").trim();
    setErroEnvio(undefined);
    if (motivo.length < 5) {
      setErroMotivo("Descreva o motivo (pelo menos 5 caracteres). Ele fica na auditoria.");
      return;
    }
    setErroMotivo(undefined);
    setEnviando(true);
    try {
      aoAlterar(
        await cliente.patch("/plataforma/clinicas/{id}", {
          caminho: { id: clinica.id },
          corpo: { status, motivo },
        }),
      );
    } catch (erro) {
      setErroEnvio(mensagemDeErro(erro));
      setEnviando(false);
    }
  }

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-situacao">
        <h2 id="titulo-situacao" ref={titulo} tabIndex={-1} className="mb-4 text-[1.125rem]">
          Alterar situação de {clinica.nome}
        </h2>
        <form noValidate onSubmit={enviar} className="grid items-start gap-5 desktop:grid-cols-2">
          <Selecao name="status" rotulo="Nova situação" defaultValue={opcoes[0]}>
            {opcoes.map((status) => (
              <option key={status} value={status}>
                {ACAO_STATUS[status]}
              </option>
            ))}
          </Selecao>
          <Campo
            name="motivo"
            rotulo="Motivo"
            required
            minLength={5}
            ajuda="Suspender bloqueia o acesso de toda a equipe e das famílias da clínica."
            erro={erroMotivo}
          />
          <div className="grid gap-3 desktop:col-span-2">
            {erroEnvio ? (
              <Aviso variante="atencao" role="alert">
                <p>{erroEnvio}</p>
              </Aviso>
            ) : null}
            <div className="flex flex-wrap gap-3">
              <Botao type="submit" disabled={enviando}>
                {enviando ? "Salvando…" : "Salvar"}
              </Botao>
              <Botao variante="secundario" onClick={aoFechar}>
                Cancelar
              </Botao>
            </div>
          </div>
        </form>
      </section>
    </Cartao>
  );
}
