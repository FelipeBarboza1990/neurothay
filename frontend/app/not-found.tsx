import Link from "next/link";

import { Marca } from "@/components/casca/marca";
import { Botao } from "@/components/ui/botao";

export default function NaoEncontrada() {
  return (
    <main id="conteudo" className="grid min-h-screen place-items-center px-6 py-12">
      <div className="grid max-w-[420px] gap-4">
        <Marca />
        <h1>Página não encontrada</h1>
        <p className="text-texto-suave">O endereço pode ter mudado ou a tela ainda não existe.</p>
        <Botao asChild variante="secundario" className="justify-self-start">
          <Link href="/">Voltar ao início</Link>
        </Botao>
      </div>
    </main>
  );
}
