# -*- coding: utf-8 -*-
"""Seleção de credencial e contrato SQL com SDK mockado, sem acesso ao Databricks.

Rodar, da raiz do projeto:
    python -m unittest tests.test_autenticacao_databricks -v

Todas as credenciais abaixo são fictícias. O ambiente é isolado e nenhum
WorkspaceClient real é criado, mesmo nos testes de falha de autenticação.

Credencial: token OBO do usuário (cabeçalho do Databricks Apps) -> perfil do CLI -> erro claro.
O cliente é criado a cada comando (sem cache), no primeiro SQL executado, e não ao obter o executor.
Por isso os testes executam um comando antes de verificar qual credencial foi usada.
"""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

from databricks.sdk.service.sql import ExecuteStatementRequestOnWaitTimeout, StatementState

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gravacao_sql as g  # noqa: E402


HOST = "https://workspace-de-teste.invalid"
WAREHOUSE = "warehouse-ficticio"
TOKEN = "token-ficticio-sem-validade"
OUTRO_TOKEN = "outro-token-ficticio"
PERFIL = "perfil-de-teste"


class TestAutenticacaoDatabricks(unittest.TestCase):
    def setUp(self):
        ambiente = mock.patch.dict(os.environ, {"DATABRICKS_HOST": HOST}, clear=True)
        ambiente.start()
        self.addCleanup(ambiente.stop)

        workspace = mock.patch("databricks.sdk.WorkspaceClient")
        self.workspace = workspace.start()
        self.addCleanup(workspace.stop)
        self.cliente = self.workspace.return_value
        self.executar_statement = self.cliente.statement_execution.execute_statement
        self.executar_statement.return_value = SimpleNamespace(
            status=SimpleNamespace(state=StatementState.SUCCEEDED, error=None)
        )

    def _executar_comando(self, perfil=None, token=""):
        """Obtém o executor e roda um comando, o que cria o cliente do Databricks."""
        executar = g.executor_databricks(WAREHOUSE, perfil, token)
        executar("SELECT 1", [])

    def test_token_do_usuario_cria_cliente_com_esse_token(self):
        self._executar_comando(token=TOKEN)

        self.workspace.assert_called_once_with(host=HOST, token=TOKEN, auth_type="pat")
        self.executar_statement.assert_called_once()

    def test_token_do_usuario_prevalece_sobre_perfil_e_oauth_do_ambiente(self):
        os.environ.update({
            "DATABRICKS_CLIENT_ID": "cliente-oauth-ficticio",
            "DATABRICKS_CLIENT_SECRET": "segredo-oauth-ficticio",
            "DATABRICKS_AUTH_TYPE": "oauth-m2m",
        })

        self._executar_comando(PERFIL, TOKEN)

        self.workspace.assert_called_once_with(host=HOST, token=TOKEN, auth_type="pat")

    def test_perfil_sem_token(self):
        self._executar_comando(PERFIL)

        self.workspace.assert_called_once_with(profile=PERFIL)
        self.executar_statement.assert_called_once()

    def test_perfil_com_token_em_branco(self):
        self._executar_comando(PERFIL, " \t\n ")

        self.workspace.assert_called_once_with(profile=PERFIL)

    def test_sem_token_nem_perfil_falha_com_mensagem_clara(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._executar_comando()

        self.assertIn("recarregue a página", str(ctx.exception))
        self.workspace.assert_not_called()
        self.executar_statement.assert_not_called()

    def test_token_em_branco_sem_perfil_falha_sem_criar_cliente(self):
        with self.assertRaises(RuntimeError):
            self._executar_comando(token=" \t\n ")

        self.workspace.assert_not_called()

    def test_variaveis_de_pat_e_segredo_nao_sao_mais_usadas(self):
        os.environ.update({"SENTINELA_DATABRICKS_TOKEN": TOKEN, "SENTINELA_TOKEN_SECRET": "scope/chave"})

        with self.assertRaises(RuntimeError):
            self._executar_comando()

        self.workspace.assert_not_called()
        self.cliente.secrets.get_secret.assert_not_called()

    def test_dois_tokens_diferentes_nao_compartilham_cliente(self):
        self._executar_comando(token=TOKEN)
        self._executar_comando(token=OUTRO_TOKEN)

        self.assertEqual(self.workspace.call_args_list, [
            mock.call(host=HOST, token=TOKEN, auth_type="pat"),
            mock.call(host=HOST, token=OUTRO_TOKEN, auth_type="pat"),
        ])

    def test_consultor_usa_o_token_recebido(self):
        self.executar_statement.return_value = SimpleNamespace(
            status=SimpleNamespace(state=StatementState.SUCCEEDED, error=None),
            result=SimpleNamespace(data_array=[["2026-1"]]))

        linhas = g.consultor_databricks(WAREHOUSE, None, TOKEN)("SELECT 1", [])

        self.assertEqual(linhas, [["2026-1"]])
        self.workspace.assert_called_once_with(host=HOST, token=TOKEN, auth_type="pat")

    def test_threads_das_tabelas_filhas_usam_o_token_recebido(self):
        """gravar_caso grava as filhas em threads, que não enxergam o Streamlit: o token vai no executor."""
        import concurrent.futures
        executar = g.executor_databricks(WAREHOUSE, None, TOKEN)

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            list(pool.map(lambda i: executar("SELECT 1", []), range(3)))

        self.assertEqual(self.workspace.call_count, 3)
        for chamada in self.workspace.call_args_list:
            self.assertEqual(chamada, mock.call(host=HOST, token=TOKEN, auth_type="pat"))

    def test_token_do_usuario_le_o_cabecalho_do_streamlit(self):
        contexto = SimpleNamespace(headers={"X-Forwarded-Access-Token": f" {TOKEN} "})
        with mock.patch("streamlit.context", contexto):
            self.assertEqual(g.token_do_usuario(), TOKEN)

    def test_token_do_usuario_aceita_cabecalho_em_minusculas(self):
        contexto = SimpleNamespace(headers={"x-forwarded-access-token": TOKEN})
        with mock.patch("streamlit.context", contexto):
            self.assertEqual(g.token_do_usuario(), TOKEN)

    def test_token_do_usuario_sem_cabecalho_ou_fora_do_streamlit_e_vazio(self):
        with mock.patch("streamlit.context", SimpleNamespace(headers={})):
            self.assertEqual(g.token_do_usuario(), "")
        self.assertEqual(g.token_do_usuario(), "")  # sem contexto de requisição

    def test_gravar_se_configurado_le_o_token_antes_das_threads(self):
        os.environ["SENTINELA_SQL_WAREHOUSE_ID"] = WAREHOUSE
        with mock.patch.object(g, "token_do_usuario", return_value=TOKEN) as tok, \
                mock.patch.object(g, "gravar_caso") as gravar:
            status, _ = g.gravar_se_configurado(mock.Mock())

        self.assertEqual(status, "ok")
        tok.assert_called_once()
        gravar.assert_called_once()

    def test_gravar_se_configurado_sem_token_nem_perfil_devolve_erro_claro(self):
        os.environ["SENTINELA_SQL_WAREHOUSE_ID"] = WAREHOUSE
        caso = mock.Mock(numero_caso="2026-9")
        with mock.patch.object(g, "gravar_caso", side_effect=lambda c, ex, *a, **k: ex("SELECT 1", [])):
            status, msg = g.gravar_se_configurado(caso)

        self.assertEqual(status, "erro")
        self.assertIn("recarregue a página", msg)

    def test_mensagens_de_permissao_viram_orientacao(self):
        self.assertIn("CAN USE", g.resumir_erro("User is not authorized to use this SQL Endpoint"))
        self.assertIn("GRANT", g.resumir_erro("[INSUFFICIENT_PERMISSIONS] Insufficient privileges"))
        self.assertIn("recarregue", g.resumir_erro("Invalid access token"))

    def test_preserva_warehouse_sql_parametros_e_timeout_do_sdk(self):
        executar = g.executor_databricks(WAREHOUSE, None, TOKEN)
        sql = "SELECT :texto, :quantidade"
        parametros = [
            {"name": "texto", "value": "Texto sintético com 'aspas'"},
            {"name": "quantidade", "value": "2", "type": "INT"},
        ]

        executar(sql, parametros)

        self.executar_statement.assert_called_once()
        args, kwargs = self.executar_statement.call_args
        self.assertEqual(args, ())
        self.assertEqual(kwargs["warehouse_id"], WAREHOUSE)
        self.assertEqual(kwargs["statement"], sql)
        self.assertEqual(kwargs["wait_timeout"], "50s")
        self.assertEqual(kwargs["on_wait_timeout"], ExecuteStatementRequestOnWaitTimeout.CANCEL)
        self.assertEqual(
            [(p.name, p.value, p.type) for p in kwargs["parameters"]],
            [("texto", "Texto sintético com 'aspas'", "STRING"), ("quantidade", "2", "INT")],
        )
        self.assertNotIn("type", parametros[0])  # A conversão não modifica a entrada.

    def test_lista_vazia_de_parametros_continua_enviada_como_none(self):
        self._executar_comando(token=TOKEN)

        self.executar_statement.assert_called_once()
        self.assertIsNone(self.executar_statement.call_args.kwargs["parameters"])


if __name__ == "__main__":
    unittest.main()
