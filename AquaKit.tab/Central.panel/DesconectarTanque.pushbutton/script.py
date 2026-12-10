# -*- coding: utf-8 -*-
"""Desconecta das conexoes os tanques/equipamentos selecionados (as pecas ficam no lugar).
Use antes de editar ou trocar um tanque; depois religue com 'Religar Pontas'."""
from pyrevit import revit, DB, forms, script
from Autodesk.Revit.UI.Selection import ObjectType, ISelectionFilter
import aquakit_mep as T

doc = revit.doc
uidoc = revit.uidoc
out = script.get_output()
TITULO = u"Desconectar Tanque"


class FiltroEquip(ISelectionFilter):
    def AllowElement(self, e):
        return T.is_equipment(e)

    def AllowReference(self, ref, pt):
        return False


equips = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
equips = [e for e in equips if e is not None and T.is_equipment(e)]
if not equips:
    try:
        refs = uidoc.Selection.PickObjects(ObjectType.Element, FiltroEquip(),
                                           u"Selecione os tanques/equipamentos e clique em Concluir")
    except Exception:
        script.exit()
    equips = [doc.GetElement(r) for r in refs]
if not equips:
    script.exit()

pecas = []
total = 0
with revit.Transaction(u"Desconectar tanques"):
    for eq in equips:
        for c in T.pipe_connectors(eq):
            for r in T.connected_refs(c):
                try:
                    c.DisconnectFrom(r)
                    total += 1
                    pecas.append(r.Owner.Id)
                except Exception as ex:
                    out.print_md(u"- Não desconectou {}: {}".format(out.linkify(r.Owner.Id), ex))

T.set_selection(uidoc, equips)
msg = u"{} ligações soltas em {} equipamento(s). As peças ficaram no lugar.\n" \
      u"Depois de editar, use 'Religar Pontas' para ligar de novo.".format(total, len(equips))
if pecas:
    out.print_md(u"**{}** — peças soltas: {}".format(TITULO, out.linkify(pecas)))
forms.toast(msg, title=TITULO)
