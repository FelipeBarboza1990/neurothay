import { NavegacaoConfiguracoes } from "@/components/configuracoes/navegacao-configuracoes";

/** Configurações do gestor: dados da clínica, salas e termos, com a navegação entre elas. */
export default function LayoutConfiguracoes({ children }: LayoutProps<"/configuracoes">) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <NavegacaoConfiguracoes />
      {children}
    </div>
  );
}
