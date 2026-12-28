-- =============================================================================
-- NeuroThay: teste de fumaça do isolamento entre clínicas (RLS)
-- =============================================================================
-- Pré-requisito: docs/banco/schema.sql já aplicado no banco.
-- Execução (como superusuário, só para criar os papéis de teste):
--   psql -v ON_ERROR_STOP=1 -d neurothay -f docs/banco/teste_rls.sql
--
-- Cria papéis de LOGIN comuns (sem superusuário, sem BYPASSRLS), membros de
-- neurothay_app e neurothay_plataforma, e prova que a clínica A não lê, não
-- altera e não referencia dados da clínica B. Tudo roda em uma transação
-- desfeita no final (ROLLBACK): o banco fica como estava.
-- Dados 100% fictícios.
-- Cada verificação imprime "OK n: ..."; qualquer falha aborta com "FALHOU".
-- =============================================================================

\set ON_ERROR_STOP 1
\set QUIET 1
\pset footer off

BEGIN;
SET LOCAL search_path = neurothay;

CREATE ROLE teste_api LOGIN NOSUPERUSER NOBYPASSRLS IN ROLE neurothay_app;
CREATE ROLE teste_plataforma LOGIN NOSUPERUSER NOBYPASSRLS IN ROLE neurothay_plataforma;

-- -----------------------------------------------------------------------------
-- Preparação: a plataforma cria duas clínicas; a API cadastra uma criança em cada.
-- -----------------------------------------------------------------------------
SET ROLE teste_plataforma;
INSERT INTO clinicas (id, nome) VALUES
    ('aaaaaaaa-0000-4000-8000-000000000001', 'Clínica Exemplo Alfa'),
    ('bbbbbbbb-0000-4000-8000-000000000002', 'Clínica Exemplo Beta');

SET ROLE teste_api;

SELECT set_config('app.clinica_id', 'aaaaaaaa-0000-4000-8000-000000000001', true);
INSERT INTO criancas (id, nome, data_nascimento)
    VALUES ('aaaaaaaa-1111-4000-8000-000000000001', 'Criança Exemplo Alfa', '2019-03-10');
INSERT INTO responsaveis (id, nome) VALUES ('aaaaaaaa-2222-4000-8000-000000000001', 'Responsável Exemplo Alfa');

SELECT set_config('app.clinica_id', 'bbbbbbbb-0000-4000-8000-000000000002', true);
INSERT INTO criancas (id, nome, data_nascimento)
    VALUES ('bbbbbbbb-1111-4000-8000-000000000002', 'Lucas F. (fictício)', '2020-07-21');
INSERT INTO responsaveis (id, nome) VALUES ('bbbbbbbb-2222-4000-8000-000000000002', 'Responsável Exemplo Beta');

\echo '--- Verificações ---'

-- 1. Os papéis usados pela aplicação não são superusuário nem ignoram RLS.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles
                WHERE rolname IN ('neurothay_app', 'neurothay_auth', 'neurothay_plataforma', 'teste_api')
                  AND (rolsuper OR rolbypassrls)) THEN
        RAISE EXCEPTION 'FALHOU 1: algum papel da aplicação tem SUPERUSER ou BYPASSRLS';
    END IF;
    RAISE NOTICE 'OK 1: papel atual = %, sem SUPERUSER e sem BYPASSRLS', current_user;
END $$;

-- 2. No contexto da clínica A, só a criança da clínica A aparece.
SELECT set_config('app.clinica_id', 'aaaaaaaa-0000-4000-8000-000000000001', true);
DO $$
DECLARE n int; nome_visto text;
BEGIN
    SELECT count(*), min(nome) INTO n, nome_visto FROM criancas;
    IF n <> 1 OR nome_visto <> 'Criança Exemplo Alfa' THEN
        RAISE EXCEPTION 'FALHOU 2: clínica A enxergou % crianças (%)', n, nome_visto;
    END IF;
    RAISE NOTICE 'OK 2: clínica A lista 1 criança (%)', nome_visto;
END $$;

-- 3. Buscar a criança da clínica B pelo id, direto, devolve vazio.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM criancas WHERE id = 'bbbbbbbb-1111-4000-8000-000000000002') THEN
        RAISE EXCEPTION 'FALHOU 3: clínica A leu a criança da clínica B pelo id';
    END IF;
    RAISE NOTICE 'OK 3: SELECT por id da clínica B retorna 0 linhas';
END $$;

-- 4. Alterar a criança da clínica B não afeta nenhuma linha.
DO $$
DECLARE n int;
BEGIN
    UPDATE criancas SET nome = 'Alterado indevidamente' WHERE id = 'bbbbbbbb-1111-4000-8000-000000000002';
    GET DIAGNOSTICS n = ROW_COUNT;
    IF n <> 0 THEN
        RAISE EXCEPTION 'FALHOU 4: UPDATE alterou % linha(s) da clínica B', n;
    END IF;
    RAISE NOTICE 'OK 4: UPDATE na criança da clínica B alterou 0 linhas';
END $$;

-- 5. Inserir uma linha marcada com a clínica B é recusado pela política (WITH CHECK).
DO $$
BEGIN
    INSERT INTO criancas (clinica_id, nome, data_nascimento)
        VALUES ('bbbbbbbb-0000-4000-8000-000000000002', 'Criança Intrusa', '2018-01-01');
    RAISE EXCEPTION 'FALHOU 5: INSERT com clinica_id de B foi aceito';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'OK 5: INSERT com clinica_id da clínica B recusado (%)', SQLERRM;
END $$;

-- 6. Ligar a criança de A ao responsável de B é barrado pela FK composta (clinica_id, id).
DO $$
BEGIN
    INSERT INTO crianca_responsavel (crianca_id, responsavel_id, parentesco, representante_legal)
        VALUES ('aaaaaaaa-1111-4000-8000-000000000001', 'bbbbbbbb-2222-4000-8000-000000000002', 'mae', true);
    RAISE EXCEPTION 'FALHOU 6: vínculo entre clínicas foi aceito';
EXCEPTION WHEN foreign_key_violation THEN
    RAISE NOTICE 'OK 6: referência cruzada entre clínicas recusada pela FK composta';
END $$;

-- 7. Desligar a RLS na sessão não é permitido para o papel da aplicação.
DO $$
BEGIN
    SET LOCAL row_security = off;
    PERFORM count(*) FROM criancas;
    RAISE EXCEPTION 'FALHOU 7: consulta com row_security=off foi executada';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'OK 7: row_security=off recusado (%)', SQLERRM;
END $$;
SET LOCAL row_security = on;

-- 8. A API não lê segredos de autenticação (sem GRANT).
DO $$
BEGIN
    PERFORM 1 FROM credenciais_usuario LIMIT 1;
    RAISE EXCEPTION 'FALHOU 8: API leu credenciais_usuario';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'OK 8: credenciais_usuario inacessível para a API (%)', SQLERRM;
END $$;

-- 9. A API não apaga fisicamente dados clínicos (sem GRANT DELETE).
DO $$
BEGIN
    DELETE FROM criancas WHERE id = 'aaaaaaaa-1111-4000-8000-000000000001';
    RAISE EXCEPTION 'FALHOU 9: DELETE em criancas foi aceito';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'OK 9: DELETE em criancas recusado (%)', SQLERRM;
END $$;

-- 10. Auditoria: grava na própria clínica; não grava em outra; não altera.
DO $$
BEGIN
    INSERT INTO auditoria (clinica_id, acao, recurso_tipo, recurso_id, crianca_id, resultado)
        VALUES ('aaaaaaaa-0000-4000-8000-000000000001', 'crianca.perfil.ler', 'crianca',
                'aaaaaaaa-1111-4000-8000-000000000001', 'aaaaaaaa-1111-4000-8000-000000000001', 'sucesso');
    BEGIN
        INSERT INTO auditoria (clinica_id, acao, resultado)
            VALUES ('bbbbbbbb-0000-4000-8000-000000000002', 'crianca.perfil.ler', 'sucesso');
        RAISE EXCEPTION 'FALHOU 10: auditoria aceitou evento de outra clínica';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    BEGIN
        UPDATE auditoria SET resultado = 'negado';
        RAISE EXCEPTION 'FALHOU 10: auditoria aceitou UPDATE';
    EXCEPTION WHEN insufficient_privilege THEN NULL;
    END;
    RAISE NOTICE 'OK 10: auditoria grava só na própria clínica e é somente inclusão';
END $$;

-- 11. Histórico de alterações foi gravado pelo gatilho e só mostra a clínica A.
DO $$
DECLARE total int; de_outra int;
BEGIN
    SELECT count(*), count(*) FILTER (WHERE clinica_id <> 'aaaaaaaa-0000-4000-8000-000000000001')
      INTO total, de_outra FROM historico_alteracoes;
    IF total = 0 OR de_outra <> 0 THEN
        RAISE EXCEPTION 'FALHOU 11: histórico visível = %, de outra clínica = %', total, de_outra;
    END IF;
    RAISE NOTICE 'OK 11: % registro(s) de histórico visíveis, todos da clínica A', total;
END $$;

-- 12. Sem clínica definida na transação, nada aparece (falha fechada).
SELECT set_config('app.clinica_id', '', true);
DO $$
DECLARE n_criancas int; n_clinicas int;
BEGIN
    SELECT count(*) INTO n_criancas FROM criancas;
    SELECT count(*) INTO n_clinicas FROM clinicas;
    IF n_criancas <> 0 OR n_clinicas <> 0 THEN
        RAISE EXCEPTION 'FALHOU 12: sem contexto, viu % crianças e % clínicas', n_criancas, n_clinicas;
    END IF;
    RAISE NOTICE 'OK 12: sem app.clinica_id, 0 crianças e 0 clínicas visíveis';
END $$;

-- 13. Clínica B enxerga só o próprio cadastro e a própria criança.
SELECT set_config('app.clinica_id', 'bbbbbbbb-0000-4000-8000-000000000002', true);
DO $$
DECLARE n_clinicas int; nome_visto text;
BEGIN
    SELECT count(*) INTO n_clinicas FROM clinicas;
    SELECT string_agg(nome, ',') INTO nome_visto FROM criancas;
    IF n_clinicas <> 1 OR nome_visto <> 'Lucas F. (fictício)' THEN
        RAISE EXCEPTION 'FALHOU 13: clínica B viu % clínicas e crianças [%]', n_clinicas, nome_visto;
    END IF;
    RAISE NOTICE 'OK 13: clínica B vê 1 clínica e só a própria criança (%)', nome_visto;
END $$;

-- 14. O operador da plataforma não lê dado de criança (sem GRANT).
SET ROLE teste_plataforma;
DO $$
BEGIN
    PERFORM 1 FROM criancas LIMIT 1;
    RAISE EXCEPTION 'FALHOU 14: plataforma leu criancas';
EXCEPTION WHEN insufficient_privilege THEN
    RAISE NOTICE 'OK 14: operador da plataforma sem acesso a criancas (%)', SQLERRM;
END $$;

-- Contraprova: o superusuário (nunca usado pela aplicação) vê as duas clínicas,
-- então os zeros acima vêm da RLS, não de dados ausentes.
RESET ROLE;
\echo '--- Contraprova como superusuário (não usado pela aplicação) ---'
SELECT c.nome AS clinica, count(cr.id) AS criancas
  FROM clinicas c LEFT JOIN criancas cr ON cr.clinica_id = c.id
 WHERE c.id IN ('aaaaaaaa-0000-4000-8000-000000000001', 'bbbbbbbb-0000-4000-8000-000000000002')
 GROUP BY c.nome ORDER BY c.nome;

\echo '--- Todas as verificações passaram; desfazendo os dados de teste ---'
ROLLBACK;
