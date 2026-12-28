"use client";

import { useCallback, useState, type FormEvent } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { CaixaMarcacao } from "@/components/ui/caixa-marcacao";
import { Campo } from "@/components/ui/campo";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { useFormulario } from "@/components/ui/formulario";
import type { Clinica, ClinicaEntrada } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import { useSessao } from "@/lib/autenticacao/sessao";
import { NOMES_DIA } from "@/lib/tempo";
import { textoDe, validarEmail, validarNome } from "@/lib/validacao";

type Horario = NonNullable<NonNullable<ClinicaEntrada["configuracoes"]>["horario_funcionamento"]>;
type Campos =
  | "nome"
  | "razao_social"
  | "encarregado_nome"
  | "encarregado_email"
  | "duracao_sessao_padrao_min"
  | "horario_funcionamento";

const ORDEM_DIAS = [1, 2, 3, 4, 5, 6, 0] as const;
const HORA = /^[0-2]\d:[0-5]\d$/;

/** Configurações > Dados da clínica (gestor): cadastro, encarregado (LGPD) e preferências da agenda. */
export function TelaClinica() {
  const { cliente } = useSessao();
  const clinica = useRecurso<Clinica>(
    useCallback((signal: AbortSignal) => cliente.get("/clinica", { signal }), [cliente]),
  );

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <div>
        <h1>Dados da clínica</h1>
        <p className="mt-1 text-texto-suave">
          Identificação, encarregado pelo tratamento de dados (LGPD) e preferências da agenda.
        </p>
      </div>
      {clinica.erro ? (
        <Aviso variante="atencao" role="alert">
          <p>{clinica.erro}</p>
        </Aviso>
      ) : null}
      {clinica.carregando && !clinica.dados ? (
        <p role="status" className="text-texto-suave">
          Carregando os dados da clínica…
        </p>
      ) : null}
      {clinica.dados ? (
        <FormularioClinica clinica={clinica.dados} aoSalvar={(c) => clinica.definir(c)} />
      ) : null}
    </div>
  );
}

function FormularioClinica({
  clinica,
  aoSalvar,
}: {
  clinica: Clinica;
  aoSalvar: (clinica: Clinica) => void;
}) {
  const { cliente } = useSessao();
  const { formulario, erros, erroEnvio, enviando, executar } = useFormulario<Campos>();
  const [sucesso, setSucesso] = useState<string>();
  const horarios = clinica.configuracoes?.horario_funcionamento ?? [];
  const [abertos, setAbertos] = useState<ReadonlySet<number>>(
    () => new Set(horarios.map((h) => h.dia_semana)),
  );

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const campos = new FormData(evento.currentTarget);
    const valores = {
      nome: textoDe(campos, "nome"),
      razao_social: textoDe(campos, "razao_social"),
      encarregado_nome: textoDe(campos, "encarregado_nome"),
      encarregado_email: textoDe(campos, "encarregado_email"),
    };
    const duracao = Number(textoDe(campos, "duracao_sessao_padrao_min"));
    const horario: Horario = ORDEM_DIAS.filter((d) => abertos.has(d)).map((d) => ({
      dia_semana: d,
      inicio: textoDe(campos, `inicio-${d}`),
      fim: textoDe(campos, `fim-${d}`),
    }));
    const horarioInvalido = horario.find(
      (h) => !HORA.test(h.inicio) || !HORA.test(h.fim) || h.fim <= h.inicio,
    );
    const locais = {
      nome: validarNome(valores.nome, "o nome da clínica"),
      encarregado_email: validarEmail(valores.encarregado_email),
      duracao_sessao_padrao_min:
        Number.isInteger(duracao) && duracao >= 15 && duracao <= 240
          ? undefined
          : "A duração vai de 15 a 240 minutos.",
      horario_funcionamento: horarioInvalido
        ? `Confira o horário de ${NOMES_DIA[horarioInvalido.dia_semana]}: o fechamento precisa ser depois da abertura.`
        : undefined,
    };
    setSucesso(undefined);
    await executar(locais, async () => {
      const corpo: ClinicaEntrada = {
        nome: valores.nome,
        // Campo apagado vira nulo (a API limpa o valor).
        razao_social: valores.razao_social || null,
        encarregado_nome: valores.encarregado_nome || null,
        encarregado_email: valores.encarregado_email || null,
        configuracoes: {
          ...clinica.configuracoes,
          duracao_sessao_padrao_min: duracao,
          horario_funcionamento: horario,
        },
      };
      aoSalvar(await cliente.patch("/clinica", { corpo }));
      setSucesso("Dados da clínica salvos.");
    });
  }

  const porDia = new Map(horarios.map((h) => [h.dia_semana, h]));
  return (
    <form ref={formulario} noValidate onSubmit={enviar} className="grid gap-6">
      <Cartao asChild>
        <section aria-labelledby="titulo-identificacao">
          <TituloCartao id="titulo-identificacao">Identificação</TituloCartao>
          <div className="grid gap-5 desktop:grid-cols-2">
            <Campo
              name="nome"
              rotulo="Nome"
              defaultValue={clinica.nome}
              required
              erro={erros.nome}
            />
            <Campo
              name="razao_social"
              rotulo="Razão social"
              defaultValue={clinica.razao_social ?? ""}
              erro={erros.razao_social}
            />
            <p className="grid gap-[0.4rem]">
              <span className="font-semibold">CNPJ</span>
              <span>{clinica.cnpj ? formatarCnpj(clinica.cnpj) : "Não informado"}</span>
              <span className="text-pequeno text-texto-suave">
                Definido no cadastro da clínica na plataforma; não muda por aqui.
              </span>
            </p>
            <p className="grid gap-[0.4rem]">
              <span className="font-semibold">Fuso horário</span>
              <span>Horário de Brasília ({clinica.fuso_horario ?? "America/Sao_Paulo"})</span>
              <span className="text-pequeno text-texto-suave">
                A agenda mostra os horários neste fuso, em qualquer computador.
              </span>
            </p>
          </div>
        </section>
      </Cartao>

      <Cartao asChild>
        <section aria-labelledby="titulo-encarregado">
          <TituloCartao id="titulo-encarregado">Encarregado de dados (LGPD)</TituloCartao>
          <div className="grid gap-5 desktop:grid-cols-2">
            <Campo
              name="encarregado_nome"
              rotulo="Nome do encarregado"
              defaultValue={clinica.encarregado_nome ?? ""}
              erro={erros.encarregado_nome}
            />
            <Campo
              name="encarregado_email"
              type="email"
              rotulo="E-mail do encarregado"
              defaultValue={clinica.encarregado_email ?? ""}
              ajuda="Canal das famílias para pedidos sobre os dados pessoais."
              erro={erros.encarregado_email}
            />
          </div>
        </section>
      </Cartao>

      <Cartao asChild>
        <section aria-labelledby="titulo-agenda">
          <TituloCartao id="titulo-agenda">Agenda</TituloCartao>
          <div className="grid gap-5">
            <div className="max-w-[16rem]">
              <Campo
                name="duracao_sessao_padrao_min"
                type="number"
                inputMode="numeric"
                min={15}
                max={240}
                step={5}
                rotulo="Duração padrão da sessão (min)"
                defaultValue={clinica.configuracoes?.duracao_sessao_padrao_min ?? 50}
                erro={erros.duracao_sessao_padrao_min}
              />
            </div>
            <fieldset
              className="grid gap-3"
              aria-describedby={erros.horario_funcionamento ? "erro-horario" : undefined}
            >
              <legend className="mb-2 font-semibold">Horário de funcionamento</legend>
              {ORDEM_DIAS.map((d) => {
                const h = porDia.get(d);
                const aberto = abertos.has(d);
                return (
                  <div
                    key={d}
                    className="grid items-end gap-3 desktop:grid-cols-[10rem_12rem_12rem]"
                  >
                    <CaixaMarcacao
                      rotulo={NOMES_DIA[d]}
                      checked={aberto}
                      className="pb-3"
                      onChange={(e) =>
                        setAbertos((atuais) => {
                          const novos = new Set(atuais);
                          if (e.target.checked) novos.add(d);
                          else novos.delete(d);
                          return novos;
                        })
                      }
                    />
                    {aberto ? (
                      <>
                        <Campo
                          name={`inicio-${d}`}
                          type="time"
                          step={900}
                          rotulo={`Abre (${NOMES_DIA[d]})`}
                          defaultValue={h?.inicio ?? "08:00"}
                        />
                        <Campo
                          name={`fim-${d}`}
                          type="time"
                          step={900}
                          rotulo={`Fecha (${NOMES_DIA[d]})`}
                          defaultValue={h?.fim ?? "18:00"}
                        />
                      </>
                    ) : (
                      <p className="pb-3 text-texto-suave desktop:col-span-2">Fechado</p>
                    )}
                  </div>
                );
              })}
              {erros.horario_funcionamento ? (
                <p id="erro-horario" className="text-pequeno font-semibold text-erro">
                  {erros.horario_funcionamento}
                </p>
              ) : null}
            </fieldset>
          </div>
        </section>
      </Cartao>

      <div className="grid gap-3">
        {erroEnvio ? (
          <Aviso variante="atencao" role="alert">
            <p>{erroEnvio}</p>
          </Aviso>
        ) : null}
        {sucesso ? (
          <Aviso variante="ok" role="status">
            <p>{sucesso}</p>
          </Aviso>
        ) : null}
        <Botao type="submit" disabled={enviando} className="w-fit">
          {enviando ? "Salvando…" : "Salvar dados da clínica"}
        </Botao>
      </div>
    </form>
  );
}

/** `12345678000190` → `12.345.678/0001-90`. */
function formatarCnpj(cnpj: string): string {
  return cnpj.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, "$1.$2.$3/$4-$5");
}
