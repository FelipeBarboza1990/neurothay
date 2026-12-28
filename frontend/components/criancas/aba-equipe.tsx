"use client";

import { useCallback, useState, type FormEvent } from "react";

import { SelecaoProfissional, UUID } from "@/components/equipe/selecao-profissional";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Icone } from "@/components/ui/icone";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import type { MembroEquipe } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import type { PerfilSessao } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";
import { formatarData, hojeIso, NOME_PROFISSAO } from "@/lib/formatos";
import { textoDe } from "@/lib/validacao";

/** Equipe da criança: todos da clínica veem; só o gestor inclui e encerra (docs/07_api.md, 7.11). */
export function AbaEquipe({ id, perfil }: { id: string; perfil: PerfilSessao | null }) {
  const { cliente } = useSessao();
  const gestor = perfil === "gestor";
  const equipe = useRecurso<readonly MembroEquipe[]>(
    useCallback(
      (signal: AbortSignal) =>
        cliente
          .get("/criancas/{id}/equipe", {
            caminho: { id },
            consulta: { incluir_encerrados: true },
            signal,
          })
          .then(({ dados }) => dados),
      [cliente, id],
    ),
  );
  const [incluindo, setIncluindo] = useState(false);
  const [encerrando, setEncerrando] = useState<MembroEquipe | null>(null);
  const [fim, setFim] = useState(hojeIso());
  const [aviso, setAviso] = useState<string>();
  const hoje = hojeIso();
  const membros = equipe.dados ?? [];
  const ativos = membros.filter((m) => !m.fim || m.fim > hoje);
  const encerrados = membros.filter((m) => m.fim && m.fim <= hoje);

  function trocar(membro: MembroEquipe) {
    equipe.definir((atual) => {
      const lista = atual ?? [];
      return lista.some((m) => m.id === membro.id)
        ? lista.map((m) => (m.id === membro.id ? membro : m))
        : [...lista, membro];
    });
  }

  return (
    <div className="grid gap-6">
      <p role="status" className="sr-only">
        {aviso}
      </p>
      <Cartao asChild>
        <section aria-labelledby="titulo-equipe-crianca">
          <header className="mb-4 flex flex-wrap items-start justify-between gap-4">
            <div>
              <TituloCartao id="titulo-equipe-crianca" className="mb-1">
                Equipe de atendimento
              </TituloCartao>
              <p className="text-[0.9375rem] text-texto-suave">
                Só os profissionais da equipe veem o perfil clínico desta criança.
              </p>
            </div>
            {gestor ? (
              <Botao onClick={() => setIncluindo(true)}>
                <Icone nome="mais" />
                Incluir profissional
              </Botao>
            ) : null}
          </header>
          <div className="grid gap-3">
            {equipe.erro ? (
              <Aviso variante="atencao" role="alert">
                <p>{equipe.erro}</p>
              </Aviso>
            ) : null}
            {equipe.carregando && !equipe.dados ? (
              <p role="status" className="text-texto-suave">
                Carregando a equipe…
              </p>
            ) : null}
            {equipe.dados && ativos.length === 0 ? (
              <EstadoVazio icone="cracha">
                Nenhum profissional na equipe desta criança ainda.
              </EstadoVazio>
            ) : null}
            {ativos.length > 0 ? (
              <TabelaEquipe
                rotulo="Profissionais da equipe"
                membros={ativos}
                aoEncerrar={
                  gestor
                    ? (membro) => {
                        setFim(hoje);
                        setEncerrando(membro);
                      }
                    : undefined
                }
              />
            ) : null}
            {encerrados.length > 0 ? (
              <>
                <h3 className="mt-2 text-corpo">Participações encerradas</h3>
                <TabelaEquipe rotulo="Participações encerradas" membros={encerrados} />
              </>
            ) : null}
          </div>
        </section>
      </Cartao>

      <Dialogo
        aberto={incluindo}
        titulo="Incluir profissional na equipe"
        descricao="A inclusão libera para o profissional o acesso ao perfil clínico desta criança."
        aoFechar={() => setIncluindo(false)}
      >
        {incluindo ? (
          <FormularioInclusao
            jaNaEquipe={new Set(ativos.map((m) => m.profissional.id))}
            aoCancelar={() => setIncluindo(false)}
            aoEnviar={async (corpo) => {
              const membro = await cliente.post("/criancas/{id}/equipe", {
                caminho: { id },
                corpo,
              });
              trocar(membro);
              setIncluindo(false);
              setAviso(`${membro.profissional.nome} incluído na equipe.`);
            }}
          />
        ) : null}
      </Dialogo>

      <DialogoConfirmacao
        aberto={encerrando !== null}
        titulo="Encerrar participação"
        descricao={`O acesso clínico de ${encerrando?.profissional.nome ?? ""} a esta criança termina na data informada.`}
        rotuloConfirmar="Encerrar participação"
        aoFechar={() => setEncerrando(null)}
        aoConfirmar={async () => {
          if (!encerrando) return;
          const membro = await cliente.post("/equipe/{id}/encerrar", {
            caminho: { id: encerrando.id },
            corpo: { fim },
          });
          trocar(membro);
          setEncerrando(null);
          setAviso(`Participação de ${membro.profissional.nome} encerrada.`);
        }}
      >
        <Campo
          rotulo="Último dia na equipe"
          type="date"
          min={encerrando?.inicio}
          value={fim}
          onChange={(e) => setFim(e.target.value)}
        />
      </DialogoConfirmacao>
    </div>
  );
}

function TabelaEquipe({
  rotulo,
  membros,
  aoEncerrar,
}: {
  rotulo: string;
  membros: readonly MembroEquipe[];
  aoEncerrar?: (membro: MembroEquipe) => void;
}) {
  return (
    <Tabela rotulo={rotulo}>
      <thead>
        <tr>
          <Th>Profissional</Th>
          <Th>Função</Th>
          <Th>Período</Th>
          {aoEncerrar ? (
            <Th>
              <span className="sr-only">Ações</span>
            </Th>
          ) : null}
        </tr>
      </thead>
      <tbody>
        {membros.map((m) => (
          <tr key={m.id}>
            <Td>
              <span className="block font-semibold">{m.profissional.nome}</span>
              <span className="text-pequeno text-texto-suave">
                {m.profissional.profissao_descricao ||
                  NOME_PROFISSAO[m.profissional.profissao] ||
                  m.profissional.profissao}
              </span>
            </Td>
            <Td>{m.funcao || "—"}</Td>
            <Td>
              {m.fim ? (
                <Selo variante="neutro">
                  {formatarData(m.inicio)} a {formatarData(m.fim)}
                </Selo>
              ) : (
                `desde ${formatarData(m.inicio)}`
              )}
            </Td>
            {aoEncerrar ? (
              <Td className="text-right">
                <Botao variante="secundario" tamanho="pequeno" onClick={() => aoEncerrar(m)}>
                  Encerrar <span className="sr-only">participação de {m.profissional.nome}</span>
                </Botao>
              </Td>
            ) : null}
          </tr>
        ))}
      </tbody>
    </Tabela>
  );
}

function FormularioInclusao({
  jaNaEquipe,
  aoEnviar,
  aoCancelar,
}: {
  jaNaEquipe: ReadonlySet<string>;
  aoEnviar: (corpo: { profissional_id: string; funcao?: string; inicio?: string }) => Promise<void>;
  aoCancelar: () => void;
}) {
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "profissional_id" | "funcao" | "inicio"
  >();

  function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const profissional = textoDe(dados, "profissional_id");
    const funcao = textoDe(dados, "funcao");
    const inicio = textoDe(dados, "inicio");
    void executar(
      {
        profissional_id: !profissional
          ? "Escolha o profissional."
          : UUID.test(profissional)
            ? undefined
            : "O identificador tem o formato 0f8fad5b-d9cb-469f-a165-70867728950e.",
      },
      () =>
        aoEnviar({
          profissional_id: profissional,
          ...(funcao ? { funcao } : {}),
          ...(inicio ? { inicio } : {}),
        }),
    );
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <SelecaoProfissional
        name="profissional_id"
        excluir={jaNaEquipe}
        erro={erros.profissional_id}
      />
      <Campo
        name="funcao"
        rotulo="Função (opcional)"
        placeholder="Fonoaudióloga de referência"
        erro={erros.funcao}
      />
      <Campo
        name="inicio"
        rotulo="Início"
        type="date"
        defaultValue={hojeIso()}
        erro={erros.inicio}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Incluir na equipe"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
