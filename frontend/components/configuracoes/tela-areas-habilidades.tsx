"use client";

import { useState, type FormEvent } from "react";

import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import { useAreas, useHabilidades } from "@/lib/api/catalogos";
import { ErroApi, mensagemDeErro } from "@/lib/api/erros";
import type { Area, Habilidade } from "@/lib/api/tipos";
import type { Recurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { textoDe } from "@/lib/validacao";

function validarNomeArea(nome: string): string | undefined {
  if (!nome) return "Informe o nome da área.";
  if (nome.length < 2) return "Use pelo menos 2 caracteres.";
  return nome.length > 100 ? "Use no máximo 100 caracteres." : undefined;
}

function validarNomeHabilidade(nome: string): string | undefined {
  if (!nome) return "Informe o nome da habilidade.";
  if (nome.length < 2) return "Use pelo menos 2 caracteres.";
  return nome.length > 200 ? "Use no máximo 200 caracteres." : undefined;
}

const porNome = <T extends { nome: string; ativa: boolean }>(a: T, b: T) =>
  Number(b.ativa) - Number(a.ativa) || a.nome.localeCompare(b.nome, "pt-BR");

function mensagemAcao(falha: unknown): string {
  return falha instanceof ErroApi && falha.status === 409 && falha.detalhe
    ? falha.detalhe
    : mensagemDeErro(falha);
}

/**
 * Configurações > Áreas e habilidades (gestor e profissional): catálogo usado nos objetivos do
 * plano terapêutico e no painel de evolução por habilidade.
 */
export function TelaAreasHabilidades() {
  const areas = useAreas();
  const habilidades = useHabilidades();
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <div>
        <h1>Áreas e habilidades</h1>
        <p className="mt-1 text-texto-suave">
          Áreas de desenvolvimento e habilidades usadas nos objetivos dos planos terapêuticos. Um
          item desativado deixa de aparecer em objetivos novos; os já registrados continuam com ele.
        </p>
      </div>
      <SecaoAreas areas={areas} />
      <SecaoHabilidades areas={areas.dados ?? []} habilidades={habilidades} />
    </div>
  );
}

function SecaoAreas({ areas }: { areas: Recurso<readonly Area[]> }) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<"nome">();
  const [aviso, setAviso] = useState<string>();
  const [erroAcao, setErroAcao] = useState<string>();
  const [editando, setEditando] = useState<Area | null>(null);
  const lista = [...(areas.dados ?? [])].sort(porNome);

  function trocar(area: Area) {
    areas.definir((atuais) => atuais?.map((a) => (a.id === area.id ? area : a)));
  }

  async function criar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const elemento = evento.currentTarget;
    const nome = textoDe(new FormData(elemento), "nome");
    setAviso(undefined);
    await executar({ nome: validarNomeArea(nome) }, async () => {
      const area = await cliente.post("/areas", { corpo: { nome } });
      areas.definir((atuais) => [...(atuais ?? []), area]);
      setAviso(`Área criada: ${area.nome}.`);
      elemento.reset();
    });
  }

  async function alternar(area: Area) {
    setErroAcao(undefined);
    try {
      const atualizada = await cliente.patch("/areas/{id}", {
        caminho: { id: area.id },
        corpo: { ativa: !area.ativa },
      });
      trocar(atualizada);
      setAviso(`${atualizada.ativa ? "Área reativada" : "Área desativada"}: ${area.nome}.`);
    } catch (falha) {
      setErroAcao(mensagemAcao(falha));
    }
  }

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-areas" className="grid gap-4">
        <TituloCartao id="titulo-areas" className="mb-0">
          Áreas de desenvolvimento
        </TituloCartao>
        <form
          ref={formulario}
          noValidate
          onSubmit={criar}
          className="flex flex-wrap items-start gap-4"
        >
          <div className="min-w-[16rem] flex-1">
            <Campo
              name="nome"
              rotulo="Nova área"
              placeholder="Ex.: Comunicação"
              maxLength={100}
              erro={erros.nome}
            />
          </div>
          <Botao type="submit" disabled={enviando} className="desktop:mt-[1.95rem]">
            {enviando ? "Salvando…" : "Criar área"}
          </Botao>
        </form>
        {erroEnvio || areas.erro || erroAcao ? (
          <Aviso variante="atencao" role="alert">
            <p>{erroAcao ?? erroEnvio ?? areas.erro}</p>
          </Aviso>
        ) : null}
        {aviso ? (
          <Aviso variante="ok" role="status">
            <p>{aviso}</p>
          </Aviso>
        ) : null}
        {areas.carregando && !areas.dados ? (
          <p role="status" className="text-texto-suave">
            Carregando as áreas…
          </p>
        ) : null}
        {areas.dados && lista.length === 0 ? (
          <EstadoVazio icone="alvo">Nenhuma área cadastrada ainda.</EstadoVazio>
        ) : null}
        {lista.length > 0 ? (
          <Tabela rotulo="Áreas de desenvolvimento" className="min-w-[28rem]">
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
              {lista.map((area) => (
                <tr key={area.id}>
                  <Td className="font-semibold">{area.nome}</Td>
                  <Td>
                    {area.ativa ? (
                      <Selo variante="ok">Ativa</Selo>
                    ) : (
                      <Selo variante="neutro">Inativa</Selo>
                    )}
                  </Td>
                  <Td className="text-right">
                    <span className="inline-flex flex-wrap justify-end gap-2">
                      <Botao
                        tamanho="pequeno"
                        variante="secundario"
                        onClick={() => setEditando(area)}
                      >
                        Renomear <span className="sr-only">{area.nome}</span>
                      </Botao>
                      <Botao tamanho="pequeno" variante="secundario" onClick={() => alternar(area)}>
                        {area.ativa ? "Desativar" : "Reativar"}{" "}
                        <span className="sr-only">{area.nome}</span>
                      </Botao>
                    </span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        ) : null}
        <Dialogo
          aberto={editando !== null}
          titulo="Renomear área"
          aoFechar={() => setEditando(null)}
        >
          {editando ? (
            <RenomearArea
              area={editando}
              aoSalvar={(a) => {
                trocar(a);
                setEditando(null);
                setAviso(`Área renomeada para ${a.nome}.`);
              }}
              aoCancelar={() => setEditando(null)}
            />
          ) : null}
        </Dialogo>
      </section>
    </Cartao>
  );
}

function RenomearArea({
  area,
  aoSalvar,
  aoCancelar,
}: {
  area: Area;
  aoSalvar: (area: Area) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<"nome">();
  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const nome = textoDe(new FormData(evento.currentTarget), "nome");
    await executar({ nome: validarNomeArea(nome) }, async () => {
      aoSalvar(await cliente.patch("/areas/{id}", { caminho: { id: area.id }, corpo: { nome } }));
    });
  }
  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <Campo
        name="nome"
        rotulo="Nome da área"
        defaultValue={area.nome}
        maxLength={100}
        erro={erros.nome}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Salvar"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

function SecaoHabilidades({
  areas,
  habilidades,
}: {
  areas: readonly Area[];
  habilidades: Recurso<readonly Habilidade[]>;
}) {
  const { cliente } = useSessao();
  const [filtro, setFiltro] = useState("");
  const [aviso, setAviso] = useState<string>();
  const [erroAcao, setErroAcao] = useState<string>();
  const [editando, setEditando] = useState<Habilidade | "nova" | null>(null);
  const nomeArea = new Map(areas.map((a) => [a.id, a.nome]));
  const lista = [...(habilidades.dados ?? [])]
    .filter((h) => !filtro || h.area_id === filtro)
    .sort(porNome);

  async function alternar(habilidade: Habilidade) {
    setErroAcao(undefined);
    try {
      const atualizada = await cliente.patch("/habilidades/{id}", {
        caminho: { id: habilidade.id },
        corpo: { ativa: !habilidade.ativa },
      });
      habilidades.definir((atuais) =>
        atuais?.map((h) => (h.id === atualizada.id ? atualizada : h)),
      );
      setAviso(
        `${atualizada.ativa ? "Habilidade reativada" : "Habilidade desativada"}: ${habilidade.nome}.`,
      );
    } catch (falha) {
      setErroAcao(mensagemAcao(falha));
    }
  }

  return (
    <Cartao asChild>
      <section aria-labelledby="titulo-habilidades" className="grid gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <TituloCartao id="titulo-habilidades" className="mb-0">
            Habilidades
          </TituloCartao>
          <Botao onClick={() => setEditando("nova")} disabled={areas.length === 0}>
            Nova habilidade
          </Botao>
        </div>
        <div className="max-w-[20rem]">
          <Selecao
            rotulo="Filtrar por área"
            value={filtro}
            onChange={(e) => setFiltro(e.target.value)}
          >
            <option value="">Todas as áreas</option>
            {areas.map((a) => (
              <option key={a.id} value={a.id}>
                {a.nome}
              </option>
            ))}
          </Selecao>
        </div>
        {habilidades.erro || erroAcao ? (
          <Aviso variante="atencao" role="alert">
            <p>{erroAcao ?? habilidades.erro}</p>
          </Aviso>
        ) : null}
        {aviso ? (
          <Aviso variante="ok" role="status">
            <p>{aviso}</p>
          </Aviso>
        ) : null}
        {habilidades.carregando && !habilidades.dados ? (
          <p role="status" className="text-texto-suave">
            Carregando as habilidades…
          </p>
        ) : null}
        {habilidades.dados && lista.length === 0 ? (
          <EstadoVazio icone="alvo">
            {areas.length === 0
              ? "Crie uma área antes de cadastrar habilidades."
              : "Nenhuma habilidade cadastrada nesta seleção."}
          </EstadoVazio>
        ) : null}
        {lista.length > 0 ? (
          <Tabela rotulo="Habilidades" className="min-w-[34rem]">
            <thead>
              <tr>
                <Th>Habilidade</Th>
                <Th>Área</Th>
                <Th>Situação</Th>
                <Th>
                  <span className="sr-only">Ações</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {lista.map((h) => (
                <tr key={h.id}>
                  <Td>
                    <span className="block font-semibold">{h.nome}</span>
                    {h.descricao ? (
                      <span className="text-pequeno text-texto-suave">{h.descricao}</span>
                    ) : null}
                  </Td>
                  <Td>{nomeArea.get(h.area_id) ?? "—"}</Td>
                  <Td>
                    {h.ativa ? (
                      <Selo variante="ok">Ativa</Selo>
                    ) : (
                      <Selo variante="neutro">Inativa</Selo>
                    )}
                  </Td>
                  <Td className="text-right">
                    <span className="inline-flex flex-wrap justify-end gap-2">
                      <Botao tamanho="pequeno" variante="secundario" onClick={() => setEditando(h)}>
                        Editar <span className="sr-only">{h.nome}</span>
                      </Botao>
                      <Botao tamanho="pequeno" variante="secundario" onClick={() => alternar(h)}>
                        {h.ativa ? "Desativar" : "Reativar"}{" "}
                        <span className="sr-only">{h.nome}</span>
                      </Botao>
                    </span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Tabela>
        ) : null}
        <Dialogo
          aberto={editando !== null}
          titulo={editando === "nova" ? "Nova habilidade" : "Editar habilidade"}
          aoFechar={() => setEditando(null)}
        >
          {editando ? (
            <FormularioHabilidade
              habilidade={editando === "nova" ? null : editando}
              areas={areas}
              areaInicial={filtro}
              aoSalvar={(h, nova) => {
                habilidades.definir((atuais) =>
                  nova ? [...(atuais ?? []), h] : atuais?.map((x) => (x.id === h.id ? h : x)),
                );
                setEditando(null);
                setAviso(nova ? `Habilidade criada: ${h.nome}.` : `Habilidade salva: ${h.nome}.`);
              }}
              aoCancelar={() => setEditando(null)}
            />
          ) : null}
        </Dialogo>
      </section>
    </Cartao>
  );
}

function FormularioHabilidade({
  habilidade,
  areas,
  areaInicial,
  aoSalvar,
  aoCancelar,
}: {
  habilidade: Habilidade | null;
  areas: readonly Area[];
  areaInicial: string;
  aoSalvar: (habilidade: Habilidade, nova: boolean) => void;
  aoCancelar: () => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<
    "area_id" | "nome" | "descricao"
  >();
  const opcoes = areas.filter((a) => a.ativa || a.id === habilidade?.area_id);

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const area_id = textoDe(dados, "area_id");
    const nome = textoDe(dados, "nome");
    const descricao = textoDe(dados, "descricao");
    await executar(
      { area_id: area_id ? undefined : "Escolha a área.", nome: validarNomeHabilidade(nome) },
      async () => {
        const corpo = { area_id, nome, descricao };
        if (habilidade) {
          aoSalvar(
            await cliente.patch("/habilidades/{id}", { caminho: { id: habilidade.id }, corpo }),
            false,
          );
        } else {
          aoSalvar(await cliente.post("/habilidades", { corpo }), true);
        }
      },
    );
  }

  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <Selecao
        name="area_id"
        rotulo="Área"
        defaultValue={habilidade?.area_id ?? areaInicial}
        erro={erros.area_id}
      >
        <option value="">Selecione</option>
        {opcoes.map((a) => (
          <option key={a.id} value={a.id}>
            {a.nome}
          </option>
        ))}
      </Selecao>
      <Campo
        name="nome"
        rotulo="Nome da habilidade"
        placeholder="Ex.: Pedir ajuda"
        defaultValue={habilidade?.nome}
        maxLength={200}
        erro={erros.nome}
      />
      <AreaTexto
        name="descricao"
        rotulo="Descrição (opcional)"
        defaultValue={habilidade?.descricao ?? ""}
        erro={erros.descricao}
      />
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo={habilidade ? "Salvar" : "Criar habilidade"}
        aoCancelar={aoCancelar}
      />
    </form>
  );
}
