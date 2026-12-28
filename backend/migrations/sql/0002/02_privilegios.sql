-- Migração 0002, parte 02_privilegios: quem usa a fila do Procrastinate.
--
-- neurothay_app          API (enfileira na transação da clínica) e worker (o login do worker
--                        é membro de neurothay_app: busca, conclui e repete tarefas).
-- neurothay_auth         enfileira o e-mail de redefinição de senha.
-- neurothay_plataforma   enfileira o convite do primeiro gestor.
--
-- A fila guarda só identificadores (convite_id, clinica_id, token_id), nunca conteúdo
-- (docs/05_arquitetura.md, seção 5.9). Auth e plataforma só incluem tarefas: o INSERT ...
-- RETURNING da função de enfileirar precisa de SELECT, mas nenhum dos dois altera ou apaga.

GRANT USAGE ON SCHEMA procrastinate TO neurothay_app, neurothay_auth, neurothay_plataforma;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA procrastinate FROM PUBLIC;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA procrastinate
    TO neurothay_app, neurothay_auth, neurothay_plataforma;
GRANT USAGE ON TYPE procrastinate_job_status, procrastinate_job_event_type,
    procrastinate_lock_mode, procrastinate_job_to_defer_v2
    TO neurothay_app, neurothay_auth, neurothay_plataforma;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA procrastinate TO neurothay_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA procrastinate TO neurothay_app;

GRANT SELECT, INSERT ON procrastinate_jobs, procrastinate_events
    TO neurothay_auth, neurothay_plataforma;
GRANT USAGE ON SEQUENCE procrastinate_jobs_id_seq, procrastinate_events_id_seq
    TO neurothay_auth, neurothay_plataforma;
