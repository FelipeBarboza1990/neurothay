import { afterAll, beforeAll, describe, expect, it } from "vitest";

import {
  dataNaClinica,
  diaDaSemana,
  fimDoMes,
  horaNaClinica,
  inicioDaSemana,
  instanteNaClinica,
  somarMinutos,
  textoSemana,
} from "@/lib/tempo";

/* O computador da recepção pode estar em outro fuso: a agenda segue o da clínica. */
describe("tempo no fuso da clínica, com o navegador em Tóquio", () => {
  const anterior = process.env.TZ;
  beforeAll(() => {
    process.env.TZ = "Asia/Tokyo";
  });
  afterAll(() => {
    process.env.TZ = anterior;
  });

  it("o fuso simulado está mesmo ativo", () => {
    expect(new Date("2026-03-09T12:00:00Z").getTimezoneOffset()).toBe(-540);
  });

  it("lê hora e data de um instante no horário de Brasília", () => {
    expect(horaNaClinica("2026-03-09T12:00:00Z")).toBe("09:00");
    // 23:30 de domingo em Brasília já é segunda em Tóquio e em UTC.
    expect(dataNaClinica("2026-03-09T02:30:00Z")).toBe("2026-03-08");
    expect(horaNaClinica("2026-03-09T09:00:00-03:00")).toBe("09:00");
  });

  it("monta o instante com o deslocamento da clínica, que a API exige", () => {
    expect(instanteNaClinica("2026-03-09", "09:00")).toBe("2026-03-09T09:00:00-03:00");
    expect(new Date(instanteNaClinica("2026-03-09", "09:00")).toISOString()).toBe(
      "2026-03-09T12:00:00.000Z",
    );
  });

  it("soma a duração da sessão, inclusive virando o dia", () => {
    expect(somarMinutos("2026-03-09T09:00:00-03:00", 50)).toBe("2026-03-09T09:50:00-03:00");
    expect(somarMinutos("2026-03-09T23:30:00-03:00", 60)).toBe("2026-03-10T00:30:00-03:00");
  });

  it("conta semanas e meses como datas puras", () => {
    expect(diaDaSemana("2026-03-09")).toBe(1);
    expect(inicioDaSemana("2026-03-15")).toBe("2026-03-09");
    expect(inicioDaSemana("2026-03-09")).toBe("2026-03-09");
    expect(fimDoMes("2026-02-10")).toBe("2026-02-28");
    expect(textoSemana("2026-03-09", "2026-03-13")).toBe("Semana de 9 a 13 de março de 2026");
    expect(textoSemana("2026-03-30", "2026-04-03")).toBe(
      "Semana de 30 de março a 3 de abril de 2026",
    );
    expect(textoSemana("2026-12-28", "2027-01-02")).toBe(
      "Semana de 28 de dezembro de 2026 a 2 de janeiro de 2027",
    );
  });
});
