"use client";

import { useState, type FormEvent } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { CaixaMarcacao } from "@/components/ui/caixa-marcacao";
import { Campo } from "@/components/ui/campo";
import { Cartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Icone } from "@/components/ui/icone";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { ErroApi } from "@/lib/api/erros";
import type { CriancaResponsavel, Esquemas, Parentesco, Responsavel } from "@/lib/api/tipos";
import type { Recurso } from "@/lib/api/use-recurso";
import type { PerfilSessao } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";
import { editaCadastro, nomeComParentesco, vinculoAtivo } from "@/lib/criancas";
import { formatarData, hojeIso, NOME_PARENTESCO } from "@/lib/formatos";
import {
  digitos,
  semVazios,
  textoDe,
  validarCpf,
  validarEmail,
  validarNome,
  validarTelefone,
  type Erros,
} from "@/lib/validacao";

type Acao =
  | { tipo: "adicionar" }
  | { tipo: "vinculo"; vinculo: CriancaResponsavel }
  | { tipo: "contato"; vinculo: CriancaResponsavel }
  | { tipo: "encerrar"; vinculo: CriancaResponsavel }
  | { tipo: "convidar"; vinculo: CriancaResponsavel };

/** Família: responsáveis, parentesco, representante legal, acesso ao portal e convite. */
export function AbaFamilia({
  id,
  perfil,
  responsaveis,
}: {
  id: string;
  perfil: PerfilSessao | null;
  responsaveis: Recurso<readonly CriancaResponsavel[]>;
}) {
  const { cliente } = useSessao();
  const [acao, setAcao] = useState<Acao | null>(null);
  const [aviso, setAviso] = useState<string>();
  const podeEditar = editaCadastro(perfil);
  const hoje = hojeIso();
  const todos = responsaveis.dados ?? [];
  const ativos = todos.filter((v) => vinculoAtivo(v, hoje));
  const encerrados = todos.filter((v) => !vinculoAtivo(v, hoje));
  const semLegal = responsaveis.dados !== undefined && !ativos.some((v) => v.representante_legal);

  function trocar(vinculo: CriancaResponsavel) {
    responsaveis.definir((atual) => {
      const lista = atual ?? [];
      return lista.some((v) => v.id === vinculo.id)
        ? lista.map((v) => (v.id === vinculo.id ? vinculo : v))
        : [...lista, vinculo];
    });
  }

  function concluir(mensagem: string) {
    setAcao(null);
    setAviso(mensagem);
  }

  return (
    <div className="grid gap-6">
      <p role="status" className="sr-only">
        {aviso}
      </p>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="m-0 text-[1.25rem]">Responsáveis</h2>
          <p className="mt-1 text-texto-suave">
            O representante legal assina o consentimento. O acesso ao portal é liberado por
            responsável.
          </p>
        </div>
        {podeEditar ? (
          <Botao onClick={() => setAcao({ tipo: "adicionar" })}>
            <Icone nome="mais" />
            Adicionar responsável
          </Botao>
        ) : null}
      </div>
      {responsaveis.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{responsaveis.erro}</p>
        </Aviso>
      ) : null}
      {responsaveis.carregando && !responsaveis.dados ? (
        <p role="status" className="text-texto-suave">
          Carregando responsáveis…
        </p>
      ) : null}
      {semLegal && ativos.length > 0 ? (
        <Aviso variante="atencao" titulo="Sem representante legal">
          <p>
            Marque quem é o representante legal da criança: só ele pode consentir com o atendimento
            e revogar o consentimento.
          </p>
        </Aviso>
      ) : null}
      {responsaveis.dados && ativos.length === 0 ? (
        <EstadoVazio icone="pessoas">Nenhum responsável cadastrado para esta criança.</EstadoVazio>
      ) : null}

      <ul className="m-0 grid list-none gap-4 p-0 desktop:grid-cols-2">
        {ativos.map((vinculo) => (
          <li key={vinculo.id}>
            <CartaoResponsavel
              vinculo={vinculo}
              podeEditar={podeEditar}
              aoAgir={(tipo) => setAcao({ tipo, vinculo })}
            />
          </li>
        ))}
      </ul>

      {encerrados.length > 0 ? (
        <section aria-labelledby="titulo-encerrados" className="grid gap-2">
          <h3 id="titulo-encerrados" className="text-corpo">
            Vínculos encerrados
          </h3>
          <ul className="m-0 grid list-none gap-1 p-0 text-texto-suave">
            {encerrados.map((v) => (
              <li key={v.id}>
                {nomeComParentesco(v)}, de {formatarData(v.inicio)} a {formatarData(v.fim)}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <Dialogo
        aberto={acao?.tipo === "adicionar"}
        titulo="Adicionar responsável"
        descricao="Cadastra a pessoa e já a vincula a esta criança."
        aoFechar={() => setAcao(null)}
        className="max-w-[48rem]"
      >
        {acao?.tipo === "adicionar" ? (
          <FormularioNovoResponsavel
            semLegal={semLegal}
            aoCancelar={() => setAcao(null)}
            aoCriar={async (dados) =>
              (await cliente.post("/responsaveis", { corpo: dados })) satisfies Responsavel
            }
            aoVincular={async (corpo) => {
              const vinculo = await cliente.post("/criancas/{id}/responsaveis", {
                caminho: { id },
                corpo,
              });
              trocar(vinculo);
              concluir(`Responsável adicionado: ${vinculo.responsavel.nome}.`);
            }}
          />
        ) : null}
      </Dialogo>

      <Dialogo
        aberto={acao?.tipo === "vinculo"}
        titulo="Editar vínculo"
        descricao={acao?.tipo === "vinculo" ? acao.vinculo.responsavel.nome : undefined}
        aoFechar={() => setAcao(null)}
      >
        {acao?.tipo === "vinculo" ? (
          <FormularioVinculo
            inicial={acao.vinculo}
            rotulo="Salvar vínculo"
            aoCancelar={() => setAcao(null)}
            aoEnviar={async (corpo) => {
              const vinculo = await cliente.patch("/crianca-responsaveis/{id}", {
                caminho: { id: acao.vinculo.id },
                corpo,
              });
              trocar(vinculo);
              concluir("Vínculo atualizado.");
            }}
          />
        ) : null}
      </Dialogo>

      <Dialogo
        aberto={acao?.tipo === "contato"}
        titulo="Editar contato"
        aoFechar={() => setAcao(null)}
        className="max-w-[48rem]"
      >
        {acao?.tipo === "contato" ? (
          <FormularioContato
            inicial={acao.vinculo.responsavel}
            rotulo="Salvar contato"
            aoCancelar={() => setAcao(null)}
            aoEnviar={async (corpo) => {
              const responsavel = await cliente.patch("/responsaveis/{id}", {
                caminho: { id: acao.vinculo.responsavel.id },
                corpo,
              });
              trocar({ ...acao.vinculo, responsavel });
              concluir("Contato atualizado.");
            }}
          />
        ) : null}
      </Dialogo>

      <DialogoConfirmacao
        aberto={acao?.tipo === "encerrar"}
        titulo="Encerrar vínculo"
        descricao={
          acao?.tipo === "encerrar"
            ? `${nomeComParentesco(acao.vinculo)} deixa de ser responsável por esta criança a partir de hoje. O acesso ao portal também termina.`
            : ""
        }
        rotuloConfirmar="Encerrar vínculo"
        aoFechar={() => setAcao(null)}
        aoConfirmar={async () => {
          if (acao?.tipo !== "encerrar") return;
          const vinculo = await cliente.patch("/crianca-responsaveis/{id}", {
            caminho: { id: acao.vinculo.id },
            corpo: { fim: hoje },
          });
          trocar(vinculo);
          concluir("Vínculo encerrado.");
        }}
      />

      <DialogoConfirmacao
        aberto={acao?.tipo === "convidar"}
        titulo="Convidar para o portal"
        descricao={
          acao?.tipo === "convidar"
            ? `Vamos enviar um convite para ${acao.vinculo.responsavel.email ?? ""}. O link vale por 72 horas e pode ser usado uma vez.`
            : ""
        }
        rotuloConfirmar="Enviar convite"
        aoFechar={() => setAcao(null)}
        aoConfirmar={async () => {
          if (acao?.tipo !== "convidar" || !acao.vinculo.responsavel.email) return;
          try {
            await cliente.post("/convites", {
              corpo: {
                email: acao.vinculo.responsavel.email,
                perfil: "responsavel",
                responsavel_id: acao.vinculo.responsavel.id,
              },
            });
          } catch (falha) {
            if (falha instanceof ErroApi && falha.status === 409) {
              throw new ErroApi({
                status: 409,
                codigo: "convite_existente",
                titulo: "Conflito",
                detalhe:
                  falha.detalhe ??
                  "Já existe um convite pendente ou um acesso ativo para este e-mail.",
              });
            }
            throw falha;
          }
          concluir(`Convite enviado para ${acao.vinculo.responsavel.email}.`);
        }}
      />
    </div>
  );
}

function CartaoResponsavel({
  vinculo,
  podeEditar,
  aoAgir,
}: {
  vinculo: CriancaResponsavel;
  podeEditar: boolean;
  aoAgir: (tipo: "vinculo" | "contato" | "encerrar" | "convidar") => void;
}) {
  const { responsavel } = vinculo;
  const podeConvidar = vinculo.pode_acessar_portal && !responsavel.tem_acesso_portal;
  return (
    <Cartao asChild className="h-full">
      <article aria-labelledby={`responsavel-${vinculo.id}`} className="grid content-start gap-3">
        <div>
          <h3 id={`responsavel-${vinculo.id}`} className="m-0 text-[1.0625rem]">
            {responsavel.nome}
          </h3>
          <p className="text-texto-suave">
            {vinculo.parentesco === "outro" && vinculo.parentesco_descricao
              ? vinculo.parentesco_descricao
              : NOME_PARENTESCO[vinculo.parentesco]}{" "}
            · desde {formatarData(vinculo.inicio)}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {vinculo.representante_legal ? (
            <Selo variante="acento" icone="escudo">
              Representante legal
            </Selo>
          ) : (
            <Selo variante="neutro">Não é representante legal</Selo>
          )}
          {responsavel.tem_acesso_portal ? (
            <Selo variante="ok" icone="check">
              Usa o portal
            </Selo>
          ) : vinculo.pode_acessar_portal ? (
            <Selo variante="info">Portal liberado, sem conta</Selo>
          ) : (
            <Selo variante="neutro">Sem acesso ao portal</Selo>
          )}
        </div>
        <dl className="m-0 grid grid-cols-[6rem_minmax(0,1fr)] gap-x-3 gap-y-1 text-[0.9375rem]">
          <dt className="font-semibold text-texto-suave">E-mail</dt>
          <dd className="m-0 break-words">{responsavel.email ?? "—"}</dd>
          <dt className="font-semibold text-texto-suave">Telefone</dt>
          <dd className="m-0">{responsavel.telefone ?? "—"}</dd>
          <dt className="font-semibold text-texto-suave">CPF</dt>
          <dd className="m-0">{responsavel.cpf_final ?? "—"}</dd>
        </dl>
        {podeEditar ? (
          <div className="flex flex-wrap gap-2">
            <Botao variante="secundario" tamanho="pequeno" onClick={() => aoAgir("vinculo")}>
              Editar vínculo <span className="sr-only">de {responsavel.nome}</span>
            </Botao>
            <Botao variante="secundario" tamanho="pequeno" onClick={() => aoAgir("contato")}>
              Editar contato <span className="sr-only">de {responsavel.nome}</span>
            </Botao>
            {podeConvidar ? (
              <Botao
                variante="secundario"
                tamanho="pequeno"
                onClick={() => aoAgir("convidar")}
                disabled={!responsavel.email}
                aria-describedby={responsavel.email ? undefined : `sem-email-${vinculo.id}`}
              >
                <Icone nome="enviar" />
                Convidar para o portal <span className="sr-only">{responsavel.nome}</span>
              </Botao>
            ) : null}
            <Botao variante="texto" tamanho="pequeno" onClick={() => aoAgir("encerrar")}>
              Encerrar vínculo <span className="sr-only">de {responsavel.nome}</span>
            </Botao>
          </div>
        ) : null}
        {podeEditar && podeConvidar && !responsavel.email ? (
          <p id={`sem-email-${vinculo.id}`} className="text-pequeno text-texto-suave">
            Cadastre um e-mail para enviar o convite do portal.
          </p>
        ) : null}
      </article>
    </Cartao>
  );
}

type DadosContato = Esquemas["ResponsavelEntrada"];
type CampoContato = "nome" | "email" | "telefone" | "cpf";

/** Valida e monta o corpo do contato; devolve os erros por campo. */
function lerContato(dados: FormData): { corpo: DadosContato; erros: Erros<CampoContato> } {
  const nome = textoDe(dados, "nome");
  const email = textoDe(dados, "email");
  const telefone = textoDe(dados, "telefone");
  const cpf = textoDe(dados, "cpf");
  const telefoneLimpo = telefone
    ? `${telefone.trim().startsWith("+") ? "+" : ""}${digitos(telefone)}`
    : "";
  return {
    corpo: semVazios({ nome, email, telefone: telefoneLimpo, cpf: digitos(cpf) }),
    erros: {
      nome: validarNome(nome),
      email: validarEmail(email),
      telefone: validarTelefone(telefone),
      cpf: validarCpf(cpf),
    },
  };
}

function CamposContato({ inicial, erros }: { inicial?: Responsavel; erros: Erros<CampoContato> }) {
  return (
    <>
      <Campo
        name="nome"
        rotulo="Nome do responsável"
        autoComplete="off"
        required
        defaultValue={inicial?.nome}
        erro={erros.nome}
      />
      <Campo
        name="email"
        rotulo="E-mail (opcional)"
        type="email"
        autoComplete="off"
        ajuda="Necessário para o convite do portal."
        defaultValue={inicial?.email ?? ""}
        erro={erros.email}
      />
      <Campo
        name="telefone"
        rotulo="Telefone (opcional)"
        type="tel"
        autoComplete="off"
        defaultValue={inicial?.telefone ?? ""}
        erro={erros.telefone}
      />
      <Campo
        name="cpf"
        rotulo="CPF (opcional)"
        inputMode="numeric"
        autoComplete="off"
        ajuda={
          inicial?.cpf_final
            ? `CPF atual termina em ${inicial.cpf_final.slice(-2)}. Deixe em branco para manter.`
            : "Só números. Fica guardado cifrado."
        }
        erro={erros.cpf}
      />
    </>
  );
}

type DadosVinculo = Omit<Esquemas["CriancaResponsavelEntrada"], "responsavel_id">;
type CampoVinculo = "parentesco" | "parentesco_descricao";

function lerVinculo(dados: FormData): { corpo: DadosVinculo; erros: Erros<CampoVinculo> } {
  const parentesco = textoDe(dados, "parentesco") as Parentesco | "";
  const descricao = textoDe(dados, "parentesco_descricao");
  const corpo: DadosVinculo = {
    parentesco: (parentesco || "outro") as Parentesco,
    representante_legal: dados.get("representante_legal") === "sim",
    pode_acessar_portal: dados.get("pode_acessar_portal") === "sim",
  };
  if (parentesco === "outro" && descricao) corpo.parentesco_descricao = descricao;
  return {
    corpo,
    erros: {
      parentesco: parentesco ? undefined : "Escolha o parentesco.",
      parentesco_descricao:
        parentesco === "outro" && !descricao ? "Descreva o parentesco." : undefined,
    },
  };
}

function CamposVinculo({
  inicial,
  erros,
  semLegal = false,
}: {
  inicial?: CriancaResponsavel;
  erros: Erros<CampoVinculo>;
  semLegal?: boolean;
}) {
  const [parentesco, setParentesco] = useState<string>(inicial?.parentesco ?? "");
  return (
    <>
      <Selecao
        name="parentesco"
        rotulo="Parentesco"
        value={parentesco}
        onChange={(e) => setParentesco(e.target.value)}
        erro={erros.parentesco}
      >
        <option value="">Selecione</option>
        {Object.entries(NOME_PARENTESCO).map(([valor, rotulo]) => (
          <option key={valor} value={valor}>
            {rotulo.charAt(0).toUpperCase() + rotulo.slice(1)}
          </option>
        ))}
      </Selecao>
      {parentesco === "outro" ? (
        <Campo
          name="parentesco_descricao"
          rotulo="Qual parentesco"
          defaultValue={inicial?.parentesco_descricao ?? ""}
          erro={erros.parentesco_descricao}
        />
      ) : null}
      <CaixaMarcacao
        name="representante_legal"
        value="sim"
        rotulo="Representante legal"
        ajuda="Quem responde legalmente pela criança: assina e revoga o consentimento."
        defaultChecked={inicial?.representante_legal ?? semLegal}
      />
      <CaixaMarcacao
        name="pode_acessar_portal"
        value="sim"
        rotulo="Pode acessar o portal"
        ajuda="Libera o convite para o portal dos responsáveis."
        defaultChecked={inicial?.pode_acessar_portal ?? false}
      />
    </>
  );
}

function FormularioNovoResponsavel({
  semLegal,
  aoCriar,
  aoVincular,
  aoCancelar,
}: {
  semLegal: boolean;
  aoCriar: (dados: DadosContato) => Promise<Responsavel>;
  aoVincular: (corpo: Esquemas["CriancaResponsavelEntrada"]) => Promise<void>;
  aoCancelar: () => void;
}) {
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    CampoContato | CampoVinculo
  >();
  // Se o vínculo falhar depois do cadastro, a nova tentativa só vincula (sem duplicar a pessoa).
  const [criado, setCriado] = useState<Responsavel>();

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const contato = lerContato(dados);
    const vinculo = lerVinculo(dados);
    void executar({ ...(criado ? {} : contato.erros), ...vinculo.erros }, async () => {
      let responsavel = criado;
      if (!responsavel) {
        responsavel = await aoCriar(contato.corpo);
        setCriado(responsavel);
      }
      await aoVincular({ responsavel_id: responsavel.id, ...vinculo.corpo });
    });
  }

  return (
    <form
      ref={formulario}
      noValidate
      onSubmit={enviar}
      className="grid items-start gap-5 desktop:grid-cols-2"
    >
      {criado ? (
        <Aviso variante="info" className="desktop:col-span-2">
          <p>{criado.nome} já foi cadastrado. Confira o vínculo e tente de novo.</p>
        </Aviso>
      ) : (
        <CamposContato erros={erros} />
      )}
      <fieldset className="grid gap-4 border-0 p-0 desktop:col-span-2">
        <legend className="mb-2 p-0 text-[1.0625rem] font-forte">Vínculo com a criança</legend>
        <CamposVinculo erros={erros} semLegal={semLegal} />
      </fieldset>
      <RodapeFormulario
        className="desktop:col-span-2"
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Adicionar responsável"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

function FormularioVinculo({
  inicial,
  rotulo,
  aoEnviar,
  aoCancelar,
}: {
  inicial: CriancaResponsavel;
  rotulo: string;
  aoEnviar: (corpo: DadosVinculo) => Promise<void>;
  aoCancelar: () => void;
}) {
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<CampoVinculo>();
  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const { corpo, erros } = lerVinculo(new FormData(evento.currentTarget));
    void executar(erros, () => aoEnviar(corpo));
  }
  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <CamposVinculo inicial={inicial} erros={erros} />
      <RodapeFormulario
        className="desktop:col-span-2"
        erro={erroEnvio}
        enviando={enviando}
        rotulo={rotulo}
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

function FormularioContato({
  inicial,
  rotulo,
  aoEnviar,
  aoCancelar,
}: {
  inicial: Responsavel;
  rotulo: string;
  aoEnviar: (corpo: DadosContato) => Promise<void>;
  aoCancelar: () => void;
}) {
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<CampoContato>();
  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const { corpo, erros } = lerContato(new FormData(evento.currentTarget));
    void executar(erros, () => aoEnviar(corpo));
  }
  return (
    <form
      ref={formulario}
      noValidate
      onSubmit={enviar}
      className="grid items-start gap-5 desktop:grid-cols-2"
    >
      <CamposContato inicial={inicial} erros={erros} />
      <RodapeFormulario
        className="desktop:col-span-2"
        erro={erroEnvio}
        enviando={enviando}
        rotulo={rotulo}
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
