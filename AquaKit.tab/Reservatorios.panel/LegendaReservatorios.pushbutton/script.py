# -*- coding: utf-8 -*-
"""Legenda de reservatorios: confere e corrige, na legenda aberta (ou escolhida), as linhas Dimensoes, Peso
Unitario (Vazio) e Peso Unitario (Cheio) de cada quadro de reservatorio com a tabela Komeco do cofre
(Reservatorios-Dimensoes-e-Pesos.md: regra do Daniel, usar a planilha, nao o que veio copiado). Mostra o que
vai mudar e pede confirmacao. Tambem compara a Quantidade do texto com a do modelo (so avisa). Preserva a
formatacao do texto. Altera o modelo (Ctrl+Z desfaz)."""
import re
from pyrevit import revit, DB, forms, script
from aquakit_dados import carrega, metros, kg

doc = revit.doc
vista = revit.active_view
if vista.ViewType != DB.ViewType.Legend:
    legendas = sorted([v for v in DB.FilteredElementCollector(doc).OfClass(DB.View)
                       if v.ViewType == DB.ViewType.Legend and u"RESERVAT" in v.Name.upper()], key=lambda v: v.Name)
    if not legendas:
        forms.alert(u"Nao ha legenda de reservatorios no projeto.", exitscript=True)
    nome = forms.SelectFromList.show([v.Name for v in legendas], title=u"Legenda de reservatorios", multiselect=False)
    if not nome:
        script.exit()
    vista = [v for v in legendas if v.Name == nome][0]

try:
    tabela = carrega()
except Exception as ex:
    forms.alert(u"Nao consegui ler a tabela Komeco do cofre:\n{}".format(ex), exitscript=True)

# reservatorios do modelo, para conferir a quantidade
modelo = {}
for i in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_MechanicalEquipment) \
        .WhereElementIsNotElementType():
    if not isinstance(i, DB.FamilyInstance):
        continue
    fam = i.Symbol.FamilyName
    if u"reservat" not in fam.lower():
        continue
    m = re.search(u"(\\d{3,5})\\s*L", i.Symbol.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString() or u"", re.I)
    if not m:
        continue
    forma = u"V" if u"vertical" in fam.lower() else u"H"
    modelo[(forma, int(m.group(1)))] = modelo.get((forma, int(m.group(1))), 0) + 1

RX_DIM = re.compile(u"(Dimensões\\(M\\):\\s*)([^\\r\\n]+)")
RX_VAZ = re.compile(u"(\\(Vazio\\):\\s*)([^\\r\\n]+)")
RX_CHE = re.compile(u"(\\(Cheio\\):\\s*)([^\\r\\n]+)")
RX_VOL = re.compile(u"Volume:\\s*([0-9.]+)")
RX_QTD = re.compile(u"Quantidade:\\s*(\\d+)")
RX_MCA = re.compile(u"\\((\\d+)\\)")

planos = []   # (textnote, [(antigo, novo)], linhas_relatorio)
avisos = []
for tn in DB.FilteredElementCollector(doc, vista.Id).OfClass(DB.TextNote):
    t = tn.Text
    if u"Volume:" not in t or u"Dimens" not in t:
        continue
    vol = int(RX_VOL.search(t).group(1).replace(u".", u""))
    forma = u"V" if u"Vertical" in t else u"H"
    mca = RX_MCA.search(t)
    pres = u"AP" if (mca and int(mca.group(1)) >= 40) or u"Alta" in t else u"BP"
    d = tabela.get((forma, pres, vol))
    if d is None:
        avisos.append(u"{} {} L {}: sem linha na tabela do cofre, nao alterado.".format(forma, vol, pres))
        continue
    novos = [(RX_DIM, u"Ø{} X {}m".format(metros(d[u"diam"]), metros(d[u"dim"]))),
             (RX_VAZ, u"{}kg".format(kg(d[u"vazio"]))),
             (RX_CHE, u"{}kg".format(kg(d[u"cheio"])))]
    trocas = []
    linhas = []
    for rx, novo in novos:
        m = rx.search(t)
        if not m:
            avisos.append(u"{} L: linha nao encontrada no texto ({}).".format(vol, rx.pattern[:12]))
            continue
        if m.group(2).strip() != novo:
            trocas.append((m.group(1) + m.group(2).strip(), m.group(1) + novo))
            linhas.append([u"{} L {} {}".format(vol, u"vertical" if forma == u"V" else u"horizontal", pres),
                           m.group(2).strip(), novo])
    q = RX_QTD.search(t)
    qm = modelo.get((forma, vol))
    if q and qm is not None and int(q.group(1)) != qm:
        avisos.append(u"{} L: quantidade no texto = {}, no modelo = {} (nao alterei).".format(vol, int(q.group(1)), qm))
    planos.append((tn, trocas, linhas, vol))

out = script.get_output()
out.print_md(u"## Legenda de reservatorios: {}".format(vista.Name))
todas = [l for _, _, linhas, _ in planos for l in linhas]
if not planos:
    out.print_md(u"Nenhum quadro de reservatorio (com Volume e Dimensoes) encontrado na legenda.")
    script.exit()
if not todas:
    out.print_md(u"**Tudo confere com a tabela Komeco do cofre.**")
else:
    out.print_table(table_data=todas, columns=[u"Reservatorio", u"Texto atual", u"Tabela Komeco"])
for a in avisos:
    out.print_md(u"- " + a)

if todas and forms.alert(u"Corrigir {} valor(es) pela tabela Komeco?".format(len(todas)), yes=True, no=True):
    with revit.Transaction(u"Legenda de reservatorios"):
        for tn, trocas, _, vol in planos:
            if not trocas:
                continue
            ft = tn.GetFormattedText()
            for antigo, novo in trocas:
                r = ft.Find(antigo, 0, True, False)
                if r is not None and r.Length > 0:
                    ft.SetPlainText(r, novo)
                else:
                    avisos.append(u"{} L: nao achei '{}' no texto formatado.".format(vol, antigo))
            tn.SetFormattedText(ft)
    out.print_md(u"**Aplicado.** Ctrl+Z desfaz. Conferir a legenda na folha.")
