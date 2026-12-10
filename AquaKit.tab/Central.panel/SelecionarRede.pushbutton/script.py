# -*- coding: utf-8 -*-
"""Selecionar rede: a partir dos elementos selecionados, seleciona tudo o que esta ligado.
Para nos reservatorios/bombas (o equipamento entra na selecao, mas nao atravessa).
Shift+clique: atravessa os equipamentos e pega a central inteira."""
from collections import deque
from pyrevit import revit, DB, script, forms
import aquakit_mep as T

doc = revit.doc
uidoc = revit.uidoc
atravessa = __shiftclick__  # noqa: F821 (definido pelo pyRevit)

ini = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
if not ini:
    ini = [revit.pick_element(u"Escolha um tubo ou conexão da rede")]
    if ini[0] is None:
        script.exit()

ini_ids = set(e.Id.IntegerValue for e in ini)
vistos = {}
fila = deque(ini)
while fila:
    e = fila.popleft()
    if e is None or e.Id.IntegerValue in vistos:
        continue
    vistos[e.Id.IntegerValue] = e
    if T.is_equipment(e) and not atravessa and e.Id.IntegerValue not in ini_ids:
        continue
    for c in T.pipe_connectors(e):
        for r in T.connected_refs(c):
            if r.Owner.Id.IntegerValue not in vistos:
                fila.append(r.Owner)

T.set_selection(uidoc, vistos.values())
n_t = sum(1 for e in vistos.values() if T.is_pipe(e))
forms.toast(u"{} elementos selecionados ({} tubos){}".format(
    len(vistos), n_t, u" — atravessando equipamentos" if atravessa else u""), title=u"Selecionar rede")
