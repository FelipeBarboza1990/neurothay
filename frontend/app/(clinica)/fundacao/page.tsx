import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";

import { PainelStatus } from "@/components/fundacao/painel-status";
import { Aviso } from "@/components/ui/aviso";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { consultarProntidao } from "@/lib/saude";

export const metadata: Metadata = { title: "Fundação" };

/** Consulta a API a cada requisição (nunca no build). */
async function StatusApi() {
  await connection();
  const resultado = await consultarProntidao(
    process.env.NEUROTHAY_API_URL ?? "http://localhost:8000",
  );
  return <PainelStatus resultado={resultado} />;
}

const PROXIMAS_ETAPAS = [
  { etapa: 4, nome: "Cadastro da criança", entrega: "perfil, responsáveis e consentimento" },
  {
    etapa: 5,
    nome: "Profissionais e gestão",
    entrega: "agenda, agendamentos recorrentes, faltas e dashboard da clínica",
  },
  {
    etapa: 6,
    nome: "Plano e evolução",
    entrega: "plano terapêutico, registro de sessão e painel de evolução",
  },
];

export default function PaginaFundacao() {
  return (
    <div className="grid gap-6">
      <div>
        <h1>Fundação</h1>
        <p className="mt-1 text-texto-suave">
          Estado dos serviços que sustentam o NeuroThay nesta primeira etapa.
        </p>
      </div>
      <Suspense
        fallback={
          <Cartao>
            <Aviso variante="neutro" icone="relogio" role="status">
              <p>Verificando a API e o banco de dados…</p>
            </Aviso>
          </Cartao>
        }
      >
        <StatusApi />
      </Suspense>
      <Cartao variante="plano" asChild>
        <section aria-labelledby="titulo-proximas">
          <TituloCartao id="titulo-proximas">Próximas etapas</TituloCartao>
          <ol className="grid list-none gap-3 p-0">
            {PROXIMAS_ETAPAS.map(({ etapa, nome, entrega }) => (
              <li key={etapa}>
                <span className="font-forte">
                  Etapa {etapa}: {nome}
                </span>
                <span className="text-texto-suave"> · {entrega}</span>
              </li>
            ))}
          </ol>
        </section>
      </Cartao>
    </div>
  );
}
