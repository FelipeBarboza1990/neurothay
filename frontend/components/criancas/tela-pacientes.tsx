"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState, type FormEvent } from "react";

import { FormularioCrianca, type DadosCrianca } from "@/components/criancas/formulario-crianca";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Campo } from "@/components/ui/campo";
import { Cartao } from "@/components/ui/cartao";
import { Dialogo } from "@/components/ui/dialogo";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Icone } from "@/components/ui/icone";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import type { Crianca } from "@/lib/api/tipos";
import { usePaginado } from "@/lib/api/use-paginado";
import { useSessao } from "@/lib/autenticacao/sessao";
import { editaCadastro } from "@/lib/criancas";
import { formatarData, textoIdade } from "@/lib/formatos";
import { digitos } from "@/lib/validacao";

type Filtro = { busca: string; status: "ativa" | "inativa" | "" };

/**
 * Pacientes: busca por nome ou CPF e filtro por situação. Para o profissional, a API devolve
 * só as crianças da sua equipe; gestor e recepção cadastram crianças novas.
 */
export function TelaPacientes() {
  const { cliente, sessao } = useSessao();
  const perfil = sessao.estado === "autenticado" ? sessao.perfil : null;
  const podeCadastrar = editaCadastro(perfil);
  const router = useRouter();
  const [filtro, setFiltro] = useState<Filtro>({ busca: "", status: "ativa" });
  const [erroBusca, setErroBusca] = useState<string>();
  const [cadastrando, setCadastrando] = useState(false);

  const buscar = useCallback(
    (cursor: string | undefined, signal: AbortSignal) =>
      cliente.get("/criancas", {
        consulta: {
          limite: 25,
          cursor,
          busca: filtro.busca || undefined,
          status: filtro.status || undefined,
        },
        signal,
      }),
    [cliente, filtro],
  );
  const lista = usePaginado<Crianca>(buscar);

  function filtrar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault();
    const dados = new FormData(evento.currentTarget);
    const texto = String(dados.get("busca") ?? "").trim();
    // CPF digitado com pontuação vira só dígitos (a API busca o CPF completo pelo índice cifrado).
    const busca =
      /^[\d.\-\s]+$/.test(texto) && digitos(texto).length === 11 ? digitos(texto) : texto;
    if (busca && busca.length < 2) {
      setErroBusca("Digite pelo menos 2 letras do nome, ou o CPF completo.");
      return;
    }
    setErroBusca(undefined);
    setFiltro({ busca, status: String(dados.get("status") ?? "") as Filtro["status"] });
  }

  async function criar(corpo: DadosCrianca) {
    const crianca = await cliente.post("/criancas", { corpo });
    setCadastrando(false);
    router.push(`/criancas/${crianca.id}`);
  }

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1>{perfil === "profissional" ? "Minhas crianças" : "Pacientes"}</h1>
          <p className="mt-1 text-texto-suave">
            {perfil === "profissional"
              ? "As crianças da sua equipe de atendimento."
              : "Crianças atendidas pela clínica: dados de cadastro, família e consentimentos."}
          </p>
        </div>
        {podeCadastrar ? (
          <Botao onClick={() => setCadastrando(true)}>
            <Icone nome="mais" />
            Nova criança
          </Botao>
        ) : null}
      </div>

      <Cartao asChild>
        <section aria-label="Lista de crianças" className="grid gap-4">
          <form
            noValidate
            role="search"
            aria-label="Buscar crianças"
            onSubmit={filtrar}
            className="grid items-start gap-4 desktop:grid-cols-[minmax(0,1fr)_14rem_auto]"
          >
            <Campo
              name="busca"
              rotulo="Nome ou CPF"
              type="search"
              autoComplete="off"
              ajuda="Parte do nome (2 letras ou mais) ou o CPF completo."
              erro={erroBusca}
            />
            <Selecao name="status" rotulo="Situação" defaultValue="ativa">
              <option value="ativa">Em atendimento</option>
              <option value="inativa">Atendimento encerrado</option>
              <option value="">Todas</option>
            </Selecao>
            <Botao
              type="submit"
              variante="secundario"
              className="w-fit desktop:mt-[1.9rem] desktop:min-h-[46px]"
            >
              Buscar
            </Botao>
          </form>

          {lista.erro ? (
            <Aviso variante="atencao" role="alert">
              <p>{lista.erro}</p>
            </Aviso>
          ) : null}
          {lista.itens.length > 0 ? (
            <Tabela rotulo="Crianças">
              <thead>
                <tr>
                  <Th>Nome</Th>
                  <Th>Idade</Th>
                  <Th>Nascimento</Th>
                  <Th>Início do atendimento</Th>
                  <Th>Situação</Th>
                </tr>
              </thead>
              <tbody>
                {lista.itens.map((crianca) => (
                  <tr key={crianca.id}>
                    <Td>
                      <Link href={`/criancas/${crianca.id}`} className="font-semibold">
                        {crianca.nome}
                      </Link>
                      {crianca.nome_preferido ? (
                        <span className="block text-pequeno text-texto-suave">
                          Prefere “{crianca.nome_preferido}”
                        </span>
                      ) : null}
                    </Td>
                    <Td>{textoIdade(crianca.idade_anos)}</Td>
                    <Td>{formatarData(crianca.data_nascimento)}</Td>
                    <Td>{formatarData(crianca.data_inicio_atendimento)}</Td>
                    <Td>
                      {crianca.status === "ativa" ? (
                        <Selo variante="ok">Em atendimento</Selo>
                      ) : (
                        <Selo variante="neutro">Encerrado</Selo>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Tabela>
          ) : null}
          {lista.carregando ? (
            <p role="status" className="text-texto-suave">
              Carregando crianças…
            </p>
          ) : null}
          {!lista.carregando && !lista.erro && lista.itens.length === 0 ? (
            <EstadoVazio icone="pessoas">
              {filtro.busca
                ? "Nenhuma criança encontrada com essa busca."
                : perfil === "profissional"
                  ? "Você ainda não está na equipe de nenhuma criança. A gestão da clínica faz essa inclusão."
                  : "Nenhuma criança cadastrada com essa situação."}
            </EstadoVazio>
          ) : null}
          {lista.temMais && !lista.carregando ? (
            <Botao variante="secundario" className="w-fit" onClick={lista.carregarMais}>
              Carregar mais
            </Botao>
          ) : null}
        </section>
      </Cartao>

      <Dialogo
        aberto={cadastrando}
        titulo="Nova criança"
        descricao="Dados de cadastro. Responsáveis, consentimento e equipe ficam no perfil, depois de salvar."
        aoFechar={() => setCadastrando(false)}
        className="max-w-[48rem]"
      >
        <FormularioCrianca
          rotuloEnviar="Cadastrar criança"
          aoEnviar={criar}
          aoCancelar={() => setCadastrando(false)}
        />
      </Dialogo>
    </div>
  );
}
