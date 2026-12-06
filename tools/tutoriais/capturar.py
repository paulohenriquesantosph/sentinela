# -*- coding: utf-8 -*-
"""Tira os prints dos tutoriais do manual (pasta tutoriais/): abre o app de demonstração (app_demo.py) no Chrome,
percorre o processo na ordem em que acontece e salva uma imagem por passo, com o ponto principal em destaque.
Uso: python capturar.py   (precisa de playwright e pillow, do Google Chrome e do app_demo rodando em DEMO_URL; veja
LEIA-ME.md)."""
import io
import os
import re
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

URL = os.environ.get("DEMO_URL", "http://localhost:8599")
CENA_ARQ = Path(os.environ["DEMO_CENA_ARQ"])
SAIDA = Path(os.environ.get("DEMO_SAIDA") or Path(__file__).resolve().parents[2] / "tutoriais")
LARG, ALT = 1000, 900
OURO = "#c9a76b"

KYC_TXT = [
    "Nome: Carlos Eduardo Mendes", "Idade: 42 anos", "Cidade/Estado: Foz do Iguaçu/PR",
    "Profissão informada: Comerciante", "Registro profissional: sem registro profissional",
    "Renda presumida: R$ 3.500,00",
    "Registro societário: sócio de empresa do ramo de Serviços Combinados de Escritório",
    "Mora em região de fronteira, divisa com o Paraguai",
    "PEP relacionado: irmão de vereador, carência até 2027",
    "Mídia negativa: contrabando, G1, 10/03/2025",
    "Reporte ao COAF em 15/03/2024 por movimentação atípica",
    "Conta cancelada por fraude em 2023",
    "Compartilha dispositivo com outra conta",
]
MOV_TXT = [
    "Período de 01/01/2026 até 30/06/2026. Total de créditos R$ 450.000,00 e total de débitos R$ 430.000,00.",
    "Contraparte de crédito: diversas pessoas físicas de renda baixa, em cidades diferentes, nomes aleatórios. Uma delas é PEP.",
    "Contraparte de débito: 2 empresas de ramos diferentes, nomes aleatórios.",
    "Saques de R$ 15.000,00.",
    "Boletos de R$ 8.500,00.",
    "Gastos no cartão de crédito de R$ 12.000,00.",
    "Empréstimo de R$ 20.000,00.",
]
COMP_TXT = ["Valores recebidos de terceiros e enviados logo em seguida a outras contas.",
            "Mensagens Pix nos créditos: arroz (2), feijão (5)."]


def esperar(page, ms=900):
    page.wait_for_timeout(ms)


class Prints:
    def __init__(self, page):
        self.page, self.n = page, 0

    def destacar(self, alvo):
        """Contorno dourado no elemento principal do passo (alvo: locator ou lista de locators)."""
        # tira os contornos dos passos anteriores: cada print destaca só o que importa
        self.page.evaluate("document.querySelectorAll('[style*=\"outline\"]').forEach(e => { e.style.outline = ''; })")
        for a in (alvo if isinstance(alvo, (list, tuple)) else [alvo]):
            a.first.evaluate("e => { if (e.tagName === 'TEXTAREA') { e.style.height = (e.scrollHeight + 8) + 'px';"
                             " e.scrollTop = 0; } }")  # caixa de texto aberta até o fim, para mostrar todas as linhas
            a.first.evaluate("e => { e = e.closest('[data-testid=\"stTextArea\"], [data-testid=\"stTextInput\"]') || e;"
                             f" e.style.outline = '3px solid {OURO}'; e.style.outlineOffset = '4px';"
                             " e.style.borderRadius = '6px'; }")

    def centralizar(self, alvo, bloco="center"):
        alvo.first.evaluate("e => e.scrollIntoView({block: '%s'})" % bloco)
        esperar(self.page, 700)

    def snap(self, nome, alvo=None, destacar=None, topo=False, bloco="center"):
        """Salva tutoriais/<nome>.png. `alvo` é centralizado na tela; `destacar` (ou o próprio alvo) ganha contorno."""
        if topo:
            self.page.evaluate("document.querySelectorAll('section.main, [data-testid=\"stMain\"], "
                               "[data-testid=\"stAppViewContainer\"]').forEach(e => e.scrollTo(0, 0))")
            esperar(self.page, 600)
        elif alvo is not None:
            self.centralizar(alvo, bloco)
        marcado = destacar if destacar is not None else alvo
        if marcado is not None:
            self.destacar(marcado)
            if alvo is not None and not topo:
                self.centralizar(alvo, bloco)  # as caixas de texto cresceram: centraliza de novo
        esperar(self.page, 500)
        img = Image.open(io.BytesIO(self.page.screenshot())).convert("RGB")
        SAIDA.mkdir(exist_ok=True)
        img.convert("P", palette=Image.ADAPTIVE, colors=160).save(SAIDA / f"{nome}.png", optimize=True)
        self.n += 1
        print(nome)


def clicar(page, nome):
    page.get_by_role("button", name=re.compile(nome, re.I)).first.click()
    esperar(page)


def digitar(page, rotulo, texto):
    alvo = page.get_by_label(rotulo, exact=False).first
    alvo.fill(texto)
    alvo.press("Tab")
    esperar(page, 600)


def aparece(page, texto, ms=30000):
    try:
        page.get_by_text(re.compile(texto, re.I)).first.wait_for(timeout=ms)
    except Exception:
        if os.environ.get("DEMO_DEBUG"):
            page.screenshot(path=os.environ["DEMO_DEBUG"], full_page=True)
        raise


def botao(page, nome):
    return page.get_by_role("button", name=re.compile(nome, re.I))


def texto(page, t):
    return page.get_by_text(re.compile(t, re.I))


def fluxo_automatico(p):
    CENA_ARQ.write_text("completo")
    page = p.new_page()
    s = Prints(page)
    page.goto(URL)
    aparece(page, "Iniciar novo caso", 20000)
    s.snap("a01_home", botao(page, "Iniciar novo caso"))
    clicar(page, "Iniciar novo caso")
    s.snap("a02_tipo", botao(page, "Pessoa Física"))
    clicar(page, "Pessoa Física")
    s.snap("a03_modo", botao(page, "Preencher com instruções"))
    clicar(page, "Preencher com instruções")

    digitar(page, "Nome do alerta", "Transfer In")
    digitar(page, "Sentença", "Cliente recebeu valores incompatíveis com a renda declarada.")
    s.snap("a04_alerta", page.get_by_label("Nome do alerta"),
           [page.get_by_label("Nome do alerta"), page.get_by_label("Sentença", exact=False)])

    digitar(page, "Informações do KYC do cliente", "\n".join(KYC_TXT))
    s.snap("k01_caixa_kyc", page.get_by_label("Informações do KYC do cliente"))
    digitar(page, "Informações das Movimentações do cliente", "\n".join(MOV_TXT))
    s.snap("m01_caixa_movimentacoes", page.get_by_label("Informações das Movimentações do cliente"))
    dica_mov = page.locator(".sx-hint").filter(has_text="Neste campo, escreva as movimentações")  # a dica inteira
    s.snap("m02_periodo_totais_contrapartes", dica_mov, dica_mov)

    dica_comp = page.locator(".sx-hint").filter(has_text="Marque o que vale para o caso nos atalhos")
    s.snap("c01_atalhos", dica_comp, [dica_comp, page.get_by_text("Fragmentação", exact=True)])
    for rotulo in ("Fragmentação", "Arredondamento diverso", "Mudança de comportamento", "Mensagens Pix"):
        page.get_by_text(rotulo, exact=True).first.click()
        esperar(page, 800)
    s.snap("c02_atalhos_marcados", page.get_by_text("Fragmentação", exact=True),
           [page.get_by_text(r, exact=True) for r in ("Fragmentação", "Arredondamento diverso", "Mudança de comportamento",
                                                      "Mensagens Pix")])
    # Mensagens Pix: lado e mensagens com a quantidade entre parênteses, uma linha por lado
    aparece(page, "quantidade entre parênteses", 15000)
    lados, msgs = page.get_by_label("Lado"), page.get_by_label("Mensagens e quantidades")
    msgs.nth(0).fill("arroz (2), feijão (5)")
    msgs.nth(0).press("Tab")
    esperar(page, 700)
    clicar(page, "Adicionar lado ou mensagens Pix")
    lados.nth(1).click()
    esperar(page, 600)
    page.get_by_role("option", name="Débitos", exact=True).click()
    esperar(page, 800)
    page.get_by_label("Mensagens e quantidades").nth(1).fill("aluguel (3)")
    page.get_by_label("Mensagens e quantidades").nth(1).press("Tab")
    esperar(page, 800)
    s.snap("c08_pix_marcador", texto(page, "quantidade entre parênteses"),
           [page.get_by_label("Mensagens e quantidades").nth(0), page.get_by_label("Mensagens e quantidades").nth(1)])
    page.evaluate("document.querySelectorAll('[data-testid=\"stTextInput\"], [data-testid=\"stTextArea\"]')"
                  ".forEach(e => { e.style.outline = ''; })")  # tira o contorno deste passo antes dos próximos prints
    page.get_by_label("Timeline de transferências (opcional)").click()
    esperar(page, 700)
    s.snap("c03_timeline_opcoes", page.get_by_label("Timeline de transferências (opcional)"))
    page.get_by_role("option", name="Rápida Evasão", exact=True).click()
    esperar(page, 800)
    digitar(page, "Informações dos Comportamentos do cliente", "\n".join(COMP_TXT))
    s.snap("c04_caixa_comportamentos", page.get_by_label("Informações dos Comportamentos do cliente"))
    aparece(page, "Abertura da conta", 15000)
    digitar(page, "Abertura da conta", "10/01/2025")
    digitar(page, "Motivo do Último Reporte", "05/03/2025 - fracionamento de valores")
    aparece(page, "Quantidade de reportes anteriores", 15000)  # o campo só surge com o último reporte preenchido
    digitar(page, "Quantidade de reportes anteriores", "2")
    s.snap("c05_mudanca_de_comportamento", page.get_by_label("Abertura da conta"),
           [page.get_by_label("Abertura da conta"), page.get_by_label("Valor do mês da mudança"),
            page.get_by_label("Motivo do Último Reporte"), page.get_by_label("Quantidade de reportes anteriores")])

    clicar(page, "Preencher automaticamente|Continuar")
    aparece(page, "Razão social.*aleatoriamente")
    esperar(page, 800)
    s.snap("a05_perguntas", texto(page, "Razão social.*aleatoriamente"))
    for k in ("Razão social", "Data de abertura", "Situação cadastral"):
        texto(page, f"{k}.*aleatoriamente").first.click()
        esperar(page, 700)
    digitar(page, re.compile(r"^PEP"), "PEP Titular: vereador de Recife, carência até 2028")
    clicar(page, "Preencher automaticamente|Continuar")
    aparece(page, "O que o Sentinela entendeu")
    esperar(page, 800)
    s.snap("a06_o_que_entendeu", texto(page, "O que o Sentinela entendeu"), botao(page, "Abrir formulário preenchido"),
           bloco="start")
    clicar(page, "Abrir formulário preenchido")

    aparece(page, "KYC - Know Your Customer")
    s.snap("a07_formulario_preenchido", topo=True)
    s.snap("k02_formulario_kyc", texto(page, "KYC - Know Your Customer"))
    s.snap("k03_formulario_sinais", page.get_by_label("PEP", exact=False), page.get_by_label("Outras informações relevantes"))
    s.snap("m03_formulario_movimentacoes", texto(page, "Resumo de movimentações"))
    s.snap("m04_formulario_outras_movimentacoes", texto(page, "Outras movimentações"))
    # Bloco 4 com as mensagens Pix à vista (uma linha por mensagem, com lado e quantidade)
    s.snap("c06_formulario_thundera", page.get_by_label("Mensagem Pix").nth(1),
           [page.get_by_label("Mensagem Pix").nth(i) for i in range(3)])
    clicar(page, "Gerar.atualizar gráfico")
    esperar(page, 2500)
    s.snap("c07_grafico_timeline", page.get_by_role("img").last)

    s.snap("a08_gerar", botao(page, "Gerar dossiê do caso"))
    clicar(page, "Gerar dossiê do caso")
    aparece(page, "Clique aqui para ver o dossiê", 60000)
    s.snap("a09_dossie_salvo", texto(page, "Clique aqui para ver o dossiê"))
    clicar(page, "Clique aqui para ver o dossiê")
    aparece(page, "Resolução do Caso", 30000)
    s.snap("a10_dossie_abas", topo=True, destacar=page.get_by_role("tab").first)
    texto(page, "Mensagens Pix").first.scroll_into_view_if_needed()
    s.snap("c09_dossie_pix", texto(page, "Mensagens Pix"), texto(page, "Mensagens Pix"))
    page.get_by_role("tab", name=re.compile("Resolução do Caso")).click()
    esperar(page, 900)
    s.snap("a11_resolucao", botao(page, "Salvar informações do caso"),
           [botao(page, "Salvar informações do caso"), botao(page, "Baixar Resolução do Caso via PDF")])
    page.get_by_role("tab", name=re.compile("Avaliação de Qualidade")).click()
    esperar(page, 900)
    s.snap("a12_avaliacao", botao(page, "Salvar Avaliação"),
           [botao(page, "Salvar Avaliação"), page.get_by_text("Baixar PDF Completo (3 Abas)")])
    page.goto(URL)
    aparece(page, "Banco de dossiês", 20000)
    clicar(page, "Banco de dossiês")
    s.snap("a13_banco", botao(page, "Banco de Dossiês - Completo"),
           [botao(page, "Banco de Dossiês - Completo"), page.get_by_label("Consultar por número", exact=False)])
    clicar(page, "Banco de Dossiês - Completo")
    esperar(page, 1200)
    s.snap("a14_banco_completo", topo=True, destacar=botao(page, "Voltar à página inicial"))


def fluxo_manual(p):
    page = p.new_page()
    s = Prints(page)
    page.goto(URL)
    aparece(page, "Iniciar novo caso", 20000)
    clicar(page, "Iniciar novo caso")
    clicar(page, "Pessoa Física")
    s.snap("z01_modo_manual", botao(page, "Preencher manualmente"))
    clicar(page, "Preencher manualmente")
    aparece(page, "Alerta / Sentença")
    s.snap("z02_bloco1", texto(page, "Alerta / Sentença"))
    s.snap("z03_bloco2", texto(page, "KYC - Know Your Customer"))
    s.snap("z04_bloco3", texto(page, "Resumo de movimentações"))
    digitar(page, "Data de abertura da conta", "10/01/2025")
    digitar(page, "Motivo do Último Reporte", "05/03/2025 - fracionamento de valores")
    aparece(page, "Quantidade de reportes anteriores", 15000)
    digitar(page, "Quantidade de reportes anteriores", "2")
    s.snap("z05_bloco4", page.get_by_label("Motivo do Último Reporte"),
           [page.get_by_label("Data de abertura da conta"), page.get_by_label("Motivo do Último Reporte"),
            page.get_by_label("Quantidade de reportes anteriores")])
    # Mensagens Pix no manual: uma linha por mensagem, com lado, quantidade e a mensagem
    page.get_by_label("Mensagens Pix").first.click()
    esperar(page, 600)
    page.get_by_role("option", name="Sim", exact=True).click()
    esperar(page, 800)
    clicar(page, "Adicionar quantidade e mensagem Pix")
    clicar(page, "Adicionar quantidade e mensagem Pix")
    clicar(page, "Adicionar quantidade e mensagem Pix")
    for i, (lado, qtd, msg) in enumerate([("Créditos", "2", "arroz"), ("Créditos", "5", "feijão"),
                                          ("Débitos", "3", "aluguel")]):
        if lado == "Débitos":
            page.get_by_label("Créditos ou débitos").nth(i).click()
            esperar(page, 500)
            page.get_by_role("option", name="Débitos", exact=True).click()
            esperar(page, 600)
        alvo_msg = page.get_by_label("Mensagem Pix").nth(i)
        alvo_msg.fill(msg)
        alvo_msg.press("Tab")
        esperar(page, 500)
        alvo_qtd = alvo_msg.locator("xpath=preceding::input[1]")  # o campo Quantidade da mesma linha
        alvo_qtd.fill(qtd)
        alvo_qtd.press("Tab")
        esperar(page, 500)
    s.snap("z08_pix_manual", page.get_by_label("Mensagem Pix").first,
           [page.get_by_label("Mensagem Pix").nth(i) for i in range(3)])
    digitar(page, "Período", "01/01/2026 até 30/06/2026")
    digitar(page, "Total de créditos", "R$450.000,00")
    digitar(page, "Total de débitos", "R$430.000,00")
    page.get_by_label("Timeline de transferências", exact=False).first.click()
    esperar(page, 600)
    page.get_by_role("option", name="Rápida Evasão", exact=True).click()
    esperar(page, 800)
    clicar(page, "Gerar.atualizar gráfico")
    esperar(page, 2500)
    s.snap("z06_timeline", page.get_by_role("img").last)
    s.snap("z07_gerar_dossie", botao(page, "Gerar dossiê do caso"))


if __name__ == "__main__":
    with sync_playwright() as pw:
        navegador = pw.chromium.launch(channel="chrome", headless=True)
        ctx = navegador.new_context(viewport={"width": LARG, "height": ALT})
        fluxo_automatico(ctx)
        fluxo_manual(ctx)
        navegador.close()
