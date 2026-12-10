# -*- coding: utf-8 -*-
"""Aplicar sistema: troca o tipo de sistema de tubulacao (ex.: Agua fria Solar,
Agua quente Solar, Recirculacao) nos tubos selecionados. Conexoes acompanham."""
from pyrevit import revit, DB, script, forms
from Autodesk.Revit.DB.Plumbing import PipingSystemType
import aquakit_mep as T

doc = revit.doc
uidoc = revit.uidoc

sel = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
pipes = [e for e in sel if T.is_pipe(e)]
if not pipes:
    forms.alert(u"Selecione os tubos (dica: Selecionar Rede).", title=u"Aplicar sistema", exitscript=True)

tipos = sorted(DB.FilteredElementCollector(doc).OfClass(PipingSystemType), key=lambda s: T.ename(s))
nomes = [T.ename(s) for s in tipos]
esc = forms.SelectFromList.show(nomes, title=u"Sistema para {} tubos".format(len(pipes)), button_name=u"Aplicar")
if not esc:
    script.exit()
sid = tipos[nomes.index(esc)].Id

falhas = 0
with revit.Transaction(u"Aplicar sistema {}".format(esc)):
    for p in pipes:
        prm = p.get_Parameter(DB.BuiltInParameter.RBS_PIPING_SYSTEM_TYPE_PARAM)
        try:
            prm.Set(sid)
        except Exception:
            falhas += 1

forms.toast(u"{} tubos em '{}'{}".format(len(pipes) - falhas, esc,
                                       u" ({} falharam)".format(falhas) if falhas else u""), title=u"Aplicar sistema")
