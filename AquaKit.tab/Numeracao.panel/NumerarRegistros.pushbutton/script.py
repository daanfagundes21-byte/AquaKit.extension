# -*- coding: utf-8 -*-
"""Numerar registros: clique nos registros na ordem desejada; cada um recebe a Marca
R1, R2, R3... (prefixo e numero inicial configuraveis). Esc termina.
Base para o mapa de registros da central."""
from pyrevit import revit, DB, UI, script, forms
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

doc = revit.doc
uidoc = revit.uidoc


class SoAcessorios(ISelectionFilter):
    def AllowElement(self, e):
        return e.Category is not None and e.Category.Id.IntegerValue == int(DB.BuiltInCategory.OST_PipeAccessory)

    def AllowReference(self, ref, pt):
        return False


pref = forms.ask_for_string(default=u"R", prompt=u"Prefixo da marca:", title=u"Numerar registros")
if pref is None:
    script.exit()
ini = forms.ask_for_string(default=u"1", prompt=u"Começar em:", title=u"Numerar registros")
if not ini:
    script.exit()
n = int(ini)
inicio = n
# Mantem os zeros digitados no inicio: "01" gera 01, 02... 10; "001" gera 001, 002...
digitos = len(ini.strip())


def formatar(numero):
    return u"{}{}".format(pref, str(numero).zfill(digitos))


feitos = []
with revit.Transaction(u"Numerar registros"):
    while True:
        try:
            ref = uidoc.Selection.PickObject(ObjectType.Element, SoAcessorios(),
                                             u"Clique no registro {} (Esc para terminar)".format(formatar(n)))
        except OperationCanceledException:
            break
        e = doc.GetElement(ref.ElementId)
        e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).Set(formatar(n))
        doc.Regenerate()
        feitos.append(e)
        n += 1

if feitos:
    forms.toast(u"{} registros numerados ({} a {})".format(len(feitos), formatar(inicio), formatar(n - 1)),
                title=u"Numerar registros")
