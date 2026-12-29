/** Abre o arquivo da URL assinada (curta duração) na própria aba; o navegador baixa o PDF. */
export function abrirArquivo(url: string): void {
  window.location.assign(url);
}
