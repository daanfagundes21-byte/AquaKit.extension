# -*- coding: utf-8 -*-
"""Limpeza final do projeto: apaga vistas e legendas que nao estao em nenhuma folha
e familias carregaveis sem nenhum uso. Usar SOMENTE com o projeto finalizado."""
import clr
clr.AddReference("System.Core")
from System.Collections.Generic import HashSet
from pyrevit import revit, DB, forms, script

doc = revit.doc
uidoc = revit.uidoc
out = script.get_output()
TITULO = u"AquaKit - Limpar projeto"


def eid(i):
    v = getattr(i, "Value", None)
    return v if v is not None else i.IntegerValue


# ---------------------------------------------------------------- aviso
if not forms.alert(
        u"ATENÇÃO: use este comando SOMENTE quando o projeto estiver FINALIZADO.\n\n"
        u"Ele apaga do modelo:\n"
        u"  • vistas que não estão em nenhuma folha\n"
        u"  • legendas que não estão em nenhuma folha\n"
        u"  • famílias carregadas sem nenhum uso\n\n"
        u"Vistas de trabalho, cortes auxiliares e famílias reservadas para uso futuro "
        u"serão perdidas. Salve uma cópia do arquivo antes.\n\n"
        u"O projeto está finalizado e deseja continuar?",
        title=TITULO, warn_icon=True, yes=True, no=True):
    script.exit()

# ---------------------------------------------------------------- vistas e legendas
TIPOS = [DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan, DB.ViewType.Elevation,
         DB.ViewType.ThreeD, DB.ViewType.Section, DB.ViewType.Detail,
         DB.ViewType.DraftingView, DB.ViewType.Legend, DB.ViewType.AreaPlan,
         DB.ViewType.EngineeringPlan, DB.ViewType.Rendering, DB.ViewType.Walkthrough]

na_folha = set(eid(vp.ViewId) for vp in
               DB.FilteredElementCollector(doc).OfClass(DB.Viewport))
abertas = set(eid(uv.ViewId) for uv in uidoc.GetOpenUIViews())
abertas.add(eid(doc.ActiveView.Id))

todas = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.View)
         if not v.IsTemplate and v.ViewType in TIPOS]

# vista principal cujas dependentes estao em folha nao pode ser apagada
# (apagar a principal apagaria as dependentes junto)
protegidas = set()
for v in todas:
    if eid(v.Id) in na_folha:
        pai = v.GetPrimaryViewId()
        if pai != DB.ElementId.InvalidElementId:
            protegidas.add(eid(pai))

candidatas = [v for v in todas
              if eid(v.Id) not in na_folha
              and eid(v.Id) not in abertas
              and eid(v.Id) not in protegidas]

itens_v = {}
for v in sorted(candidatas, key=lambda x: (x.ViewType != DB.ViewType.Legend, str(x.ViewType), x.Name)):
    tipo = u"Legenda" if v.ViewType == DB.ViewType.Legend else u"Vista ({})".format(v.ViewType)
    itens_v[u"{} — {}  [{}]".format(tipo, v.Name, eid(v.Id))] = v.Id

ids_vistas = []
if itens_v:
    sel = forms.SelectFromList.show(
        [forms.TemplateListItem(k, checked=True) for k in itens_v],
        title=u"Vistas e legendas fora de folhas — desmarque o que quiser manter",
        multiselect=True, button_name=u"Apagar selecionadas", width=800, height=600)
    if sel is None:
        script.exit()
    ids_vistas = [itens_v[k] for k in sel]

# ---------------------------------------------------------------- execucao
apagadas_v, falhas = [], []
tg = DB.TransactionGroup(doc, TITULO)
tg.Start()
try:
    if ids_vistas:
        t = DB.Transaction(doc, u"Apagar vistas e legendas não usadas")
        t.Start()
        for i in ids_vistas:
            el = doc.GetElement(i)
            if el is None:  # ja saiu junto com a vista principal
                continue
            nome = el.Name
            try:
                doc.Delete(i)
                apagadas_v.append(nome)
            except Exception as ex:
                falhas.append(u"{} — {}".format(nome, ex))
        t.Commit()

    # familias sem uso (calculado depois de apagar as vistas, que liberam etiquetas etc.)
    nao_usados = doc.GetUnusedElements(HashSet[DB.ElementId]())
    fams = [doc.GetElement(i) for i in nao_usados]
    fams = [f for f in fams if isinstance(f, DB.Family) and not f.IsInPlace]
    itens_f = {}
    for f in sorted(fams, key=lambda x: ((x.FamilyCategory.Name if x.FamilyCategory else u""), x.Name)):
        cat = f.FamilyCategory.Name if f.FamilyCategory else u"-"
        itens_f[u"{} — {}  [{}]".format(cat, f.Name, eid(f.Id))] = f.Id

    apagadas_f = []
    if itens_f:
        sel = forms.SelectFromList.show(
            [forms.TemplateListItem(k, checked=True) for k in itens_f],
            title=u"Famílias sem uso — desmarque o que quiser manter",
            multiselect=True, button_name=u"Apagar selecionadas", width=800, height=600)
        if sel:
            t = DB.Transaction(doc, u"Apagar famílias não usadas")
            t.Start()
            for k in sel:
                i = itens_f[k]
                el = doc.GetElement(i)
                if el is None:
                    continue
                nome = el.Name
                try:
                    doc.Delete(i)
                    apagadas_f.append(nome)
                except Exception as ex:
                    falhas.append(u"{} — {}".format(nome, ex))
            t.Commit()
    tg.Assimilate()
except Exception:
    if tg.HasStarted():
        tg.RollBack()
    raise

# ---------------------------------------------------------------- relatorio
out.print_md(u"# Limpeza do projeto — {}".format(doc.Title))
out.print_md(u"**Vistas/legendas apagadas:** {}  \n**Famílias apagadas:** {}  \n**Falhas:** {}"
             .format(len(apagadas_v), len(apagadas_f), len(falhas)))
if abertas:
    out.print_md(u"_Vistas abertas na tela não são apagadas. Feche-as e rode de novo se quiser apagá-las._")
if falhas:
    out.print_md(u"## Não apagados")
    for f in falhas:
        out.print_md(u"- " + f)
forms.toast(u"{} vistas/legendas e {} famílias apagadas. Ctrl+Z desfaz."
            .format(len(apagadas_v), len(apagadas_f)), title=TITULO)
