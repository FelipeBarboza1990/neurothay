-- Migração 0003, parte 01: crianças escolhidas em comunicados de alcance "criancas_selecionadas".
-- Trecho literal de docs/banco/schema.sql (seção 13). Arquivo congelado.

-- Crianças escolhidas pelo autor (o rascunho guarda a escolha; a publicação materializa os
-- destinatários a partir dela).
CREATE TABLE comunicado_criancas (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    clinica_id      uuid NOT NULL DEFAULT app_clinica_id() REFERENCES clinicas (id),
    comunicado_id   uuid NOT NULL,
    crianca_id      uuid NOT NULL,
    UNIQUE (clinica_id, comunicado_id, crianca_id),
    FOREIGN KEY (clinica_id, comunicado_id) REFERENCES comunicados (clinica_id, id),
    FOREIGN KEY (clinica_id, crianca_id) REFERENCES criancas (clinica_id, id)
);

ALTER TABLE comunicado_criancas ENABLE ROW LEVEL SECURITY;
ALTER TABLE comunicado_criancas FORCE ROW LEVEL SECURITY;
CREATE POLICY isolamento_clinica ON comunicado_criancas TO neurothay_app
    USING (clinica_id = app_clinica_id()) WITH CHECK (clinica_id = app_clinica_id());

GRANT SELECT, INSERT ON comunicado_criancas TO neurothay_app;
