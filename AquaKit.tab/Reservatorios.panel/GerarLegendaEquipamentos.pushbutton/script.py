# -*- coding: utf-8 -*-
"""Gerar legenda de equipamentos: desenha na legenda "LEG- LISTA DE EQUIPAMENTOS"
o quadro padrao Tecset (mesmas medidas da legenda da Torre B / LEG- LEGENDA ESTILOS):
um quadro por sistema, titulo Bahnschrift 3mm em faixa cinza, cabecalho ITEM / DESCRICAO / QTD,
linhas de 11,2 mm alternando branco e cinza, descricao em ate 2 linhas, QTD com 2 digitos.

Le os mesmos campos do Numerar Equipamentos (AQ_Descrição Lista, AQ_Complemento, AQ_Sistema, Marca).
Apaga e redesenha o conteudo da legenda; o resto do modelo nao muda.
Rodar de novo sempre que entrar ou sair equipamento (depois do Numerar Equipamentos)."""
from collections import OrderedDict
from pyrevit import revit, DB, script, forms
import aquakit_equip as AQ

doc = revit.doc
out = script.get_output()
TITULO = u"Gerar legenda de equipamentos"
NOME_LEGENDA = u"LEG- LISTA DE EQUIPAMENTOS"


def mm(v):
    return v / 304.8


# ---- medidas do padrao (mm), medidas na legenda "LISTA DE EQUIPAMENTOS - TORRE B" ----
LARG = 146.64                                       # largura total
COLS = [(0.0, 18.51), (19.20, 127.52), (128.21, 146.64)]  # faixas cinza das 3 colunas
H_TIT, GAP_TIT, H_CAB, H_LIN = 11.21, 1.96, 7.16, 11.20
GAP_QUADROS = 6.0                                    # espaco entre quadros
X_ITEM, X_DESC, X_QTD = 9.23, 21.67, 137.51          # pontos de alinhamento dos textos
W_ITEM, W_DESC, W_QTD, W_TIT = 20.57, 106.54, 10.13, 141.97
DY_TIT, DY_CAB, DY_1L, DY_2L = 2.91, 1.66, 3.50, 1.70  # do topo da faixa ate o topo do texto

# ---- tipos ----
def nome_tipo(t):
    """Nome de um ElementType no IronPython (t.Name falha em alguns tipos)."""
    try:
        return DB.Element.Name.__get__(t)
    except Exception:
        p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        return p.AsString() if p else u""


def tipo_por_nome(classe, nomes):
    tipos = list(DB.FilteredElementCollector(doc).OfClass(classe))
    for n in nomes:
        for t in tipos:
            if nome_tipo(t) == n:
                return t
    return None


txt_corpo = tipo_por_nome(DB.TextNoteType, [u"2,5mm Arial Transparente", u"2,5mm Arial", u"2.5mm Arial"])
txt_titulo = tipo_por_nome(DB.TextNoteType, [u"Bahnschrift 3mm 2", u"Bahnschrift 3mm Transparente", u"Bahnschrift 3mm"])
reg_titulo = tipo_por_nome(DB.FilledRegionType, [u"Cinza Claro - 237"])
reg_faixa = tipo_por_nome(DB.FilledRegionType, [u"Cinza Claro - 238"])
faltam = [n for n, t in [(u"texto 2,5mm Arial", txt_corpo), (u"texto Bahnschrift 3mm 2", txt_titulo),
                         (u"região Cinza Claro - 237", reg_titulo), (u"região Cinza Claro - 238", reg_faixa)] if t is None]
if faltam:
    forms.alert(u"Faltam tipos do template: " + u", ".join(faltam) +
                u".\nCopie a legenda LEG- LISTA DE EQUIPAMENTOS do TEMPLATE AQUECIMENTO TECSET.", title=TITULO, exitscript=True)

# ---- dados ----
equip = AQ.coletar(doc)
if not equip:
    forms.alert(u"Nenhum equipamento com 'AQ_Descrição Lista' preenchida.", title=TITULO, exitscript=True)
errados = [x for x in equip if AQ.base_sistema(x[u"sis"]) is None]
if errados:
    forms.alert(u"Há equipamentos com AQ_Sistema escrito errado. Rode o Numerar Equipamentos para ver quais.",
                title=TITULO, exitscript=True)
sem_marca = [x for x in equip if not x[u"marca"]]
if sem_marca:
    if forms.alert(u"{} equipamento(s) sem número de item.\nNumerar todos agora (Numerar Equipamentos)?".format(len(sem_marca)),
                   title=TITULO, yes=True, no=True):
        with revit.Transaction(u"Numerar equipamentos"):
            for marca, k, elementos in AQ.plano_numeracao(equip):
                for e in elementos:
                    e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).Set(marca)
        equip = AQ.coletar(doc)
    else:
        script.exit()

previsao = forms.alert(u"Acrescentar \"(PREVISÃO)\" nos títulos?", title=TITULO, yes=True, no=True)

# quadros: sistema -> linhas (marca, desc, comp, qtd)
quadros = OrderedDict()
for base, nome in [(0, u""), (100, u"GRAVIDADE"), (200, u"PRESSURIZADO")]:
    linhas = {}
    for x in equip:
        if AQ.base_sistema(x[u"sis"])[0] != base:
            continue
        k = (x[u"marca"], x[u"desc"], x[u"comp"])
        linhas[k] = linhas.get(k, 0) + 1
    if linhas:
        quadros[nome] = sorted(linhas.items(), key=lambda kv: (kv[0][0], AQ.grupo_ordem(kv[0][1])))

# mesma marca com descricoes diferentes = numeracao desatualizada
repetidas = {}
for nome, linhas in quadros.items():
    for (marca, d, c), q in linhas:
        repetidas.setdefault((nome, marca), set()).add((d, c))
conflito = [m for (n, m), s in repetidas.items() if len(s) > 1]
if conflito:
    if not forms.alert(u"Itens diferentes com o mesmo número ({}). Rode o Numerar Equipamentos antes.\n"
                       u"Gerar assim mesmo?".format(u", ".join(sorted(conflito))), title=TITULO, yes=True, no=True):
        script.exit()

# ---- legenda de destino ----
legendas = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.View)
            if v.ViewType == DB.ViewType.Legend and not v.IsTemplate]
alvo = [v for v in legendas if v.Name == NOME_LEGENDA]
if not legendas:
    forms.alert(u"O projeto não tem nenhuma legenda. Crie uma (Vista > Legendas) e rode de novo.", title=TITULO, exitscript=True)


def caixa(x0, y0, x1, y1):
    """CurveLoop retangular (mm, y0 = baixo)."""
    p = [DB.XYZ(mm(x0), mm(y0), 0), DB.XYZ(mm(x1), mm(y0), 0), DB.XYZ(mm(x1), mm(y1), 0), DB.XYZ(mm(x0), mm(y1), 0)]
    loop = DB.CurveLoop()
    for i in range(4):
        loop.Append(DB.Line.CreateBound(p[i], p[(i + 1) % 4]))
    return loop


def regiao(view, tipo, loops, linha_invisivel):
    from System.Collections.Generic import List
    lst = List[DB.CurveLoop]()
    for l in loops:
        lst.Add(l)
    r = DB.FilledRegion.Create(doc, tipo.Id, view.Id, lst)
    if linha_invisivel is not None and DB.FilledRegion.IsValidLineStyleIdForFilledRegion(doc, linha_invisivel):
        r.SetLineStyleId(linha_invisivel)
    return r


def texto(view, tipo, x, y, largura, s, alinhamento):
    opt = DB.TextNoteOptions(tipo.Id)
    opt.HorizontalAlignment = alinhamento
    opt.VerticalAlignment = DB.VerticalTextAlignment.Top
    return DB.TextNote.Create(doc, view.Id, DB.XYZ(mm(x), mm(y), 0), mm(largura), s, opt)


def linha_invisivel_id():
    for g in DB.FilteredElementCollector(doc).OfClass(DB.GraphicsStyle):
        c = g.GraphicsStyleCategory
        if c is not None and c.Id.IntegerValue == int(DB.BuiltInCategory.OST_InvisibleLines):
            return g.Id
    return None


CENTRO = DB.HorizontalTextAlignment.Center
ESQ = DB.HorizontalTextAlignment.Left

with revit.Transaction(TITULO):
    if alvo:
        view = alvo[0]
    else:
        view = doc.GetElement(legendas[0].Duplicate(DB.ViewDuplicateOption.Duplicate))
        view.Name = NOME_LEGENDA
    # as medidas sao em mm de papel: legenda sempre em 1:1 (padrao das LEG- Tecset)
    if view.Scale != 1:
        view.Scale = 1
    # limpa o conteudo anterior (textos, regioes e linhas de detalhe)
    apagar = [e.Id for e in DB.FilteredElementCollector(doc, view.Id).WhereElementIsNotElementType()
              if isinstance(e, (DB.TextNote, DB.FilledRegion, DB.DetailCurve))]
    for i in apagar:
        doc.Delete(i)
    inv = linha_invisivel_id()

    y = 0.0
    for nome, linhas in quadros.items():
        tit = u"LEGENDA - EQUIPAMENTOS" + (u" - " + nome if nome else u"") + (u" (PREVISÃO)" if previsao else u"")
        regiao(view, reg_titulo, [caixa(0.07, y - H_TIT, LARG, y)], inv)
        texto(view, txt_titulo, LARG / 2.0, y - DY_TIT, W_TIT, tit, CENTRO)
        y -= H_TIT + GAP_TIT
        regiao(view, reg_faixa, [caixa(a, y - H_CAB, b, y) for a, b in COLS], inv)
        texto(view, txt_corpo, X_ITEM, y - DY_CAB, W_ITEM, u"ITEM", CENTRO)
        texto(view, txt_corpo, X_DESC, y - DY_CAB, W_DESC, u"DESCRIÇÃO", ESQ)
        texto(view, txt_corpo, X_QTD, y - DY_CAB, W_QTD, u"QTD", CENTRO)
        y -= H_CAB
        for i, ((marca, desc, comp), qtd) in enumerate(linhas):
            if i % 2 == 1:
                regiao(view, reg_faixa, [caixa(a, y - H_LIN, b, y) for a, b in COLS], inv)
            l1, l2 = AQ.duas_linhas(desc, comp)
            texto(view, txt_corpo, X_ITEM, y - DY_1L, W_ITEM, marca, CENTRO)
            texto(view, txt_corpo, X_DESC, y - (DY_2L if l2 else DY_1L), W_DESC, l1 + (u"\r" + l2 if l2 else u""), ESQ)
            texto(view, txt_corpo, X_QTD, y - DY_1L, W_QTD, str(qtd).zfill(2), CENTRO)
            y -= H_LIN
        y -= GAP_QUADROS

revit.uidoc.ActiveView = view
total = sum(len(l) for l in quadros.values())
forms.toast(u"{} quadro(s), {} itens em '{}'".format(len(quadros), total, NOME_LEGENDA), title=TITULO)
