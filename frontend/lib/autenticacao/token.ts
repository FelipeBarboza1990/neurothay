import { ehPerfilSessao, type PerfilSessao } from "@/lib/autenticacao/perfis";

/** Claims do access token usadas pela interface (a assinatura é conferida só pela API). */
export type ClaimsToken = {
  /** Ausente no token sem contexto (antes de escolher clínica e perfil). */
  perfil: PerfilSessao | null;
  clinicaId: string | null;
  expiraEm: number;
};

/** Lê o payload do JWT (base64url). Devolve `null` se o token não tiver o formato esperado. */
export function lerClaims(token: string): ClaimsToken | null {
  const payload = token.split(".")[1];
  if (!payload) return null;
  try {
    const base64 = payload.replace(/-/g, "+").replace(/_/g, "/");
    const binario = atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "="));
    const json = new TextDecoder().decode(Uint8Array.from(binario, (c) => c.charCodeAt(0)));
    const claims: unknown = JSON.parse(json);
    if (typeof claims !== "object" || claims === null) return null;
    const { perfil, cid, exp } = claims as Record<string, unknown>;
    return {
      perfil: ehPerfilSessao(perfil) ? perfil : null,
      clinicaId: typeof cid === "string" ? cid : null,
      expiraEm: typeof exp === "number" ? exp : 0,
    };
  } catch {
    return null;
  }
}
