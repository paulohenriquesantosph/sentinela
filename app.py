# -*- coding: utf-8 -*-
"""
Sentinela PLD — versão Databricks (Streamlit)
================================================
Fluxo das telas, com o design do artefato original (ver estilo.py).

Camadas:
  - core.py        : modelo, nota de qualidade, risco, gráfico e Banco de Dossiês
  - ia.py          : preenchimento automático por IA
  - pdf_dossie.py  : PDF do dossiê (Informações + Resolução + Avaliação)
  - dossie_html.py : aba "Informações do Caso" em HTML
  - opcoes.py      : listas de razões/jurisprudências e rubricas de qualidade
  - estilo.py      : todo o visual (CSS, arte de fundo, cartões)
  - app.py         : este arquivo, apenas o fluxo das telas

Ver README.md para publicar no Databricks.
"""

from __future__ import annotations

import copy
import hashlib
import html
import json
import os
import time
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import streamlit as st

import dossie_html
import estilo
import armazenamento_volume
import gravacao_sql
import ia
import manual
import pdf_dossie
from core import (
    Caso, Socio, ContraparteMovimentacao, OutraMovimentacao, ItemArredondamento, MensagemPix,
    ArmazenamentoLocal, aplicar_timeline_ao_caso, gerar_series_timeline,
    aplicar_timeline_cripto_ao_caso, extrair_montante, montante_cripto, TITULO_TIMELINE_CRIPTO,
    renderizar_timeline_png, calcular_nota_scorecard, listar_drivers_scorecard, faixa_nota,
    formatar_nota, estilo_diligencia, inferir_genero, validar_caso, parse_valor_br,
    agora_iso, formatar_data_br, formatar_brl,
    TIPOS_CASO, TIPO_PJ, TIPO_UNDER18, TIPO_CRIPTO, TIPO_NUINVEST, TIPOS_REGIAO_RISCO_1, TIPOS_PEP, TIPOS_CONTRAPARTE,
    TIPOS_OUTRAS_MOV, OPCOES_EVASAO, OPCOES_EVASAO_CRIPTO, gerar_series_timeline_cripto, pilula_cripto, lados_da_timeline,
    SO_CREDITOS, SO_DEBITOS, caso_combina_com_busca, qtd_reportes_valida, qtd_reportes_efetiva, ERRO_QTD_REPORTES,
)
from opcoes import (
    DILIGENCIAS, RAZOES_CLEAR, RAZOES_CANCELAMENTO, JURISPRUDENCIA_NUPAGAMENTOS,
    JURISPRUDENCIA_REPORTAR_NUINVEST, JURISPRUDENCIA_REPORTAR_CANCELAR_NUINVEST,
)

st.set_page_config(page_title="Sentinela PLD", page_icon="\U0001F6E1️", layout="wide",
                   initial_sidebar_state="collapsed")


@st.cache_resource
def _store() -> Tuple[Any, str]:
    return armazenamento_volume.criar_armazenamento()


store, AVISO_ARMAZENAMENTO = _store()
ss = st.session_state

URL_FEEDBACK = "https://forms.gle/z6sdUZawYvgf4fn3A"
SIM_NAO = ["Não", "Sim"]
GENEROS = {"": "", "Masculino": "M", "Feminino": "F"}

DEFAULTS: Dict[str, Any] = {
    "tela": "home",
    "tipo_caso_novo": None,
    "caso_selecionado": None,
    "dossie_voltar": "banco",
    "gerado_numero": None,
    "banco_modo": "",
    "banco_pagina": 0,
    "rascunhos": {},
    "banco_termo": "",
    "ia_avisos": [],
    "ia_erro": "",
    "ia_pendente": None,
    "ia_confirmar": None,
    "origem_ia": False,
    "_modo_caso": "",       # "Automático" ou "Manual" (métrica interna de tempo de preenchimento)
    "_inicio_caso": None,   # time.time() de quando o analista escolheu o modo
    "sql_pendente": None,
    "sql_resultado": None,
    "sql_limpar": False,
    "dossie_base": None,
    "erros_form": [],
    "timeline": None,
    "timeline_cripto": None,
    "snapshot": None,
    "_uid": 0,
}
for _k, _v in DEFAULTS.items():
    if _k not in ss:
        ss[_k] = _v

# ---------------------------------------------------------------------------
# Navegação e estado do formulário
# ---------------------------------------------------------------------------
_PREFIXOS_FORM = ("f_", "L_", "r_")


def ir_para(tela: str) -> None:
    ss.tela = tela


def iniciar_preenchimento(modo: str, tela: str) -> None:
    """Escolha do modo de preenchimento: começa a contar o tempo até o dossiê ser gerado (métrica interna)."""
    ss._modo_caso = modo
    ss._inicio_caso = time.time()
    ir_para(tela)


def _chaves_form() -> List[str]:
    return [k for k in list(ss.keys()) if isinstance(k, str) and k.startswith(_PREFIXOS_FORM)]


def limpar_formulario() -> None:
    for k in _chaves_form():
        del ss[k]
    ss.timeline = None
    ss.timeline_cripto = None
    ss.snapshot = None
    ss.gerado_numero = None
    ss.ia_avisos = []
    ss.ia_pendente = None
    ss.ia_confirmar = None
    ss.origem_ia = False
    ss.sql_pendente = None
    ss.sql_resultado = None
    ss.erros_form = []


def guardar_formulario() -> None:
    """Foto do formulário antes de sair para o dossiê (as chaves dos widgets somem
    quando o widget deixa de ser desenhado). 'Voltar ao Sentinela' restaura."""
    ss.snapshot = {k: ss[k] for k in _chaves_form() if k in ss}


def restaurar_formulario() -> None:
    if ss.snapshot:
        for k, v in ss.snapshot.items():
            ss[k] = v
        ss.snapshot = None


def ver_dossie(numero: str, voltar_para: str) -> None:
    if voltar_para == "formulario":
        guardar_formulario()
    ss.caso_selecionado = numero
    ss.dossie_voltar = voltar_para
    ss.dossie_base = None  # o dossiê é lido da base de novo a cada abertura
    ir_para("dossie")


def voltar_do_dossie() -> None:
    destino = ss.dossie_voltar or "banco"
    if destino == "formulario":
        restaurar_formulario()
    ir_para(destino)


def _novo_id() -> int:
    ss._uid += 1
    return ss._uid


def _lista(nome: str) -> List[int]:
    return ss.setdefault(f"L_{nome}", [])


def _kr(nome: str, rid: int, campo: str) -> str:
    return f"r_{nome}_{rid}_{campo}"


LINHA_PADRAO: Dict[str, Dict[str, str]] = {
    "cred": {"tipo": "Pessoa Física", "pct": "", "valor": "", "ntrans": "", "nome": "", "idade": "",
             "cidade": "", "renda": "", "regprof": "", "dataab": "", "ramo": "", "porte": "", "fat": "",
             "regsoc": "Não", "regsoc_d": "", "regiao": "Não", "regiao_d": "", "pep": "Não", "pep_d": "",
             "hpld": "Não", "hpld_d": "", "hfraude": "Não", "hfraude_d": "", "midia": "Não", "midia_d": ""},
    "om": {"tipo": "Saques", "info": ""},
    "ar": {"cd": "Créditos", "qtd": "", "valor": ""},
    "px": {"cd": "Créditos", "qtd": "", "msg": ""},
    "pxia": {"cd": "Créditos", "txt": ""},  # Mensagens Pix do preenchimento automático (marcador)
    "so": {"nome": "", "idade": "", "endereco": "", "renda": "", "patrimonio": "", "regiao": "Não",
           "tipo_regiao": TIPOS_REGIAO_RISCO_1[0], "pep": "Não", "tipo_pep": TIPOS_PEP[0], "desc_pep": "",
           "hpld": "Não", "hpld_d": "", "hfraude": "Não", "hfraude_d": "", "midia": "Não", "midia_d": ""},
}
LINHA_PADRAO["deb"] = LINHA_PADRAO["cred"]


def _padrao_lista(nome: str) -> Dict[str, str]:
    return LINHA_PADRAO[nome]


def add_linha(nome: str, valores: Optional[Dict[str, str]] = None) -> int:
    rid = _novo_id()
    _lista(nome).append(rid)
    for campo, padrao in _padrao_lista(nome).items():
        ss[_kr(nome, rid, campo)] = (valores or {}).get(campo, padrao)
    return rid


def rem_ultima(nome: str) -> None:
    ids = _lista(nome)
    if ids:
        rid = ids.pop()
        for k in [k for k in list(ss.keys()) if isinstance(k, str) and k.startswith(f"r_{nome}_{rid}_")]:
            del ss[k]


# (chave do formulário, atributo do Caso) — usados para carregar e ler o formulário
CAMPOS: List[tuple] = [
    ("f_fator", "fator_gerador"), ("f_data_alerta", "data_alerta"), ("f_sentenca", "sentenca"),
    ("f_nome", "nome_cliente"), ("f_idade", "idade"), ("f_cidade", "cidade_estado"),
    ("f_ult_atualizacao", "ultima_atualizacao_cadastral"), ("f_profissao", "profissao_informada"),
    ("f_renda", "renda_presumida"), ("f_regprof", "registro_profissional"),
    ("f_regsoc", "registro_societario"), ("f_rs_razao", "reg_soc_razao_social"),
    ("f_rs_data", "reg_soc_data_abertura"), ("f_rs_situacao", "reg_soc_situacao_cadastral"),
    ("f_rs_ramo", "reg_soc_ramo_atividade"),
    ("f_regiao", "regiao_risco"), ("f_tipo_regiao", "tipo_regiao_risco"), ("f_tipo_regiao2", "tipo_regiao_risco_2"),
    ("f_pep", "pep"), ("f_tipo_pep", "tipo_pep"), ("f_desc_pep", "descricao_pep"),
    ("f_midia", "midia_negativa"), ("f_midia_d", "midia_negativa_detalhe"),
    ("f_hpld", "historico_pld"), ("f_hpld_d", "historico_pld_detalhe"),
    ("f_hfraude", "historico_fraude"), ("f_hfraude_d", "historico_fraude_detalhe"),
    ("f_outras_info", "outras_info"),
    ("f_empresa", "nome_empresa"), ("f_emp_data", "data_abertura"), ("f_emp_ramo", "ramo_atividade"),
    ("f_emp_porte", "porte"), ("f_emp_fat", "faturamento_presumido"), ("f_emp_end", "endereco"),
    ("f_pres_online", "presenca_online"),
    ("f_fachada", "fachada_empresa"),
    ("f_rep_nome", "rep_nome"), ("f_rep_renda", "rep_renda_presumida"), ("f_rep_regprof", "rep_reg_prof"),
    ("f_rep_regsoc", "rep_reg_soc"), ("f_rep_hpld", "rep_hist_pld"), ("f_rep_hfraude", "rep_hist_fraude"),
    ("f_periodo", "mov_periodo"), ("f_tot_cred", "mov_total_credito"),
    ("f_tot_cp_cred", "mov_total_contrapartes_credito"), ("f_tot_deb", "mov_total_debito"),
    ("f_tot_cp_deb", "mov_total_contrapartes_debito"),
    ("f_arred", "comp_arredondamento"), ("f_pix", "comp_pix"), ("f_evasao", "comp_evasao"),
    ("f_evasao_cripto", "comp_evasao_cripto"),
    ("f_mudanca", "comp_mudanca_comportamento"), ("f_data_conta", "comp_data_abertura_ultimo_reporte"),
    ("f_ultimo_reporte", "comp_data_ultimo_reporte"), ("f_qtd_reportes", "comp_qtd_reportes_anteriores"),
]

CP_CAMPOS = [("tipo", "tipo"), ("pct", "porcentagem"), ("valor", "valor"), ("ntrans", "num_transacoes"),
             ("nome", "nome"), ("idade", "idade"), ("cidade", "cidade_estado"), ("renda", "renda_presumida"),
             ("regprof", "registro_profissional"), ("dataab", "data_abertura"), ("ramo", "ramo_atividade"),
             ("porte", "porte"), ("fat", "faturamento_presumido"),
             ("regsoc", "registro_societario"), ("regsoc_d", "registro_societario_detalhe"),
             ("regiao", "regiao_risco"), ("regiao_d", "regiao_risco_detalhe"), ("pep", "pep"), ("pep_d", "pep_detalhe"),
             ("hpld", "historico_pld"), ("hpld_d", "historico_pld_detalhe"),
             ("hfraude", "historico_fraude"), ("hfraude_d", "historico_fraude_detalhe"),
             ("midia", "midia_negativa"), ("midia_d", "midia_negativa_detalhe")]
SOCIO_CAMPOS = [("nome", "nome"), ("idade", "idade"), ("endereco", "endereco"), ("renda", "renda_presumida"),
                ("patrimonio", "patrimonio"), ("regiao", "regiao_risco"), ("tipo_regiao", "tipo_regiao_risco"),
                ("pep", "pep"), ("tipo_pep", "tipo_pep"), ("desc_pep", "descricao_pep"),
                ("hpld", "historico_pld"), ("hpld_d", "historico_pld_detalhe"),
                ("hfraude", "historico_fraude"), ("hfraude_d", "historico_fraude_detalhe"),
                ("midia", "midia_negativa"), ("midia_d", "midia_negativa_detalhe")]


def carregar_caso_no_formulario(caso: Caso) -> None:
    """Joga um Caso (por exemplo, o devolvido pela IA) nos campos do formulário."""
    limpar_formulario()
    for chave, attr in CAMPOS:
        ss[chave] = getattr(caso, attr) or ""
    for chave, padrao in (("f_regsoc", "Não"), ("f_regiao", "Não"), ("f_pep", "Não"), ("f_midia", "Não"),
                          ("f_hpld", "Não"), ("f_hfraude", "Não"), ("f_pres_online", "Não"),
                          ("f_fachada", "Não"), ("f_arred", "Não"), ("f_pix", "Não")):
        ss[chave] = ss.get(chave) or padrao
    ss["f_genero"] = next((k for k, v in GENEROS.items() if v == caso.genero), "")
    for cp_nome, lista in (("cred", caso.contrapartes_credito), ("deb", caso.contrapartes_debito)):
        for cp in lista:
            add_linha(cp_nome, {c: (getattr(cp, a) or _padrao_lista(cp_nome)[c]) for c, a in CP_CAMPOS})
    for om in caso.outras_movimentacoes:
        add_linha("om", {"tipo": om.tipo if om.tipo in TIPOS_OUTRAS_MOV else "Outros", "info": om.info})
    for a in caso.arredondamento_itens:
        add_linha("ar", {"cd": a.cred_deb if a.cred_deb in ("Créditos", "Débitos") else "Créditos",
                         "qtd": a.quantidade, "valor": a.valor})
    for p in caso.pix_itens:
        add_linha("px", {"cd": p.cred_deb if p.cred_deb in ("Créditos", "Débitos") else "Créditos",
                         "qtd": p.quantidade, "msg": p.mensagem})
    for s in caso.socios:
        add_linha("so", {c: (getattr(s, a) or _padrao_lista("so")[c]) for c, a in SOCIO_CAMPOS})


def _txt(chave: str, padrao: str = "") -> str:
    v = ss.get(chave, padrao)
    return (v if isinstance(v, str) else padrao).strip()


def email_do_analista() -> str:
    """E-mail de quem está usando o Sentinela. No Databricks Apps vem no cabeçalho X-Forwarded-Email (login do
    usuário); fora dele, usa SENTINELA_ANALISTA_EMAIL (testes locais); sem nenhum dos dois, fica em branco."""
    try:
        cab = st.context.headers
        email = cab.get("X-Forwarded-Email") or cab.get("X-Forwarded-Preferred-Username") or ""
    except Exception:  # noqa: BLE001 - sem contexto de requisição (testes, execução local)
        email = ""
    return (email or os.environ.get("SENTINELA_ANALISTA_EMAIL", "")).strip().lower()


def montar_caso_do_formulario(tipo_caso: str) -> Caso:
    """Lê todos os campos do formulário e devolve o Caso (sem número definitivo)."""
    caso = Caso(numero_caso="tmp", tipo_caso=tipo_caso)
    for chave, attr in CAMPOS:
        valor = ss.get(chave, getattr(caso, attr))
        setattr(caso, attr, valor.strip() if isinstance(valor, str) else valor)
    caso.comp_qtd_reportes_anteriores = qtd_reportes_efetiva(  # sem último reporte o campo some e não vale
        caso.comp_qtd_reportes_anteriores, caso.comp_data_ultimo_reporte)
    caso.genero = GENEROS.get(ss.get("f_genero", ""), "") or (inferir_genero(caso.nome_cliente) or "")
    if caso.tipo_regiao_risco != TIPOS_REGIAO_RISCO_1[2]:
        caso.tipo_regiao_risco_2 = ""

    def _cp(nome):
        out = []
        for rid in _lista(nome):
            v = {c: _txt(_kr(nome, rid, c), _padrao_lista(nome)[c]) for c, _ in CP_CAMPOS}
            out.append(ContraparteMovimentacao(**{a: v[c] for c, a in CP_CAMPOS}))
        return out

    caso.contrapartes_credito = _cp("cred")
    caso.contrapartes_debito = _cp("deb")
    caso.outras_movimentacoes = [
        OutraMovimentacao(tipo=_txt(_kr("om", r, "tipo"), "Outros"), info=_txt(_kr("om", r, "info")))
        for r in _lista("om") if _txt(_kr("om", r, "info"))]
    if caso.comp_arredondamento == "Sim":
        caso.arredondamento_itens = [
            ItemArredondamento(cred_deb=_txt(_kr("ar", r, "cd"), "Créditos"), quantidade=_txt(_kr("ar", r, "qtd")),
                               valor=_txt(_kr("ar", r, "valor"))) for r in _lista("ar")]
    if caso.comp_pix == "Sim":
        caso.pix_itens = [
            MensagemPix(cred_deb=_txt(_kr("px", r, "cd"), "Créditos"), quantidade=_txt(_kr("px", r, "qtd")),
                        mensagem=_txt(_kr("px", r, "msg"))) for r in _lista("px")]
    if caso.eh_pj():
        caso.socios = []
        for rid in _lista("so"):
            v = {c: _txt(_kr("so", rid, c), _padrao_lista("so")[c]) for c, _ in SOCIO_CAMPOS}
            caso.socios.append(Socio(**{a: v[c] for c, a in SOCIO_CAMPOS}))
    return caso


# ---------------------------------------------------------------------------
# Widgets com estado por chave
# ---------------------------------------------------------------------------

def _init(chave: str, padrao: Any) -> None:
    if chave not in ss:
        ss[chave] = padrao


PH_ULTIMO_REPORTE = "Ex: 05/03/2026 - motivo"


def campo(rotulo: str, chave: str, padrao: str = "", obrig: bool = False, ph: Optional[str] = None,
          area: bool = False, altura: Optional[int] = None, container=None, mono: bool = False,
          oculto_rotulo: bool = False, desabilitado: bool = False, on_change=None):
    alvo = container or st
    _init(chave, padrao)
    r = estilo.req(rotulo) if obrig else rotulo
    kw = dict(key=chave, placeholder=ph, label_visibility="collapsed" if oculto_rotulo else "visible",
              disabled=desabilitado, on_change=on_change)
    if area:
        return alvo.text_area(r, height=altura or 90, **kw)
    return alvo.text_input(r, **kw)


def escolha(rotulo: str, chave: str, opcoes: List[str], padrao: Optional[str] = None, obrig: bool = False,
            container=None, desabilitado: bool = False):
    alvo = container or st
    padrao = opcoes[0] if padrao is None else padrao
    if ss.get(chave) not in opcoes:
        ss[chave] = padrao
    r = estilo.req(rotulo) if obrig else rotulo
    return alvo.selectbox(r, opcoes, key=chave, disabled=desabilitado,
                          format_func=lambda x: x if x else "—")


def selecao_estreita(rotulo: str, chave: str, opcoes: List[str], obrig: bool = True, padrao: Optional[str] = None):
    """Select pequeno (uma coluna estreita), como nas capturas."""
    c, _ = st.columns([1, 4])
    return escolha(rotulo, chave, opcoes, padrao, obrig, container=c)


def botao_link(rotulo: str, **kw):
    with estilo.variante("lnk"):
        return st.button(rotulo, **kw)


# ---------------------------------------------------------------------------
# HOME
# ---------------------------------------------------------------------------
def tela_home() -> None:
    estilo.titulo_cartao(
        eyebrow="Gerador de Casos - Calibração", titulo="SENTINELA",
        subtitulo_forte="Confecção de casos individuais para análise",
        descricao=("Organiza o questionário do caso (alerta, KYC, movimentação, comportamentos AML 360, "
                   "parecer e diligência) em um dossiê individual e padronizado, pronto para análise e arquivo."),
        carimbo="Uso interno · Confidencial")
    st.button("Iniciar novo caso", type="primary", key="home_novo",
              on_click=lambda: (limpar_formulario(), setattr(ss, "caso_selecionado", None), ir_para("escolher_tipo")))
    st.button("Banco de dossiês", type="secondary", key="home_banco",
              on_click=lambda: (setattr(ss, "caso_selecionado", None), setattr(ss, "banco_modo", ""),
                                setattr(ss, "dossie_voltar", "banco"), ir_para("banco")))
    botao_link("📖 Manual do usuário: como criar um dossiê", key="home_manual", on_click=ir_para, args=("manual",))
    estilo.link_externo("Formulário de Feedback e Sugestões", URL_FEEDBACK)


# ---------------------------------------------------------------------------
# ESCOLHA DO TIPO DE CASO
# ---------------------------------------------------------------------------
def _escolher_tipo(tipo: str) -> None:
    ss.tipo_caso_novo = tipo
    limpar_formulario()
    ir_para("modo_preenchimento")


def tela_escolher_tipo() -> None:
    estilo.titulo_cartao("Etapa 1 de 2", "SENTINELA", pequeno=True, descricao_normal=(
        "Escolha o tipo de caso que será gerado para esta calibração."))
    with estilo.variante("opcoes"):
        for i, tipo in enumerate(TIPOS_CASO):
            st.button(tipo, key=f"tipo_{i}", type="secondary", on_click=_escolher_tipo, args=(tipo,))
        # NuPay ainda não existe como tipo de caso: o botão fica só para registro, sem clique e fora de TIPOS_CASO
        st.button("NuPay (em construção)", key="tipo_nupay", type="secondary", disabled=True)
    botao_link("← Voltar", key="tipo_voltar", on_click=ir_para, args=("home",))


# ---------------------------------------------------------------------------
# MODO DE PREENCHIMENTO
# ---------------------------------------------------------------------------
def tela_modo_preenchimento() -> None:
    estilo.titulo_cartao("Etapa 2 de 2", "SENTINELA", pequeno=True,
                         descricao_normal="Como você quer preencher este caso?")
    with estilo.variante("opcoes"):
        st.button("Preencher com instruções (automático)", key="modo_auto", type="primary",
                  on_click=iniciar_preenchimento, args=("Automático", "preenchimento_ia"))
        st.button("Preencher manualmente", key="modo_manual", type="secondary",
                  on_click=iniciar_preenchimento, args=("Manual", "formulario"))
    botao_link("← Voltar", key="modo_voltar", on_click=ir_para, args=("escolher_tipo",))


# ---------------------------------------------------------------------------
# PREENCHIMENTO AUTOMÁTICO VIA IA
# ---------------------------------------------------------------------------
def _respostas_kyc(caso: Caso) -> Dict[str, str]:
    faltas = ia.faltas_kyc(caso)
    respostas = {k: _txt(f"ia_kyc_{k}") for k in faltas}
    # dados da empresa que o analista deixou a cargo do Sentinela ("Preencher aleatoriamente")
    aleatorias = [k for k in faltas if ia.aceita_aleatorio_kyc(k) and ss.get(f"ia_kyc_aleat_{k}")]
    respostas.update(ia.respostas_aleatorias_kyc(aleatorias))
    return respostas


def _concluir_ia(caso: Caso, avisos: List[str]) -> None:
    ia.completar_obrigatorios(caso)
    ss.ia_erro = ""
    ss.ia_pendente = None
    ss.ia_confirmar = None
    carregar_caso_no_formulario(caso)
    ss.ia_avisos = avisos
    ss.origem_ia = True
    ir_para("formulario")


def _refazer_ia() -> None:
    ss.ia_pendente = None
    ss.ia_confirmar = None
    ss.ia_erro = ""


def _atalhos_ligados() -> List[str]:
    return [k for k in ia.ATALHOS_COMPORTAMENTO if ss.get(f"ia_at_{k}")]


def _linhas_pix_ia() -> List[tuple]:
    """Linhas de Mensagens Pix do marcador do automático: (lado, texto "arroz (2), feijão (5)")."""
    return [(ss.get(_kr("pxia", rid, "cd")) or "Créditos", _txt(_kr("pxia", rid, "txt"))) for rid in _lista("pxia")]


def _comp_ia() -> str:
    """Caixa de Comportamentos + marcadores ligados + modo de evasão escolhido."""
    return ia.texto_com_atalhos(_txt("ia_comp"), _atalhos_ligados(), ss.get("ia_evasao") or "")


def _texto_ia() -> str:
    """Os três textos do preenchimento automático juntos (para detectar, por exemplo, mudança de comportamento)."""
    return "\n".join(t for t in (_txt("ia_kyc"), _txt("ia_mov"), _comp_ia()) if t)


def _para_confirmacao(caso: Caso, avisos: List[str]) -> None:
    """Última etapa antes do formulário: mostra o que o Sentinela entendeu para o analista conferir."""
    ss.ia_erro = ""
    ss.ia_pendente = None
    ss.ia_confirmar = {"caso": caso, "avisos": avisos, "comp": _comp_ia()}


def _abrir_formulario_ia() -> None:
    conf = ss.get("ia_confirmar")
    if conf:
        _concluir_ia(conf["caso"], conf["avisos"])


def _preencher_com_ia() -> None:
    pend = ss.get("ia_pendente")
    if pend:  # 2ª etapa: o analista respondeu as perguntas de KYC
        caso = pend["caso"]
        ia.aplicar_respostas_kyc(caso, _respostas_kyc(caso))
        faltas = ia.faltas_kyc(caso)
        if faltas:
            ss.ia_erro = "Preencha: " + "; ".join(
                f"{ia.grupo_kyc(caso, k)}: {ia.rotulo_kyc(caso, k)[0]}" for k in faltas) + "."
            return
        _para_confirmacao(caso, pend["avisos"])
        return
    erros = []
    if not _txt("ia_fator"):
        erros.append("Nome do alerta")
    if not _txt("ia_data"):
        erros.append("Data do alerta")
    if not _txt("ia_sentenca"):
        erros.append("Sentença")
    if not (_txt("ia_kyc") or _txt("ia_mov") or _comp_ia() or ss.get("ia_at_pix")):
        erros.append("pelo menos uma das informações (KYC, Movimentações ou Comportamentos)")
    pix_campos: List[MensagemPix] = []
    if ss.get("ia_at_pix"):  # marcador Mensagens Pix: lado e mensagens com quantidade em cada linha
        pix_campos, erros_pix = ia.itens_pix_dos_campos(_linhas_pix_ia())
        erros += erros_pix
    mudanca = None
    data_conta = _txt("ia_mc_conta") or ia.data_abertura_conta_do_texto(_texto_ia())  # o texto também vale
    if ia.menciona_mudanca_comportamento(_texto_ia()):
        mudanca, erros_mc = ia.validar_mudanca(
            data_conta, _txt("ia_data"), _txt("ia_mc_valor"))
        erros += erros_mc
        erros += ia.validar_datas_conta(data_conta, _txt("ia_ultimo_reporte"), _txt("ia_data"),
                                        conta_ja_validada=True, qtd_reportes=_txt("ia_qtd_reportes"))
    else:
        erros += ia.validar_datas_conta(data_conta, _txt("ia_ultimo_reporte"), _txt("ia_data"),
                                        qtd_reportes=_txt("ia_qtd_reportes"))
    if erros:
        ss.ia_erro = "Preencha: " + "; ".join(erros) + "."
        return
    try:
        caso, avisos = ia.extrair_caso_via_ia(
            tipo_caso=ss.tipo_caso_novo or TIPOS_CASO[0],
            fator_gerador=_txt("ia_fator"), data_alerta=_txt("ia_data"), sentenca=_txt("ia_sentenca"),
            kyc=_txt("ia_kyc"), movimentacoes=_txt("ia_mov"), comportamentos=_comp_ia(), mudanca=mudanca)
    except ia.ErroExtracaoIA as e:
        ss.ia_erro = str(e)
        return
    except Exception as e:  # noqa: BLE001 - erro inesperado não pode derrubar a tela
        ss.ia_erro = f"Erro inesperado ao preencher com IA: {e}"
        return
    # as duas datas informadas na tela valem mais que a leitura da IA; sem último reporte, o dossiê diz que não há
    # Histórico de AML
    caso.comp_data_abertura_ultimo_reporte = data_conta or caso.comp_data_abertura_ultimo_reporte
    caso.comp_data_ultimo_reporte = _txt("ia_ultimo_reporte") or caso.comp_data_ultimo_reporte
    caso.comp_qtd_reportes_anteriores = qtd_reportes_efetiva(
        _txt("ia_qtd_reportes") or caso.comp_qtd_reportes_anteriores, caso.comp_data_ultimo_reporte)
    if pix_campos:  # os campos valem; o que a IA leu do texto livre entra depois, sem repetir
        caso.pix_itens = ia.mesclar_pix(pix_campos, list(caso.pix_itens) if caso.comp_pix == "Sim" else [])
        caso.comp_pix = "Sim"
    ia.zerar_sinais_nao_mencionados(caso, _txt("ia_kyc"))  # só a caixa de KYC alimenta o titular
    ia.zerar_sinais_contrapartes(caso, _texto_ia())
    ia.marcar_sinais_do_texto_kyc(caso, _txt("ia_kyc"))
    if ss.get("ia_evasao"):
        caso.comp_evasao = ss.ia_evasao  # o modo escolhido no marcador vale mais que a leitura da IA
    if ia.faltas_kyc(caso):
        ss.ia_erro = ""
        ss.ia_pendente = {"caso": caso, "avisos": avisos}
        return
    _para_confirmacao(caso, avisos)


def _painel_kyc_pendente(caso: Caso) -> None:
    """Perguntas sobre os "Sim" do KYC (cliente e contrapartes) que vieram sem detalhes."""
    estilo.dica("<b>Faltam informações do KYC.</b> O resumo indicou \"Sim\" em alguns itens sem trazer os "
                "detalhes. Informe abaixo; eles vão direto para os campos do formulário (Bloco 2 e contrapartes "
                "do Bloco 3).")
    tipo_escolhido = _txt("ia_kyc_tipo_regiao_risco") or caso.tipo_regiao_risco
    grupo_atual = None
    for chave in ia.faltas_kyc(caso):
        if chave == "tipo_regiao_risco_2" and tipo_escolhido != TIPOS_REGIAO_RISCO_1[2]:
            continue
        grupo = ia.grupo_kyc(caso, chave)
        if grupo != grupo_atual:
            estilo.subtitulo(grupo)
            grupo_atual = grupo
        rotulo, dica = ia.rotulo_kyc(caso, chave)
        opcoes = ia.opcoes_kyc(chave)
        if ia.aceita_aleatorio_kyc(chave):
            st.checkbox(f"{rotulo}: pode preencher aleatoriamente?", key=f"ia_kyc_aleat_{chave}")
            if ss.get(f"ia_kyc_aleat_{chave}"):
                continue
        if opcoes:
            escolha(rotulo, f"ia_kyc_{chave}", [""] + opcoes, padrao="", obrig=True)
        else:
            campo(rotulo, f"ia_kyc_{chave}", obrig=True, ph=dica or None)


def _painel_entendido(conf: Dict[str, Any]) -> None:
    """"O que o Sentinela entendeu": resumo do que vai para o formulário, para o analista conferir."""
    estilo.dica("<b>O que o Sentinela entendeu.</b> Confira abaixo. Se estiver certo, abra o formulário; se algo "
                "estiver errado, volte e edite o texto. Depois você ainda revisa o formulário inteiro.")
    for secao, linhas in ia.resumo_entendido(conf["caso"], conf["comp"]):
        estilo.subtitulo(secao)
        if not linhas:
            st.caption("Nada informado nesta parte.")
        if linhas:
            itens = "".join(f"<li>{html.escape(x.strip())}</li>" for x in linhas)
            st.html(f"<ul style='text-align:left;margin:4px 0 10px 18px;padding:0;line-height:1.5'>{itens}</ul>")
    for aviso in conf["avisos"]:
        st.caption("⚠ " + aviso)


def tela_preenchimento_ia() -> None:
    pend = ss.get("ia_pendente")
    conf = ss.get("ia_confirmar")
    bloq = bool(pend) or bool(conf)
    estilo.titulo_cartao("Preenchimento com instruções", "DESCREVA O CASO", pequeno=True)
    campo("Nome do alerta", "ia_fator", obrig=True, desabilitado=bloq)
    campo("Data do alerta", "ia_data", padrao=formatar_data_br(date.today()), obrig=True, desabilitado=bloq)
    campo("Sentença", "ia_sentenca", obrig=True, area=True, altura=80, desabilitado=bloq)
    if ss.tipo_caso_novo == TIPO_PJ:
        estilo.dica("<b>Caso PJ — dados da empresa.</b> Inclua em <b>Informações do KYC</b>: <b>Nome da Empresa, Data de Abertura, "
                    "Ramo de Atividade, Porte, Faturamento Presumido, Endereço, Fachada</b> (Sim ou Não) e "
                    "<b>Presença Online</b> (Sim ou Não). Fachada e Presença Online vão para o formulário "
                    "apenas como Sim ou Não.")
        estilo.dica("<b>Caso PJ — dados do sócio.</b> Para cada sócio, inclua: <b>Nome, Idade, Endereço, Renda "
                    "Presumida, Patrimônio</b> e, se houver, <b>Região de Risco, PEP, Mídia Negativa, Histórico de "
                    "PLD e Histórico de Fraude</b>. Sem endereço do sócio, vale o endereço da empresa.")
    elif ss.tipo_caso_novo == TIPO_UNDER18:
        estilo.dica("<b>Caso Under 18 — dados do responsável legal.</b> Inclua em <b>Informações do KYC</b>: <b>Nome do responsável "
                    "legal, Renda Presumida, Registro Profissional, Registro Societário, Histórico de PLD e "
                    "Histórico de Fraude</b> do responsável legal pelo menor de idade.")
    if ss.tipo_caso_novo == TIPO_NUINVEST:
        estilo.dica("<b>Caso NuInvest — dados de KYC de NuInvest.</b> Inclua em <b>Informações do KYC</b>, além das "
                    "informações cadastrais do cliente, os <b>dados de KYC de NuInvest</b> (perfil de investidor, "
                    "patrimônio e produtos de investimento, origem dos recursos, tempo de relacionamento etc.). "
                    "O que for detalhado de NuInvest vai para <b>Outras Informações Relevantes</b> do KYC, uma por linha.")
    estilo.dica("Preencha pelo menos um dos três campos: <b>KYC</b>, <b>Movimentações</b> ou <b>Comportamentos</b>. "
                "Cada um preenche só a sua seção do formulário.")
    campo("Informações do KYC do cliente", "ia_kyc", area=True, altura=130, desabilitado=bloq)
    campo("Informações das Movimentações do cliente", "ia_mov", area=True, altura=170, desabilitado=bloq)
    estilo.dica("<b>Neste campo, escreva as movimentações:</b><br>"
                "• o <b>período</b> e os <b>totais</b> de crédito e de débito (ex: de janeiro a junho de 2026; "
                "crédito R$ 80.000,00 e débito R$ 75.000,00);<br>"
                "• <b>uma contraparte por linha</b>, dizendo se é de crédito ou de débito;<br>"
                "• as <b>outras movimentações</b> (saques, boletos, cartão, empréstimos, criptomoedas, investimentos), "
                "<b>uma por linha</b>.")
    estilo.dica("<b>Comportamentos.</b> Marque o que vale para o caso nos atalhos, sem digitar nada. O que não tem "
                "atalho, escreva na caixa <b>Informações dos Comportamentos</b>. Pode usar os dois: o efeito não é "
                "dobrado.")
    ca, cb = st.columns(2)
    for i, (chave, (rotulo, _)) in enumerate(ia.ATALHOS_COMPORTAMENTO.items()):
        (ca if i % 2 == 0 else cb).checkbox(rotulo, key=f"ia_at_{chave}", disabled=bloq)
    if ss.get("ia_at_pix"):
        estilo.dica("<b>Mensagens Pix.</b> Informe o <b>lado</b> (créditos ou débitos) e as mensagens com a "
                    "<b>quantidade entre parênteses</b>, uma linha por lado: <code>arroz (2), feijão (5)</code>. "
                    "Cada mensagem vira uma mensagem separada, e o número é a quantidade daquela mensagem. Para "
                    "créditos e débitos, adicione uma linha para cada lado. Você também pode descrever o Pix na "
                    "caixa de Comportamentos; o que vier dos campos vale primeiro.")
        if not _lista("pxia"):
            add_linha("pxia")
        for rid in _lista("pxia"):
            c1, c2 = st.columns([1.6, 3])
            escolha("Lado", _kr("pxia", rid, "cd"), ["Créditos", "Débitos"], obrig=True, container=c1,
                    desabilitado=bloq)
            campo("Mensagens e quantidades", _kr("pxia", rid, "txt"), obrig=True, ph=ia.EXEMPLO_PIX,
                  container=c2, desabilitado=bloq)
        b1, b2, _ = st.columns([1.7, 1, 1.3])  # a tela do automático é estreita: o Remover não pode quebrar a palavra
        with b1, estilo.variante("sm"):
            st.button("+ Adicionar lado ou mensagens Pix", key="add_pxia", type="secondary", on_click=add_linha,
                      args=("pxia",), disabled=bloq)
        with b2, estilo.variante("sm"):
            st.button("Remover", key="rem_pxia", type="secondary", on_click=rem_ultima, args=("pxia",),
                      disabled=bloq or len(_lista("pxia")) < 2)
    escolha("Timeline de transferências (opcional)", "ia_evasao", [""] + list(ia.FRASES_EVASAO), padrao="",
            desabilitado=bloq)
    campo("Informações dos Comportamentos do cliente", "ia_comp", area=True, altura=130, desabilitado=bloq)
    if ia.menciona_mudanca_comportamento(_texto_ia()):
        estilo.dica("<b>Você citou mudança de comportamento.</b> As movimentações serão descritas em 6 meses: o "
                    "último é o mês do alerta (mês da mudança) e os outros 5 são os meses anteriores. Se não "
                    "informar o valor, o Sentinela cria um valor elevado para o mês da mudança, sempre abaixo do "
                    "total movimentado no período do alerta.")
        campo("Valor do mês da mudança (opcional)", "ia_mc_valor", ph="Ex: R$160.000,00",
              container=st.columns(2)[0], desabilitado=bloq)
    estilo.dica("<b>Datas da conta e reportes.</b> A <b>data de abertura da conta</b> é obrigatória: preencha o campo abaixo "
                "ou escreva no KYC (ex: <i>Abertura da conta: 10/01/2020</i>); ela nunca vai para Outras informações "
                "relevantes. O <b>último "
                "reporte</b> é opcional: escreva a <b>data e o motivo</b> (ex: 05/03/2026 - fracionamento de "
                "valores); sem ele, o dossiê informa que <b>não há Histórico de AML</b>. Ao preencher, aparece a "
                "<b>quantidade de reportes anteriores</b>, obrigatória, de 1 em diante.")
    esquerda = st.columns(2)[0]  # um campo embaixo do outro
    with esquerda:
        campo("Data de abertura da conta", "ia_mc_conta", obrig=True, ph="DD/MM/AAAA", desabilitado=bloq)
        campo("Data e Motivo do Último Reporte (Opcional)", "ia_ultimo_reporte", ph=PH_ULTIMO_REPORTE,
              desabilitado=bloq)
        if _txt("ia_ultimo_reporte"):  # só aparece com o último reporte preenchido
            campo("Quantidade de reportes anteriores", "ia_qtd_reportes", obrig=True, ph="Ex: 2", desabilitado=bloq)
    if pend:
        _painel_kyc_pendente(pend["caso"])
    if conf:
        _painel_entendido(conf)
        st.button("Abrir formulário preenchido", key="ia_abrir", type="primary", on_click=_abrir_formulario_ia)
        botao_link("Voltar e editar", key="ia_editar", on_click=_refazer_ia)
        botao_link("← Voltar", key="ia_voltar", on_click=lambda: (_refazer_ia(), ir_para("modo_preenchimento")))
        return
    if ss.ia_erro:
        estilo.msg_erro(ss.ia_erro)
    with st.spinner("Chamando a IA para preencher o formulário…"):
        st.button("Continuar" if pend else "Preencher automaticamente", key="ia_preencher", type="primary",
                  on_click=_preencher_com_ia)
    if pend:
        botao_link("Refazer com outro resumo", key="ia_refazer", on_click=_refazer_ia)
    botao_link("← Voltar", key="ia_voltar", on_click=lambda: (_refazer_ia(), ir_para("modo_preenchimento")))


# ---------------------------------------------------------------------------
# FORMULÁRIO
# ---------------------------------------------------------------------------
def _bloco_contraparte(nome: str, rid: int, n: int) -> None:
    def k(c):
        return _kr(nome, rid, c)

    with st.container(border=True):
        estilo.marcador("sx-sub")
        pj = ss.get(k("tipo")) == "Pessoa Jurídica"
        escolha("Tipo de contraparte", k("tipo"), TIPOS_CONTRAPARTE, obrig=True,
                container=st.columns([1, 2])[0])
        c1, c2, c3 = st.columns(3)
        campo("Porcentagem", k("pct"), obrig=True, ph="Ex: 14%", container=c1)
        campo("Valor", k("valor"), obrig=True, ph="Ex: R$70.000,00", container=c2)
        campo("Número de transações", k("ntrans"), obrig=True, container=c3)
        if pj:
            c1, c2, c3 = st.columns(3)
            campo("Nome", k("nome"), obrig=True, container=c1)
            campo("Data de abertura", k("dataab"), obrig=True, container=c2)
            campo("Cidade/Estado", k("cidade"), obrig=True, container=c3)
            c1, c2, c3 = st.columns(3)
            campo("Ramo de atividade", k("ramo"), obrig=True, container=c1)
            campo("Porte", k("porte"), container=c2)
            campo("Faturamento presumido", k("fat"), obrig=True, container=c3)
        else:
            c1, c2, c3 = st.columns(3)
            campo("Nome", k("nome"), obrig=True, container=c1)
            campo("Idade", k("idade"), obrig=True, container=c2)
            campo("Cidade/Estado", k("cidade"), obrig=True, container=c3)
            c1, c2 = st.columns(2)
            campo("Renda presumida", k("renda"), obrig=True, container=c1)
            campo("Registro profissional", k("regprof"), obrig=True, container=c2)
        for fila in ((("Registro societário", "regsoc"), ("Região de risco", "regiao"), ("PEP", "pep")),
                     (("Histórico de PLD", "hpld"), ("Histórico de fraude", "hfraude"), ("Mídia negativa", "midia"))):
            cols = st.columns(3)
            for col, (rot, c) in zip(cols, fila):
                escolha(rot, k(c), SIM_NAO, obrig=True, container=col)
            cols = st.columns(3)
            for col, (rot, c) in zip(cols, fila):
                if ss.get(k(c)) == "Sim":
                    campo(f"Detalhes — {rot}", k(c + "_d"), container=col)


def _bloco_lado(rotulo: str, nome: str, tot_chave_valor: str, tot_chave_cp: str, tipo: str) -> None:
    """Totais + contrapartes de um lado (crédito ou débito)."""
    lado = "Crédito" if nome == "cred" else "Débito"
    c1, c2 = st.columns(2)
    campo(f"Total de {lado}s", tot_chave_valor, obrig=True, ph="Exemplo: R$100.000,00", container=c1)
    campo(f"Total de contrapartes ({lado.lower()})", tot_chave_cp, obrig=True, container=c2)
    st.html(f'<div class="sx-sub-rot">Adicione contrapartes principais de {lado.lower()} ★</div>')
    for i, rid in enumerate(_lista(nome), 1):
        _bloco_contraparte(nome, rid, i)
    b1, b2, _ = st.columns([1.3, 1, 3])
    with b1, estilo.variante("sm"):
        st.button("+ Adicionar contraparte", key=f"add_{nome}", type="secondary", on_click=add_linha, args=(nome,))
    with b2, estilo.variante("sm"):
        st.button("Remover", key=f"rem_{nome}", type="secondary", on_click=rem_ultima, args=(nome,),
                  disabled=not _lista(nome))


def _gerar_grafico() -> None:
    total_c, total_d = parse_valor_br(_txt("f_tot_cred")), parse_valor_br(_txt("f_tot_deb"))
    if not (total_c or total_d):
        ss.erros_form = ["Preencha Total de Créditos/Débitos no Bloco 3 antes de gerar o gráfico."]
        return
    ss.erros_form = []
    ini, cred, deb = gerar_series_timeline(_txt("f_periodo"), total_c, total_d, _txt("f_evasao"))
    ss.timeline = {"inicio": ini, "cred": cred, "deb": deb,
                   "sig": (_txt("f_periodo"), total_c, total_d, _txt("f_evasao"))}


@st.cache_data(show_spinner=False, max_entries=24)
def _png_timeline(inicio: str, cred: tuple, deb: tuple, titulo: str = "Timeline de Transferências") -> bytes:
    return renderizar_timeline_png(inicio, list(cred), list(deb), titulo=titulo)


def _montante_cripto_form() -> float:
    """Montante (R$) das linhas de Outras movimentações do tipo Criptomoedas, lido do formulário."""
    return round(sum(extrair_montante(_txt(_kr("om", r, "info"))) for r in _lista("om")
                     if _txt(_kr("om", r, "tipo")) == "Criptomoedas"), 2)


def _gerar_grafico_cripto() -> None:
    montante = _montante_cripto_form()
    if montante <= 0:
        ss.erros_form = ["Informe o montante (R$) na descrição de Outras movimentações do tipo Criptomoedas "
                         "antes de gerar o gráfico."]
        return
    ss.erros_form = []
    ini, cred, deb = gerar_series_timeline_cripto(_txt("f_periodo"), montante, _txt("f_evasao_cripto"))
    ss.timeline_cripto = {"inicio": ini, "cred": cred, "deb": deb,
                          "sig": (_txt("f_periodo"), montante, _txt("f_evasao_cripto"))}


def _bloco_timeline_cripto() -> None:
    """Timeline de criptomoedas (só casos Cripto): mesmo racional dos repasses rápidos, mas com o montante
    informado na descrição das Outras movimentações do tipo Criptomoedas."""
    montante = _montante_cripto_form()
    if montante <= 0:
        estilo.nota("Timeline de criptomoedas: para habilitar, adicione em Outras movimentações (Bloco 3) uma "
                    "linha do tipo Criptomoedas com o montante (R$) na descrição.")
        return
    e1, _ = st.columns([1, 2])
    escolha("Timeline de transferências — Criptomoedas", "f_evasao_cripto", OPCOES_EVASAO_CRIPTO, padrao="",
            container=e1)
    if not _txt("f_evasao_cripto"):
        return
    estilo.nota("O gráfico é montado com o montante informado na descrição de Outras movimentações "
                "(Criptomoedas) e o Período preenchido no Bloco 3. \"Só Créditos\" mostra apenas valores recebidos "
                "(sem débitos) e \"Só Débitos\" apenas valores transferidos (sem créditos).")
    with estilo.variante("sm"):
        st.button("+ Gerar/atualizar gráfico (Criptomoedas)", key="gerar_grafico_cripto", type="secondary",
                  on_click=_gerar_grafico_cripto)
    tc = ss.timeline_cripto
    if tc:
        rot, cor = pilula_cripto(Caso(numero_caso="x", tipo_caso=TIPO_CRIPTO, comp_evasao_cripto=_txt("f_evasao_cripto")))
        st.html('<div class="sx-pills">'
                + estilo.pilula(rot, "R$ " + formatar_brl(montante).replace("R$", ""), "gde " + cor)
                + "</div>")
        st.image(_png_timeline(tc["inicio"], tuple(tc["cred"]), tuple(tc["deb"]), TITULO_TIMELINE_CRIPTO),
                 use_column_width=True)


def _gerar_dossie(tipo_caso: str) -> None:
    caso = montar_caso_do_formulario(tipo_caso)
    caso.numero_caso = "tmp"  # o número definitivo (ANO-N) só é reservado depois da validação
    # Caso vindo do preenchimento automático: o que não foi informado fica em branco e some do dossiê,
    # então a geração não é barrada por campos vazios (no preenchimento manual a validação continua).
    faltando = [] if ss.get("origem_ia") else validar_caso(caso)
    if not qtd_reportes_valida(caso.comp_qtd_reportes_anteriores, caso.comp_data_ultimo_reporte):  # vale também para o caso vindo do automático
        faltando.append(ERRO_QTD_REPORTES)
    if faltando:
        ss.erros_form = faltando
        ss.gerado_numero = None
        return
    ss.erros_form = []
    caso.numero_caso = store.reservar_numero_caso()
    caso.analista_email = email_do_analista()  # vale para o manual e para o automático: os dois passam por aqui
    # Métrica interna (só no banco): modo e tempo desde a escolha do modo. Sem início conhecido, fica em branco.
    caso.modo_preenchimento = ss.get("_modo_caso") or ""
    if ss.get("_inicio_caso"):
        caso.tempo_preenchimento_seg = str(max(0, int(round(time.time() - ss._inicio_caso))))
        ss._inicio_caso = None  # o próximo caso começa um novo cronômetro ao escolher o modo
    sig = (caso.mov_periodo, parse_valor_br(caso.mov_total_credito), parse_valor_br(caso.mov_total_debito),
           caso.comp_evasao)
    tl = ss.timeline
    if caso.comp_evasao:
        if tl and tl.get("sig") == sig:
            caso.timeline_inicio, caso.timeline_creditos, caso.timeline_debitos = tl["inicio"], tl["cred"], tl["deb"]
        else:
            aplicar_timeline_ao_caso(caso)
            if caso.timeline_creditos:
                ss.timeline = {"inicio": caso.timeline_inicio, "cred": caso.timeline_creditos,
                               "deb": caso.timeline_debitos, "sig": sig}
    if caso.tipo_caso == TIPO_CRIPTO and caso.comp_evasao_cripto:
        sig_c = (caso.mov_periodo, montante_cripto(caso), caso.comp_evasao_cripto)
        tc = ss.timeline_cripto
        if tc and tc.get("sig") == sig_c:
            caso.timeline_cripto_inicio = tc["inicio"]
            caso.timeline_cripto_creditos, caso.timeline_cripto_debitos = tc["cred"], tc["deb"]
        elif aplicar_timeline_cripto_ao_caso(caso):
            ss.timeline_cripto = {"inicio": caso.timeline_cripto_inicio, "cred": caso.timeline_cripto_creditos,
                                  "deb": caso.timeline_cripto_debitos, "sig": sig_c}
    caso.scorecard_tipo = caso.rubrica()
    pdf_bytes = pdf_dossie.gerar_pdf(caso, "completo")
    store.salvar_caso(caso, pdf_bytes)
    ss.gerado_numero = caso.numero_caso
    # Gravação do dossiê na base de casos (usr.sentinela_aml), feita na tela com um indicador de progresso.
    # Só o dossiê gerado é gravado; salvar Resolução ou Avaliação depois não grava nada.
    ss.sql_pendente = caso.numero_caso if gravacao_sql.configurado() else None
    ss.sql_resultado = None
    ss.sql_limpar = False


def _regravar_sql(numero: str) -> None:
    """Nova tentativa de gravar o dossiê na base (apaga antes o que tenha entrado numa falha parcial)."""
    ss.sql_pendente = numero
    ss.sql_limpar = True


def _gravar_na_base(caso: Caso) -> None:
    """Grava o dossiê na base de casos e guarda o resultado para mostrar ao analista."""
    with st.spinner("Gravando o dossiê na base de casos…"):
        status, msg = gravacao_sql.gravar_se_configurado(caso, limpar=bool(ss.get("sql_limpar")))
    ss.sql_pendente = None
    ss.sql_limpar = False
    ss.sql_resultado = {"numero": caso.numero_caso, "status": status, "msg": msg}


def _bloco_resp_legal() -> None:
    estilo.subtitulo("Campos adicionais — Caso Under 18")
    c1, c2 = st.columns(2)
    campo("Nome do responsável legal", "f_rep_nome", obrig=True, container=c1)
    campo("Renda presumida do responsável legal", "f_rep_renda", obrig=True, container=c2)
    c3, c4 = st.columns(2)
    campo("Registro profissional do responsável legal", "f_rep_regprof", obrig=True, container=c3)
    campo("Registro societário do responsável legal", "f_rep_regsoc", obrig=True, container=c4)
    c5, c6 = st.columns(2)
    campo("Histórico de PLD do responsável legal", "f_rep_hpld", obrig=True, container=c5)
    campo("Histórico de fraude do responsável legal", "f_rep_hfraude", obrig=True, container=c6)


def tela_formulario() -> None:
    tipo_caso = ss.tipo_caso_novo or TIPOS_CASO[0]
    eh_pj = tipo_caso == TIPO_PJ
    restaurar_formulario()

    if ss.ia_avisos:
        st.info("**Revise o que a IA preencheu.** " + " ".join(f"• {a}" for a in ss.ia_avisos))

    # ---- BLOCO 1 ----
    with estilo.cartao():
        estilo.cabecalho_bloco("Bloco 1", "Alerta / Sentença")
        st.html('<div class="sx-rot-fixo">Tipo de caso de calibração</div>'
                f'<div class="sx-pill-tracejada">{tipo_caso}</div>')
        c1, c2 = st.columns(2)
        campo("Fator gerador/alerta", "f_fator", obrig=True, container=c1)
        campo("Data do alerta", "f_data_alerta", padrao=formatar_data_br(date.today()), obrig=True, container=c2)
        campo("Descrição da sentença", "f_sentenca", obrig=True, area=True, altura=80)

    # ---- BLOCO 2 ----
    with estilo.cartao():
        estilo.cabecalho_bloco("Bloco 2", "KYC - Know Your Customer")
        if eh_pj:
            c1, c2, c3 = st.columns(3)
            campo("Nome da empresa", "f_empresa", obrig=True, container=c1)
            campo("Data de abertura", "f_emp_data", obrig=True, container=c2)
            campo("Ramo de atividade", "f_emp_ramo", obrig=True, container=c3)
            c4, c5, c6 = st.columns(3)
            campo("Porte", "f_emp_porte", obrig=True, container=c4)
            campo("Faturamento presumido", "f_emp_fat", obrig=True, container=c5)
            campo("Endereço", "f_emp_end", obrig=True, container=c6)
            selecao_estreita("Presença online", "f_pres_online", SIM_NAO)
            selecao_estreita("Fachada da empresa", "f_fachada", SIM_NAO)
        else:
            if tipo_caso == TIPO_UNDER18:
                _bloco_resp_legal()
            c1, c2, c3 = st.columns(3)
            campo("Nome do cliente", "f_nome", obrig=True, container=c1)
            campo("Idade", "f_idade", obrig=True, container=c2)
            campo("Cidade/Estado", "f_cidade", obrig=True, container=c3)
            nome_atual = _txt("f_nome")
            if nome_atual and inferir_genero(nome_atual) is None:
                g1, _ = st.columns([1, 2])
                escolha("Gênero do cliente (nome ambíguo)", "f_genero", list(GENEROS), padrao="", obrig=True,
                        container=g1)
                if GENEROS.get(ss.get("f_genero", ""), "") == "":
                    estilo.nota("Não foi possível inferir o gênero pelo primeiro nome. Informe para definir o "
                                "avatar do dossiê.")
            c4, c5 = st.columns(2)
            campo("Última atualização cadastral", "f_ult_atualizacao", obrig=True, container=c4)
            campo("Profissão informada pelo cliente", "f_profissao", obrig=True, container=c5)
            c6, c7, c8 = st.columns(3)
            campo("Renda presumida do cliente", "f_renda", obrig=True, container=c6)
            campo("Registros profissionais", "f_regprof", obrig=True, container=c7)
            escolha("Registros societários", "f_regsoc", SIM_NAO, obrig=True, container=c8)
            if ss.get("f_regsoc") == "Sim":
                s1, s2, s3, s4 = st.columns(4)
                campo("Razão social", "f_rs_razao", obrig=True, container=s1)
                campo("Data de abertura", "f_rs_data", obrig=True, container=s2)
                campo("Situação cadastral", "f_rs_situacao", obrig=True, container=s3)
                campo("Ramo de atividade", "f_rs_ramo", obrig=True, container=s4)

        selecao_estreita("Região de risco", "f_regiao", SIM_NAO)
        if ss.get("f_regiao") == "Sim":
            r1, r2 = st.columns(2)
            escolha("Risco da região", "f_tipo_regiao", TIPOS_REGIAO_RISCO_1, obrig=True, container=r1)
            if ss.get("f_tipo_regiao") == TIPOS_REGIAO_RISCO_1[2]:
                campo("Qual região de risco?", "f_tipo_regiao2", obrig=True, container=r2)
        selecao_estreita("PEP", "f_pep", SIM_NAO)
        if ss.get("f_pep") == "Sim":
            p1, p2 = st.columns([1, 2])
            escolha("Tipo de PEP", "f_tipo_pep", TIPOS_PEP, obrig=True, container=p1)
            campo("Descrição do PEP e carência", "f_desc_pep", obrig=True, container=p2)
        selecao_estreita("Mídia negativa", "f_midia", SIM_NAO)
        if ss.get("f_midia") == "Sim":
            campo("Detalhes da mídia negativa", "f_midia_d", obrig=True,
                  ph="Link da mídia, ou breve resumo, data e fonte")
        selecao_estreita("Histórico de PLD", "f_hpld", SIM_NAO)
        if ss.get("f_hpld") == "Sim":
            campo("Detalhes do histórico de PLD", "f_hpld_d", obrig=True)
        selecao_estreita("Histórico de fraudes", "f_hfraude", SIM_NAO)
        if ss.get("f_hfraude") == "Sim":
            campo("Detalhes do histórico de fraude", "f_hfraude_d", obrig=True)
        campo("Outras informações relevantes", "f_outras_info", area=True, altura=120,
              ph="Uma informação por linha. Ex: redes sociais, processos, compartilhamento de dispositivo e, "
                 "em NuInvest/Crypto, os dados específicos do caso")

    # ---- BLOCO 2.1 (PJ) ----
    if eh_pj:
        with estilo.cartao():
            estilo.cabecalho_bloco("Bloco 2.1", "Informações sobre o sócio")
            for rid in _lista("so"):
                k = lambda c, rid=rid: _kr("so", rid, c)  # noqa: E731
                with st.container(border=True):
                    estilo.marcador("sx-sub")
                    c1, c2, c3 = st.columns(3)
                    campo("Nome", k("nome"), obrig=True, container=c1)
                    campo("Idade", k("idade"), obrig=True, container=c2)
                    campo("Endereço", k("endereco"), obrig=True, container=c3)
                    c4, c5 = st.columns(2)
                    campo("Renda presumida", k("renda"), obrig=True, container=c4)
                    campo("Patrimônio", k("patrimonio"), container=c5)
                    for fila in ((("Região de risco", "regiao"), ("PEP", "pep"), ("Mídia negativa", "midia")),
                                 (("Histórico de PLD", "hpld"), ("Histórico de fraude", "hfraude"))):
                        cols = st.columns(3)
                        for col, (rot, c) in zip(cols, fila):
                            escolha(rot, k(c), SIM_NAO, obrig=True, container=col)
                        cols = st.columns(3)
                        for col, (rot, c) in zip(cols, fila):
                            if ss.get(k(c)) != "Sim":
                                continue
                            if c == "regiao":
                                escolha("Risco da região", k("tipo_regiao"), TIPOS_REGIAO_RISCO_1, container=col)
                            elif c == "pep":
                                escolha("Tipo de PEP", k("tipo_pep"), TIPOS_PEP, container=col)
                                campo("Descrição do PEP e carência", k("desc_pep"), container=col)
                            else:
                                campo(f"Detalhes — {rot}", k(c + "_d"), container=col)
            b1, b2, _ = st.columns([1.2, 1, 3])
            with b1, estilo.variante("sm"):
                st.button("+ Adicionar sócio", key="add_so", type="secondary", on_click=add_linha, args=("so",))
            with b2, estilo.variante("sm"):
                st.button("Remover", key="rem_so", type="secondary", on_click=rem_ultima, args=("so",),
                          disabled=not _lista("so"))

    # ---- BLOCO 3 ----
    with estilo.cartao():
        estilo.cabecalho_bloco("Bloco 3", "Resumo de movimentações")
        campo("Período", "f_periodo", obrig=True, ph="Ex: 01/06/2026 até 01/08/2026")
        _bloco_lado("Crédito", "cred", "f_tot_cred", "f_tot_cp_cred", tipo_caso)
        _bloco_lado("Débito", "deb", "f_tot_deb", "f_tot_cp_deb", tipo_caso)
        st.html('<div class="sx-sub-rot">Outras movimentações (opcional)</div>')
        for rid in _lista("om"):
            c1, c2 = st.columns([1, 3])
            escolha("Tipo", _kr("om", rid, "tipo"), TIPOS_OUTRAS_MOV, container=c1)
            campo("Descrição", _kr("om", rid, "info"), area=True, altura=80, container=c2)
        b1, b2, _ = st.columns([1.8, 1, 2.6])
        with b1, estilo.variante("sm"):
            st.button("+ Adicionar outra movimentação", key="add_om", type="secondary", on_click=add_linha, args=("om",))
        with b2, estilo.variante("sm"):
            st.button("Remover", key="rem_om", type="secondary", on_click=rem_ultima, args=("om",),
                      disabled=not _lista("om"))

    # ---- BLOCO 4 ----
    with estilo.cartao():
        estilo.cabecalho_bloco("Bloco 4", "Thundera - AML 360")
        selecao_estreita("Transações em perfil de arredondamento nas unidades de milhar ou em valores aproximados",
                         "f_arred", SIM_NAO)
        if ss.get("f_arred") == "Sim":
            for rid in _lista("ar"):
                c1, c2, c3 = st.columns(3)
                escolha("Créditos ou débitos", _kr("ar", rid, "cd"), ["Créditos", "Débitos"], obrig=True, container=c1)
                campo("Quantidade", _kr("ar", rid, "qtd"), obrig=True, container=c2)
                campo("Valor", _kr("ar", rid, "valor"), obrig=True, ph="Ex: R$1.000,00", container=c3)
            b1, b2, _ = st.columns([1.6, 1, 2.8])
            with b1, estilo.variante("sm"):
                st.button("+ Adicionar quantidade/valor", key="add_ar", type="secondary", on_click=add_linha,
                          args=("ar",))
            with b2, estilo.variante("sm"):
                st.button("Remover", key="rem_ar", type="secondary", on_click=rem_ultima, args=("ar",),
                          disabled=not _lista("ar"))
        selecao_estreita("Mensagens Pix", "f_pix", SIM_NAO)
        if ss.get("f_pix") == "Sim":
            for rid in _lista("px"):
                c1, c2, c3 = st.columns(3)
                escolha("Créditos ou débitos", _kr("px", rid, "cd"), ["Créditos", "Débitos"], obrig=True, container=c1)
                campo("Quantidade", _kr("px", rid, "qtd"), obrig=True, container=c2)
                campo("Mensagem Pix", _kr("px", rid, "msg"), obrig=True, container=c3)
            b1, b2, _ = st.columns([2, 1, 2.4])
            with b1, estilo.variante("sm"):
                st.button("+ Adicionar quantidade e mensagem Pix", key="add_px", type="secondary", on_click=add_linha,
                          args=("px",))
            with b2, estilo.variante("sm"):
                st.button("Remover", key="rem_px", type="secondary", on_click=rem_ultima, args=("px",),
                          disabled=not _lista("px"))
        e1, _ = st.columns([1, 2])
        escolha("Timeline de transferências", "f_evasao", OPCOES_EVASAO, padrao="", obrig=True, container=e1)
        if _txt("f_evasao"):
            estilo.nota("O gráfico é montado automaticamente com base no Total de Créditos, Total de Débitos e "
                        "Período preenchidos no Bloco 3. \"Só Créditos\" mostra apenas créditos (sem débitos); \"Só "
                        "Débitos\", apenas débitos (sem créditos).")
            with estilo.variante("sm"):
                st.button("+ Gerar/atualizar gráfico", key="gerar_grafico", type="secondary", on_click=_gerar_grafico)
            tl = ss.timeline
            if tl:
                ver_c, ver_d = lados_da_timeline(_txt("f_evasao"))
                st.html('<div class="sx-pills">'
                        + (estilo.pilula("Créditos", "R$ " + formatar_brl(parse_valor_br(_txt("f_tot_cred"))).replace("R$", ""), "gde verde") if ver_c else "")
                        + (estilo.pilula("Débitos", "R$ " + formatar_brl(parse_valor_br(_txt("f_tot_deb"))).replace("R$", ""), "gde vermelho") if ver_d else "")
                        + "</div>")
                st.image(_png_timeline(tl["inicio"], tuple(tl["cred"]), tuple(tl["deb"])), use_column_width=True)
        if tipo_caso == TIPO_CRIPTO:
            _bloco_timeline_cripto()
        campo("Mudança de comportamento", "f_mudanca", area=True, altura=130)
        esquerda = st.columns(2)[0]  # um campo embaixo do outro
        campo("Data de abertura da conta", "f_data_conta", obrig=True, ph="DD/MM/AAAA", container=esquerda)
        campo("Data e Motivo do Último Reporte (Opcional)", "f_ultimo_reporte", ph=PH_ULTIMO_REPORTE,
              container=esquerda)
        if _txt("f_ultimo_reporte"):  # só aparece com o último reporte preenchido
            campo("Quantidade de reportes anteriores", "f_qtd_reportes", obrig=True, ph="Ex: 2", container=esquerda)
        estilo.nota("Sem data e motivo do último reporte, o dossiê informa que não há Histórico de AML. Ao "
                    "preencher, a quantidade de reportes anteriores é obrigatória (número de 1 em diante).")

    estilo.nota("Parecer Final do Analista, Alíneas Específicas e Diligência ficam disponíveis para preenchimento "
                "dentro do dossiê, após a geração — durante a calibração do time.")
    if ss.erros_form:
        estilo.msg_erro("Faltam campos obrigatórios: " + "; ".join(ss.erros_form) + ".")
    b1, b2, _ = st.columns([1.5, 1, 3])
    with b1:
        st.button("Gerar dossiê do caso", key="gerar_dossie", type="primary", on_click=_gerar_dossie, args=(tipo_caso,))
    with b2:
        st.button("← Voltar", key="form_voltar", type="secondary", on_click=ir_para, args=("modo_preenchimento",))

    numero = ss.gerado_numero
    if numero:
        caso = store.carregar_caso(numero)
        if caso:
            estilo.msg_ok(f"Dossiê {numero} salvo no Banco de Dossiês.")
            if AVISO_ARMAZENAMENTO:
                st.warning(AVISO_ARMAZENAMENTO)
            if ss.get("sql_pendente") == numero:
                _gravar_na_base(caso)
            res = ss.get("sql_resultado")
            if res and res["numero"] == numero:
                if res["status"] == "ok":
                    estilo.msg_ok(f"Dossiê gravado também na base de casos ({res['msg']}), disponível para consulta.")
                elif res["status"] == "erro":
                    st.warning("O dossiê foi salvo no Banco de Dossiês, mas não foi possível gravá-lo na base de "
                               f"casos: {res['msg']}")
                    st.button("Tentar gravar na base novamente", key="regravar_sql", type="secondary",
                              on_click=_regravar_sql, args=(numero,))
            elif not gravacao_sql.configurado():
                st.info("O dossiê NÃO foi gravado na base de casos: a gravação está desativada neste ambiente "
                        "(SENTINELA_SQL_WAREHOUSE_ID não definida).")
            st.button(f"\U0001F4C4 Clique aqui para ver o dossiê {numero}", key="ver_dossie_gerado", type="primary",
                      on_click=ver_dossie, args=(numero, "formulario"))
            pdf = store.carregar_pdf(numero)
            if pdf:
                st.download_button("⬇ Baixar PDF do dossiê", data=pdf, file_name=f"dossie_{numero}.pdf",
                                   mime="application/pdf", key="dl_gerado")
            st.html(dossie_html.cabecalho_html(caso))
            for h in dossie_html.informacoes_html(caso):
                st.html(h)


# ---------------------------------------------------------------------------
# DOSSIÊ: Informações, Resolução e Avaliação
# ---------------------------------------------------------------------------
def _digest_resolucao(caso: Caso) -> str:
    """Resumo do que cada grupo digitou na Resolução e na Avaliação. Entra na chave do cache do PDF: o cache é
    compartilhado entre as sessões, e grupos diferentes no mesmo caso não podem receber o PDF um do outro."""
    dados = {c: getattr(caso, c) for c in CAMPOS_RASCUNHO}
    return hashlib.sha1(json.dumps(dados, sort_keys=True, default=str, ensure_ascii=False).encode()).hexdigest()


@st.cache_data(show_spinner=False, max_entries=48)
def _pdf_cache(numero: str, atualizado_em: str, escopo: str, extra: str, _caso: Caso) -> bytes:
    return pdf_dossie.gerar_pdf(_caso, escopo)


# A Resolução do Caso e a Avaliação de Qualidade NÃO são gravadas no banco: ficam só na sessão de quem está na tela
# (um rascunho por caso). "Salvar" guarda os dados digitados para gerar o PDF, então vários grupos podem trabalhar no
# mesmo caso ao mesmo tempo, cada um na sua própria tela.
CAMPOS_RASCUNHO = ("parecer_final", "alineas", "jurisprudencias_selecionadas", "razoes_clear_selecionadas",
                   "razoes_cancelamento_selecionadas", "anexos", "diligencia", "resolucao_salva_em",
                   "resolucao_bloqueada_em", "scorecard_tipo", "scorecard_drivers_marcados", "scorecard_feedback",
                   "scorecard_salvo_em")


def _com_rascunho(caso: Caso) -> Caso:
    """O caso do banco com a Resolução e a Avaliação em branco, mais o que esta sessão já salvou na tela."""
    vazio = Caso(numero_caso=caso.numero_caso, tipo_caso=caso.tipo_caso)
    for campo_ in CAMPOS_RASCUNHO:
        setattr(caso, campo_, copy.deepcopy(getattr(vazio, campo_)))
    for campo_, valor in ss.rascunhos.get(caso.numero_caso, {}).items():
        setattr(caso, campo_, copy.deepcopy(valor))
    return caso


def _caso_da_tela(numero: str) -> Optional[Caso]:
    caso = store.carregar_caso(numero)
    if caso is None:
        base = ss.get("dossie_base") or {}
        caso = base.get("caso") if base.get("status") == "ok" and base.get("numero") == numero else None
    return _com_rascunho(caso) if caso else None


def _guardar_rascunho(caso: Caso) -> None:
    ss.rascunhos[caso.numero_caso] = {c: copy.deepcopy(getattr(caso, c)) for c in CAMPOS_RASCUNHO}


def _quando(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m/%Y, %H:%M:%S")
    except (TypeError, ValueError):
        return iso or ""


def _selo_do_caso(caso: Caso) -> None:
    est = estilo_diligencia(caso.diligencia)
    if est == "pendente":
        estilo.selo("Diligência pendente", "pendente")
    else:
        estilo.selo(caso.diligencia, est)


# -- Resolução --------------------------------------------------------------

def _res_valor(caso: Caso, secao: str) -> Any:
    return {
        "parecer": caso.parecer_final, "alineas": caso.alineas,
        "jurisprudencias": caso.jurisprudencias_selecionadas,
        "razoes_clear": caso.razoes_clear_selecionadas,
        "razoes_cancelamento": caso.razoes_cancelamento_selecionadas,
        "anexos": caso.anexos,
        "diligencia": caso.diligencia,
    }[secao]


def _res_ler_widgets(caso: Caso, secao: str) -> None:
    n = caso.numero_caso
    if secao == "parecer":
        caso.parecer_final = ss.get(f"res_{n}_parecer", caso.parecer_final)
    elif secao == "alineas":
        caso.alineas = ss.get(f"res_{n}_alineas", caso.alineas)
    elif secao == "jurisprudencias":
        sel = []
        for grupo, opcoes in (("nupag", JURISPRUDENCIA_NUPAGAMENTOS), ("rep", JURISPRUDENCIA_REPORTAR_NUINVEST),
                              ("repcanc", JURISPRUDENCIA_REPORTAR_CANCELAR_NUINVEST)):
            sel += [o for i, o in enumerate(opcoes) if ss.get(f"res_{n}_jur_{grupo}_{i}", o in caso.jurisprudencias_selecionadas)]
        caso.jurisprudencias_selecionadas = sel
    elif secao == "razoes_clear":
        caso.razoes_clear_selecionadas = [o for i, o in enumerate(RAZOES_CLEAR)
                                          if ss.get(f"res_{n}_clear_{i}", o in caso.razoes_clear_selecionadas)]
    elif secao == "razoes_cancelamento":
        caso.razoes_cancelamento_selecionadas = [
            o for i, o in enumerate(RAZOES_CANCELAMENTO)
            if ss.get(f"res_{n}_canc_{i}", o in caso.razoes_cancelamento_selecionadas)]
    elif secao == "anexos":
        caso.anexos = ss.get(f"res_{n}_anexos", caso.anexos)
    elif secao == "diligencia":
        v = ss.get(f"res_{n}_diligencia", caso.diligencia)
        caso.diligencia = v if v in DILIGENCIAS else ""


def _salvar_caso_inteiro(numero: str) -> None:
    caso = _caso_da_tela(numero)
    if not caso:
        return
    agora = agora_iso()
    for secao in caso.secoes_resolucao():
        if secao not in caso.resolucao_salva_em:
            _res_ler_widgets(caso, secao)
            caso.resolucao_salva_em[secao] = agora
    caso.resolucao_bloqueada_em = agora
    _guardar_rascunho(caso)


def _reabrir_caso(numero: str) -> None:
    caso = _caso_da_tela(numero)
    if caso:
        caso.resolucao_bloqueada_em = ""
        caso.resolucao_salva_em = {}
        _guardar_rascunho(caso)


def _bloqueada(caso: Caso, secao: str) -> bool:
    return bool(caso.resolucao_bloqueada_em) or secao in caso.resolucao_salva_em


def _secao_resolucao(caso: Caso, secao: str, titulo: str, rotulo_pendente: str, corpo_fn, caixa_pendente="pend",
                     vazio_ok: bool = False) -> None:
    """Cartão de uma seção da Resolução: título, caixa (pendente/preenchida) e corpo. O salvamento é um só,
    no fim da aba (`_barra_salvar_resolucao`)."""
    travada = _bloqueada(caso, secao)
    with estilo.cartao():
        estilo.titulo_secao(titulo)
        with estilo.caixa("ok" if travada else caixa_pendente):
            estilo.rotulo_estado("Preenchido e bloqueado na calibração do time" if travada else rotulo_pendente, travada)
            corpo_fn(travada)


def _checkboxes(caso: Caso, prefixo: str, opcoes: List[str], marcadas: List[str], travada: bool) -> None:
    for i, o in enumerate(opcoes):
        chave = f"res_{caso.numero_caso}_{prefixo}_{i}"
        _init(chave, o in marcadas)
        st.checkbox(o, key=chave, disabled=travada)


AVISO_SALVAR = ("Clique em salvar só depois de conferir as informações e de preencher todos os campos. Salvar guarda "
                "os dados só nesta tela, para gerar o PDF: nada é gravado no banco. Baixe o PDF antes de fechar ou "
                "atualizar a página.")


def _barra_salvar_resolucao(caso: Caso) -> None:
    """Único botão de salvar da aba, no fim da página, com o aviso acima e o PDF da Resolução logo abaixo."""
    n = caso.numero_caso
    with estilo.cartao():
        if caso.resolucao_bloqueada_em:
            st.button("Informações salvas e bloqueadas", key=f"bloq_{n}", disabled=True)
            estilo.salvo_em(f"Caso salvo e bloqueado em {_quando(caso.resolucao_bloqueada_em)}.")
            with estilo.variante("lnk"):
                st.button("Reabrir para edição", key=f"reabrir_{n}", on_click=_reabrir_caso, args=(n,))
            pdf = _pdf_cache(n, caso.atualizado_em, "resolucao", _digest_resolucao(caso), caso)
            st.download_button("Baixar Resolução do Caso via PDF", data=pdf, file_name=f"dossie_{n}_resolucao.pdf",
                               mime="application/pdf", key=f"dl_res_{n}")
        else:
            if caso.resolucao_salva_em:  # casos antigos, com seções salvas uma a uma, ainda podem ser reabertos
                with estilo.variante("lnk"):
                    st.button("Reabrir para edição", key=f"reabrir_{n}", on_click=_reabrir_caso, args=(n,))
            estilo.nota(AVISO_SALVAR)
            st.button("Salvar informações do caso", key=f"salvar_caso_{n}", type="primary",
                      on_click=_salvar_caso_inteiro, args=(n,))
            st.button("Baixar Resolução do Caso via PDF", key=f"dl_res_off_{n}", disabled=True)
            estilo.nota("O PDF fica disponível depois de salvar. Ele inclui as abas Informações do Caso e "
                        "Resolução do Caso.")


def _aba_resolucao(caso: Caso) -> None:
    n = caso.numero_caso
    _selo_do_caso(caso)

    def parecer(tr):
        campo("Parecer", f"res_{n}_parecer", padrao=caso.parecer_final, area=True, altura=170, desabilitado=tr,
              ph="Elaboração livre do parecer, sem limite de caracteres.", oculto_rotulo=True)

    def alineas(tr):
        campo("Alíneas", f"res_{n}_alineas", padrao=caso.alineas, area=True, altura=140, desabilitado=tr,
              ph="Insira as alíneas aplicáveis, sem limite de caracteres.", oculto_rotulo=True)

    def jurisprudencias(tr):
        for titulo, prefixo, opcoes in (
                ("Opções de Jurisprudência para NuPagamentos", "jur_nupag", JURISPRUDENCIA_NUPAGAMENTOS),
                ("Jurisprudências para Reportar (NuInvest)", "jur_rep", JURISPRUDENCIA_REPORTAR_NUINVEST),
                ("Jurisprudências para Reportar e Cancelar (NuInvest)", "jur_repcanc",
                 JURISPRUDENCIA_REPORTAR_CANCELAR_NUINVEST)):
            estilo.subtitulo(titulo)
            _checkboxes(caso, prefixo, opcoes, caso.jurisprudencias_selecionadas, tr)

    def razoes_clear(tr):
        _checkboxes(caso, "clear", RAZOES_CLEAR, caso.razoes_clear_selecionadas, tr)

    def razoes_canc(tr):
        _checkboxes(caso, "canc", RAZOES_CANCELAMENTO, caso.razoes_cancelamento_selecionadas, tr)

    def anexos(tr):
        campo("Anexos", f"res_{n}_anexos", padrao=caso.anexos, area=True, altura=130, desabilitado=tr,
              ph="Informe se você irá anexar algum documento e qual para este caso "
                 "(apenas a descrição e um anexo por linha).", oculto_rotulo=True)

    def diligencia(tr):
        chave = f"res_{n}_diligencia"
        opcoes = [""] + DILIGENCIAS
        if ss.get(chave) not in opcoes:
            ss[chave] = caso.diligencia if caso.diligencia in DILIGENCIAS else ""
        st.selectbox("Diligência", opcoes, key=chave, disabled=tr, label_visibility="collapsed",
                     format_func=lambda x: x if x else "Selecione")

    pend = "Pendente — preencher na calibração do time"
    _secao_resolucao(caso, "parecer", "Parecer Final do Analista", pend, parecer)
    _secao_resolucao(caso, "alineas", "Alíneas", pend, alineas)
    _secao_resolucao(caso, "jurisprudencias", "Jurisprudências", "Seleção múltipla — opcional", jurisprudencias)
    _secao_resolucao(caso, "razoes_clear", "Razões de Clear", "Seleção múltipla — opcional", razoes_clear)
    _secao_resolucao(caso, "razoes_cancelamento", "Razões de Cancelamento", "Seleção múltipla — opcional",
                     razoes_canc)
    if caso.tipo_caso == TIPO_CRIPTO:
        _secao_resolucao(caso, "anexos", "Anexos", "Opcional — informe os documentos anexados", anexos)
    _secao_resolucao(caso, "diligencia", "Diligência", "Pendente — definir na calibração do time", diligencia,
                     caixa_pendente="dash")
    _barra_salvar_resolucao(caso)


# -- Avaliação de Qualidade ------------------------------------------------

def _drivers_marcados(caso: Caso, travada: bool) -> List[str]:
    """Critérios marcados agora (widgets) ou salvos (se travada)."""
    n = caso.numero_caso
    if travada:
        return list(caso.scorecard_drivers_marcados)
    marcados = []
    for cat in listar_drivers_scorecard(caso.rubrica()):
        for i, d in enumerate(cat["drivers"]):
            chave = f"av_{n}_{cat['categoria']}_{i}"
            if ss.get(chave, d["nome"] in caso.scorecard_drivers_marcados):
                marcados.append(d["nome"])
    return marcados


def _salvar_avaliacao(numero: str) -> None:
    caso = _caso_da_tela(numero)
    if not caso:
        return
    caso.scorecard_tipo = caso.rubrica()
    caso.scorecard_drivers_marcados = _drivers_marcados(caso, False)
    caso.scorecard_feedback = ss.get(f"av_{numero}_feedback", caso.scorecard_feedback)
    caso.scorecard_salvo_em = agora_iso()
    _guardar_rascunho(caso)


def _reabrir_avaliacao(numero: str) -> None:
    caso = _caso_da_tela(numero)
    if caso:
        caso.scorecard_salvo_em = ""
        _guardar_rascunho(caso)


def _aba_avaliacao(caso: Caso) -> None:
    n = caso.numero_caso
    travada = bool(caso.scorecard_salvo_em)
    rubrica = caso.rubrica()
    marcados = _drivers_marcados(caso, travada)
    nota = calcular_nota_scorecard(rubrica, marcados)
    feedback_atual = ss.get(f"av_{n}_feedback", caso.scorecard_feedback)

    with estilo.cartao():
        estilo.titulo_secao(f"Avaliação de Qualidade — {rubrica}")
        faixa = faixa_nota(nota)
        st.html('<div class="sx-nota-box"><div class="sx-nota-rot">Nota final</div>'
                f'<div class="sx-nota-val {faixa}">{formatar_nota(nota)}</div></div>')
        for cat in listar_drivers_scorecard(rubrica):
            estilo.subtitulo(f"Categoria: {cat['categoria']} — Peso {cat['peso'] * 100:.0f}%")
            for i, d in enumerate(cat["drivers"]):
                chave = f"av_{n}_{cat['categoria']}_{i}"
                _init(chave, d["nome"] in caso.scorecard_drivers_marcados)
                st.checkbox(d["nome"], key=chave, disabled=travada)
                st.html(f'<div class="sx-drv-desc">{_esc(d["aplicabilidade"])}</div>')
        estilo.subtitulo("Feedback de Qualidade")
        campo("Feedback de qualidade", f"av_{n}_feedback", padrao=caso.scorecard_feedback, area=True, altura=120,
              desabilitado=travada, oculto_rotulo=True)

    # Fim da aba: aviso, único botão de salvar, PDF desta aba e PDF completo (3 abas)
    with estilo.cartao():
        if travada:
            st.button("Avaliação salva e bloqueada", key=f"bloq_av_{n}", disabled=True)
            estilo.salvo_em(f"Avaliação salva em {_quando(caso.scorecard_salvo_em)}. Nota final: {formatar_nota(nota)}.")
            with estilo.variante("lnk"):
                st.button("Reabrir para edição", key=f"reabrir_av_{n}", on_click=_reabrir_avaliacao, args=(n,))
        else:
            estilo.nota(AVISO_SALVAR)
            st.button("Salvar Avaliação", key=f"salvar_av_{n}", type="primary", on_click=_salvar_avaliacao, args=(n,))
        tmp = Caso.from_dict(caso.to_dict())
        tmp.scorecard_drivers_marcados = marcados
        tmp.scorecard_feedback = feedback_atual
        extra = _digest_resolucao(tmp)
        pdf = _pdf_cache(n, caso.atualizado_em, "avaliacao", extra, tmp)
        st.download_button("Baixar Avaliação de Qualidade via PDF", data=pdf, file_name=f"dossie_{n}_avaliacao.pdf",
                           mime="application/pdf", key=f"dl_av_{n}")
        completo = _pdf_cache(n, caso.atualizado_em, "completo", extra, tmp)
        st.download_button("Baixar PDF Completo (3 Abas)", data=completo, file_name=f"dossie_{n}.pdf",
                           mime="application/pdf", key=f"dl_completo_{n}")


def _esc(texto: str) -> str:
    from html import escape
    return escape(texto or "")


def tela_dossie() -> None:
    numero = ss.get("caso_selecionado")
    caso = store.carregar_caso(numero) if numero else None
    # "Informações do Caso" vêm da base de casos; Resolução e Avaliação só existem nos arquivos
    if numero and (not ss.get("dossie_base") or ss.dossie_base["numero"] != numero):
        status, da_base, msg = gravacao_sql.carregar_se_configurado(numero)
        ss.dossie_base = {"numero": numero, "status": status, "caso": da_base, "msg": msg}
    base = ss.get("dossie_base") or {"status": "desativado", "caso": None, "msg": ""}
    if not caso and base["status"] == "ok":
        caso = base["caso"]  # caso que só existe na base: Resolução e Avaliação começam em branco
    if caso:
        _com_rascunho(caso)  # Resolução e Avaliação: só o que esta sessão salvou na tela, nunca o que está no banco
    if not caso:
        estilo.msg_erro("Caso não encontrado.")
        st.button("← Voltar ao Banco de Dossiês", key="dossie_nao_achou", type="secondary",
                  on_click=ir_para, args=("banco",))
        return

    st.html(dossie_html.cabecalho_html(caso))
    aba1, aba2, aba3 = st.tabs(["Informações do Caso", "Resolução do Caso", "Avaliação de Qualidade"])
    with aba1:
        if base["status"] == "ok":
            st.caption(f"Dossiê lido da base de casos ({base['msg']}).")
        elif base["status"] == "nao_encontrado":
            st.warning(f"Este caso não está na base de casos ({base['msg']}); exibindo o dossiê salvo no Banco de "
                       "Dossiês.")
        elif base["status"] == "erro":
            st.warning(f"Não foi possível ler o dossiê da base de casos ({base['msg']}); exibindo o dossiê salvo "
                       "no Banco de Dossiês.")
        for h in dossie_html.informacoes_html(base["caso"] if base["status"] == "ok" else caso):
            st.html(h)
    with aba2:
        _aba_resolucao(caso)
    with aba3:
        _aba_avaliacao(caso)
    # Voltar fica no fim da página, abaixo de qualquer aba
    with estilo.variante("topo"):
        st.button("← Voltar ao Sentinela", key="dossie_voltar_btn", type="primary", on_click=voltar_do_dossie)
    st.html(f'<div class="sx-rodape">Sentinela PLD · Dossiê gerado em {_quando(caso.criado_em)} '
            '· Uso interno e confidencial</div>')


# ---------------------------------------------------------------------------
# BANCO DE DOSSIÊS
# ---------------------------------------------------------------------------
def _buscar() -> None:
    ss.banco_modo = "busca"
    ss.caso_selecionado = None


POR_PAGINA = 10  # casos por página no "Banco de Dossiês - Completo"


def _abrir_banco_completo() -> None:
    ss.banco_pagina = 0
    ss.caso_selecionado = None
    ir_para("banco_completo")


def _pagina(delta: int) -> None:
    ss.banco_pagina = max(0, int(ss.get("banco_pagina") or 0) + delta)


def _voltar_ao_banco() -> None:
    ss.banco_modo = ""
    ss.banco_pagina = 0
    ir_para("banco")


def _rotulo_caso(item: Dict[str, Any]) -> str:
    """Só o número e o nome do cliente (sem tipo nem status)."""
    nome = (item.get("nome_cliente") or "").strip()
    return f"{item['numero_caso']}  —  {nome}" if nome else str(item["numero_caso"])


def _lista_de_casos(itens: List[Dict[str, Any]], origem: str) -> None:
    with estilo.variante("linhas"):
        for item in itens:
            st.button(_rotulo_caso(item), key=f"abrir_{item['numero_caso']}", type="secondary",
                      on_click=ver_dossie, args=(item["numero_caso"], origem))


def _casos_salvos() -> List[Dict[str, Any]]:
    """Todos os dossiês salvos: os da base de casos (se configurada) e os do Banco de Dossiês em arquivos."""
    arquivos = store.listar_indice()
    status, da_base, msg = gravacao_sql.listar_se_configurado()
    if status == "erro":
        st.warning(f"Não foi possível consultar a base de casos ({msg}); exibindo só os dossiês do Banco de Dossiês.")
    if status != "ok":
        return arquivos
    por_numero = {i["numero_caso"]: i for i in arquivos}
    lista = [{**por_numero.get(i["numero_caso"], {}), **{k: v for k, v in i.items() if v}} for i in da_base]
    na_base = {i["numero_caso"] for i in da_base}
    lista += [i for i in arquivos if i["numero_caso"] not in na_base]
    lista.sort(key=lambda i: i.get("criado_em", ""), reverse=True)
    return lista


def tela_banco() -> None:
    estilo.titulo_cartao("Gerador de Casos - Calibração", "BANCO DE DOSSIÊS", pequeno=True,
                         classe_titulo="sx-title-banco")
    if AVISO_ARMAZENAMENTO:
        st.warning(AVISO_ARMAZENAMENTO)
    c1, c2 = st.columns([4, 1.1], vertical_alignment="bottom")
    with c1:
        campo("Consultar por número do caso, nome do cliente ou e-mail do analista", "banco_termo",
              ph="Ex: 2026-3, Maria Souza ou nome.sobrenome@empresa.com", on_change=_buscar)
    with c2:
        st.button("Buscar", key="banco_buscar", type="primary", on_click=_buscar)
    with estilo.variante("larga"):
        st.button("Banco de Dossiês - Completo", key="banco_tudo", type="secondary", on_click=_abrir_banco_completo)

    termo = (ss.get("banco_termo") or "").strip()
    if ss.banco_modo == "busca" and termo:
        resultados = [i for i in _casos_salvos() if caso_combina_com_busca(i, termo)]
        if resultados:
            _lista_de_casos(resultados, "banco")
        else:
            estilo.vazio(f'Nenhum caso encontrado com o número, nome do cliente ou e-mail do analista "{termo}". '
                         'Verifique o que foi digitado ou use "Banco de Dossiês - Completo".')
    else:
        estilo.vazio('Digite o número do caso, o nome do cliente ou o e-mail do analista acima e clique em "Buscar", '
                     'ou abra o "Banco de Dossiês - Completo" para ver todos os dossiês salvos.')
    botao_voltar = st.button("← Voltar", key="banco_voltar", type="secondary", on_click=ir_para, args=("home",))


def tela_banco_completo() -> None:
    estilo.titulo_cartao("Gerador de Casos - Calibração", "BANCO DE DOSSIÊS - COMPLETO", pequeno=True,
                         classe_titulo="sx-title-banco")
    if AVISO_ARMAZENAMENTO:
        st.warning(AVISO_ARMAZENAMENTO)
    casos = _casos_salvos()
    paginas = max(1, -(-len(casos) // POR_PAGINA))
    pagina = min(max(0, int(ss.get("banco_pagina") or 0)), paginas - 1)
    ss.banco_pagina = pagina
    if not casos:
        estilo.vazio("Nenhum dossiê salvo ainda. Gere um caso para ele aparecer aqui.")
    else:
        _lista_de_casos(casos[pagina * POR_PAGINA:(pagina + 1) * POR_PAGINA], "banco_completo")
        estilo.dica(f"Página {pagina + 1} de {paginas} · {len(casos)} dossiê(s) no total")
    c1, c2 = st.columns(2)
    with c1:
        st.button("← Página anterior", key="banco_anterior", type="secondary", disabled=pagina == 0,
                  on_click=_pagina, args=(-1,))
    with c2:
        st.button("Próxima página →", key="banco_proxima", type="secondary", disabled=pagina >= paginas - 1,
                  on_click=_pagina, args=(1,))
    st.button("Voltar à página inicial do Banco de Dossiês", key="banco_inicio", type="secondary",
              on_click=_voltar_ao_banco)


def tela_manual() -> None:
    manual.tela_manual()
    botao_link("← Voltar", key="manual_voltar", on_click=ir_para, args=("home",))


# ---------------------------------------------------------------------------
# Roteamento
# ---------------------------------------------------------------------------
TELAS = {
    "home": (tela_home, "home"),
    "escolher_tipo": (tela_escolher_tipo, "tipo"),
    "modo_preenchimento": (tela_modo_preenchimento, "modo"),
    "preenchimento_ia": (tela_preenchimento_ia, "ia"),
    "formulario": (tela_formulario, "formulario"),
    "dossie": (tela_dossie, "dossie"),
    "banco": (tela_banco, "banco"),
    "banco_completo": (tela_banco_completo, "banco"),
    "manual": (tela_manual, "manual"),
}
_fn, _css = TELAS.get(ss.tela, TELAS["home"])
estilo.aplicar_estilo(_css)
_fn()
