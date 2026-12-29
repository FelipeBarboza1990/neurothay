"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { podeAcessar } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";
import { cn } from "@/lib/utils";

const SECOES = [
  { href: "/configuracoes", rotulo: "Dados da clínica" },
  { href: "/configuracoes/salas", rotulo: "Salas" },
  { href: "/configuracoes/termos", rotulo: "Termos de consentimento" },
  { href: "/configuracoes/areas-habilidades", rotulo: "Áreas e habilidades" },
] as const;

/** Links entre as seções de Configurações que o perfil pode abrir, com a atual marcada (`aria-current`). */
export function NavegacaoConfiguracoes() {
  const caminho = usePathname();
  const { sessao } = useSessao();
  const perfil = sessao.estado === "autenticado" ? sessao.perfil : null;
  const secoes = SECOES.filter((s) => perfil && podeAcessar(perfil, s.href));
  return (
    <nav aria-label="Configurações">
      <ul className="m-0 flex [scrollbar-width:thin] list-none gap-1 overflow-x-auto border-b border-borda p-0">
        {secoes.map((s) => (
          <li key={s.href}>
            <Link
              href={s.href}
              aria-current={caminho === s.href ? "page" : undefined}
              className={cn(
                "-mb-px block min-h-12 border-b-[3px] border-transparent px-[0.9rem] py-3 font-semibold whitespace-nowrap text-texto-suave no-underline",
                "hover:text-texto aria-[current=page]:border-acento aria-[current=page]:text-acento-forte",
              )}
            >
              {s.rotulo}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
