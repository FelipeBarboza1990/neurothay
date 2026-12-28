"use client";

import { useState, type FormEvent } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { useFormulario } from "@/components/ui/formulario";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import { ErroApi, mensagemDeErro } from "@/lib/api/erros";
import { useSalas } from "@/lib/api/catalogos";
import type { Sala } from "@/lib/api/tipos";
import { useSessao } from "@/lib/autenticacao/sessao";
import { textoDe } from "@/lib/validacao";

function validarNomeSala(nome: string): string | undefined {
  if (!nome) return "Informe o nome da sala.";
  return nome.length > 100 ? "Use no máximo 100 caracteres." : undefined;
}

/** Configurações > Salas (gestor): criar, renomear e desativar salas de atendimento. */
export function TelaSalas() {
  const { cliente } = useSessao();
  const salas = useSalas();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<"nome">();
  const [aviso, setAviso] = useState<string>();
  const [editando, setEditando] = useState<string | null>(null);
  const [erroAcao, setErroAcao] = useState<string>();
  const lista = [...(salas.dados ?? [])].sort(
    (a, b) => Number(b.ativa) - Number(a.ativa) || a.nome.localeCompare(b.nome, "pt-BR"),
  );

  function trocar(sala: Sala) {
    salas.definir((atuais) => atuais?.map((s) => (s.id === sala.id ? sala : s)));
  }

  async function criar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const elemento = evento.currentTarget;
    const nome = textoDe(new FormData(elemento), "nome");
    setAviso(undefined);
    await executar({ nome: validarNomeSala(nome) }, async () => {
      const sala = await cliente.post("/salas", { corpo: { nome } });
      salas.definir((atuais) => [...(atuais ?? []), sala]);
      setAviso(`Sala criada: ${sala.nome}.`);
      elemento.reset();
    });
  }

  async function alternar(sala: Sala) {
    setErroAcao(undefined);
    try {
      const atualizada = await cliente.patch("/salas/{id}", {
        caminho: { id: sala.id },
        corpo: { ativa: !sala.ativa },
      });
      trocar(atualizada);
      setAviso(`${atualizada.ativa ? "Sala reativada" : "Sala desativada"}: ${sala.nome}.`);
    } catch (falha) {
      setErroAcao(
        falha instanceof ErroApi && falha.status === 409 && falha.detalhe
          ? falha.detalhe
          : mensagemDeErro(falha),
      );
    }
  }

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <div>
        <h1>Salas</h1>
        <p className="mt-1 text-texto-suave">
          Salas de atendimento usadas na agenda. Uma sala desativada deixa de aparecer para novos
          agendamentos; os antigos continuam com ela.
        </p>
      </div>

      <Cartao asChild>
        <section aria-labelledby="titulo-nova-sala">
          <TituloCartao id="titulo-nova-sala">Nova sala</TituloCartao>
          <form
            ref={formulario}
            noValidate
            onSubmit={criar}
            className="flex flex-wrap items-start gap-4"
          >
            <div className="min-w-[16rem] flex-1">
              <Campo name="nome" rotulo="Nome da sala" maxLength={100} erro={erros.nome} />
            </div>
            <Botao type="submit" disabled={enviando} className="desktop:mt-[1.95rem]">
              {enviando ? "Salvando…" : "Criar sala"}
            </Botao>
          </form>
          {erroEnvio ? (
            <Aviso variante="atencao" role="alert" className="mt-3">
              <p>{erroEnvio}</p>
            </Aviso>
          ) : null}
        </section>
      </Cartao>

      <Cartao asChild>
        <section aria-labelledby="titulo-salas" className="grid gap-3">
          <TituloCartao id="titulo-salas" className="mb-1">
            Salas da clínica
          </TituloCartao>
          {aviso ? (
            <Aviso variante="ok" role="status">
              <p>{aviso}</p>
            </Aviso>
          ) : null}
          {salas.erro || erroAcao ? (
            <Aviso variante="atencao" role="alert">
              <p>{erroAcao ?? salas.erro}</p>
            </Aviso>
          ) : null}
          {salas.carregando && !salas.dados ? (
            <p role="status" className="text-texto-suave">
              Carregando as salas…
            </p>
          ) : null}
          {salas.dados && lista.length === 0 ? (
            <EstadoVazio icone="sala">Nenhuma sala cadastrada ainda.</EstadoVazio>
          ) : null}
          {lista.length > 0 ? (
            <Tabela rotulo="Salas da clínica" className="min-w-[28rem]">
              <thead>
                <tr>
                  <Th>Nome</Th>
                  <Th>Situação</Th>
                  <Th>
                    <span className="sr-only">Ações</span>
                  </Th>
                </tr>
              </thead>
              <tbody>
                {lista.map((sala) => (
                  <tr key={sala.id}>
                    <Td>
                      {editando === sala.id ? (
                        <RenomearSala
                          sala={sala}
                          aoSalvar={(s) => {
                            trocar(s);
                            setEditando(null);
                            setAviso(`Sala renomeada para ${s.nome}.`);
                          }}
                          aoCancelar={() => setEditando(null)}
                        />
                      ) : (
                        <span className="font-semibold">{sala.nome}</span>
                      )}
                    </Td>
                    <Td>
                      {sala.ativa ? (
                        <Selo variante="ok">Ativa</Selo>
                      ) : (
                        <Selo variante="neutro">Inativa</Selo>
                      )}
                    </Td>
                    <Td className="text-right">
                      {editando === sala.id ? null : (
                        <span className="inline-flex flex-wrap justify-end gap-2">
                          <Botao
                            tamanho="pequeno"
                            variante="secundario"
                            onClick={() => setEditando(sala.id)}
                          >
                            Renomear <span className="sr-only">{sala.nome}</span>
                          </Botao>
                          <Botao
                            tamanho="pequeno"
                            variante="secundario"
                            onClick={() => alternar(sala)}
                          >
                            {sala.ativa ? "Desativar" : "Reativar"}{" "}
                            <span className="sr-only">{sala.nome}</span>
                          </Botao>
                        </span>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Tabela>
          ) : null}
        </section>
      </Cartao>
    </div>
  );
}

function RenomearSala({
  sala,
  aoSalvar,
  aoCancelar,
}: {
  sala: Sala;
  aoSalvar: (sala: Sala) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<"nome">();

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const nome = textoDe(new FormData(evento.currentTarget), "nome");
    await executar({ nome: validarNomeSala(nome) }, async () => {
      aoSalvar(await cliente.patch("/salas/{id}", { caminho: { id: sala.id }, corpo: { nome } }));
    });
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-2">
      <Campo
        name="nome"
        rotulo={`Novo nome de ${sala.nome}`}
        defaultValue={sala.nome}
        maxLength={100}
        erro={erros.nome}
      />
      {erroEnvio ? (
        <Aviso variante="atencao" role="alert">
          <p>{erroEnvio}</p>
        </Aviso>
      ) : null}
      <span className="flex gap-2">
        <Botao type="submit" tamanho="pequeno" disabled={enviando}>
          Salvar
        </Botao>
        <Botao tamanho="pequeno" variante="secundario" onClick={aoCancelar}>
          Cancelar
        </Botao>
      </span>
    </form>
  );
}
