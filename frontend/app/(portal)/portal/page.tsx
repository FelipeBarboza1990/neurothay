import type { Metadata } from "next";

import { Aviso } from "@/components/ui/aviso";
import { Cartao, TituloCartao } from "@/components/ui/cartao";

export const metadata: Metadata = { title: "Início" };

export default function PaginaPortal() {
  return (
    <>
      <div>
        <h1 className="text-[1.5rem]">Portal dos responsáveis</h1>
        <p className="mt-1 text-texto-suave">
          Onde a família acompanha a agenda, a evolução e as atividades da criança.
        </p>
      </div>
      <Aviso variante="neutro" titulo="Em construção">
        <p>O portal chega na etapa 7, depois do login e do cadastro da criança.</p>
      </Aviso>
      <Cartao asChild className="p-[1.15rem]">
        <section aria-labelledby="titulo-privacidade">
          <TituloCartao id="titulo-privacidade">Privacidade</TituloCartao>
          <p>
            Nenhum dado da criança fica guardado no celular: relatórios e registros são sempre
            buscados na hora, com acesso autenticado.
          </p>
        </section>
      </Cartao>
    </>
  );
}
