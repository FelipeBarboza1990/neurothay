"use client";

import { useCallback, useState } from "react";

import { Campo } from "@/components/ui/campo";
import { Selecao } from "@/components/ui/selecao";
import type { Profissional } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { NOME_PROFISSAO } from "@/lib/formatos";

/** Formato do identificador do cadastro, para o campo manual (fallback). */
export const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function profissao(p: Profissional): string {
  return p.profissao_descricao || NOME_PROFISSAO[p.profissao] || p.profissao;
}

function conselho(p: Profissional): string {
  if (!p.conselho_sigla || !p.conselho_numero) return "";
  return `${p.conselho_sigla} ${p.conselho_numero}${p.conselho_uf ? `/${p.conselho_uf}` : ""}`;
}

/** Texto da opção: nome, profissão e conselho (o que distingue homônimos). */
export function rotuloProfissional(p: Profissional): string {
  return [p.nome, profissao(p), conselho(p)].filter(Boolean).join(" · ");
}

function normalizar(texto: string): string {
  return texto
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();
}

/** Busca todas as páginas de profissionais ativos (a clínica tem poucas dezenas). */
async function listarTodos(
  buscar: (cursor: string | undefined) => Promise<{
    dados: Profissional[];
    paginacao: { proximo_cursor?: string | null };
  }>,
): Promise<Profissional[]> {
  const todos: Profissional[] = [];
  let cursor: string | undefined;
  do {
    const pagina = await buscar(cursor);
    todos.push(...pagina.dados);
    cursor = pagina.paginacao.proximo_cursor ?? undefined;
  } while (cursor);
  return todos;
}

type PropsSelecaoProfissional = {
  /** Nome do campo no formulário: o valor enviado é o id do cadastro do profissional. */
  name: string;
  erro?: string;
  /** Profissionais que não podem ser escolhidos (já na equipe, por exemplo). */
  excluir?: ReadonlySet<string>;
};

/**
 * Escolha de profissional ativo da clínica: um filtro por nome, profissão ou conselho e a
 * lista nativa de opções. Se a lista não puder ser carregada, vira o campo do identificador do
 * cadastro, para a ação não ficar bloqueada.
 */
export function SelecaoProfissional({ name, erro, excluir }: PropsSelecaoProfissional) {
  const { cliente } = useSessao();
  const profissionais = useRecurso<readonly Profissional[]>(
    useCallback(
      (signal: AbortSignal) =>
        listarTodos((cursor) =>
          cliente.get("/profissionais", {
            consulta: { status: "ativo", limite: 100, cursor },
            signal,
          }),
        ),
      [cliente],
    ),
  );
  const [filtro, setFiltro] = useState("");
  const [escolhido, setEscolhido] = useState("");

  if (profissionais.falha !== undefined) {
    return (
      <Campo
        name={name}
        rotulo="Identificador do cadastro do profissional"
        ajuda="Não foi possível carregar a lista de profissionais. Informe o identificador do cadastro."
        autoComplete="off"
        spellCheck={false}
        className="font-mono"
        erro={erro}
      />
    );
  }

  const termo = normalizar(filtro.trim());
  const disponiveis = (profissionais.dados ?? []).filter((p) => !excluir?.has(p.id));
  const visiveis = disponiveis.filter(
    (p) => !termo || normalizar(rotuloProfissional(p)).includes(termo) || p.id === escolhido,
  );

  return (
    <div className="grid gap-3">
      <Campo
        rotulo="Buscar profissional"
        type="search"
        autoComplete="off"
        ajuda="Por nome, profissão ou número do conselho."
        value={filtro}
        onChange={(evento) => setFiltro(evento.target.value)}
      />
      <Selecao
        name={name}
        rotulo="Profissional"
        value={escolhido}
        onChange={(evento) => setEscolhido(evento.target.value)}
        disabled={profissionais.carregando}
        ajuda={
          profissionais.carregando
            ? undefined
            : disponiveis.length === 0
              ? "Nenhum profissional ativo disponível."
              : `${visiveis.length} de ${disponiveis.length} profissionais.`
        }
        erro={erro}
      >
        <option value="">{profissionais.carregando ? "Carregando…" : "Selecione"}</option>
        {visiveis.map((p) => (
          <option key={p.id} value={p.id}>
            {rotuloProfissional(p)}
          </option>
        ))}
      </Selecao>
    </div>
  );
}
