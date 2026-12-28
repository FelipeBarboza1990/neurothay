"use client";

import { useState, type FormEvent } from "react";

import { AvisoConflito } from "@/components/agenda/aviso-conflito";
import { normalizar, rotuloProfissional } from "@/components/equipe/selecao-profissional";
import { Campo } from "@/components/ui/campo";
import { CaixaMarcacao } from "@/components/ui/caixa-marcacao";
import { RodapeFormulario, useFormulario } from "@/components/ui/formulario";
import { Selecao } from "@/components/ui/selecao";
import { ErroApi, type ConflitoAgenda } from "@/lib/api/erros";
import { useCriancasAtivas } from "@/lib/api/catalogos";
import type {
  Agendamento,
  Esquemas,
  Profissional,
  Sala,
  SerieAgendamentoCriada,
} from "@/lib/api/tipos";
import { useSessao } from "@/lib/autenticacao/sessao";
import { diaDaSemana, instanteNaClinica, NOMES_DIA, somarMinutos } from "@/lib/tempo";
import { textoDe } from "@/lib/validacao";

export type CamposAgendamento =
  | "crianca_id"
  | "profissional_id"
  | "sala_id"
  | "data"
  | "hora"
  | "duracao_minutos"
  | "dias_semana"
  | "intervalo_semanas"
  | "data_fim"
  // Nomes da API que não têm campo próprio no formulário.
  | "inicio"
  | "fim"
  | "data_inicio"
  | "hora_inicio";

export type ValoresAgendamento = {
  crianca_id: string;
  profissional_id: string;
  data: string;
  hora: string;
  duracao_minutos: string;
  repeticao: "avulso" | "semanal";
  dias_semana: readonly number[];
  data_fim: string;
};

/** Validação local, igual às regras do contrato (o servidor confere de novo). */
export function validarAgendamento(
  v: ValoresAgendamento,
): Partial<Record<CamposAgendamento, string>> {
  const erros: Partial<Record<CamposAgendamento, string>> = {};
  if (!v.crianca_id) erros.crianca_id = "Escolha a criança.";
  if (!v.profissional_id) erros.profissional_id = "Escolha o profissional.";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(v.data)) erros.data = "Informe a data.";
  if (!/^[0-2]\d:[0-5]\d$/.test(v.hora)) erros.hora = "Informe o horário, como 09:00.";
  const duracao = Number(v.duracao_minutos);
  if (!Number.isInteger(duracao) || duracao < 15 || duracao > 240) {
    erros.duracao_minutos = "A duração vai de 15 a 240 minutos.";
  }
  if (v.repeticao === "semanal") {
    if (v.dias_semana.length === 0) erros.dias_semana = "Escolha pelo menos um dia da semana.";
    if (v.data_fim && v.data && v.data_fim < v.data) {
      erros.data_fim = "A data final não pode ser antes da data de início.";
    }
  }
  return erros;
}

export type ResultadoAgendamento =
  { tipo: "avulso"; agendamento: Agendamento } | { tipo: "serie"; serie: SerieAgendamentoCriada };

type PropsFormulario = {
  profissionais: readonly Profissional[];
  salas: readonly Sala[];
  /** Profissional da sessão: agenda só para si e não cria séries. */
  profissionalFixo: string | null;
  podeCriarSerie: boolean;
  dataInicial: string;
  duracaoPadrao: number;
  /** Agendamentos já carregados, para dar nome aos conflitos. */
  conhecidos: readonly Agendamento[];
  aoConcluir: (resultado: ResultadoAgendamento) => void;
  aoCancelar: () => void;
};

/** Novo agendamento: sessão avulsa ou série semanal (protótipo agenda.html, "Novo agendamento"). */
export function FormularioAgendamento({
  profissionais,
  salas,
  profissionalFixo,
  podeCriarSerie,
  dataInicial,
  duracaoPadrao,
  conhecidos,
  aoConcluir,
  aoCancelar,
}: PropsFormulario) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<CamposAgendamento>();
  const [conflitos, setConflitos] = useState<readonly ConflitoAgenda[]>([]);
  const [data, setData] = useState(dataInicial);
  const [repeticao, setRepeticao] = useState<"avulso" | "semanal">("avulso");
  const [dias, setDias] = useState<readonly number[]>([diaDaSemana(dataInicial)]);
  const salasAtivas = salas.filter((s) => s.ativa);

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const campos = new FormData(evento.currentTarget);
    const valores: ValoresAgendamento = {
      crianca_id: textoDe(campos, "crianca_id"),
      profissional_id: profissionalFixo ?? textoDe(campos, "profissional_id"),
      data,
      hora: textoDe(campos, "hora"),
      duracao_minutos: textoDe(campos, "duracao_minutos"),
      repeticao,
      dias_semana: dias,
      data_fim: textoDe(campos, "data_fim"),
    };
    const salaId = textoDe(campos, "sala_id") || undefined;
    setConflitos([]);
    await executar(validarAgendamento(valores), async () => {
      const minutos = Number(valores.duracao_minutos);
      if (repeticao === "avulso") {
        try {
          const agendamento = await cliente.post("/agendamentos", {
            corpo: {
              crianca_id: valores.crianca_id,
              profissional_id: valores.profissional_id,
              sala_id: salaId,
              inicio: instanteNaClinica(valores.data, valores.hora),
              fim: somarMinutos(instanteNaClinica(valores.data, valores.hora), minutos),
            },
          });
          aoConcluir({ tipo: "avulso", agendamento });
        } catch (falha) {
          if (falha instanceof ErroApi && falha.conflitos.length > 0) {
            setConflitos(falha.conflitos);
            return;
          }
          throw falha;
        }
        return;
      }
      const corpo: Esquemas["SerieAgendamentoEntrada"] = {
        crianca_id: valores.crianca_id,
        profissional_id: valores.profissional_id,
        sala_id: salaId,
        dias_semana: [...dias].sort(),
        hora_inicio: valores.hora,
        duracao_minutos: minutos,
        data_inicio: valores.data,
        intervalo_semanas: Number(textoDe(campos, "intervalo_semanas") || "1"),
      };
      if (valores.data_fim) corpo.data_fim = valores.data_fim;
      const serie = await cliente.post("/series-agendamento", { corpo });
      aoConcluir({ tipo: "serie", serie });
    });
  }

  const ordemDias = [1, 2, 3, 4, 5, 6, 0];
  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-4">
      <SelecaoCrianca erro={erros.crianca_id} />
      <div className="grid gap-4 desktop:grid-cols-2">
        {profissionalFixo ? (
          <p className="grid gap-[0.4rem]">
            <span className="font-semibold">Profissional</span>
            <span>
              Você ({profissionais.find((p) => p.id === profissionalFixo)?.nome ?? "sua agenda"})
            </span>
          </p>
        ) : (
          <Selecao
            name="profissional_id"
            rotulo="Profissional"
            defaultValue=""
            erro={erros.profissional_id}
          >
            <option value="">Selecione</option>
            {profissionais.map((p) => (
              <option key={p.id} value={p.id}>
                {rotuloProfissional(p)}
              </option>
            ))}
          </Selecao>
        )}
        <Selecao name="sala_id" rotulo="Sala" defaultValue="" erro={erros.sala_id}>
          <option value="">Sem sala</option>
          {salasAtivas.map((s) => (
            <option key={s.id} value={s.id}>
              {s.nome}
            </option>
          ))}
        </Selecao>
      </div>
      <div className="grid gap-4 desktop:grid-cols-3">
        <Campo
          name="data"
          type="date"
          rotulo={repeticao === "semanal" ? "Começa em" : "Data"}
          value={data}
          onChange={(e) => setData(e.target.value)}
          required
          erro={erros.data ?? erros.data_inicio ?? erros.inicio}
        />
        <Campo
          name="hora"
          type="time"
          rotulo="Horário"
          step={300}
          defaultValue="09:00"
          required
          erro={erros.hora ?? erros.hora_inicio}
        />
        <Campo
          name="duracao_minutos"
          type="number"
          inputMode="numeric"
          min={15}
          max={240}
          step={5}
          rotulo="Duração (min)"
          defaultValue={duracaoPadrao}
          required
          erro={erros.duracao_minutos ?? erros.fim}
        />
      </div>
      {podeCriarSerie ? (
        <fieldset className="grid gap-2">
          <legend className="mb-2 font-semibold">Repetição</legend>
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            {(
              [
                ["avulso", "Sessão avulsa"],
                ["semanal", "Toda semana"],
              ] as const
            ).map(([valor, rotulo]) => (
              <label key={valor} className="flex min-h-11 cursor-pointer items-center gap-2">
                <input
                  type="radio"
                  name="repeticao"
                  value={valor}
                  checked={repeticao === valor}
                  onChange={() => {
                    setRepeticao(valor);
                    if (valor === "semanal" && data) setDias([diaDaSemana(data)]);
                  }}
                  className="size-5 accent-acento"
                />
                {rotulo}
              </label>
            ))}
          </div>
        </fieldset>
      ) : null}
      {repeticao === "semanal" ? (
        <>
          <fieldset
            className="grid gap-2"
            aria-describedby={erros.dias_semana ? "erro-dias-semana" : undefined}
          >
            <legend className="mb-2 font-semibold">Dias da semana</legend>
            <div className="flex flex-wrap gap-x-5 gap-y-2">
              {ordemDias.map((d) => (
                <CaixaMarcacao
                  key={d}
                  rotulo={NOMES_DIA[d]}
                  checked={dias.includes(d)}
                  aria-invalid={erros.dias_semana ? true : undefined}
                  onChange={(e) =>
                    setDias((atuais) =>
                      e.target.checked ? [...atuais, d] : atuais.filter((x) => x !== d),
                    )
                  }
                />
              ))}
            </div>
            {erros.dias_semana ? (
              <p id="erro-dias-semana" className="text-pequeno font-semibold text-erro">
                {erros.dias_semana}
              </p>
            ) : null}
          </fieldset>
          <div className="grid gap-4 desktop:grid-cols-2">
            <Selecao
              name="intervalo_semanas"
              rotulo="Repetir"
              defaultValue="1"
              erro={erros.intervalo_semanas}
            >
              <option value="1">Toda semana</option>
              <option value="2">A cada 2 semanas</option>
              <option value="3">A cada 3 semanas</option>
              <option value="4">A cada 4 semanas</option>
            </Selecao>
            <Campo
              name="data_fim"
              type="date"
              rotulo="Repetir até (opcional)"
              min={data}
              ajuda="Sem data final, a agenda é gerada para as próximas 12 semanas."
              erro={erros.data_fim}
            />
          </div>
        </>
      ) : null}
      {conflitos.length > 0 ? (
        <AvisoConflito conflitos={conflitos} conhecidos={conhecidos} />
      ) : null}
      <RodapeFormulario
        erro={erroEnvio}
        enviando={enviando}
        rotulo="Agendar"
        aoCancelar={aoCancelar}
      />
    </form>
  );
}

/** Escolha da criança com filtro por nome (a lista vem só com as crianças ativas visíveis). */
function SelecaoCrianca({ erro }: { erro: string | undefined }) {
  const criancas = useCriancasAtivas();
  const [filtro, setFiltro] = useState("");
  const [escolhida, setEscolhida] = useState("");
  const termo = normalizar(filtro.trim());
  const todas = criancas.dados ?? [];
  const visiveis = todas.filter(
    (c) => !termo || normalizar(c.nome).includes(termo) || c.id === escolhida,
  );
  return (
    <div className="grid gap-3 desktop:grid-cols-2">
      <Campo
        rotulo="Buscar criança"
        type="search"
        autoComplete="off"
        value={filtro}
        onChange={(e) => setFiltro(e.target.value)}
      />
      <Selecao
        name="crianca_id"
        rotulo="Criança"
        value={escolhida}
        onChange={(e) => setEscolhida(e.target.value)}
        disabled={criancas.carregando}
        erro={erro ?? criancas.erro}
      >
        <option value="">{criancas.carregando ? "Carregando…" : "Selecione"}</option>
        {visiveis.map((c) => (
          <option key={c.id} value={c.id}>
            {c.nome}
          </option>
        ))}
      </Selecao>
    </div>
  );
}
