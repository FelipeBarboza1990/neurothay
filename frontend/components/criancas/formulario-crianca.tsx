"use client";

import { useRef, useState, type FormEvent } from "react";

import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Selecao } from "@/components/ui/selecao";
import { errosPorCampo, mensagemDeErro } from "@/lib/api/erros";
import type { Crianca, Esquemas } from "@/lib/api/tipos";
import { hojeIso, NOME_SEXO } from "@/lib/formatos";
import {
  digitos,
  focarPrimeiroErro,
  textoDe,
  validarCpf,
  validarDataPassada,
  validarNome,
  type Erros,
} from "@/lib/validacao";

type CampoCrianca =
  "nome" | "nome_preferido" | "data_nascimento" | "sexo" | "cpf" | "data_inicio_atendimento";

export type DadosCrianca = Esquemas["CriancaEntrada"];

type PropsFormulario = {
  /** Na edição, os dados atuais (o CPF nunca volta da API: deixar vazio mantém o atual). */
  inicial?: Crianca;
  rotuloEnviar: string;
  aoEnviar: (dados: DadosCrianca) => Promise<void>;
  aoCancelar: () => void;
};

/** Dados pessoais da criança (CriancaEntrada): nome, nome preferido, nascimento, sexo, CPF e início. */
export function FormularioCrianca({
  inicial,
  rotuloEnviar,
  aoEnviar,
  aoCancelar,
}: PropsFormulario) {
  const formulario = useRef<HTMLFormElement>(null);
  const [erros, setErros] = useState<Erros<CampoCrianca>>({});
  const [erroEnvio, setErroEnvio] = useState<string>();
  const [enviando, setEnviando] = useState(false);
  const hoje = hojeIso();

  async function enviar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const nome = textoDe(dados, "nome");
    const nascimento = textoDe(dados, "data_nascimento");
    const cpf = digitos(textoDe(dados, "cpf"));
    const inicio = textoDe(dados, "data_inicio_atendimento");
    const novos: Erros<CampoCrianca> = {
      nome: validarNome(nome),
      data_nascimento: validarDataPassada(nascimento, hoje, "Informe a data de nascimento."),
      cpf: validarCpf(textoDe(dados, "cpf")),
      data_inicio_atendimento:
        inicio && inicio < nascimento ? "O início não pode ser antes do nascimento." : undefined,
    };
    const comErro = Object.fromEntries(Object.entries(novos).filter(([, v]) => v));
    setErros(comErro);
    setErroEnvio(undefined);
    if (Object.keys(comErro).length > 0) {
      focarPrimeiroErro(formulario.current);
      return;
    }
    const corpo: DadosCrianca = { nome, data_nascimento: nascimento };
    const preferido = textoDe(dados, "nome_preferido");
    if (preferido || inicial?.nome_preferido) corpo.nome_preferido = preferido;
    const sexo = textoDe(dados, "sexo");
    if (sexo) corpo.sexo = sexo as NonNullable<DadosCrianca["sexo"]>;
    if (cpf) corpo.cpf = cpf;
    if (inicio) corpo.data_inicio_atendimento = inicio;

    setEnviando(true);
    try {
      await aoEnviar(corpo);
    } catch (falha) {
      const porCampo = errosPorCampo(falha);
      if (Object.keys(porCampo).length > 0) {
        setErros(porCampo);
        focarPrimeiroErro(formulario.current);
      } else setErroEnvio(mensagemDeErro(falha));
    } finally {
      setEnviando(false);
    }
  }

  return (
    <form
      ref={formulario}
      noValidate
      onSubmit={enviar}
      className="grid items-start gap-5 desktop:grid-cols-2"
    >
      <Campo
        name="nome"
        rotulo="Nome completo"
        autoComplete="off"
        required
        defaultValue={inicial?.nome}
        erro={erros.nome}
      />
      <Campo
        name="nome_preferido"
        rotulo="Como prefere ser chamada (opcional)"
        autoComplete="off"
        defaultValue={inicial?.nome_preferido ?? ""}
        erro={erros.nome_preferido}
      />
      <Campo
        name="data_nascimento"
        rotulo="Data de nascimento"
        type="date"
        required
        max={hoje}
        defaultValue={inicial?.data_nascimento}
        erro={erros.data_nascimento}
      />
      <Selecao
        name="sexo"
        rotulo="Sexo (opcional)"
        defaultValue={inicial?.sexo ?? ""}
        erro={erros.sexo}
      >
        <option value="">Não informar agora</option>
        {Object.entries(NOME_SEXO).map(([valor, rotulo]) => (
          <option key={valor} value={valor}>
            {rotulo}
          </option>
        ))}
      </Selecao>
      <Campo
        name="cpf"
        rotulo="CPF (opcional)"
        inputMode="numeric"
        autoComplete="off"
        ajuda={
          inicial?.cpf_final
            ? `CPF atual termina em ${inicial.cpf_final.slice(-2)}. Deixe em branco para manter.`
            : "Só números. Fica guardado cifrado; a tela mostra só o final."
        }
        erro={erros.cpf}
      />
      <Campo
        name="data_inicio_atendimento"
        rotulo="Início do atendimento (opcional)"
        type="date"
        defaultValue={inicial?.data_inicio_atendimento ?? ""}
        erro={erros.data_inicio_atendimento}
      />
      <div className="grid gap-3 desktop:col-span-2">
        {erroEnvio ? (
          <Aviso variante="atencao" role="alert">
            <p>{erroEnvio}</p>
          </Aviso>
        ) : null}
        <div className="flex flex-wrap justify-end gap-2">
          <Botao variante="secundario" onClick={aoCancelar}>
            Cancelar
          </Botao>
          <Botao type="submit" disabled={enviando}>
            {enviando ? "Salvando…" : rotuloEnviar}
          </Botao>
        </div>
      </div>
    </form>
  );
}
