"""Manual do usuário do Sentinela: menu com as seções, comandos rápidos e tutoriais com texto e prints (HTML estático)."""
from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

import streamlit as st

CSS_MANUAL = """
.sx-man{ text-align:left; font-family:var(--sans); color:var(--ink); font-size:14.5px; line-height:1.55; }
.sx-man h3{ font-family:var(--display); font-size:17px; color:var(--purple-deep); margin:26px 0 8px;
  padding-bottom:4px; border-bottom:2px dashed var(--purple-soft); }
.sx-man p{ margin:6px 0; }
.sx-man ol, .sx-man ul{ margin:6px 0 6px 20px; padding:0; }
.sx-man li{ margin:4px 0; }
.sx-man code{ font-family:var(--mono); font-size:12.5px; background:rgba(62,42,99,.10); padding:1px 6px; border-radius:4px; }
.sx-man .sx-man-aviso{ margin:12px 0; padding:12px 14px; border:2px solid var(--gold); border-radius:10px;
  background:rgba(201,167,107,.16); }
.sx-man .sx-man-aviso b.t{ display:block; font-family:var(--mono); font-size:11.5px; letter-spacing:.14em;
  text-transform:uppercase; color:var(--purple-deep); margin-bottom:4px; }
.sx-man table{ width:100%; border-collapse:collapse; margin:8px 0; font-size:13.5px; }
.sx-man th, .sx-man td{ border:1px solid var(--purple-soft); padding:6px 8px; text-align:left; vertical-align:top; }
.sx-man th{ background:rgba(62,42,99,.10); font-family:var(--mono); font-size:11.5px; letter-spacing:.08em; text-transform:uppercase; }
.sx-man pre{ font-family:var(--mono); font-size:12.5px; background:rgba(25,21,31,.06); border-radius:8px;
  padding:10px 12px; margin:8px 0; white-space:pre-wrap; }
.sx-man .sx-man-fluxo{ margin:10px 0; padding:10px 12px; border-radius:8px; background:rgba(62,42,99,.08);
  font-family:var(--mono); font-size:12.5px; line-height:1.9; }
[data-testid="stRadio"] label, [data-testid="stRadio"] label p{ text-align:left !important; justify-content:flex-start; }
.sx-man h4{ font-family:var(--display); font-size:15px; color:var(--purple-deep); margin:22px 0 4px; }
.sx-man .sx-man-passo-n{ display:inline-block; min-width:26px; padding:1px 8px; margin-right:8px; border-radius:12px;
  background:var(--purple-deep); color:#fff; font-family:var(--mono); font-size:12px; text-align:center; }
.sx-man .sx-man-vazio{ margin:14px 0; padding:22px 16px; border:2px dashed var(--purple-soft); border-radius:10px;
  text-align:center; color:var(--purple-deep); }
"""

SECAO_VALIDACAO = """
<div class="sx-man">
<h3>Validando um Caso Antes de Adicionar ao Sentinela</h3>
<p>Antes de adicionar um caso no Sentinela, ele precisa ser <b>validado com o IC4 do seu time</b>.</p>
<p>Além disso, o caso registrado no Sentinela deve <b>se inspirar em um caso real que já tenha sido validado pelo
time de Qualidade</b> por meio das <b>monitorias de qualidade</b>. Assim garantimos a <b>conformidade com o time de
Qualidade</b>: a calibração parte de um caso que já passou pela régua deles.</p>
<div class="sx-man-aviso"><b class="t">Exceção</b>
Casos avaliados por qualidade com <b>nota 100</b> podem ser adicionados ao Sentinela <b>sem necessidade de
calibração com o IC4 da unit</b>.</div>
</div>
"""

SECAO_O_QUE_E = """
<div class="sx-man">
<h3>Sentinela PLD: o que é?</h3>
<p>O Sentinela pega o questionário de um caso de PLD (alerta, KYC, movimentações e comportamentos) e transforma num
<b>dossiê individual e padronizado</b>, pronto para análise, arquivo e calibração do time. Ele serve pra montar casos
de calibração com agilidade, sem perder o padrão.</p>
<p>Você pode criar o caso de <b>dois jeitos</b>:</p>
<ul>
<li><b>Do zero (manual):</b> você preenche o formulário campo a campo.</li>
<li><b>Por instruções (automático):</b> você <b>conta o caso em texto</b>, em três caixas (KYC, Movimentações e
Comportamentos), e o Sentinela preenche o formulário por você. Depois é só conferir.</li>
</ul>
<p>Os tipos de caso são <b>PF, PJ, Cripto, NuInvest e Under 18</b>. O tipo muda alguns campos: a PJ pede dados da
empresa e dos sócios, e o Under 18 pede os dados do responsável legal.</p>
<p>No fim, o Sentinela gera o <b>dossiê</b> com três abas (Informações do Caso, Resolução do Caso e Avaliação de
Qualidade), salva no <b>Banco de Dossiês</b> e deixa você baixar tudo em PDF.</p>
<div class="sx-man-aviso"><b class="t">Importante</b>
Campo sem informação fica <b>em branco</b> e <b>não aparece no dossiê</b>. O Sentinela nunca inventa registro
profissional, registro societário nem sinais de KYC (PEP, mídia negativa, histórico de PLD e de fraude, região de
risco): se você não falar, fica "Não". <b>Sempre confira antes de gerar o dossiê.</b>
A <b>Resolução do Caso</b> e a <b>Avaliação de Qualidade</b> não ficam gravadas no banco: elas existem só na tela de
quem preencheu e saem em PDF. O banco guarda apenas o caso original.</div>
</div>
"""

SECAO_FLUXO = """
<div class="sx-man">
<h3>Fluxo de Telas do Sentinela</h3>
<div class="sx-man-fluxo">Home → Etapa 1 (tipo de caso) → Etapa 2 (modo de preenchimento) → Descrever o caso ou Formulário
→ Gerar dossiê → Dossiê (3 abas) → Banco de Dossiês</div>
<p><b>Home.</b> É a porta de entrada. Dela você inicia um <b>novo caso</b>, abre o <b>Banco de dossiês</b>, chega neste
manual ou manda um feedback.</p>
<p><b>Etapa 1: tipo de caso.</b> Escolha PF, PJ, Cripto, NuInvest ou Under 18.</p>
<p><b>Etapa 2: modo de preenchimento.</b> Escolha <b>Preencher com instruções (automático)</b> ou
<b>Preencher manualmente</b>.</p>
<p><b>Descrever o caso (só no automático).</b> Você informa o Nome do alerta, a Data do alerta e a Sentença, e conta o
caso nas três caixas. Se faltar algum detalhe, o Sentinela pergunta. Antes de abrir o formulário, aparece a tela
<b>"O que o Sentinela entendeu"</b>, com o resumo do que vai ser preenchido: você confere e segue em
<b>Abrir formulário preenchido</b> ou volta em <b>Voltar e editar</b>.</p>
<p><b>Formulário.</b> É dividido em blocos: <b>Bloco 1</b> Alerta/Sentença, <b>Bloco 2</b> KYC (o <b>2.1</b> traz os
sócios, só na PJ), <b>Bloco 3</b> Resumo de movimentações e <b>Bloco 4</b> Thundera AML 360 (arredondamento, Pix,
timeline e mudança de comportamento). Os campos com ★ são obrigatórios. No fim fica o botão
<b>Gerar dossiê do caso</b>.</p>
<p><b>Dossiê.</b> Abre em três abas:</p>
<ul>
<li><b>Informações do Caso:</b> mostra só o que foi preenchido, sem classificar risco.</li>
<li><b>Resolução do Caso:</b> parecer, alíneas, jurisprudências, razões de Clear e de Cancelamento, Anexos (só no
Cripto) e diligência. Tem <b>um único botão de salvar</b>, no fim da aba, e o PDF da Resolução logo abaixo.</li>
<li><b>Avaliação de Qualidade:</b> critérios, nota e feedback. Também tem um único botão, <b>Salvar Avaliação</b>, e
é aqui que fica o <b>Baixar PDF Completo (3 Abas)</b>.</li>
</ul>
<p>Depois de salvar, a aba fica bloqueada. Se precisar mexer, use <b>Reabrir para edição</b>.</p>
<p><b>Atenção: Resolução e Avaliação não ficam gravadas no banco.</b> O botão de salvar das duas abas só guarda o
que você digitou <b>nesta tela</b>, para gerar o PDF. Por isso, <b>baixe o PDF antes de fechar ou atualizar a
página</b>: depois disso, os dados dessas abas se perdem. O banco guarda só o caso original (as Informações do Caso).
Como cada pessoa tem a sua tela, <b>vários grupos podem trabalhar no mesmo caso ao mesmo tempo</b>, sem interferir
um no outro.</p>
<p><b>Analista que registrou o caso.</b> Ao gerar o dossiê, o Sentinela guarda o <b>e-mail de quem registrou o
caso</b>, pegando o login que você usa para entrar no Sentinela (você não digita nada). Isso vale para todos os tipos
de caso e para os dois modos de preenchimento, manual e automático. O e-mail aparece no <b>Bloco 1 (Alerta /
Sentença)</b> do dossiê e do PDF, como <b>Analista que registrou o caso</b>, e fica gravado no banco, na coluna
<code>analista_email</code>. Dossiês gerados antes dessa mudança não têm o e-mail.</p>
<p><b>Banco de Dossiês.</b> Você digita o <b>número do caso</b>, o <b>nome do cliente</b> ou o <b>e-mail do analista</b>
(basta um pedaço, e maiúsculas e minúsculas não importam) e clica em <b>Buscar</b>, ou abre o <b>Banco de
Dossiês - Completo</b>, que lista todos os casos salvos, <b>10 por página</b>, com os botões de página anterior,
próxima página e voltar ao início. A lista mostra só o <b>número e o nome do cliente</b>.</p>
<p><b>Número do caso.</b> Os casos são numerados em sequência: <code>2026-1</code>, <code>2026-2</code>,
<code>2026-3</code>… A contagem não recomeça na virada do ano: o primeiro caso de 2027 continua de onde o de 2026
parou (por exemplo, <code>2027-51</code>).</p>
</div>
"""

SECAO_ZERO = """
<div class="sx-man">
<h3>Como criar um caso do zero</h3>
<p>Aqui você preenche o formulário campo a campo. Siga o passo a passo abaixo, na ordem: cada passo traz um print da tela.
No fim, a Resolução do Caso e a Avaliação de Qualidade são salvas na própria tela do dossiê.</p>
<div class="sx-man-aviso"><b class="t">Antes de salvar</b>
Clique em salvar só depois de conferir as informações e de preencher todos os campos. Depois de salvo, a aba fica
bloqueada. E lembre: Resolução e Avaliação <b>não são gravadas no banco</b>, então baixe o PDF antes de fechar ou
atualizar a página.</div>
</div>
"""

SECAO_AUTO = """
<div class="sx-man">
<h3>Como criar um caso via instruções automáticas</h3>
<p>Aqui você <b>conta o caso em texto</b> e o Sentinela preenche o formulário. Siga o passo a passo abaixo, na ordem:
cada passo traz um print da tela. Como escrever em cada caixa está na seção 6 do menu.</p>
<p><b>Datas da conta:</b> informe a <b>Data de abertura da conta</b> (obrigatória) e, se houver, a <b>Data e Motivo
do Último Reporte</b> (opcional; sem ele, o dossiê informa "Não há Histórico de AML"). Se preencher, aparece a
<b>Quantidade de reportes anteriores</b>, que passa a ser obrigatória (só número, de 1 em diante). <b>NuInvest:</b> no KYC, inclua também os
dados de KYC de NuInvest, que vão para Outras informações relevantes.</p>
<p><b>PJ:</b> no KYC, informe Nome da Empresa, Data de Abertura, Ramo de Atividade, Porte, Faturamento Presumido,
Endereço, Fachada e Presença Online (Sim ou Não) e, para cada sócio, Nome, Idade, Endereço, Renda Presumida,
Patrimônio e os sinais de risco. <b>Under 18:</b> informe os dados do responsável legal.</p>
</div>
"""

SECAO_COMANDOS = """
<div class="sx-man">
<h3>Como descrever via comandos automáticos</h3>
<p>Cada uma das três caixas tem o seu jeito de escrever. Role a página para ver os comandos de <b>KYC</b>, de <b>Resumo das Movimentações</b> e de <b>Comportamentos</b>, nessa ordem.</p>
</div>
"""

SECAO_KYC = """
<div class="sx-man">
<h3>KYC: informações do cliente</h3>
<p>Escreva na caixa <b>Informações do KYC do cliente</b>, <b>uma informação por linha</b>, no formato
<code>Campo: valor</code>. O Sentinela lê essas linhas direto e coloca cada dado no campo certo. Texto livre também
funciona, mas o formato <code>Campo: valor</code> é o mais certeiro:</p>
<pre>Nome: Carlos Eduardo Mendes
Idade: 42 anos
Cidade/Estado: Foz do Iguaçu/PR
Profissão informada: Comerciante
Registro profissional: sem registro profissional
Renda presumida: R$ 3.500,00</pre>
<table>
<tr><th>Se você escrever</th><th>O Sentinela faz isto</th></tr>
<tr><td><code>Registro societário: sócio de empresa do ramo de Serviços Combinados de Escritório</code></td><td>Marca Registro societário = Sim, com o ramo. Se faltar razão social, data de abertura ou situação, ele pergunta (ou preenche de forma aleatória, se você topar).</td></tr>
<tr><td><code>Mora em região de fronteira</code> (ou garimpo, extração mineral ou de madeira, Quadrilátero Ferrífero)</td><td>Região de risco = Sim e o tipo da região.</td></tr>
<tr><td><code>PEP relacionado: irmão de vereador, carência até 2027</code></td><td>PEP = Sim, com tipo e descrição.</td></tr>
<tr><td><code>Mídia negativa: contrabando, G1, 10/03/2025</code></td><td>Mídia negativa = Sim, com o texto.</td></tr>
<tr><td><code>Reporte ao COAF em 15/03/2024 por movimentação atípica</code></td><td>Histórico de PLD = Sim, com o texto. <b>A data tem de ser completa (dia, mês e ano)</b>: se você escrever só o ano (ex: "em 2024") ou nenhuma data, o Sentinela pergunta a data antes de abrir o formulário.</td></tr>
<tr><td><code>Abertura da conta: 10/01/2020</code> (ou "Conta aberta em 10/01/2020")</td><td>Preenche o campo <b>Data de abertura da conta</b>. Essa data <b>nunca</b> vai para Outras informações relevantes.</td></tr>
<tr><td><code>Conta cancelada por fraude em 2023</code></td><td>Histórico de fraude = Sim, com o texto.</td></tr>
<tr><td><code>Compartilha dispositivo com outra conta</code></td><td>Qualquer outra informação vai para <b>Outras informações relevantes</b>, uma por linha.</td></tr>
</table>
<ul>
<li><b>Campos que ele reconhece:</b> Nome, Idade, Cidade/Estado, Profissão informada, Registro profissional, Renda presumida, Registro societário, Região de risco, PEP, Mídia negativa, Histórico de PLD (ou COAF), Histórico de fraude e Outras informações. Para dizer que não tem, escreva <code>PEP: não</code>.</li>
<li><b>Não falou, fica "Não".</b> Região de risco, PEP, mídia negativa, histórico de PLD e de fraude só viram "Sim" se você mencionar. "Não é PEP", por exemplo, não conta como menção.</li>
<li><b>Citou mas esqueceu o detalhe?</b> Escreva a informação na mesma linha. Se não escrever, o Sentinela abre um campinho pra você completar. No <b>histórico de PLD</b> (reporte ao COAF), o detalhe precisa trazer a <b>data completa DD/MM/AAAA</b>; sem ela, ele sempre pergunta (se você responder só com a data, ele a junta ao texto que você já escreveu).</li>
<li><b>PEP, mídia negativa, histórico de PLD, histórico de fraude e último reporte nunca ficam em Outras informações relevantes.</b> Escritos na caixa de KYC (no formato <code>Campo: valor</code>, como <code>Mídia negativa: contrabando, G1, 10/03/2025</code>), eles vão para o campo próprio do titular. O <code>Último reporte: 05/03/2026 - fracionamento de valores</code> vale em qualquer caixa. <b>Regra fixa: o que você escreve em Movimentações ou Comportamentos nunca vai para os dados do titular no KYC</b> (nome, idade, cidade, renda, registros, sinais e outras informações só saem da caixa de KYC). As únicas exceções são a data de abertura da conta e o último reporte, que valem em qualquer caixa. <b>Se a informação se refere a uma contraparte</b> (a linha cita o nome dela, diz "contraparte" ou vem logo abaixo da linha dela), ela vai <b>só para os campos dessa contraparte</b> e nunca para os do titular. Frases soltas nas caixas de Movimentações e Comportamentos continuam sendo lidas como sendo das contrapartes.</li>
<li><b>Data de abertura da conta:</b> se você a escrever no KYC, o Sentinela usa essa data no campo próprio (a data digitada no campo da tela, se houver, vale mais). Ela não aparece em Outras informações relevantes.</li>
<li><b>Sem dados?</b> Escreva "preencha com dados aleatórios" e ele cria cada informação no campo certo.</li>
<li><b>Outras informações relevantes: uma informação por linha.</b> No dossiê e no PDF, cada informação sai em uma
linha própria, com espaço entre elas, sem juntar uma com a outra. Se você escrever várias no mesmo trecho no formato
<code>Rótulo: valor; Rótulo: valor</code> ou com marcadores (<code>-</code>, <code>•</code>), o Sentinela separa cada
uma em sua linha. Isso vale para todos os tipos de caso.</li>
<li><b>Caso NuInvest:</b> além das informações cadastrais do cliente, escreva na caixa de KYC os <b>dados de KYC de
NuInvest</b> (por exemplo, perfil de investidor, patrimônio e produtos de investimento, origem dos recursos e tempo de
relacionamento). Tudo o que for detalhado de NuInvest vai para <b>Outras informações relevantes</b>, uma por linha.
Esse aviso só aparece quando o tipo escolhido é NuInvest.</li>
</ul>
</div>
"""

SECAO_MOV = """
<div class="sx-man">
<h3>Resumo das Movimentações</h3>
<p>Escreva na caixa <b>Informações das Movimentações do cliente</b>. Informe sempre o <b>período</b> e o <b>total
movimentado via crédito</b> e <b>via débito</b>. Depois descreva <b>uma contraparte por linha (ou parágrafo)</b>,
dizendo se é de crédito ou de débito, e as outras movimentações, <b>uma por linha</b>:</p>
<pre>Período de 01/01/2026 até 30/06/2026. Total de créditos R$ 450.000,00 e total de débitos R$ 430.000,00.
Contraparte de crédito: João da Silva, 29 anos, Guarulhos/SP, registro profissional como Administrador, sócio de empresa do ramo de Promoção de Vendas.
Contraparte de crédito: Maria Souza, 41 anos, Curitiba/PR, PEP.
Contraparte de débito: Empresa Alfa Ltda, ramo de Transportes, Médio Porte.
Saques de R$ 15.000,00.
Boletos de R$ 8.500,00.
Empréstimo de R$ 20.000,00.</pre>
<table>
<tr><th>Comando rápido</th><th>O que acontece</th></tr>
<tr><td><code>Período de 01/06/2026 até 01/08/2026</code>, <code>créditos de R$ ...</code>, <code>débitos de R$ ...</code></td><td>Período e totais.</td></tr>
<tr><td><code>João Silva (PF, 35 anos, São Paulo/SP), 40%, R$ 200.000,00, 23 transações</code></td><td>Contraparte descrita, com todos os campos informados.</td></tr>
<tr><td><code>120 contrapartes de crédito</code></td><td>O total entra como número. Descreva só as 3 a 5 principais.</td></tr>
<tr><td><code>diversas / muitas contrapartes</code>, <code>pode preencher o restante</code></td><td>O Sentinela cria de 3 a 5 contrapartes por lado, com nomes, idades e cidades diferentes.</td></tr>
<tr><td><code>uma contraparte de crédito e uma de débito</code>, <code>preencha apenas o que informei</code></td><td>Ele faz só o que você pediu. O que não foi informado fica em branco.</td></tr>
<tr><td><code>renda baixa</code> / <code>renda alta</code></td><td>Renda de R$ 1.300 a R$ 3.200 (baixa) ou R$ 35 mil a R$ 150 mil (alta), diferente em cada contraparte.</td></tr>
<tr><td><code>mesma localidade</code> / <code>cidades diferentes do titular</code></td><td>Mesma cidade/estado do titular, ou cidades diferentes entre si.</td></tr>
<tr><td><code>aleatório</code>, <code>invente os nomes</code></td><td>Autoriza criar nomes, idades e cidades.</td></tr>
<tr><td><code>empresas de ramos diferentes</code>, <code>faturamento baixo/elevado</code>, <code>Médio Porte</code></td><td>Contrapartes PJ com ramo, porte e faturamento anual coerentes.</td></tr>
<tr><td><code>uma delas é PEP / sócia de empresa / tem mídia negativa</code></td><td>Marca Sim na contraparte e pergunta o detalhe. <b>Quem você não citar fica "Não"</b>, e registro profissional e societário nunca são inventados.</td></tr>
<tr><td><code>3 contrapartes são PEP</code></td><td>Uma contraparte para cada, com PEP marcado.</td></tr>
</table>
<p><b>No dossiê e no PDF</b>, o <b>período</b>, o <b>total de créditos</b> e o <b>total de débitos</b>, e o <b>total de
contrapartes</b> aparecem em <b>destaque</b>: letras um pouco maiores e mais espaço até a descrição das contrapartes de
crédito e de débito. Vale para todos os tipos de caso.</p>
<p><b>Outras movimentações</b> (tudo que não for transferência bancária comum): cite o tipo e o valor, uma por
linha, e o Sentinela cria a linha certa. No dossiê, cada linha sai separada das outras, com espaço entre elas.</p>
<table>
<tr><th>Termos</th><th>Tipo no formulário</th></tr>
<tr><td>saque, sacou, caixa eletrônico</td><td>Saques</td></tr>
<tr><td>boleto</td><td>Boletos</td></tr>
<tr><td>cartão de crédito, fatura</td><td>Gastos Cartão de Crédito</td></tr>
<tr><td>cartão de débito, compras no débito</td><td>Gastos Cartão de Débito</td></tr>
<tr><td>empréstimo, consignado, financiamento</td><td>Empréstimos</td></tr>
<tr><td>cripto, bitcoin, BTC, USDT</td><td>Criptomoedas</td></tr>
<tr><td>investimento, CDB, Tesouro, renda fixa, ações</td><td>Investimentos</td></tr>
</table>
</div>
"""

SECAO_COMP = """
<div class="sx-man">
<h3>Comportamentos</h3>
<p>Aqui você tem <b>três jeitos</b>, e eles <b>funcionam juntos</b>: marcar os atalhos, escolher a timeline e/ou
escrever na caixa <b>Informações dos Comportamentos do cliente</b>.</p>

<p><b>1. Marque os atalhos.</b> Logo acima da caixa de Comportamentos tem cinco marcadores. É só clicar no que vale
para o caso (o <b>Mensagens Pix</b> abre campos para você preencher):</p>
<ul>
<li><b>Fragmentação:</b> total alto de contrapartes, sem concentração em nenhuma.</li>
<li><b>Fracionamento:</b> cada contraparte com muitas transações.</li>
<li><b>Arredondamento diverso:</b> várias transações arredondadas.</li>
<li><b>Mudança de comportamento:</b> o Sentinela monta a narrativa dos 6 meses.</li>
<li><b>Mensagens Pix:</b> abre campos para você informar o <b>lado</b> e as <b>mensagens com a quantidade</b> (veja abaixo).</li>
</ul>

<p><b>Como preencher as Mensagens Pix.</b> Ao marcar <b>Mensagens Pix</b>, aparece uma linha com <b>Lado</b>
(Créditos ou Débitos) e <b>Mensagens e quantidades</b>. Escreva cada mensagem com a <b>quantidade entre parênteses</b>.
Cada mensagem vira uma mensagem separada no dossiê, e o número é a quantidade <b>daquela</b> mensagem:</p>
<table>
<tr><th>Situação</th><th>O que você preenche</th></tr>
<tr><td>Só nos <b>créditos</b></td><td>Lado: <b>Créditos</b>. Mensagens: <code>arroz (2), feijão (5), compras (3), pedido (4)</code></td></tr>
<tr><td>Só nos <b>débitos</b></td><td>Lado: <b>Débitos</b>. Mensagens: <code>aluguel (3), condomínio (1), boleto (2)</code></td></tr>
<tr><td>Nos <b>dois lados</b></td><td>Duas linhas. Clique em <b>+ Adicionar lado ou mensagens Pix</b>. Linha 1: <b>Créditos</b>, <code>arroz (2), feijão (5)</code>. Linha 2: <b>Débitos</b>, <code>aluguel (3)</code></td></tr>
</table>
<ul>
<li><b>Créditos e débitos nunca vão na mesma linha:</b> escolha o lado e adicione outra linha para o outro lado.</li>
<li>Toda mensagem precisa da quantidade entre parênteses. Sem isso, o Sentinela avisa e não prossegue.</li>
<li>Se você também descrever o Pix na caixa de Comportamentos, vale o que está nos campos, e o que mais aparecer no texto é somado, sem repetir a mesma mensagem no mesmo lado. No texto, use o mesmo formato:
<code>Mensagens Pix nos créditos: arroz (2), feijão (5).</code></li>
</ul>

<p><b>No preenchimento manual.</b> O marcador e o formato <code>arroz (2), feijão (5)</code> existem só no automático. No
manual, o Pix é preenchido no <b>Bloco 4 (Thundera AML 360)</b>: em <b>Mensagens Pix</b>, escolha <b>Sim</b> e preencha
<b>uma linha por mensagem</b>, com <b>Créditos ou débitos</b>, <b>Quantidade</b> e <b>Mensagem Pix</b>. O resultado no
dossiê é o mesmo:</p>
<table>
<tr><th>No automático (uma linha por lado)</th><th>No manual (uma linha por mensagem)</th></tr>
<tr><td>Créditos: <code>arroz (2), feijão (5)</code><br>Débitos: <code>aluguel (3)</code></td>
<td>Créditos, 2, <code>arroz</code><br>Créditos, 5, <code>feijão</code><br>Débitos, 3, <code>aluguel</code></td></tr>
</table>
<p>Use <b>+ Adicionar quantidade e mensagem Pix</b> para criar cada linha e <b>Remover</b> para apagar a última.</p>

<p><b>2. Escolha a Timeline de transações.</b> No campo <b>Timeline de transferências (opcional)</b>, escolha como o
dinheiro se comportou. O Sentinela monta o gráfico a partir do período e dos totais de crédito e débito:</p>
<ul>
<li><b>Rápida Evasão:</b> o que entra sai logo em seguida.</li>
<li><b>Sem Rápida Evasão:</b> o dinheiro fica na conta.</li>
<li><b>Só Créditos (Sem Débitos):</b> o gráfico mostra só os créditos.</li>
<li><b>Só Débitos (Sem Créditos):</b> o gráfico mostra só os débitos.</li>
</ul>
<p>No caso <b>Cripto</b>, a timeline de criptomoedas usa o montante das Criptomoedas que você colocou nas Outras
movimentações.</p>

<p><b>3. Ou escreva na caixa.</b> Dá o mesmo efeito dos atalhos, e também serve pra tudo que não tem marcador:</p>
<table>
<tr><th>Comando rápido (exemplo)</th><th>O que o Sentinela preenche pra você</th></tr>
<tr><td><code>Houve fragmentação nos créditos.</code></td><td>Total alto de contrapartes (60 a 200 ou o número informado), sem concentração: percentuais baixos e diferentes.</td></tr>
<tr><td><code>Alto fracionamento entre as contrapartes.</code></td><td>Cada contraparte descrita com muitas transações (cerca de 30 a 150).</td></tr>
<tr><td><code>Fragmentação e fracionamento.</code></td><td>Os dois efeitos juntos.</td></tr>
<tr><td><code>Diversas transações arredondadas em R$ 1.000,00 e R$ 2.000,00.</code></td><td>Várias linhas de Arredondamento, por valor e por lado (créditos e débitos). Com números seus, usa os seus.</td></tr>
<tr><td><code>Mensagens Pix nos créditos: arroz (2), feijão (5).</code><br><code>Mensagens Pix nos débitos: aluguel (3).</code></td><td>Uma linha de Pix por mensagem, com quantidade e lado. No formato <code>arroz (2), feijão (5)</code>, cada mensagem tem a sua quantidade.</td></tr>
<tr><td><code>Rápida evasão dos valores recebidos.</code> / <code>Sem rápida evasão.</code></td><td>Timeline em Rápida Evasão ou Sem Rápida Evasão.</td></tr>
<tr><td><code>Só créditos, sem débitos.</code> / <code>Só débitos, sem recebimentos.</code></td><td>Timeline de um lado só.</td></tr>
<tr><td><code>Houve mudança de comportamento.</code></td><td>Aparece o campo <b>valor do mês da mudança</b> (opcional). O Sentinela monta a narrativa: o último dos 6 meses é o mês do alerta e os outros 5 são os anteriores. Sem valor, ele cria um valor elevado, sempre abaixo do total do período. No dossiê e no PDF, o título fica <b>Valores Movimentados por Mês (últimos seis meses)</b>.</td></tr>
<tr><td><code>Alta concentração em Carlos Lima.</code></td><td>A contraparte principal passa de 50%. Sem essa palavra, ninguém passa de 50%.</td></tr>
<tr><td><code>Recebeu R$ 200.000,00 em bitcoin, enviado em seguida a uma exchange.</code> (Cripto)</td><td>Timeline de criptomoedas com o montante e o modo de evasão.</td></tr>
</table>
<p>Se você marcar um atalho <b>e</b> escrever o mesmo na caixa, não tem problema: o efeito não é dobrado. A timeline
escolhida no campo tem prioridade sobre a que estiver escrita no texto.</p>

<p><b>Datas da conta (sempre, com ou sem mudança de comportamento).</b> Logo abaixo, o Sentinela pede duas datas, no
formato DD/MM/AAAA:</p>
<ul>
<li><b>Data de abertura da conta (obrigatória).</b> Tem de ser anterior à data do alerta.</li>
<li><b>Data e Motivo do Último Reporte (opcional).</b> Escreva a data e, em seguida, o motivo, por exemplo:
<code>05/03/2026 - fracionamento de valores</code>. O texto tem de <b>começar pela data</b> (DD/MM/AAAA): ela tem de ser
válida, a partir da abertura da conta e não depois do alerta. <b>Se deixar em branco, o dossiê e o PDF informam "Não há
Histórico de AML".</b></li>
<li><b>Quantidade de reportes anteriores (obrigatória quando há último reporte).</b> O campo <b>só aparece depois que
você preenche a Data e Motivo do Último Reporte</b> (ao sair do campo, a tela mostra o novo). Aceita <b>apenas número, de
1 em diante</b> (por exemplo, <code>1</code> ou <code>3</code>); <code>0</code> não vale, porque se há um último reporte
já houve pelo menos um. O dossiê e o PDF mostram a quantidade junto da data e do motivo. Se você apagar o último
reporte, o campo some e a quantidade é descartada.</li>
</ul>
<p>Na tela, os campos ficam <b>um embaixo do outro</b>: abertura da conta, último reporte e, só quando há último
reporte, a quantidade de reportes anteriores.</p>
<p>Vale para todos os tipos de caso, no preenchimento automático e no manual. Se a quantidade faltar (havendo último reporte) ou tiver zero, letra, sinal ou
vírgula, o Sentinela avisa e não gera o caso até você corrigir.</p>
</div>
"""

SECAO_FORMATO = """
<div class="sx-man">
<h3>Formato Sugerido de Calibração - Sentinela PLD</h3>
<p>Este é o roteiro sugerido para conduzir uma calibração usando o Sentinela. Quem <b>levou o caso</b> conduz a
reunião, e todo mundo trabalha no Sentinela.</p>

<table>
<tr><th>Etapa</th><th>Tempo</th></tr>
<tr><td>1. Introdução do Caso</td><td>5 minutos</td></tr>
<tr><td>2. Resolução do Caso (em grupos)</td><td>11 minutos</td></tr>
<tr><td>3. Avaliação de Qualidade (em grupos)</td><td>10 minutos</td></tr>
<tr><td>4. Gabarito e Comentários Finais</td><td>5 minutos</td></tr>
</table>

<h3>Etapa 1: Introdução do Caso (5 minutos)</h3>
<ol>
<li><b>Comece mostrando o Sentinela.</b> Dê um <b>overview geral</b> de como usar a ferramenta na calibração: onde o caso
fica, as abas do dossiê (Informações do Caso, Resolução do Caso e Avaliação de Qualidade) e o que será feito em cada
etapa.</li>
<li><b>Disponibilize o link da ferramenta</b> e peça para todos acessarem:
<a href="https://sentinela-2093534396923660.aws.databricksapps.com" target="_blank">https://sentinela-2093534396923660.aws.databricksapps.com</a></li>
<li>Peça para as pessoas abrirem o <b>Banco de dossiês</b> e <b>abrirem o caso da calibração</b>. Passe o <b>número do
caso</b> para todos na reunião (por exemplo, <code>2026-12</code>) e confirme que todo mundo conseguiu abrir.</li>
<li>Faça uma <b>pequena leitura do caso</b>, explicando o cenário de modo geral.</li>
<li>Informe que os participantes serão <b>divididos em 2 grupos aleatórios</b> e enviados para salas separadas para
resolver o caso.</li>
</ol>

<h3>Etapa 2: Resolução do Caso (11 minutos)</h3>
<p>O tempo é a média geral de um caso real.</p>
<ol>
<li>Cada grupo vai para a sua sala. Dentro dela, <b>todos têm autonomia para participar</b> da resolução.</li>
<li>Os dois grupos abrem o <b>mesmo caso original</b> (o número passado na introdução). Não precisa duplicar nada: cada
grupo trabalha na sua própria tela, e um não interfere no outro.</li>
<li><b>Só uma pessoa</b> do grupo preenche os campos da aba <b>Resolução do Caso</b>: parecer, alíneas,
jurisprudências, razões e diligência.</li>
<li>Quando terminarem, e com <b>todos os campos da aba preenchidos</b>, clique em <b>Salvar informações do
caso</b> e depois em <b>Baixar Resolução do Caso via PDF</b>. O salvar guarda os dados só na tela do grupo, para
gerar o PDF.</li>
<li>Passados os 11 minutos, <b>todos voltam para a sala principal</b>.</li>
</ol>

<h3>Etapa 3: Avaliação de Qualidade (10 minutos)</h3>
<ol>
<li>Na sala principal, os grupos <b>trocam entre si os PDFs da resolução do caso</b>.</li>
<li>Cada grupo volta para a sua sala e tem <b>10 minutos para corrigir o caso do outro grupo</b>, lendo o PDF que
recebeu e preenchendo a aba <b>Avaliação de Qualidade</b> do caso (na mesma tela em que o grupo trabalhou): marque os
critérios, escreva o feedback, clique em <b>Salvar Avaliação</b> e baixe o <b>PDF da avaliação</b>.</li>
<li>Depois de realizado, todos <b>voltam para a sala principal</b>.</li>
</ol>

<h3>Etapa 4: Gabarito e Comentários Finais (5 minutos)</h3>
<ol>
<li>Cada grupo <b>escolhe um integrante</b> para falar.</li>
<li>Esse integrante comenta <b>primeiro como foi a resolução do caso</b> e, depois, <b>como ficou a avaliação de
qualidade do outro grupo</b>. Isso vale para os dois grupos.</li>
<li>Por fim, <b>quem levou o caso passa o gabarito</b> e a calibração está finalizada.</li>
</ol>

<div class="sx-man-aviso"><b class="t">Lembretes</b>
Antes de salvar a Resolução ou a Avaliação, confira as informações e preencha todos os campos. Depois de salvo, a
aba fica bloqueada (dá para usar <b>Reabrir para edição</b> se precisar mexer).<br>
<b>Nada da Resolução nem da Avaliação fica gravado no banco.</b> Baixe os PDFs antes de fechar ou atualizar a
página, senão os dados se perdem.</div>
</div>
"""

# Prints dos tutoriais (pasta tutoriais/), tirados do app na ordem em que o processo acontece (veja tools/tutoriais).
IMAGENS_DIR = Path(__file__).parent / "tutoriais"

# Um passo é (título, texto em HTML, arquivo do print ou "").
Passo = Tuple[str, str, str]

PASSOS_FLUXO: List[Passo] = [
    ("Home", "É a porta de entrada. O botão <b>Iniciar novo caso</b> começa um caso, e o <b>Banco de dossiês</b> abre os casos já salvos.", "a01_home.png"),
    ("Dossiê em três abas", "Depois de gerar, o dossiê abre em <b>Informações do Caso</b>, <b>Resolução do Caso</b> e <b>Avaliação de Qualidade</b>.", "a10_dossie_abas.png"),
    ("Banco de Dossiês", "Busque pelo <b>número do caso</b>, pelo <b>nome do cliente</b> ou pelo <b>e-mail do analista</b> que registrou o caso, ou abra o <b>Banco de Dossiês - Completo</b>.", "a13_banco.png"),
    ("Banco de Dossiês - Completo", "Lista todos os casos salvos, <b>10 por página</b>, só com o número e o nome do cliente. Use <b>Página anterior</b>, <b>Próxima página</b> e <b>Voltar à página inicial do Banco de Dossiês</b>.", "a14_banco_completo.png"),
]

PASSOS_DEPOIS_DE_GERAR: List[Passo] = [
    ("Gerar o dossiê", "Com tudo conferido e os campos com ★ preenchidos, clique em <b>Gerar dossiê do caso</b>. Se faltar algo obrigatório, o Sentinela avisa quais são.", "a08_gerar.png"),
    ("Dossiê salvo", "O caso recebe o próximo número da sequência (por exemplo, <code>2026-3</code>), registra o <b>e-mail do analista</b> que o gerou e é salvo no Banco de Dossiês. Clique para abrir o dossiê.", "a09_dossie_salvo.png"),
    ("As três abas", "O dossiê abre em <b>Informações do Caso</b>, que mostra só o que foi preenchido.", "a10_dossie_abas.png"),
    ("Resolução do Caso", "Preencha parecer, alíneas, jurisprudências, razões e diligência. No fim da aba tem <b>um único botão de salvar</b>, com o aviso para conferir tudo antes, e o <b>Baixar Resolução do Caso via PDF</b> logo abaixo (ele libera depois de salvar). O salvar guarda os dados só nesta tela: <b>nada vai para o banco</b>, então baixe o PDF antes de fechar a página.", "a11_resolucao.png"),
    ("Avaliação de Qualidade", "Marque os critérios, escreva o feedback e clique em <b>Salvar Avaliação</b>. Aqui ficam o PDF da avaliação e o <b>Baixar PDF Completo (3 Abas)</b>, que sai com o que está na tela. Depois de salvar, use <b>Reabrir para edição</b> se precisar mexer. Também aqui nada é gravado no banco.", "a12_avaliacao.png"),
]

PASSOS_ZERO: List[Passo] = [
    ("Escolha o modo manual", "Depois de escolher o tipo de caso, na Etapa 2 clique em <b>Preencher manualmente</b>.", "z01_modo_manual.png"),
    ("Bloco 1: Alerta / Sentença", "Preencha o fator gerador/alerta, a data do alerta e a descrição da sentença.", "z02_bloco1.png"),
    ("Bloco 2: KYC", "Preencha os dados do cliente, o cadastro e os sinais (registro societário, região de risco, PEP, mídia negativa, histórico de PLD e de fraude). Ao marcar \"Sim\" num sinal, aparece o campo do detalhe. Em <b>Outras informações relevantes</b>, escreva uma informação por linha. No caso NuInvest, os dados de KYC de NuInvest vão aqui.", "z03_bloco2.png"),
    ("Bloco 3: Resumo de movimentações", "Informe o período, os totais de crédito e de débito, as contrapartes e as <b>Outras movimentações</b>.", "z04_bloco3.png"),
    ("Bloco 4: Thundera AML 360", "Preencha arredondamento, mensagens Pix, a <b>Timeline de transferências</b> e a mudança de comportamento. Informe a <b>Data de abertura da conta</b> (obrigatória, ★) e, se houver, a <b>Data e Motivo do Último Reporte</b> (opcional, ex: 05/03/2026 - fracionamento de valores): sem ele, o dossiê informa \"Não há Histórico de AML\". Ao preencher, aparece abaixo a <b>Quantidade de reportes anteriores</b>, obrigatória, só número, de 1 em diante.", "z05_bloco4.png"),
    ("Mensagens Pix (manual)", "Em <b>Mensagens Pix</b>, escolha <b>Sim</b>. Aparece uma linha com <b>Créditos ou débitos</b>, <b>Quantidade</b> e <b>Mensagem Pix</b>. <b>Cada mensagem ocupa uma linha</b>: para <code>arroz (2), feijão (5)</code> nos créditos e <code>aluguel (3)</code> nos débitos, preencha três linhas (Créditos, 2, arroz; Créditos, 5, feijão; Débitos, 3, aluguel). Clique em <b>+ Adicionar quantidade e mensagem Pix</b> para criar outra linha e em <b>Remover</b> para apagar a última. Créditos e débitos ficam sempre em linhas separadas, e todos os campos com ★ são obrigatórios.", "z08_pix_manual.png"),
    ("Timeline de transferências", "Escolha o tipo (por exemplo, Rápida Evasão) e clique em <b>Gerar/atualizar gráfico</b>. O gráfico usa o período e os totais do Bloco 3.", "z06_timeline.png"),
    ("Gerar o dossiê", "Confira os campos com ★ e clique em <b>Gerar dossiê do caso</b>.", "z07_gerar_dossie.png"),
]

PASSOS_AUTO: List[Passo] = [
    ("Home", "Clique em <b>Iniciar novo caso</b>.", "a01_home.png"),
    ("Etapa 1: tipo de caso", "Escolha o tipo: PF, PJ, Cripto, NuInvest ou Under 18. O botão <b>NuPay</b> aparece desativado (\"em construção\") e ainda não pode ser usado.", "a02_tipo.png"),
    ("Etapa 2: modo de preenchimento", "Clique em <b>Preencher com instruções (automático)</b>.", "a03_modo.png"),
    ("Alerta e sentença", "Preencha o <b>Nome do alerta</b>, a <b>Data do alerta</b> e a <b>Sentença</b>. O automático nunca altera esses três.", "a04_alerta.png"),
    ("As três caixas", "Conte o caso em <b>Informações do KYC</b>, <b>Movimentações</b> e <b>Comportamentos</b>. Como escrever em cada uma está na seção 6 do menu.", "k01_caixa_kyc.png"),
    ("Perguntas do Sentinela", "Clique em <b>Preencher automaticamente</b>. Se faltar algum detalhe, o Sentinela pergunta: o detalhe de um sinal que você citou, os dados da empresa de um registro societário (você pode marcar \"pode preencher aleatoriamente?\") ou a data de abertura da conta (obrigatória). A data e motivo do último reporte são opcionais (e, se informados, pedem a quantidade de reportes anteriores, de 1 em diante): sem eles, o dossiê informa \"Não há Histórico de AML\".", "a05_perguntas.png"),
    ("O que o Sentinela entendeu", "Antes de abrir o formulário, o Sentinela mostra o resumo do que vai preencher. Se estiver certo, clique em <b>Abrir formulário preenchido</b>. Se algo estiver errado, clique em <b>Voltar e editar</b>.", "a06_o_que_entendeu.png"),
    ("Formulário preenchido", "O formulário abre com os dados. <b>Revise os Blocos 1 a 4</b>: o que você não informou fica em branco, e você pode completar na mão.", "a07_formulario_preenchido.png"),
] + PASSOS_DEPOIS_DE_GERAR + [
    ("Banco de Dossiês", "Para reabrir um caso depois, use o <b>Banco de dossiês</b>: busca por número, nome do cliente ou e-mail do analista, ou <b>Banco de Dossiês - Completo</b>.", "a13_banco.png"),
]

PASSOS_KYC: List[Passo] = [
    ("Escreva uma informação por linha", "Na caixa <b>Informações do KYC do cliente</b>, use o formato <code>Campo: valor</code>, uma informação por linha.", "k01_caixa_kyc.png"),
    ("Responda o que faltar", "Se você citou um registro societário sem os dados da empresa, ou um sinal sem detalhe, o Sentinela pergunta. Marque \"pode preencher aleatoriamente?\" ou digite a informação.", "a05_perguntas.png"),
    ("Confira no formulário (Bloco 2)", "Cada dado vai para o seu campo: nome, idade, cidade, profissão, registro profissional e renda.", "k02_formulario_kyc.png"),
    ("Sinais de risco e outras informações", "Região de risco, PEP, mídia negativa, histórico de PLD e de fraude viram \"Sim\" só se você mencionou, com o seu texto no detalhe. O que não tem campo vai para <b>Outras informações relevantes</b>.", "k03_formulario_sinais.png"),
]

PASSOS_MOV: List[Passo] = [
    ("Escreva período, totais, contrapartes e outras movimentações", "Na caixa <b>Informações das Movimentações do cliente</b>, informe o período e os totais, uma contraparte por linha (dizendo se é de crédito ou de débito) e as outras movimentações, uma por linha.", "m01_caixa_movimentacoes.png"),
    ("Leia a dica da caixa", "Logo abaixo da caixa, o Sentinela lembra o que escrever neste campo: o <b>período</b> e os <b>totais</b> de crédito e de débito, <b>uma contraparte por linha</b> (dizendo se é de crédito ou de débito) e as <b>outras movimentações</b>, uma por linha.", "m02_periodo_totais_contrapartes.png"),
    ("Confira o Bloco 3", "Período, totais e contrapartes aparecem preenchidos. Quem você não citou como PEP, por exemplo, fica com os sinais em \"Não\".", "m03_formulario_movimentacoes.png"),
    ("Outras movimentações", "Cada tipo citado (saques, boletos, cartões, empréstimos, criptomoedas, investimentos) vira uma linha, com o valor que você escreveu.", "m04_formulario_outras_movimentacoes.png"),
]

PASSOS_COMP: List[Passo] = [
    ("1. Atalhos de comportamento", "Acima da caixa de Comportamentos ficam os atalhos: Fragmentação, Fracionamento, Arredondamento diverso, Mudança de comportamento e Mensagens Pix.", "c01_atalhos.png"),
    ("2. Marque o que vale para o caso", "Clique nos que se aplicam. Fragmentação, Fracionamento, Arredondamento diverso e Mudança de comportamento não precisam de mais nada. O <b>Mensagens Pix</b> abre campos para você preencher (próximo passo).", "c02_atalhos_marcados.png"),
    ("3. Mensagens Pix: lado e mensagens com quantidade", "Ao marcar <b>Mensagens Pix</b>, aparece uma linha com <b>Lado</b> (Créditos ou Débitos) e <b>Mensagens e quantidades</b>. Escreva cada mensagem com a <b>quantidade entre parênteses</b>, por exemplo <code>arroz (2), feijão (5)</code>: cada mensagem vira uma mensagem separada, e o número é a quantidade <b>daquela</b> mensagem. <b>Créditos e débitos não vão na mesma linha</b>: clique em <b>+ Adicionar lado ou mensagens Pix</b> e preencha uma linha para cada lado (na imagem, créditos na primeira linha e débitos na segunda). Toda mensagem precisa da quantidade entre parênteses; sem ela, o Sentinela avisa e não prossegue. Se você só tem um dos lados, deixe uma única linha.", "c08_pix_marcador.png"),
    ("4. Escolha a Timeline de transações", "No campo <b>Timeline de transferências (opcional)</b>, escolha: Rápida Evasão, Sem Rápida Evasão, Só Créditos ou Só Débitos.", "c03_timeline_opcoes.png"),
    ("5. Escreva o que não tem atalho", "Na caixa <b>Informações dos Comportamentos do cliente</b>, escreva o restante. O Pix também pode ser descrito aqui, no mesmo formato, por exemplo <code>Mensagens Pix nos créditos: arroz (2), feijão (5).</code>. Se você usar o marcador e a caixa, vale primeiro o que está nos campos, e o que mais aparecer no texto é somado, sem repetir a mesma mensagem no mesmo lado.", "c04_caixa_comportamentos.png"),
    ("6. Mudança de comportamento e datas da conta", "Ao marcar a mudança de comportamento, aparece o campo do valor do mês da mudança (opcional). Os campos da conta aparecem sempre, um embaixo do outro: a <b>data de abertura da conta</b> (obrigatória, antes da data do alerta), a <b>data e motivo do último reporte</b> (opcional) e, só se ele for preenchido, a <b>quantidade de reportes anteriores</b> (obrigatória, só número, de 1 em diante). No dossiê, o título dos meses fica <b>Valores Movimentados por Mês (últimos seis meses)</b>.", "c05_mudanca_de_comportamento.png"),
    ("7. Confira o Bloco 4 (Pix no formulário)", "O Bloco 4 chega preenchido. Na imagem, em <b>Mensagens Pix</b> (<b>Sim</b>), as mensagens do exemplo aparecem <b>uma por linha</b>, cada uma com <b>Créditos ou débitos</b>, <b>Quantidade</b> e <b>Mensagem Pix</b>: <code>Créditos, 2, arroz</code>, <code>Créditos, 5, feijão</code> e <code>Débitos, 3, aluguel</code>. Confira os lados e as quantidades e corrija o que precisar, ou use <b>+ Adicionar quantidade e mensagem Pix</b> e <b>Remover</b>. Arredondamento, timeline e mudança de comportamento também chegam preenchidos.", "c06_formulario_thundera.png"),
    ("8. Gráfico da Timeline de Transações", "A timeline escolhida vira o gráfico de transferências, montado com o período e os totais do Bloco 3.", "c07_grafico_timeline.png"),
    ("9. Como o Pix aparece no dossiê", "Depois de gerar o dossiê, a seção <b>Mensagens Pix</b> mostra uma linha por mensagem, com o lado e a quantidade: <b>CRÉDITOS — Quantidade 2 / Mensagem 1: arroz</b>, <b>CRÉDITOS — Quantidade 5 / Mensagem 2: feijão</b> e <b>DÉBITOS — Quantidade 3 / Mensagem 3: aluguel</b>. A numeração das mensagens segue a ordem das linhas, sem reiniciar por lado. Se você marcou \"Não\" em Mensagens Pix, ou não informou nenhuma mensagem, a seção não aparece.", "c09_dossie_pix.png"),
]

SECAO_MACROS = """
<div class="sx-man">
<h3>Sugestões de Macros (comandos automáticos)</h3>
<p>Modelos prontos para colar nas caixas do <b>Preenchimento automático</b>. Cada caixa tem dois tipos de comando:</p>
<ul>
<li><b>Comando Detalhado:</b> o roteiro com os campos em branco. Você completa com os dados do caso e o Sentinela preenche
só o que você informou.</li>
<li><b>Comando Simplista:</b> um comando curto que dá mais autonomia ao Sentinela, que pode <b>preencher dados de forma
aleatória</b>. Troque os valores de exemplo pelos do caso.</li>
</ul>

<h3>KYC (caixa Informações do KYC do cliente)</h3>
<h4>Comando Detalhado</h4>
<pre>Nome: 
Idade: 
Cidade/Estado: 
Profissão: 
Renda presumida: 
Registro profissional: 
Registro societário: 
Região de risco: 
PEP: 
Mídia negativa: 
Histórico de PLD: 
Histórico de fraude: 
Abertura da conta: </pre>
<h4>Comando Simplista</h4>
<pre>Nome: Ana Paula Souza
Cidade/Estado: Recife/PE
Preencha o restante do KYC com dados aleatórios: idade, renda, profissão, registros, razão social e demais detalhes. Pode preencher aleatoriamente.</pre>

<h3>Movimentações (caixa Informações das Movimentações do cliente)</h3>
<h4>Comando Detalhado</h4>
<pre>Período de __/__/____ a __/__/____. Total de créditos R$ ____ e débitos R$ ____.
Contrapartes de crédito:
Nome, idade, cidade/estado, valor (porcentagem), número de transações
Contrapartes de débito:
Nome, idade, cidade/estado, valor (porcentagem), número de transações
Saques de R$ ____.</pre>
<h4>Comando Simplista 1: fragmentação, sem capacidade e de cidades distantes</h4>
<pre>Período de 01/01/2026 a 30/06/2026. Total de créditos R$ 450.000,00 e débitos R$ 430.000,00.
Há fragmentação de contrapartes de crédito: diversas pessoas físicas de renda baixa, sem vínculo aparente, de cidades distantes (SP, BA, RS, AM, PE), sem capacidade financeira compatível.
Pode preencher o restante de forma aleatória: valores, nomes, cidades, registros profissionais e societários.</pre>
<h4>Comando Simplista 2: transações concentradas em poucas contrapartes</h4>
<pre>Período de 01/01/2026 a 30/06/2026. Total de créditos R$ 300.000,00 e débitos R$ 290.000,00.
Transações concentradas em poucas contrapartes: 2 de crédito (cerca de 90% do total) e 1 de débito (cerca de 95%).
Pode preencher nome, cidade e estado de forma aleatória.</pre>
<p>No Comando Simplista 2, o Sentinela não segura a quantidade de contrapartes quando você autoriza o preenchimento
aleatório: o "2 e 1" vai só como texto para a IA. Se vier contraparte a mais, apague as linhas extras no formulário.</p>

<h3>Comportamentos (caixa Informações dos Comportamentos do cliente)</h3>
<h4>Comando Detalhado</h4>
<pre>Houve fragmentação: diversas contrapartes de crédito (___) e de débito (___), de forma fracionada, com valores bastante fracionados.
Diversas transações arredondadas: ___ créditos e ___ débitos de R$ ____.
Houve mudança de comportamento: média de R$ ____ por mês e, em (mês), R$ ____.
Rápida evasão dos valores recebidos: repasses nos mesmos dias dos recebimentos.
Último reporte: __/__/____ - motivo</pre>
<p>Os <code>(___)</code> da fragmentação são opcionais: sem o número, apague os parênteses.</p>
<h4>Comando Simplista</h4>
<pre>Houve fragmentação, com diversas contrapartes de crédito e de débito e valores bastante fracionados, além de arredondamento e mudança de comportamento. Rápida evasão dos valores recebidos, com repasses nos mesmos dias dos recebimentos. Pode preencher valores, quantidades e meses de forma aleatória, coerentes com os totais.</pre>
<p>Para mensagens Pix, use o marcador <b>Mensagens Pix</b>, que abre uma linha por lado. Para a timeline de
transferências, escolha também o seletor.</p>

<h3>Regras que valem para todos os comandos</h3>
<ul>
<li><b>KYC do titular:</b> só a caixa de KYC alimenta os dados do titular. O que você escreve em Movimentações ou
Comportamentos nunca vai para eles. Só a frase de dados aleatórios escrita na caixa de KYC autoriza o Sentinela a
criar dados do titular.</li>
<li><b>Contrapartes:</b> se a linha cita o nome da contraparte ou a palavra "contraparte", o dado (PEP, mídia
negativa, histórico de PLD ou de fraude) vai só para ela.</li>
<li><b>Exceções:</b> a data de abertura da conta e o último reporte valem em qualquer caixa.</li>
<li><b>Campos próprios:</b> PEP, mídia negativa, histórico de PLD, histórico de fraude, abertura da conta e último
reporte nunca ficam em Outras informações relevantes.</li>
<li><b>Datas:</b> o histórico de PLD (reporte ao COAF) precisa de dia, mês e ano; sem isso o Sentinela pergunta. O
último reporte pede a quantidade de reportes anteriores, de 1 em diante.</li>
</ul>
</div>
"""

Parte = Tuple[str, List[Passo]]  # (texto em HTML, passos com prints que vêm depois dele)

# Menu do manual: (título, partes). Cada parte mostra o texto e, depois, o passo a passo com prints.
MENU: List[Tuple[str, List[Parte]]] = [
    ("1. Sentinela PLD: o que é?", [(SECAO_O_QUE_E, [])]),
    ("2. Validando um Caso Antes de Adicionar ao Sentinela", [(SECAO_VALIDACAO, [])]),
    ("3. Fluxo de Telas do Sentinela", [(SECAO_FLUXO, PASSOS_FLUXO)]),
    ("4. Como Criar um Caso do Zero", [(SECAO_ZERO, PASSOS_ZERO + PASSOS_DEPOIS_DE_GERAR[1:])]),
    ("5. Como Criar um Caso via Instruções Automáticas", [(SECAO_AUTO, PASSOS_AUTO)]),
    ("6. Como Descrever via Comandos Automáticos: KYC, Resumo das Movimentações e Comportamentos", [
        (SECAO_COMANDOS, []),
        (SECAO_KYC, PASSOS_KYC),
        (SECAO_MOV, PASSOS_MOV),
        (SECAO_COMP, PASSOS_COMP),
    ]),
    ("7. Sugestões de Macros (comandos automáticos)", [(SECAO_MACROS, [])]),
    ("8. Formato Sugerido de Calibração - Sentinela PLD", [(SECAO_FORMATO, [])]),
]


def _mostrar_passos(passos: List[Passo]) -> None:
    st.html("<style>" + CSS_MANUAL + "</style><div class='sx-man'><h3>Passo a passo com prints</h3></div>")
    for n, (titulo, texto, imagem) in enumerate(passos, 1):
        st.html("<div class='sx-man'><h4><span class='sx-man-passo-n'>%d</span>%s</h4><p>%s</p></div>"
                % (n, titulo, texto))
        caminho = IMAGENS_DIR / imagem
        if imagem and caminho.is_file():
            st.image(str(caminho), use_column_width=True)


def tela_manual() -> None:
    from estilo import titulo_cartao
    titulo_cartao("Manual do usuário", "SENTINELA", pequeno=True,
                  descricao_normal="Como criar um dossiê, sem mistério.")
    titulos = [t for t, _ in MENU]
    # "1." no começo do rótulo viraria item de lista (e o número sumiria): a barra invertida mantém o texto
    escolhida = st.radio("Menu do manual", titulos, key="manual_secao",
                         format_func=lambda t: t.replace(". ", r"\. ", 1))
    for html, passos in dict(MENU)[escolhida]:
        st.html("<style>" + CSS_MANUAL + "</style>" + html)
        if passos:
            _mostrar_passos(passos)
