/** Página do contrato com paginação por cursor (docs/07_api.md, 7.4). */
type Pagina<T> = { dados: T[]; paginacao: { proximo_cursor?: string | null } };

/** Busca todas as páginas de uma lista curta (profissionais, crianças ativas de uma clínica). */
export async function listarTodos<T>(
  buscar: (cursor: string | undefined) => Promise<Pagina<T>>,
): Promise<T[]> {
  const todos: T[] = [];
  let cursor: string | undefined;
  do {
    const pagina = await buscar(cursor);
    todos.push(...pagina.dados);
    cursor = pagina.paginacao.proximo_cursor ?? undefined;
  } while (cursor);
  return todos;
}
