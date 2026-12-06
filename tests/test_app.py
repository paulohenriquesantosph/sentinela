# -*- coding: utf-8 -*-
"""Testes da interface (app.py) com o AppTest do Streamlit — sem navegador.

Rodar, da raiz do projeto:
    ./venv/bin/python -m unittest tests.test_app -v
Cobre: navegação, os 5 tipos de caso, validação de obrigatórios, sócios (PJ), responsável legal
(Under 18), rubrica NuInvest, gênero ambíguo, preenchimento por IA (servidor fake) e o Banco.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

import gravacao_sql  # noqa: E402
import pdf_dossie  # noqa: E402
from core import ArmazenamentoLocal, TIPOS_CASO  # noqa: E402
from tests.test_ia import FakeLLM  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(RAIZ, "app.py")


class BaseApp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="sentinela_app_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        p = mock.patch.dict(os.environ, {"SENTINELA_DATA_DIR": self.dir})
        p.start()
        self.addCleanup(p.stop)
        st.cache_resource.clear()
        st.cache_data.clear()
        self.store = ArmazenamentoLocal(self.dir)

    def app(self) -> AppTest:
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        return at

    def clicar(self, at, key):
        if key == "ia_preencher" and any(w.key == "ia_mc_conta" for w in at.text_input) \
                and not at.text_input(key="ia_mc_conta").value:
            at.text_input(key="ia_mc_conta").set_value("10/01/2020")  # a data de abertura da conta é obrigatória
            at.run()
        at.button(key=key).click().run()
        self.assertFalse(at.exception, [e.value for e in at.exception])

    def confirmar(self, at):
        """Passo "O que o Sentinela entendeu": abre o formulário preenchido."""
        if at.session_state.tela == "preenchimento_ia" and any(b.key == "ia_abrir" for b in at.button):
            self.clicar(at, "ia_abrir")

    def ir_para_formulario(self, at, indice_tipo):
        self.clicar(at, "home_novo")
        self.clicar(at, f"tipo_{indice_tipo}")
        self.clicar(at, "modo_manual")
        self.assertEqual(at.session_state.tela, "formulario")

    @staticmethod
    def preencher(at, **campos):
        for chave, valor in campos.items():
            widget = next((w for w in (at.text_input, at.text_area, at.selectbox) if _tem(w, chave)), None)
            assert widget is not None, f"campo {chave} não encontrado"
            widget(key=chave).set_value(valor)
        at.run()

    def preencher_bloco3(self, at):
        self.preencher(at, f_data_conta="10/01/2020", f_periodo="01/04/2026 até 30/09/2026", f_tot_cred="R$500.000,00", f_tot_deb="R$500.000,00",
                       f_tot_cp_cred="63", f_tot_cp_deb="52")


def _html(at) -> str:
    """Todo o HTML emitido na tela, já sem escape (&quot; etc.)."""
    import html
    return html.unescape(" ".join(h.proto.body for h in at.get("html")))


def _tem(colecao, chave):
    try:
        colecao(key=chave)
        return True
    except KeyError:
        return False


class TestNavegacao(BaseApp):
    def test_home_tipo_modo_e_voltar(self):
        at = self.app()
        self.assertEqual(at.session_state.tela, "home")
        self.clicar(at, "home_novo")
        self.assertEqual(at.session_state.tela, "escolher_tipo")
        self.assertTrue(at.button(key="tipo_nupay").disabled)  # NuPay (em construção): só para registro
        self.assertEqual(at.button(key="tipo_nupay").label, "NuPay (em construção)")
        self.assertNotIn("NuPay", " ".join(TIPOS_CASO))
        self.clicar(at, "tipo_voltar")
        self.assertEqual(at.session_state.tela, "home")
        self.clicar(at, "home_novo")
        self.clicar(at, "tipo_0")
        self.assertEqual(at.session_state.tela, "modo_preenchimento")
        self.assertEqual(at.session_state.tipo_caso_novo, "Pessoa Física (PF)")
        self.clicar(at, "modo_voltar")
        self.assertEqual(at.session_state.tela, "escolher_tipo")

    def test_banco_vazio_e_sem_resultado(self):
        at = self.app()
        self.clicar(at, "home_banco")
        self.assertEqual(at.session_state.tela, "banco")
        self.clicar(at, "banco_tudo")
        self.assertEqual(at.session_state.tela, "banco_completo")
        self.assertIn("Nenhum dossiê salvo", _html(at))
        self.clicar(at, "banco_inicio")
        self.assertEqual(at.session_state.tela, "banco")
        at.text_input(key="banco_termo").set_value("CASO-00000000")
        self.clicar(at, "banco_buscar")
        self.assertIn('Nenhum caso encontrado com o número, nome do cliente ou e-mail do analista "CASO-00000000"',
                      _html(at))


class TestGerarDossie(BaseApp):
    def gerar(self, at):
        self.clicar(at, "gerar_dossie")
        return at.session_state.gerado_numero

    def test_validacao_lista_o_que_falta(self):
        at = self.app()
        self.ir_para_formulario(at, 0)
        self.assertIsNone(self.gerar(at))
        faltando = " ".join(at.session_state.erros_form)
        for campo in ("Nome do Cliente", "Idade", "Renda Presumida", "Período", "Total de Créditos"):
            self.assertIn(campo, faltando)
        self.assertEqual(self.store.listar_indice(), [])

    def test_pf_gera_grava_e_abre_no_banco(self):
        at = self.app()
        self.ir_para_formulario(at, 0)
        self.preencher(at, f_fator="Transfer In", f_sentenca="Alerta por volume incompatível.",
                       f_nome="João Paulo Carvalho Dias", f_idade="28", f_cidade="São Paulo/SP", f_renda="R$1.200,00",
                       f_evasao="Rápida Evasão", f_data_conta="10/01/2026")
        self.preencher_bloco3(at)
        self.clicar(at, "add_cred")
        self.assertEqual(len(at.session_state["L_cred"]), 1)
        rid = at.session_state["L_cred"][0]
        self.preencher(at, **{f"r_cred_{rid}_nome": "Marcos Vinícius Andrade", f"r_cred_{rid}_pct": "14%",
                              f"r_cred_{rid}_valor": "R$70.000,00", f"r_cred_{rid}_ntrans": "23"})
        numero = self.gerar(at)
        self.assertTrue(numero and numero.startswith("2026-"), numero)
        caso = self.store.carregar_caso(numero)
        self.assertEqual(caso.nome_cliente, "João Paulo Carvalho Dias")
        self.assertEqual(caso.genero, "M")
        self.assertEqual(caso.contrapartes_credito[0].nome, "Marcos Vinícius Andrade")
        self.assertAlmostEqual(sum(caso.timeline_creditos), 500000, places=2)
        self.assertTrue(self.store.carregar_pdf(numero).startswith(b"%PDF"))
        # abrir pelo Banco
        self.clicar(at, "ver_dossie_gerado")
        self.assertEqual(at.session_state.tela, "dossie")
        self.assertEqual(len(at.tabs), 3)
        self.clicar(at, "dossie_voltar_btn")
        self.assertEqual(at.session_state.tela, "formulario")
        self.assertEqual(at.text_input(key="f_nome").value, "João Paulo Carvalho Dias")  # formulário restaurado

    def test_pj_com_socio(self):
        at = self.app()
        self.ir_para_formulario(at, 1)
        self.preencher(at, f_empresa="Padaria Estrela Ltda", f_emp_fat="R$80.000,00")
        self.preencher_bloco3(at)
        self.clicar(at, "add_so")
        rid = at.session_state["L_so"][0]
        self.preencher(at, **{f"r_so_{rid}_nome": "Maria Souza", f"r_so_{rid}_pep": "Sim"})
        numero = self.gerar(at)
        caso = self.store.carregar_caso(numero)
        self.assertTrue(caso.eh_pj())
        self.assertEqual(caso.socios[0].nome, "Maria Souza")

    def test_under18_e_nuinvest_e_cripto(self):
        for indice, tipo in ((2, "Cripto"), (3, "NuInvest"), (4, "Under 18")):
            at = self.app()
            self.ir_para_formulario(at, indice)
            self.preencher(at, f_nome="Pedro Henrique Lima", f_idade="16", f_renda="R$500,00")
            if tipo == "Under 18":
                self.preencher(at, f_rep_nome="Ana Lima", f_rep_renda="R$3.000,00")
            self.preencher_bloco3(at)
            numero = self.gerar(at)
            caso = self.store.carregar_caso(numero)
            self.assertEqual(caso.tipo_caso, tipo)
            self.assertEqual(caso.rubrica(), "AML NuInvest" if tipo == "NuInvest" else "AML Nupag")
            if tipo == "Under 18":
                self.assertEqual(caso.rep_nome, "Ana Lima")

    def test_genero_ambiguo_pede_resposta(self):
        at = self.app()
        self.ir_para_formulario(at, 0)
        self.preencher(at, f_nome="Alex Silva", f_idade="30", f_renda="R$2.000,00")
        self.preencher_bloco3(at)
        self.assertIsNone(self.gerar(at))
        self.assertIn("Gênero do cliente", " ".join(at.session_state.erros_form))
        at.selectbox(key="f_genero").set_value("Feminino").run()
        numero = self.gerar(at)
        self.assertEqual(self.store.carregar_caso(numero).genero, "F")


class TestResolucaoEAvaliacao(BaseApp):
    def caso_gerado(self, indice_tipo=0):
        at = self.app()
        self.ir_para_formulario(at, indice_tipo)
        self.preencher(at, f_nome="João Paulo Carvalho Dias", f_idade="28", f_renda="R$1.200,00")
        self.preencher_bloco3(at)
        self.clicar(at, "gerar_dossie")
        numero = at.session_state.gerado_numero
        self.clicar(at, "ver_dossie_gerado")
        return at, numero

    def abrir_caso(self, n):
        """Outra sessão (outro grupo) abrindo o mesmo caso."""
        at = self.app()
        at.session_state.tela = "dossie"
        at.session_state.caso_selecionado = n
        at.run()
        return at

    def test_um_unico_salvar_na_resolucao_trava_so_na_tela_e_nao_grava_no_banco(self):
        at, n = self.caso_gerado()
        chaves = [b.key for b in at.button]
        self.assertEqual([k for k in chaves if k.startswith(f"salvar_{n}_") or k.startswith(f"editar_{n}_")], [])
        self.assertIn("Clique em salvar só depois de conferir", _html(at))
        self.assertIn("nada é gravado no banco", _html(at))
        at.text_area(key=f"res_{n}_parecer").set_value("Parecer do analista.").run()
        at.selectbox(key=f"res_{n}_diligencia").set_value("Cancelar").run()
        self.clicar(at, f"salvar_caso_{n}")
        rasc = at.session_state.rascunhos[n]  # guardado só na sessão, para gerar o PDF
        self.assertEqual((rasc["parecer_final"], rasc["diligencia"]), ("Parecer do analista.", "Cancelar"))
        self.assertTrue(rasc["resolucao_bloqueada_em"])
        self.assertEqual(set(rasc["resolucao_salva_em"]), {"parecer", "alineas", "jurisprudencias", "razoes_clear",
                                                           "razoes_cancelamento", "diligencia"})
        self.assertTrue(at.text_area(key=f"res_{n}_parecer").disabled)
        self.assertIn("Baixar Resolução do Caso via PDF", [e.proto.label for e in at.get("download_button")])
        # nada foi para o banco: o caso gravado continua sem Resolução
        c = self.store.carregar_caso(n)
        self.assertEqual((c.parecer_final, c.diligencia, c.resolucao_bloqueada_em), ("", "", ""))
        self.assertEqual(self.store.listar_indice()[0]["diligencia"], "Pendente")
        # reabrir libera a edição
        self.clicar(at, f"reabrir_{n}")
        self.assertFalse(at.text_area(key=f"res_{n}_parecer").disabled)
        self.assertFalse(at.session_state.rascunhos[n]["resolucao_bloqueada_em"])

    def test_diligencia_tem_a_opcao_escalar_para_o_mlro(self):
        for indice, tipo in ((0, "PF"), (2, "Cripto"), (3, "NuInvest")):  # a caixa é a mesma em todos os tipos
            with self.subTest(tipo=tipo):
                at, n = self.caso_gerado(indice)
                caixa = at.selectbox(key=f"res_{n}_diligencia")
                self.assertIn("Escalar para o MLRO", caixa.options)
                self.assertEqual(caixa.options[-1], "Escalar para o MLRO")  # as quatro anteriores continuam
                self.assertEqual(len(caixa.options), 6)  # "Selecione" + 5 diligências
                caixa.set_value("Escalar para o MLRO").run()
                self.clicar(at, f"salvar_caso_{n}")
                self.assertEqual(at.session_state.rascunhos[n]["diligencia"], "Escalar para o MLRO")
                self.assertIn("Escalar para o MLRO", _html(at))  # selo da diligência
                self.assertNotIn("Diligência pendente", _html(at))

    def test_dois_grupos_no_mesmo_caso_nao_se_misturam(self):
        at1, n = self.caso_gerado()
        at2 = self.abrir_caso(n)
        at1.text_area(key=f"res_{n}_parecer").set_value("Parecer do grupo 1.").run()
        self.clicar(at1, f"salvar_caso_{n}")
        at2.text_area(key=f"res_{n}_parecer").set_value("Parecer do grupo 2.").run()
        self.clicar(at2, f"salvar_caso_{n}")
        self.assertEqual(at1.session_state.rascunhos[n]["parecer_final"], "Parecer do grupo 1.")
        self.assertEqual(at2.session_state.rascunhos[n]["parecer_final"], "Parecer do grupo 2.")
        self.assertEqual(self.store.carregar_caso(n).parecer_final, "")
        # um terceiro acesso ao caso original abre em branco
        at3 = self.abrir_caso(n)
        self.assertEqual(at3.text_area(key=f"res_{n}_parecer").value, "")
        self.assertFalse(at3.text_area(key=f"res_{n}_parecer").disabled)
        # e a avaliação de um grupo também não aparece para o outro
        self.clicar(at1, f"salvar_av_{n}")
        self.assertTrue(at1.session_state.rascunhos[n]["scorecard_salvo_em"])
        self.assertEqual(at2.session_state.rascunhos[n]["scorecard_salvo_em"], "")

    def test_cache_do_pdf_nao_mistura_os_grupos(self):
        """O cache de PDF é compartilhado entre as sessões: cada grupo recebe o PDF do que digitou."""
        at1, n = self.caso_gerado()
        at2 = self.abrir_caso(n)
        st.cache_data.clear()
        gerados = []
        original = pdf_dossie.gerar_pdf
        with mock.patch.object(pdf_dossie, "gerar_pdf", side_effect=lambda c, e="completo", g=None: (
                gerados.append((e, c.parecer_final)), original(c, e))[1]):
            at1.text_area(key=f"res_{n}_parecer").set_value("Parecer do grupo 1.").run()
            self.clicar(at1, f"salvar_caso_{n}")
            at2.text_area(key=f"res_{n}_parecer").set_value("Parecer do grupo 2.").run()
            self.clicar(at2, f"salvar_caso_{n}")
        self.assertIn(("resolucao", "Parecer do grupo 1."), gerados)
        self.assertIn(("resolucao", "Parecer do grupo 2."), gerados)  # não veio do cache do outro grupo
        self.assertIn(("completo", "Parecer do grupo 2."), gerados)

    def test_pdf_completo_sai_com_o_que_esta_na_tela(self):
        at, n = self.caso_gerado()
        at.text_area(key=f"res_{n}_parecer").set_value("Parecer único do grupo.").run()
        self.clicar(at, f"salvar_caso_{n}")
        at.text_area(key=f"av_{n}_feedback").set_value("Feedback do grupo.").run()
        gerados = []
        st.cache_data.clear()  # o PDF é guardado em cache por (caso, aba, conteúdo): força gerar de novo
        original = pdf_dossie.gerar_pdf
        with mock.patch.object(pdf_dossie, "gerar_pdf", side_effect=lambda c, e="completo", g=None: (
                gerados.append((e, c.parecer_final, c.scorecard_feedback)), original(c, e))[1]):
            at.run()
        self.assertIn(("completo", "Parecer único do grupo.", "Feedback do grupo."), gerados)

    def test_ordem_dos_botoes_e_pdf_completo_so_na_avaliacao(self):
        for indice, tipo in ((0, "PF"), (2, "Cripto"), (3, "NuInvest")):
            with self.subTest(tipo=tipo):
                at, n = self.caso_gerado(indice)
                chaves = [b.key for b in at.button]
                # salvar -> PDF da Resolução (abaixo do salvar) -> avaliação -> Voltar ao Sentinela
                self.assertEqual(chaves.index(f"dl_res_off_{n}"), chaves.index(f"salvar_caso_{n}") + 1)
                self.assertLess(chaves.index(f"dl_res_off_{n}"), chaves.index(f"salvar_av_{n}"))
                self.assertLess(chaves.index(f"salvar_av_{n}"), chaves.index("dossie_voltar_btn"))
                self.assertEqual(chaves[-1], "dossie_voltar_btn")
                self.assertEqual(sum(1 for k in chaves if k.startswith("dl_completo_")), 0)  # download_button não é "button"
                html = _html(at)
                self.assertEqual(html.count("Baixar PDF Completo (3 Abas)"), 0)
                rotulos = [e.proto.label for e in at.get("download_button")]
                self.assertEqual(rotulos.count("Baixar PDF Completo (3 Abas)"), 1)
                self.assertNotIn("⬇ PDF completo (3 abas)", rotulos)

    def test_anexos_so_no_caso_cripto(self):
        at, n = self.caso_gerado(0)
        self.assertNotIn(f"res_{n}_anexos", [w.key for w in at.text_area])
        self.assertNotIn("Anexos", _html(at))
        at, n = self.caso_gerado(2)
        self.assertEqual(self.store.carregar_caso(n).tipo_caso, "Cripto")
        self.assertIn("Anexos", _html(at))
        campo = at.text_area(key=f"res_{n}_anexos")
        self.assertIn("Informe se você irá anexar algum documento e qual para este caso "
                      "(apenas a descrição e um anexo por linha)", campo.placeholder)
        chaves = [w.key for w in at.text_area]
        self.assertIn(f"res_{n}_anexos", chaves)

    def test_anexos_salvar_travar_e_pdf(self):
        at, n = self.caso_gerado(2)
        at.text_area(key=f"res_{n}_anexos").set_value("Extrato da exchange\nComprovante de residência\n\n").run()
        self.clicar(at, f"salvar_caso_{n}")
        rasc = at.session_state.rascunhos[n]
        self.assertEqual(rasc["anexos"].strip().splitlines()[:2], ["Extrato da exchange", "Comprovante de residência"])
        self.assertTrue(rasc["resolucao_bloqueada_em"])
        self.assertEqual(set(rasc["resolucao_salva_em"]), {"parecer", "alineas", "jurisprudencias", "razoes_clear",
                                                           "razoes_cancelamento", "anexos", "diligencia"})
        self.assertTrue(at.text_area(key=f"res_{n}_anexos").disabled)
        self.assertEqual(self.store.carregar_caso(n).anexos, "")  # nada gravado no banco
        self.assertIn("Baixar Resolução do Caso via PDF", [e.proto.label for e in at.get("download_button")])

    def test_avaliacao_nota_por_categoria_e_so_na_tela(self):
        at, n = self.caso_gerado()
        from opcoes import SCORECARD_NUPAG
        cc, bc, bi = SCORECARD_NUPAG[0], SCORECARD_NUPAG[1], SCORECARD_NUPAG[3]
        for cat, qtd in ((cc, 2), (bc, 1), (bi, 1)):
            for i in range(qtd):
                at.checkbox(key=f"av_{n}_{cat['categoria']}_{i}").check()
        at.run()
        self.assertIn("70%", _html(at))
        at.text_area(key=f"av_{n}_feedback").set_value("Faltou detalhar os saques.").run()
        self.clicar(at, f"salvar_av_{n}")
        rasc = at.session_state.rascunhos[n]
        self.assertEqual(len(rasc["scorecard_drivers_marcados"]), 4)
        self.assertEqual(rasc["scorecard_feedback"], "Faltou detalhar os saques.")
        self.assertTrue(rasc["scorecard_salvo_em"])
        self.assertTrue(at.button(key=f"bloq_av_{n}").disabled)
        self.assertTrue(at.checkbox(key=f"av_{n}_{cc['categoria']}_0").disabled)
        self.assertIn("70%", _html(at))
        c = self.store.carregar_caso(n)  # nada foi para o banco
        self.assertEqual((c.scorecard_drivers_marcados, c.scorecard_feedback, c.scorecard_salvo_em), ([], "", ""))
        self.clicar(at, f"reabrir_av_{n}")
        self.assertFalse(at.session_state.rascunhos[n]["scorecard_salvo_em"])
        self.assertEqual(at.button(key=f"salvar_av_{n}").label, "Salvar Avaliação")


class TestManual(BaseApp):
    def test_menu_do_manual_tem_as_oito_secoes_macros_e_o_roteiro_da_calibracao(self):
        import manual
        at = self.app()
        at.session_state.tela = "manual"
        at.run()
        radio = at.radio(key="manual_secao")
        self.assertEqual(len(radio.options), 8)
        # o rótulo leva uma barra invertida depois do número (senão o Markdown o transforma em lista)
        self.assertTrue(radio.options[0].replace("\\", "").startswith("1. Sentinela PLD"))
        self.assertTrue(radio.options[-1].endswith("Formato Sugerido de Calibração - Sentinela PLD"))
        esperado = {
            1: "Sentinela PLD: o que é?", 2: "Validando um Caso Antes de Adicionar ao Sentinela",
            3: "Fluxo de Telas do Sentinela", 4: "Como criar um caso do zero",
            5: "Como criar um caso via instruções automáticas", 6: "Resumo das Movimentações",
            7: "Sugestões de Macros (comandos automáticos)", 8: "Formato Sugerido de Calibração - Sentinela PLD"}
        for i, (opcao, _) in enumerate(manual.MENU, 1):
            at.radio(key="manual_secao").set_value(opcao).run()
            self.assertFalse(at.exception)
            self.assertIn(esperado[i].lower(), _html(at).lower(), opcao)
            if i == 2:
                for trecho in ("validado com o IC4 do seu time", "nota 100", "sem necessidade de calibração com o IC4 da unit"):
                    self.assertIn(trecho.lower(), " ".join(_html(at).lower().split()).replace("<b>", "").replace("</b>", ""))
            if i == 6:
                corpo = _html(at)
                for trecho in ("Informações do KYC do cliente", "Resumo das Movimentações", "Timeline de transações",
                               "Marque os atalhos", "Rápida Evasão"):
                    self.assertIn(trecho, corpo)
            if i == 7:
                corpo = _html(at)
                for trecho in ("Comando Detalhado", "Comando Simplista", "Comando Simplista 2", "repasses nos mesmos dias",
                               "valores bastante fracionados", "Abertura da conta:"):
                    self.assertIn(trecho, corpo)
                self.assertNotIn("Boletos", corpo)
        corpo = _html(at)  # a seção 8 traz o roteiro da calibração
        for trecho in ("5 minutos", "11 minutos", "10 minutos", "Gabarito e Comentários Finais",
                       "sentinela-2093534396923660.aws.databricksapps.com", "divididos em 2 grupos aleatórios",
                       "nada da resolução nem da avaliação fica gravado no banco"):
            self.assertIn(trecho.lower(), corpo.lower())

    def test_todo_passo_do_manual_tem_o_seu_print(self):
        import manual
        usados = set()
        for _, partes in manual.MENU:
            for _, passos in partes:
                for titulo, texto, imagem in passos:
                    self.assertTrue(imagem and (manual.IMAGENS_DIR / imagem).is_file(), f"sem print: {titulo}")
                    usados.add(imagem)
        self.assertGreaterEqual(len(usados), 30)
        self.assertFalse(list(manual.IMAGENS_DIR.parent.glob("videos/*.gif")), "os GIFs antigos foram trocados pelos prints")

    def test_manual_mostra_passos_numerados_com_print(self):
        at = self.app()
        at.session_state.tela = "manual"
        at.run()
        at.radio(key="manual_secao").set_value(
            "5. Como Criar um Caso via Instruções Automáticas").run()
        self.assertIn("Passo a passo com prints", _html(at))
        self.assertIn("O que o Sentinela entendeu", _html(at))
        self.assertGreaterEqual(len(at.get("imgs")), 10)


class TestHome(BaseApp):
    def test_home_tem_links_do_manual_e_do_feedback(self):
        at = self.app()
        links = [(e.proto.label, e.proto.url) for e in at.get("link_button")]
        self.assertEqual(links, [("Formulário de Feedback e Sugestões", "https://forms.gle/z6sdUZawYvgf4fn3A")])
        self.assertIn("home_manual", [b.key for b in at.button])


class TestIA(BaseApp):
    def test_preenchimento_automatico_leva_ao_formulario_com_dados(self):
        fake = FakeLLM()
        self.addCleanup(fake.fechar)
        env = {"ANTHROPIC_API_KEY": "x", "ANTHROPIC_BASE_URL": fake.url, "SENTINELA_LLM_FORMATO": "openai",
               "SENTINELA_LLM_MODELO": "fake"}
        with mock.patch.dict(os.environ, env):
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, "tipo_0")
            self.clicar(at, "modo_auto")
            # campos obrigatórios do analista
            self.clicar(at, "ia_preencher")
            self.assertIn("Preencha", at.session_state.ia_erro)
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta por volume incompatível.")
            at.text_area(key="ia_kyc").set_value("Cliente João Paulo Carvalho Dias, renda R$1.200,00, R$500 mil.")
            at.text_area(key="ia_mov").set_value("Saques de R$90.000,00 em 38 saques.")
            at.run()
            self.clicar(at, "ia_preencher")
            self.confirmar(at)
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
            # a IA nunca preenche os campos do analista: continuam os digitados
            self.assertEqual(at.text_input(key="f_fator").value, "Transfer In")
            self.assertEqual(at.text_input(key="f_nome").value, "João Paulo Carvalho Dias")
            self.assertEqual(len(at.session_state["L_cred"]), 5)
            self.assertEqual(len(at.session_state["L_deb"]), 5)
            self.assertEqual(len(at.session_state["L_ar"]), 6)
            self.assertEqual(len(at.session_state["L_om"]), 1)
            self.assertIn("Abril R$160.000,00", at.text_area(key="f_mudanca").value)
            self.clicar(at, "gerar_dossie")
            self.assertTrue(at.session_state.gerado_numero)

    def test_tela_tem_tres_caixas_e_envia_separado(self):
        fake = FakeLLM()
        self.addCleanup(fake.fechar)
        env = {"ANTHROPIC_API_KEY": "x", "ANTHROPIC_BASE_URL": fake.url, "SENTINELA_LLM_FORMATO": "openai",
               "SENTINELA_LLM_MODELO": "fake"}
        with mock.patch.dict(os.environ, env):
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, "tipo_0")
            self.clicar(at, "modo_auto")
            chaves = [t.key for t in at.text_area]
            self.assertTrue({"ia_kyc", "ia_mov", "ia_comp"} <= set(chaves))
            self.assertNotIn("ia_resumo", chaves)
            self.assertNotIn("ia_outras", chaves)
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta por volume incompatível.")
            self.clicar(at, "ia_preencher")  # nenhuma das três preenchida
            self.assertIn("pelo menos uma", at.session_state.ia_erro)
            at.text_area(key="ia_kyc").set_value("KYC-AAAA cliente João")
            at.text_area(key="ia_mov").set_value("MOV-BBBB créditos de R$500 mil")
            at.text_area(key="ia_comp").set_value("COMP-CCCC arredondamento")
            at.run()
            self.clicar(at, "ia_preencher")
            self.confirmar(at)
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
            self.assertEqual(len(fake.requisicoes), 1)
            msg = fake.requisicoes[0][2]["messages"][1]["content"]
            for rotulo in ("INFORMAÇÕES DO KYC DO CLIENTE", "INFORMAÇÕES DAS MOVIMENTAÇÕES DO CLIENTE",
                           "INFORMAÇÕES DOS COMPORTAMENTOS DO CLIENTE"):
                self.assertIn(rotulo, msg)

    def test_atalhos_de_comportamento_e_tela_de_confirmacao(self):
        fake = FakeLLM()
        self.addCleanup(fake.fechar)
        env = {"ANTHROPIC_API_KEY": "x", "ANTHROPIC_BASE_URL": fake.url, "SENTINELA_LLM_FORMATO": "openai",
               "SENTINELA_LLM_MODELO": "fake"}
        with mock.patch.dict(os.environ, env):
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, "tipo_0")
            self.clicar(at, "modo_auto")
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta.")
            at.text_area(key="ia_kyc").set_value("Nome: Ana Lima\nIdade: 30 anos\nPEP: não")
            at.checkbox(key="ia_at_fragmentacao").set_value(True)
            at.selectbox(key="ia_evasao").set_value("Só Créditos (Sem Débitos)")
            at.run()
            self.clicar(at, "ia_preencher")
            # as frases dos atalhos vão na caixa de Comportamentos enviada à IA
            msg = fake.requisicoes[0][2]["messages"][1]["content"]
            self.assertIn("Houve fragmentação.", msg)
            self.assertIn("Só créditos, sem débitos.", msg)
            # confirmação: ainda na tela, mostrando o que foi entendido, sem abrir o formulário
            self.assertEqual(at.session_state.tela, "preenchimento_ia")
            self.assertTrue(any(b.key == "ia_abrir" for b in at.button))
            texto = " ".join(e.proto.body for e in at.get("html"))
            self.assertIn("Nome: Ana Lima", texto)
            self.assertIn("Idade: 30", texto)
            self.assertIn("PEP: Não", texto)
            self.assertIn("Fragmentação: Sim", texto)
            self.assertIn("Só Créditos", texto)
            # voltar e editar mantém o texto e volta ao botão de preencher
            self.clicar(at, "ia_editar")
            self.assertTrue(any(b.key == "ia_preencher" for b in at.button))
            self.assertEqual(at.text_area(key="ia_kyc").value, "Nome: Ana Lima\nIdade: 30 anos\nPEP: não")
            self.clicar(at, "ia_preencher")
            self.clicar(at, "ia_abrir")
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
            self.assertEqual(at.text_input(key="f_nome").value, "Ana Lima")
            self.assertEqual(at.selectbox(key="f_evasao").value, "Só Créditos (Sem Débitos)")

    def _preparar_pix_ia(self, fake):
        env = {"ANTHROPIC_API_KEY": "x", "ANTHROPIC_BASE_URL": fake.url, "SENTINELA_LLM_FORMATO": "openai",
               "SENTINELA_LLM_MODELO": "fake"}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        at = self.app()
        self.clicar(at, "home_novo")
        self.clicar(at, "tipo_0")
        self.clicar(at, "modo_auto")
        at.text_input(key="ia_fator").set_value("Transfer In")
        at.text_area(key="ia_sentenca").set_value("Alerta.")
        at.text_area(key="ia_kyc").set_value("Nome: Ana Lima\nIdade: 30 anos")
        return at

    def _linhas_pix(self, at):
        ids = at.session_state["L_pxia"]
        return ids, lambda r, c: at.session_state[f"r_pxia_{r}_{c}"]

    def test_marcador_pix_abre_campos_e_grava_uma_mensagem_por_item(self):
        fake = FakeLLM()
        self.addCleanup(fake.fechar)
        at = self._preparar_pix_ia(fake)
        self.assertFalse(any(k.startswith("r_pxia_") for k in at.session_state.filtered_state))  # fechado
        at.checkbox(key="ia_at_pix").set_value(True)
        at.run()
        ids, v = self._linhas_pix(at)
        self.assertEqual(len(ids), 1)  # abre com uma linha (lado + mensagens)
        at.session_state[f"r_pxia_{ids[0]}_cd"] = "Créditos"
        at.session_state[f"r_pxia_{ids[0]}_txt"] = "arroz (2), feijão (5)"
        self.clicar(at, "add_pxia")
        ids, v = self._linhas_pix(at)
        self.assertEqual(len(ids), 2)
        at.session_state[f"r_pxia_{ids[1]}_cd"] = "Débitos"
        at.session_state[f"r_pxia_{ids[1]}_txt"] = "aluguel (3)"
        at.run()
        self.clicar(at, "ia_preencher")
        self.confirmar(at)
        self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
        self.assertEqual(at.selectbox(key="f_pix").value, "Sim")
        ids = at.session_state["L_px"]
        linhas = [(at.session_state[f"r_px_{r}_cd"], at.session_state[f"r_px_{r}_qtd"],
                   at.session_state[f"r_px_{r}_msg"]) for r in ids]
        self.assertEqual(linhas, [("Créditos", "2", "arroz"), ("Créditos", "5", "feijão"), ("Débitos", "3", "aluguel")])

    def test_marcador_pix_sem_quantidade_entre_parenteses_nao_chama_a_ia(self):
        fake = FakeLLM()
        self.addCleanup(fake.fechar)
        at = self._preparar_pix_ia(fake)
        at.checkbox(key="ia_at_pix").set_value(True)
        at.run()
        ids, _ = self._linhas_pix(at)
        at.session_state[f"r_pxia_{ids[0]}_txt"] = "arroz, feijão, compras"
        at.run()
        self.clicar(at, "ia_preencher")
        self.assertEqual(at.session_state.tela, "preenchimento_ia")
        self.assertIn("Mensagens Pix, linha 1 (Créditos)", at.session_state.ia_erro)
        self.assertEqual(len(fake.requisicoes), 0)

    def test_marcador_pix_desligado_nao_exige_nada_e_nao_altera_o_pix(self):
        fake = FakeLLM()
        self.addCleanup(fake.fechar)
        at = self._preparar_pix_ia(fake)
        self.clicar(at, "ia_preencher")
        self.confirmar(at)
        self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
        self.assertEqual(at.session_state["L_px"] if "L_px" in at.session_state else [], [])

    def test_erro_da_ia_aparece_na_tela(self):
        fake = FakeLLM()
        self.addCleanup(fake.fechar)
        fake.roteiro = [(401, {"error": "nao autorizado"})]
        env = {"ANTHROPIC_API_KEY": "x", "ANTHROPIC_BASE_URL": fake.url, "SENTINELA_LLM_FORMATO": "openai"}
        with mock.patch.dict(os.environ, env):
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, "tipo_0")
            self.clicar(at, "modo_auto")
            at.text_input(key="ia_fator").set_value("A")
            at.text_area(key="ia_sentenca").set_value("B")
            at.text_area(key="ia_kyc").set_value("C")
            at.run()
            self.clicar(at, "ia_preencher")
            self.assertEqual(at.session_state.tela, "preenchimento_ia")
            self.assertIn("401", at.session_state.ia_erro)


class TestGravacaoNaBase(BaseApp):
    """Ao GERAR o dossiê ele é gravado na base de casos (usr.sentinela_aml); Resolução e Avaliação não gravam."""

    def _fake(self, falhar_em=None):
        class Fake:
            def __init__(self):
                self.comandos = []
                self.falhar_em = falhar_em

            def __call__(self, sql, parametros):
                self.comandos.append((sql, parametros))
                if self.falhar_em and self.falhar_em in sql:
                    raise gravacao_sql.ErroGravacao("warehouse indisponível")
        return Fake()

    def _gerar(self, at):
        self.ir_para_formulario(at, 0)
        self.preencher(at, f_nome="João Paulo Carvalho Dias", f_idade="28", f_renda="R$1.200,00")
        self.preencher_bloco3(at)
        self.clicar(at, "gerar_dossie")
        return at.session_state.gerado_numero

    def test_gera_e_grava_so_o_dossie(self):
        fake = self._fake()
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "executor_databricks", return_value=fake):
            at = self.app()
            numero = self._gerar(at)
            self.assertTrue(numero)
            self.assertIn("INTO usr.sentinela_aml.casos ", fake.comandos[0][0])
            linhas = json.loads(fake.comandos[0][1][0]["value"])
            self.assertEqual((linhas[0]["numero_caso"], linhas[0]["tipo_caso"], linhas[0]["nome_cliente"]),
                             (numero, "Pessoa Física (PF)", "João Paulo Carvalho Dias"))
            self.assertIn("gravado também na base de casos (usr.sentinela_aml)", _html(at))
            n = len(fake.comandos)
            # Resolução e Avaliação NÃO gravam nada
            self.clicar(at, "ver_dossie_gerado")
            at.text_area(key=f"res_{numero}_parecer").set_value("Parecer.").run()
            self.clicar(at, f"salvar_caso_{numero}")
            self.assertEqual(len(fake.comandos), n)
            self.assertEqual(at.session_state.rascunhos[numero]["parecer_final"], "Parecer.")  # só na tela
            self.assertEqual(self.store.carregar_caso(numero).parecer_final, "")  # nem nos arquivos

    def test_botao_do_dossie_mostra_o_que_esta_na_base(self):
        fake = self._fake()
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "executor_databricks", return_value=fake):
            at = self.app()
            numero = self._gerar(at)
            caso_base = self.store.carregar_caso(numero)
            caso_base.nome_cliente = "Nome vindo da base"
            consultar = mock.Mock(return_value=[[json.dumps(caso_base.to_dict(), ensure_ascii=False)]])
            with mock.patch.object(gravacao_sql, "consultor_databricks", return_value=consultar):
                self.clicar(at, "ver_dossie_gerado")
            self.assertEqual(consultar.call_args[0][1][0]["value"], numero)
            html = _html(at)
            self.assertIn("Nome vindo da base", html)
            self.assertIn("Dossiê lido da base de casos (usr.sentinela_aml)", " ".join(c.value for c in at.caption))

    def test_dossie_cai_para_os_arquivos_se_a_base_falhar(self):
        fake = self._fake()
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "executor_databricks", return_value=fake):
            at = self.app()
            numero = self._gerar(at)
            with mock.patch.object(gravacao_sql, "consultor_databricks", side_effect=RuntimeError("sem acesso")):
                self.clicar(at, "ver_dossie_gerado")
            self.assertIn("Não foi possível ler o dossiê da base de casos (sem acesso)",
                          " ".join(w.value for w in at.warning))
            self.assertIn("João Paulo Carvalho Dias", _html(at))

    def test_banco_completo_lista_os_casos_da_base(self):
        fake = self._fake()
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "executor_databricks", return_value=fake):
            at = self.app()
            numero = self._gerar(at)
        linhas = [["2026-SO-NA-BASE", "Maria da Base", "Cripto", "2099-01-01T10:00:00"],
                  [numero, "João Paulo Carvalho Dias", "Pessoa Física (PF)", "2026-10-05T10:00:00"]]
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "consultor_databricks", return_value=lambda sql, p: linhas):
            at = self.app()
            at.session_state.tela = "banco"
            at.run()
            self.clicar(at, "banco_tudo")
            chaves = [b.key for b in at.button]
            self.assertIn("abrir_2026-SO-NA-BASE", chaves)
            self.assertEqual(chaves.count(f"abrir_{numero}"), 1)  # sem duplicar o que está nos dois lugares

    def test_banco_completo_pagina_de_10_em_10_e_mostra_so_numero_e_nome(self):
        linhas = [[f"2026-{n}", f"Cliente {n}", "Cripto", f"2026-10-{n:02d}T10:00:00"] for n in range(1, 26)]
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "consultor_databricks", return_value=lambda sql, p: linhas):
            at = self.app()
            at.session_state.tela = "banco"
            at.run()
            self.clicar(at, "banco_tudo")
            abrir = lambda: [b for b in at.button if (b.key or "").startswith("abrir_")]  # noqa: E731
            self.assertEqual(len(abrir()), 10)
            self.assertEqual(abrir()[0].label, "2026-25  —  Cliente 25")  # mais recente primeiro
            for b in abrir():
                self.assertNotIn("Pendente", b.label)
                self.assertNotIn("CRIPTO", b.label.upper())
            self.assertIn("Página 1 de 3", _html(at))
            self.assertTrue(at.button(key="banco_anterior").disabled)
            self.clicar(at, "banco_proxima")
            self.assertEqual(abrir()[0].label, "2026-15  —  Cliente 15")
            self.clicar(at, "banco_proxima")
            self.assertEqual(len(abrir()), 5)
            self.assertTrue(at.button(key="banco_proxima").disabled)
            self.assertIn("Página 3 de 3", _html(at))
            self.clicar(at, "banco_anterior")
            self.assertIn("Página 2 de 3", _html(at))
            self.clicar(at, "banco_inicio")
            self.assertEqual(at.session_state.tela, "banco")
            self.clicar(at, "banco_tudo")
            self.assertIn("Página 1 de 3", _html(at))  # abre sempre na primeira página

    def test_abrir_caso_do_banco_completo_volta_para_a_mesma_pagina(self):
        linhas = [[f"2026-{n}", f"Cliente {n}", "Cripto", f"2026-10-{n:02d}T10:00:00"] for n in range(1, 26)]
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "consultor_databricks", return_value=lambda sql, p: linhas), \
                mock.patch.object(gravacao_sql, "carregar_se_configurado", return_value=("erro", None, "x")):
            at = self.app()
            at.session_state.tela = "banco"
            at.run()
            self.clicar(at, "banco_tudo")
            self.clicar(at, "banco_proxima")
            self.clicar(at, "abrir_2026-15")
            self.assertEqual(at.session_state.tela, "dossie")
            self.assertEqual(at.session_state.dossie_voltar, "banco_completo")
            self.assertEqual(at.session_state.banco_pagina, 1)

    def test_busca_por_numero_encontra_caso_que_so_esta_na_base(self):
        linhas = [["2026-SO-NA-BASE", "Maria da Base", "Cripto", "2099-01-01T10:00:00"]]
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "consultor_databricks", return_value=lambda sql, p: linhas):
            at = self.app()
            at.session_state.tela = "banco"
            at.run()
            at.text_input(key="banco_termo").set_value("so-na").run()
            self.clicar(at, "banco_buscar")
            self.assertIn("abrir_2026-SO-NA-BASE", [b.key for b in at.button])

    def test_busca_por_nome_do_cliente_e_por_email_do_analista(self):
        linhas = [["2026-7", "Maria da Base", "Cripto", "2099-01-01T10:00:00", "ana.souza@empresa.com"],
                  ["2026-8", "Joao Outro", "PF", "2099-01-02T10:00:00", "bruno@empresa.com"]]
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "consultor_databricks", return_value=lambda sql, p: linhas):
            for termo, esperado in (("maria da", ["abrir_2026-7"]), ("ANA.SOUZA@", ["abrir_2026-7"]),
                                    ("bruno@empresa", ["abrir_2026-8"]), ("2026-", ["abrir_2026-7", "abrir_2026-8"])):
                at = self.app()
                at.session_state.tela = "banco"
                at.run()
                at.text_input(key="banco_termo").set_value(termo).run()
                self.clicar(at, "banco_buscar")
                abertos = sorted(b.key for b in at.button if b.key.startswith("abrir_"))
                self.assertEqual(abertos, esperado, termo)

    def test_email_do_analista_vai_para_o_caso_o_dossie_e_o_indice_nos_dois_modos(self):
        import dossie_html
        with mock.patch.dict(os.environ, {"SENTINELA_ANALISTA_EMAIL": "Ana.Souza@Empresa.com"}):
            for i in range(5):
                at = self.app()
                self.ir_para_formulario(at, i)
                if i == 1:
                    self.preencher(at, f_empresa="Padaria Estrela Ltda", f_emp_fat="R$80.000,00")
                else:
                    self.preencher(at, f_nome="Pedro Henrique Lima", f_idade="30", f_renda="R$2.000,00")
                if i == 4:
                    self.preencher(at, f_rep_nome="Ana Lima", f_rep_renda="R$3.000,00")
                self.preencher_bloco3(at)
                self.clicar(at, "gerar_dossie")
                n = at.session_state.gerado_numero
                caso = self.store.carregar_caso(n)
                self.assertEqual(caso.analista_email, "ana.souza@empresa.com")
                self.assertIn("ana.souza@empresa.com", dossie_html.secao_alerta(caso))
                self.assertIn(n, [x["numero_caso"] for x in self.store.buscar_por_numero("ana.souza")])
        d = {"kyc": {}, "movimentacoes": {"periodo": "01/04/2026 até 30/06/2026", "totalCredito": "R$1.000,00"}}
        with mock.patch.dict(os.environ, {"SENTINELA_ANALISTA_EMAIL": "bruno@empresa.com"}), \
                mock.patch("ia.extrair_dados_do_texto", return_value=d):
            at = self.app()
            self.clicar(at, "home_novo"); self.clicar(at, "tipo_3"); self.clicar(at, "modo_auto")
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta.")
            at.text_area(key="ia_kyc").set_value("Movimentou R$1.000,00. Preencha apenas o que eu informei.")
            at.run()
            self.clicar(at, "ia_preencher"); self.confirmar(at)
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
            self.clicar(at, "gerar_dossie")
            self.assertEqual(self.store.carregar_caso(at.session_state.gerado_numero).analista_email, "bruno@empresa.com")

    def test_quantidade_de_reportes_so_com_ultimo_reporte_de_um_em_diante(self):
        import dossie_html
        ULT = "05/03/2026 - fracionamento de valores"
        # manual: o campo da quantidade só aparece com o último reporte preenchido; então é obrigatório (1 em diante)
        at = self.app()
        self.ir_para_formulario(at, 0)
        self.assertEqual([t for t in at.text_input if t.key == "f_qtd_reportes"], [])
        at.text_input(key="f_ultimo_reporte").set_value(ULT); at.run()
        self.assertEqual(len([t for t in at.text_input if t.key == "f_qtd_reportes"]), 1)
        for qtd, ok in (("", False), ("abc", False), ("-1", False), ("0", False), ("4", True)):
            at = self.app()
            self.ir_para_formulario(at, 0)
            self.preencher(at, f_nome="Pedro Henrique Lima", f_idade="30", f_renda="R$2.000,00",
                           f_ultimo_reporte=ULT)
            at.run()
            self.preencher(at, f_qtd_reportes=qtd)
            self.preencher_bloco3(at)
            self.clicar(at, "gerar_dossie")
            n = at.session_state.gerado_numero
            self.assertEqual(bool(n), ok, (qtd, at.session_state.erros_form))
            if n:
                caso = self.store.carregar_caso(n)
                self.assertEqual(caso.comp_qtd_reportes_anteriores, qtd)
                self.assertEqual(caso.comp_data_ultimo_reporte, ULT)
                self.assertIn("Quantidade de reportes anteriores", dossie_html.secao_thundera(caso))
        # automático: o campo só aparece com o último reporte; a quantidade vale e passa ao formulário e ao dossiê
        d = {"kyc": {}, "movimentacoes": {"periodo": "01/04/2026 até 30/06/2026", "totalCredito": "R$1.000,00"}}
        with mock.patch("ia.extrair_dados_do_texto", return_value=d):
            for qtd, ok in (("x", False), ("0", False), ("2", True)):
                at = self.app()
                self.clicar(at, "home_novo"); self.clicar(at, "tipo_0"); self.clicar(at, "modo_auto")
                at.text_input(key="ia_fator").set_value("Transfer In")
                at.text_area(key="ia_sentenca").set_value("Alerta.")
                at.text_area(key="ia_kyc").set_value("Movimentou R$1.000,00. Preencha apenas o que eu informei.")
                at.run()
                self.assertEqual([t for t in at.text_input if t.key == "ia_qtd_reportes"], [])
                at.text_input(key="ia_mc_conta").set_value("10/01/2020")
                at.text_input(key="ia_ultimo_reporte").set_value(ULT)
                at.run()
                at.text_input(key="ia_qtd_reportes").set_value(qtd)
                at.run()
                at.button(key="ia_preencher").click().run()
                self.confirmar(at)
                self.assertEqual(at.session_state.tela == "formulario", ok, (qtd, at.session_state.ia_erro))
                if ok:
                    self.assertEqual(at.text_input(key="f_qtd_reportes").value, "2")
                    self.clicar(at, "gerar_dossie")
                    self.assertEqual(self.store.carregar_caso(at.session_state.gerado_numero).comp_qtd_reportes_anteriores, "2")
                else:
                    self.assertIn("Quantidade de reportes anteriores", at.session_state.ia_erro)

    def test_abertura_da_conta_escrita_no_kyc_preenche_o_campo_e_nao_vai_para_outras_informacoes(self):
        d = {"kyc": {"outrasInformacoes": "Conta aberta em 10/01/2020"},
             "movimentacoes": {"periodo": "01/04/2026 até 30/06/2026", "totalCredito": "R$1.000,00"}}
        with mock.patch("ia.extrair_dados_do_texto", return_value=d):
            at = self.app()
            self.clicar(at, "home_novo"); self.clicar(at, "tipo_0"); self.clicar(at, "modo_auto")
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta.")
            at.text_area(key="ia_kyc").set_value("Movimentou R$1.000,00.\nAbertura da conta: 10/01/2020")
            at.run()  # o campo da tela fica em branco: vale a data escrita no KYC
            at.button(key="ia_preencher").click().run()
            self.confirmar(at)
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
            self.assertEqual(at.text_input(key="f_data_conta").value, "10/01/2020")
            self.assertNotIn("Conta aberta", at.session_state.f_outras_info if "f_outras_info" in at.session_state else "")

    def test_metrica_de_tempo_e_modo_so_no_banco_nunca_no_dossie(self):
        import dossie_html
        import esquema_sql
        d = {"kyc": {}, "movimentacoes": {"periodo": "01/04/2026 até 30/06/2026", "totalCredito": "R$1.000,00"}}
        with mock.patch("ia.extrair_dados_do_texto", return_value=d):
            # manual: o relógio é lido ao escolher o modo e ao gerar
            at = self.app()
            self.ir_para_formulario(at, 0)
            self.preencher(at, f_nome="Pedro Henrique Lima", f_idade="30", f_renda="R$2.000,00")
            self.preencher_bloco3(at)
            self.clicar(at, "gerar_dossie")
            n = at.session_state.gerado_numero
            caso = self.store.carregar_caso(n)
            self.assertEqual(caso.modo_preenchimento, "Manual")
            self.assertTrue(caso.tempo_preenchimento_seg.isdigit(), caso.tempo_preenchimento_seg)
            self.assertNotIn("preenchimento", dossie_html.secao_alerta(caso).lower())
            html = _html(at)
            self.assertNotIn("Tempo de preenchimento", html)
            self.assertNotIn("tempo_preenchimento", html)
        # automático
        at = self.app()
        self.clicar(at, "home_novo"); self.clicar(at, "tipo_0"); self.clicar(at, "modo_auto")
        self.assertEqual(at.session_state["_modo_caso"], "Automático")
        self.assertTrue(at.session_state["_inicio_caso"])
        with mock.patch("ia.extrair_dados_do_texto", return_value=d):
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta.")
            at.text_area(key="ia_kyc").set_value("Movimentou R$1.000,00. Preencha apenas o que eu informei.")
            at.run()
            self.clicar(at, "ia_preencher"); self.confirmar(at)
            self.clicar(at, "gerar_dossie")
        caso = self.store.carregar_caso(at.session_state.gerado_numero)
        self.assertEqual(caso.modo_preenchimento, "Automático")
        self.assertTrue(caso.tempo_preenchimento_seg.isdigit())
        self.assertIsNone(at.session_state["_inicio_caso"])  # zera ao gerar: o próximo caso conta de novo
        # banco: vira INT em `casos` e fica fora das views por tipo
        linha = gravacao_sql.linhas_do_caso(caso)["casos"][0]
        self.assertEqual(linha["modo_preenchimento"], "Automático")
        self.assertIsInstance(linha["tempo_preenchimento_seg"], int)
        for v, (_t, grupo) in esquema_sql.VIEWS.items():
            self.assertNotIn("tempo_preenchimento_seg", esquema_sql.colunas_da_view(grupo))
            self.assertNotIn("modo_preenchimento", esquema_sql.colunas_da_view(grupo))

    def test_banco_completo_cai_para_os_arquivos_se_a_base_falhar(self):
        fake = self._fake()
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "executor_databricks", return_value=fake):
            at = self.app()
            numero = self._gerar(at)
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "consultor_databricks", side_effect=RuntimeError("sem acesso")):
            at = self.app()
            at.session_state.tela = "banco"
            at.run()
            self.clicar(at, "banco_tudo")
            self.assertIn(f"abrir_{numero}", [b.key for b in at.button])
            self.assertIn("Não foi possível consultar a base de casos (sem acesso)",
                          " ".join(w.value for w in at.warning))

    def test_sem_a_variavel_nada_e_enviado(self):
        with mock.patch.dict(os.environ, {}), mock.patch.object(gravacao_sql, "executor_databricks") as exe:
            os.environ.pop("SENTINELA_SQL_WAREHOUSE_ID", None)
            at = self.app()
            self.assertTrue(self._gerar(at))
            exe.assert_not_called()
            self.assertTrue(any("NÃO foi gravado na base de casos" in i.value for i in at.info))
            self.assertNotIn("gravado também na base de casos", _html(at))

    def test_falha_nao_derruba_o_dossie_e_permite_tentar_de_novo(self):
        fake = self._fake(falhar_em="INTO usr.sentinela_aml.casos ")
        with mock.patch.dict(os.environ, {"SENTINELA_SQL_WAREHOUSE_ID": "wh1"}), \
                mock.patch.object(gravacao_sql, "executor_databricks", return_value=fake):
            at = self.app()
            numero = self._gerar(at)
            self.assertTrue(numero)
            self.assertTrue(self.store.carregar_caso(numero))  # o dossiê continua salvo no Banco de Dossiês
            avisos = " ".join(w.value for w in at.warning)
            self.assertIn("não foi possível gravá-lo na base de casos", avisos)
            self.assertIn("regravar_sql", [b.key for b in at.button])
            n = len(fake.comandos)
            fake.falhar_em = None
            self.clicar(at, "regravar_sql")
            nova = fake.comandos[n:]
            self.assertTrue(nova[0][0].startswith("DELETE"))  # limpa o que tenha entrado antes
            self.assertIn("gravado também na base de casos", _html(at))


class TestTimelineBancariaNoFormulario(BaseApp):
    def _formulario(self, indice_tipo=0):
        at = self.app()
        self.ir_para_formulario(at, indice_tipo)
        if indice_tipo == 1:  # PJ
            self.preencher(at, f_empresa="Padaria Estrela Ltda", f_emp_fat="R$80.000,00")
        else:
            self.preencher(at, f_nome="Pedro Henrique Lima", f_idade="31", f_renda="R$3.000,00")
        self.preencher(at, f_data_conta="10/01/2020", f_periodo="01/04/2026 até 30/06/2026", f_tot_cred="R$500.000,00", f_tot_deb="R$40.000,00",
                       f_tot_cp_cred="63", f_tot_cp_deb="52")
        return at

    def test_opcoes_em_todos_os_tipos(self):
        esperadas = ["—", "Rápida Evasão", "Sem Rápida Evasão", "Só Créditos (Sem Débitos)",
                     "Só Débitos (Sem Créditos)"]
        for indice in range(5):
            at = self._formulario(indice)
            self.assertEqual(at.selectbox(key="f_evasao").options, esperadas, indice)

    def test_modos_desenham_so_o_que_existe(self):
        casos = (("Só Créditos (Sem Débitos)", 500000, 0), ("Só Débitos (Sem Créditos)", 0, 40000))
        for modo, esp_c, esp_d in casos:
            with self.subTest(modo=modo):
                at = self._formulario()
                at.selectbox(key="f_evasao").set_value(modo).run()
                self.clicar(at, "gerar_grafico")
                tl = at.session_state.timeline
                self.assertEqual((round(sum(tl["cred"])), round(sum(tl["deb"]))), (esp_c, esp_d))
                self.clicar(at, "gerar_dossie")
                caso = self.store.carregar_caso(at.session_state.gerado_numero)
                self.assertEqual(caso.comp_evasao, modo)
                self.assertEqual((round(sum(caso.timeline_creditos)), round(sum(caso.timeline_debitos))), (esp_c, esp_d))
                bloco = _html(at).split("Timeline de Transferências")[1]
                for proibido in ("Só Créditos", "Só Débitos", "Evasão Parcial"):
                    self.assertNotIn(proibido, bloco)

    def test_evasao_parcial_nao_e_mais_oferecida(self):
        at = self._formulario()
        self.assertFalse([o for o in at.selectbox(key="f_evasao").options if "Parcial" in o])
        at.selectbox(key="f_evasao").set_value("Rápida Evasão").run()
        self.assertNotIn("Evasão Parcial", _html(at))


class TestTimelineCriptoNoFormulario(BaseApp):
    def _formulario(self, indice_tipo):
        at = self.app()
        self.ir_para_formulario(at, indice_tipo)
        self.preencher(at, f_nome="Pedro Henrique Lima", f_idade="31", f_renda="R$3.000,00")
        self.preencher(at, f_data_conta="10/01/2020", f_periodo="01/04/2026 até 30/06/2026", f_tot_cred="R$500.000,00", f_tot_deb="R$500.000,00",
                       f_tot_cp_cred="63", f_tot_cp_deb="52")
        return at

    def _add_cripto(self, at, info):
        self.clicar(at, "add_om")
        rid = at.session_state["L_om"][0]
        at.selectbox(key=f"r_om_{rid}_tipo").set_value("Criptomoedas")
        at.text_area(key=f"r_om_{rid}_info").set_value(info).run()

    def test_so_aparece_no_cripto_e_com_montante(self):
        at = self._formulario(2)  # Cripto
        self.assertNotIn("f_evasao_cripto", [w.key for w in at.selectbox])
        self.assertIn("adicione em Outras movimentações", _html(at))
        self._add_cripto(at, "Enviou R$200.000,00 para exchange")
        self.assertIn("f_evasao_cripto", [w.key for w in at.selectbox])
        self.assertEqual(at.selectbox(key="f_evasao_cripto").options,
                         ["—", "Rápida Evasão", "Sem Rápida Evasão", "Só Créditos (Sem Débitos)",
                          "Só Débitos (Sem Créditos)"])
        # PF e NuInvest não têm o campo, mesmo com cripto em Outras movimentações
        for indice in (0, 3):
            at2 = self._formulario(indice)
            self._add_cripto(at2, "Enviou R$200.000,00 para exchange")
            self.assertNotIn("f_evasao_cripto", [w.key for w in at2.selectbox], indice)

    def test_sem_montante_na_descricao_nao_habilita(self):
        at = self._formulario(2)
        self._add_cripto(at, "Enviou para exchange, sem valor")
        self.assertNotIn("f_evasao_cripto", [w.key for w in at.selectbox])

    def test_gera_grafico_e_o_dossie_guarda_a_serie(self):
        at = self._formulario(2)
        self._add_cripto(at, "Enviou R$200.000,00 para exchange")
        at.selectbox(key="f_evasao_cripto").set_value("Rápida Evasão").run()
        self.clicar(at, "gerar_grafico_cripto")
        self.assertEqual(round(sum(at.session_state.timeline_cripto["cred"])), 200000)
        self.clicar(at, "gerar_dossie")
        numero = at.session_state.gerado_numero
        self.assertTrue(numero, at.session_state.erros_form)
        caso = self.store.carregar_caso(numero)
        self.assertEqual(caso.comp_evasao_cripto, "Rápida Evasão")
        self.assertEqual(round(sum(caso.timeline_cripto_creditos)), 200000)
        self.assertIn("Timeline de Transferências — Criptomoedas", _html(at))
        self.assertNotIn("Rápida Evasão", _html(at).split("Timeline de Transferências — Criptomoedas")[1])

    def test_modos_de_um_lado_so_desenham_o_lado_escolhido(self):
        for modo, lado_cheio, lado_vazio in (("Só Créditos (Sem Débitos)", "cred", "deb"),
                                             ("Só Débitos (Sem Créditos)", "deb", "cred")):
            with self.subTest(modo=modo):
                at = self._formulario(2)
                self._add_cripto(at, "Enviou R$200.000,00 para exchange")
                at.selectbox(key="f_evasao_cripto").set_value(modo).run()
                self.clicar(at, "gerar_grafico_cripto")
                tl = at.session_state.timeline_cripto
                self.assertEqual(round(sum(tl[lado_cheio])), 200000)
                self.assertEqual(sum(tl[lado_vazio]), 0)
                self.clicar(at, "gerar_dossie")
                caso = self.store.carregar_caso(at.session_state.gerado_numero)
                self.assertEqual(caso.comp_evasao_cripto, modo)
                cheio = caso.timeline_cripto_creditos if lado_cheio == "cred" else caso.timeline_cripto_debitos
                vazio = caso.timeline_cripto_debitos if lado_cheio == "cred" else caso.timeline_cripto_creditos
                self.assertEqual((round(sum(cheio)), sum(vazio)), (200000, 0))
                html = _html(at)
                self.assertNotIn("Só Créditos", html.split("Timeline de Transferências — Criptomoedas")[1])
                self.assertNotIn("Só Débitos", html.split("Timeline de Transferências — Criptomoedas")[1])


    def test_automatico_marca_a_evasao_pelo_texto(self):
        d = {"kyc": {"nome": "Ana Lima"}, "movimentacoes": {"periodo": "01/04/2026 até 30/06/2026",
                                                              "totalCredito": "R$1.000,00"},
             "outrasMovimentacoes": [{"tipo": "Criptomoedas", "info": "Recebeu R$300.000,00 em cripto e enviou em seguida"}]}
        with mock.patch("ia.extrair_dados_do_texto", return_value=d):
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, "tipo_2")
            self.clicar(at, "modo_auto")
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta.")
            at.text_area(key="ia_kyc").set_value("Cliente cripto.")
            at.text_area(key="ia_mov").set_value("Cripto: R$300.000,00, enviou em seguida.")
            at.run()
            self.clicar(at, "ia_preencher")
            self.confirmar(at)
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
            self.assertEqual(at.selectbox(key="f_evasao_cripto").value, "Rápida Evasão")


class TestIAPerguntasKYC(BaseApp):
    def _dados(self):
        return {"kyc": {"nome": "Ana Lima", "idade": "30", "cidadeEstado": "",
                        "regiaoRisco": "Sim", "pep": "Sim", "tipoPep": "PEP Titular", "midiaNegativa": "Sim"},
                "movimentacoes": {"periodo": "01/04/2026 até 30/06/2026", "totalCredito": "R$1.000,00",
                                  "totalDebito": "R$900,00"}}

    def test_pergunta_o_que_faltou_e_preenche_o_formulario(self):
        with mock.patch("ia.extrair_dados_do_texto", return_value=self._dados()):
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, "tipo_0")
            self.clicar(at, "modo_auto")
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta.")
            at.text_area(key="ia_kyc").set_value("Ana, região de risco, PEP e mídia negativa.")
            at.run()
            self.clicar(at, "ia_preencher")
            # ficou na tela, perguntando só o que faltou (o tipo de PEP já veio)
            self.assertEqual(at.session_state.tela, "preenchimento_ia")
            chaves = [w.key for w in at.text_input if w.key.startswith("ia_kyc_")]
            self.assertEqual(sorted(chaves), ["ia_kyc_cidade_estado", "ia_kyc_descricao_pep",
                                              "ia_kyc_midia_negativa_detalhe"])
            self.assertEqual([w.key for w in at.selectbox if w.key.startswith("ia_kyc_")],
                             ["ia_kyc_tipo_regiao_risco"])
            # sem responder, não avança
            self.clicar(at, "ia_preencher")
            self.assertEqual(at.session_state.tela, "preenchimento_ia")
            self.assertIn("Cidade/Estado", at.session_state.ia_erro)
            at.text_input(key="ia_kyc_cidade_estado").set_value("Tabatinga/AM")
            at.selectbox(key="ia_kyc_tipo_regiao_risco").set_value("Região de Fronteira")
            at.text_input(key="ia_kyc_descricao_pep").set_value("Vereadora, carência até 2028")
            at.text_input(key="ia_kyc_midia_negativa_detalhe").set_value("g1.com/x, 10/05/2026, G1")
            at.run()
            self.clicar(at, "ia_preencher")
            self.confirmar(at)
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
            self.assertEqual(at.text_input(key="f_cidade").value, "Tabatinga/AM")
            self.assertEqual(at.selectbox(key="f_regiao").value, "Sim")
            self.assertEqual(at.selectbox(key="f_tipo_regiao").value, "Região de Fronteira")
            self.assertEqual(at.selectbox(key="f_pep").value, "Sim")
            self.assertEqual(at.text_input(key="f_desc_pep").value, "Vereadora, carência até 2028")
            self.assertEqual(at.text_input(key="f_midia_d").value, "g1.com/x, 10/05/2026, G1")

    def test_pergunta_detalhes_das_contrapartes(self):
        d = {"kyc": {"nome": "Ana Lima", "idade": "30"},
             "movimentacoes": {"periodo": "01/04/2026 até 30/06/2026", "totalCredito": "R$1.000,00",
                               "totalDebito": "R$900,00",
                               "contrapartesCredito": [
                                   {"tipo": "Pessoa Física", "nome": "João", "porcentagem": "20%", "pep": "Sim"},
                                   {"tipo": "Pessoa Física", "nome": "", "porcentagem": "10%", "pep": "Sim"}]}}
        with mock.patch("ia.extrair_dados_do_texto", return_value=d):
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, "tipo_0")
            self.clicar(at, "modo_auto")
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta.")
            at.text_area(key="ia_kyc").set_value("Duas contrapartes de crédito são PEP.")
            at.run()
            self.clicar(at, "ia_preencher")
            self.assertEqual(at.session_state.tela, "preenchimento_ia")
            self.assertEqual(sorted(w.key for w in at.text_input if w.key.startswith("ia_kyc_")),
                             ["ia_kyc_cp__cred__0__pep_detalhe", "ia_kyc_cp__cred__1__pep_detalhe"])
            at.text_input(key="ia_kyc_cp__cred__0__pep_detalhe").set_value("Vereador, carência até 2028")
            at.text_input(key="ia_kyc_cp__cred__1__pep_detalhe").set_value("Secretária estadual")
            at.run()
            self.clicar(at, "ia_preencher")
            self.confirmar(at)
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
            rids = at.session_state["L_cred"]
            self.assertEqual(len(rids), 2)
            self.assertEqual(at.text_input(key=f"r_cred_{rids[0]}_pep_d").value, "Vereador, carência até 2028")
            self.assertEqual(at.text_input(key=f"r_cred_{rids[1]}_pep_d").value, "Secretária estadual")


    def test_pj_pede_dados_da_empresa_e_pergunta_socios(self):
        d = {"kyc": {"nomeEmpresa": "Padaria Estrela", "dataAbertura": "01/02/2020", "ramoAtividade": "Padaria",
                     "porte": "ME", "faturamentoPresumido": "R$80.000,00", "endereco": "Rua A, 10",
                     "presencaOnline": "Sim", "fachadaEmpresa": "Sim",
                     "socios": [{"nome": "Maria", "pep": "Sim", "tipoPep": "PEP Titular"},
                                {"nome": "", "pep": "Sim", "tipoPep": "PEP Titular", "descricaoPep": "Prefeito"}]},
             "movimentacoes": {"periodo": "01/04/2026 até 30/06/2026", "totalCredito": "R$1.000,00",
                               "totalDebito": "R$900,00"}}
        with mock.patch("ia.extrair_dados_do_texto", return_value=d):
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, "tipo_1")
            self.clicar(at, "modo_auto")
            self.assertIn("Presença Online", _html(at))  # instrução com os dados da PJ
            self.assertIn("Caso PJ — dados do sócio", _html(at))  # e com os dados do sócio
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta.")
            at.text_area(key="ia_kyc").set_value(
                "Padaria Estrela, aberta em 01/02/2020, ramo Padaria, porte ME, faturamento R$80.000,00, Rua A, 10, "
                "com presença online e fachada. Dois sócios PEP: Maria e outro sem nome.")
            at.run()
            self.clicar(at, "ia_preencher")
            self.assertEqual(at.session_state.tela, "preenchimento_ia")
            self.assertEqual([w.key for w in at.text_input if w.key.startswith("ia_kyc_")],
                             ["ia_kyc_so__0__descricao_pep"])
            at.text_input(key="ia_kyc_so__0__descricao_pep").set_value("Vereadora")
            at.run()
            self.clicar(at, "ia_preencher")
            self.confirmar(at)
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
            self.assertEqual(at.selectbox(key="f_pres_online").value, "Sim")
            self.assertEqual(at.selectbox(key="f_fachada").value, "Sim")
            self.assertFalse([w for w in at.text_input if w.key in ("f_pres_online_d", "f_fachada_d")])
            rids = at.session_state["L_so"]
            self.assertEqual(at.text_input(key=f"r_so_{rids[0]}_desc_pep").value, "Vereadora")
            self.assertEqual(at.text_input(key=f"r_so_{rids[1]}_desc_pep").value, "Prefeito")


    def test_perguntas_e_mudanca_em_todos_os_tipos_de_caso(self):
        d = {"kyc": {"nome": "Ana Lima", "idade": "30", "cidadeEstado": "Fortaleza/CE", "nomeEmpresa": "Padaria Estrela"},
             "movimentacoes": {"periodo": "01/04/2026 até 30/06/2026", "totalCredito": "R$1.000,00",
                               "totalDebito": "R$900,00",
                               "contrapartesCredito": [{"tipo": "Pessoa Física", "nome": "João", "porcentagem": "20%",
                                                        "pep": "Sim"}]}}
        for indice in range(5):  # PF, PJ, Cripto, NuInvest, Under 18
            with self.subTest(tipo=indice), mock.patch("ia.extrair_dados_do_texto", return_value=d):
                at = self.app()
                self.clicar(at, "home_novo")
                self.clicar(at, f"tipo_{indice}")
                self.clicar(at, "modo_auto")
                at.text_input(key="ia_fator").set_value("Transfer In")
                at.text_area(key="ia_sentenca").set_value("Alerta.")
                at.text_area(key="ia_kyc").set_value("Contraparte PEP. Houve mudança de comportamento.")
                at.run()
                # a mudança de comportamento pergunta valor e data de abertura/último reporte, em qualquer tipo
                self.assertEqual(sorted(w.key for w in at.text_input if w.key.startswith("ia_mc_")),
                                 ["ia_mc_conta", "ia_mc_valor"])
                at.text_input(key="ia_mc_conta").set_value("10/01/2025")
                at.text_input(key="ia_data").set_value("15/06/2026")
                at.run()
                self.clicar(at, "ia_preencher")
                self.assertEqual(at.session_state.tela, "preenchimento_ia", at.session_state.ia_erro)
                self.assertEqual([w.key for w in at.text_input if w.key.startswith("ia_kyc_")],
                                 ["ia_kyc_cp__cred__0__pep_detalhe"])
                at.text_input(key="ia_kyc_cp__cred__0__pep_detalhe").set_value("Vereador")
                at.run()
                self.clicar(at, "ia_preencher")
                self.confirmar(at)
                self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
                self.assertEqual(len(at.text_area(key="f_mudanca").value.splitlines()), 6)


    def test_instrucoes_por_tipo_de_caso(self):
        esperado = {0: [], 1: ["dados da empresa", "dados do sócio"], 2: [], 3: [], 4: ["dados do responsável legal"]}
        for indice, trechos in esperado.items():
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, f"tipo_{indice}")
            self.clicar(at, "modo_auto")
            html = _html(at)
            for t in ("dados da empresa", "dados do sócio", "dados do responsável legal"):
                (self.assertIn if t in trechos else self.assertNotIn)(t, html, f"tipo {indice}: {t}")
            if indice == 4:
                self.assertIn("Registro Societário, Histórico de PLD e Histórico de Fraude", html)


    def test_automatico_com_dados_minimos_gera_dossie_sem_marcadores(self):
        d = {"kyc": {}, "movimentacoes": {"periodo": "01/04/2026 até 30/06/2026", "totalCredito": "R$1.000,00"}}
        with mock.patch("ia.extrair_dados_do_texto", return_value=d):
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, "tipo_0")
            self.clicar(at, "modo_auto")
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta.")
            at.text_area(key="ia_kyc").set_value("Movimentou R$1.000,00. Preencha apenas o que eu informei.")
            at.run()
            self.clicar(at, "ia_preencher")
            self.confirmar(at)
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)
            self.assertEqual(at.text_input(key="f_nome").value, "")  # sem marcador "Não informado"
            self.assertEqual(at.text_input(key="f_renda").value, "")
            self.clicar(at, "gerar_dossie")
            numero = at.session_state.gerado_numero
            self.assertTrue(numero, at.session_state.erros_form)  # a geração não é barrada por campos em branco
            caso = self.store.carregar_caso(numero)
            self.assertEqual((caso.nome_cliente, caso.renda_presumida, caso.mov_total_debito), ("", "", ""))
            html = _html(at)
            for proibido in ("Não informado", "Sem nome", "R$ 0,00"):
                self.assertNotIn(proibido, html)
            self.assertTrue(self.store.carregar_pdf(numero).startswith(b"%PDF"))


    def test_sem_faltas_vai_direto_ao_formulario(self):
        d = self._dados()
        d["kyc"].update({"cidadeEstado": "Tabatinga/AM", "tipoRegiaoRisco": "Região de Fronteira",
                         "descricaoPep": "Vereadora", "midiaNegativaDetalhe": "G1, 10/05/2026"})
        with mock.patch("ia.extrair_dados_do_texto", return_value=d):
            at = self.app()
            self.clicar(at, "home_novo")
            self.clicar(at, "tipo_0")
            self.clicar(at, "modo_auto")
            at.text_input(key="ia_fator").set_value("Transfer In")
            at.text_area(key="ia_sentenca").set_value("Alerta.")
            at.text_area(key="ia_kyc").set_value("Ana, tudo informado.")
            at.run()
            self.clicar(at, "ia_preencher")
            self.confirmar(at)
            self.assertEqual(at.session_state.tela, "formulario", at.session_state.ia_erro)


if __name__ == "__main__":
    unittest.main()
