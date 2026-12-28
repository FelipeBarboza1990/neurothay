import { Aviso } from "@/components/ui/aviso";
import { MOTIVO_CONFLITO } from "@/lib/agenda";
import type { ConflitoAgenda } from "@/lib/api/erros";
import type { Agendamento } from "@/lib/api/tipos";
import { dataNaClinica, diaDaSemana, diaMes, horaNaClinica, NOMES_DIA } from "@/lib/tempo";

/**
 * Erro 409 `conflito_agenda`: mostra cada agendamento que ocupa o horário pedido. A API não manda
 * o nome da criança (pode ser de fora da equipe do profissional); se o agendamento estiver na
 * semana aberta, o nome vem daí.
 */
export function AvisoConflito({
  conflitos,
  conhecidos,
}: {
  conflitos: readonly ConflitoAgenda[];
  conhecidos: readonly Agendamento[];
}) {
  return (
    <Aviso variante="atencao" role="alert" titulo="Horário ocupado">
      <p>Escolha outro horário, outra sala ou outro profissional.</p>
      <ul className="mt-1 list-disc pl-5">
        {conflitos.map((c) => {
          const dia = dataNaClinica(c.inicio);
          const outro = conhecidos.find((a) => a.id === c.agendamento_id);
          return (
            <li key={`${c.agendamento_id}-${c.motivo}`}>
              {NOMES_DIA[diaDaSemana(dia)]}, {diaMes(dia)}, das {horaNaClinica(c.inicio)} às{" "}
              {horaNaClinica(c.fim)}: {MOTIVO_CONFLITO[c.motivo]}
              {outro ? ` (${outro.crianca.nome} com ${outro.profissional.nome})` : ""}.
            </li>
          );
        })}
      </ul>
    </Aviso>
  );
}
