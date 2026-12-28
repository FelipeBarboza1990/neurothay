"use client";

import { useCallback, useState } from "react";

import { AreaTexto } from "@/components/ui/area-texto";
import { Aviso } from "@/components/ui/aviso";
import { Botao } from "@/components/ui/botao";
import { Cartao, TituloCartao } from "@/components/ui/cartao";
import { DialogoConfirmacao } from "@/components/ui/dialogo-confirmacao";
import { EstadoVazio } from "@/components/ui/estado-vazio";
import { Icone } from "@/components/ui/icone";
import { Selecao } from "@/components/ui/selecao";
import { Selo } from "@/components/ui/selo";
import { Tabela, Td, Th } from "@/components/ui/tabela";
import type { Consentimento, CriancaResponsavel, Termo } from "@/lib/api/tipos";
import { useRecurso } from "@/lib/api/use-recurso";
import type { PerfilSessao } from "@/lib/autenticacao/perfis";
import { useSessao } from "@/lib/autenticacao/sessao";
import { editaCadastro, nomeComParentesco, vinculoAtivo } from "@/lib/criancas";
import { formatarDataHora, hojeIso, NOME_FINALIDADE } from "@/lib/formatos";

const NOME_MEIO: Record<Consentimento["meio"], string> = {
  assinatura_digitalizada: "Termo assinado (digitalizado)",
  aceite_eletronico: "Aceite no portal",
};

/**
 * Consentimentos da criança (ativos e revogados). O registro pela clínica exige o termo
 * assinado digitalizado, que chega com o envio de documentos; a revogação comunicada à
 * clínica é registrada aqui, sempre em nome de um representante legal.
 */
export function AbaConsentimentos({
  id,
  perfil,
  responsaveis,
}: {
  id: string;
  perfil: PerfilSessao | null;
  responsaveis: readonly CriancaResponsavel[];
}) {
  const { cliente } = useSessao();
  const podeEditar = editaCadastro(perfil);
  const consentimentos = useRecurso<readonly Consentimento[]>(
    useCallback(
      (signal: AbortSignal) =>
        cliente
          .get("/criancas/{id}/consentimentos", { caminho: { id }, signal })
          .then(({ dados }) => dados),
      [cliente, id],
    ),
  );
  const termos = useRecurso<readonly Termo[]>(
    useCallback(
      (signal: AbortSignal) =>
        cliente.get("/termos-consentimento", { signal }).then(({ dados }) => dados),
      [cliente],
    ),
  );
  const [revogando, setRevogando] = useState<Consentimento | null>(null);
  const [revogacao, setRevogacao] = useState({ responsavel: "", motivo: "" });
  const [erroResponsavel, setErroResponsavel] = useState<string>();
  const [aviso, setAviso] = useState<string>();

  const hoje = hojeIso();
  const legais = responsaveis.filter((v) => vinculoAtivo(v, hoje) && v.representante_legal);
  const nomePorId = new Map(responsaveis.map((v) => [v.responsavel.id, v.responsavel.nome]));
  const vigentes = (termos.dados ?? []).filter((t) => !t.substituido_em);

  function abrirRevogacao(consentimento: Consentimento) {
    const quemConsentiu = legais.find((v) => v.responsavel.id === consentimento.responsavel_id);
    setRevogacao({
      responsavel: quemConsentiu?.responsavel.id ?? legais[0]?.responsavel.id ?? "",
      motivo: "",
    });
    setErroResponsavel(undefined);
    setRevogando(consentimento);
  }

  return (
    <div className="grid gap-6">
      <p role="status" className="sr-only">
        {aviso}
      </p>
      <Cartao asChild>
        <section aria-labelledby="titulo-consentimentos">
          <header className="mb-4 flex flex-wrap items-start justify-between gap-4">
            <div>
              <TituloCartao id="titulo-consentimentos" className="mb-1">
                Consentimentos
              </TituloCartao>
              <p className="text-[0.9375rem] text-texto-suave">
                Quem consente e quem revoga é sempre o representante legal da criança.
              </p>
            </div>
            {podeEditar ? (
              <div className="grid max-w-[22rem] justify-items-end gap-1">
                <Botao disabled aria-describedby="explicacao-registro">
                  <Icone nome="documento" />
                  Registrar consentimento
                </Botao>
                <p id="explicacao-registro" className="text-right text-pequeno text-texto-suave">
                  O registro do termo assinado chega com o envio de documentos.
                </p>
              </div>
            ) : null}
          </header>

          <div className="grid gap-3">
            {podeEditar && responsaveis.length > 0 && legais.length === 0 ? (
              <Aviso variante="atencao" titulo="Sem representante legal">
                <p>
                  Nenhum responsável desta criança está marcado como representante legal. Marque-o
                  na aba Família: sem ele, não é possível registrar nem revogar consentimentos.
                </p>
              </Aviso>
            ) : null}
            {consentimentos.erro ? (
              <Aviso variante="atencao" role="alert">
                <p>{consentimentos.erro}</p>
              </Aviso>
            ) : null}
            {consentimentos.carregando && !consentimentos.dados ? (
              <p role="status" className="text-texto-suave">
                Carregando consentimentos…
              </p>
            ) : null}
            {consentimentos.dados?.length === 0 ? (
              <EstadoVazio icone="documento">
                Nenhum consentimento registrado. Sem o consentimento do representante legal, a
                clínica não deve iniciar o atendimento.
              </EstadoVazio>
            ) : null}
            {consentimentos.dados && consentimentos.dados.length > 0 ? (
              <Tabela rotulo="Consentimentos da criança">
                <thead>
                  <tr>
                    <Th>Termo</Th>
                    <Th>Responsável</Th>
                    <Th>Como</Th>
                    <Th>Situação</Th>
                    {podeEditar ? (
                      <Th>
                        <span className="sr-only">Ações</span>
                      </Th>
                    ) : null}
                  </tr>
                </thead>
                <tbody>
                  {consentimentos.dados.map((c) => (
                    <tr key={c.id}>
                      <Td>
                        <span className="block font-semibold">
                          {NOME_FINALIDADE[c.termo.finalidade] ?? c.termo.finalidade}
                        </span>
                        <span className="text-pequeno text-texto-suave">
                          versão {c.termo.versao}
                        </span>
                      </Td>
                      <Td>{nomePorId.get(c.responsavel_id) ?? "Responsável"}</Td>
                      <Td>
                        {NOME_MEIO[c.meio]}
                        <span className="block text-pequeno text-texto-suave">
                          em {formatarDataHora(c.concedido_em)}
                        </span>
                      </Td>
                      <Td>
                        {c.revogado_em ? (
                          <>
                            <Selo variante="neutro">
                              Revogado em {formatarDataHora(c.revogado_em)}
                            </Selo>
                            {c.motivo_revogacao ? (
                              <span className="mt-1 block text-pequeno text-texto-suave">
                                {c.motivo_revogacao}
                              </span>
                            ) : null}
                          </>
                        ) : (
                          <Selo variante="ok" icone="check">
                            Ativo
                          </Selo>
                        )}
                      </Td>
                      {podeEditar ? (
                        <Td className="text-right">
                          {c.revogado_em ? null : (
                            <Botao
                              variante="secundario"
                              tamanho="pequeno"
                              onClick={() => abrirRevogacao(c)}
                            >
                              Registrar revogação{" "}
                              <span className="sr-only">
                                de {NOME_FINALIDADE[c.termo.finalidade] ?? c.termo.finalidade}
                              </span>
                            </Botao>
                          )}
                        </Td>
                      ) : null}
                    </tr>
                  ))}
                </tbody>
              </Tabela>
            ) : null}
          </div>
        </section>
      </Cartao>

      <Cartao variante="plano" asChild>
        <section aria-labelledby="titulo-termos-vigentes">
          <TituloCartao id="titulo-termos-vigentes">Termos vigentes da clínica</TituloCartao>
          {termos.erro ? <p className="text-texto-suave">{termos.erro}</p> : null}
          {termos.dados && vigentes.length === 0 ? (
            <p className="text-texto-suave">
              Nenhum termo publicado. A gestão da clínica publica os termos em Configurações.
            </p>
          ) : null}
          {vigentes.length > 0 ? (
            <ul className="m-0 grid list-none gap-1 p-0">
              {vigentes.map((t) => (
                <li key={t.id}>
                  {NOME_FINALIDADE[t.finalidade] ?? t.finalidade}: versão {t.versao}, publicada em{" "}
                  {formatarDataHora(t.publicado_em)}
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      </Cartao>

      <DialogoConfirmacao
        aberto={revogando !== null}
        titulo="Registrar revogação"
        descricao="Use quando o representante legal comunicar a revogação à clínica (por escrito ou pessoalmente). A partir daqui, o consentimento deixa de valer."
        rotuloConfirmar="Registrar revogação"
        aoFechar={() => setRevogando(null)}
        aoConfirmar={async () => {
          if (!revogando) return;
          if (!revogacao.responsavel) {
            setErroResponsavel("Escolha o representante legal que pediu a revogação.");
            return;
          }
          const atualizado = await cliente.post("/consentimentos/{id}/revogar", {
            caminho: { id: revogando.id },
            corpo: {
              responsavel_id: revogacao.responsavel,
              ...(revogacao.motivo.trim() ? { motivo: revogacao.motivo.trim() } : {}),
            },
          });
          consentimentos.definir((atual) =>
            atual?.map((c) => (c.id === atualizado.id ? atualizado : c)),
          );
          setRevogando(null);
          setAviso("Revogação registrada.");
        }}
      >
        {legais.length === 0 ? (
          <Aviso variante="atencao">
            <p>
              Nenhum representante legal ativo. Marque o representante legal na aba Família antes de
              registrar a revogação.
            </p>
          </Aviso>
        ) : (
          <Selecao
            rotulo="Representante legal que pediu"
            value={revogacao.responsavel}
            onChange={(e) => setRevogacao((v) => ({ ...v, responsavel: e.target.value }))}
            ajuda="Só o representante legal pode revogar."
            erro={erroResponsavel}
          >
            {legais.map((v) => (
              <option key={v.responsavel.id} value={v.responsavel.id}>
                {nomeComParentesco(v)}
              </option>
            ))}
          </Selecao>
        )}
        <AreaTexto
          rotulo="Motivo (opcional)"
          maxLength={1000}
          value={revogacao.motivo}
          onChange={(e) => setRevogacao((v) => ({ ...v, motivo: e.target.value }))}
        />
      </DialogoConfirmacao>
    </div>
  );
}
