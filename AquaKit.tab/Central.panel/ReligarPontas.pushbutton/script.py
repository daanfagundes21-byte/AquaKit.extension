# -*- coding: utf-8 -*-
"""Religar pontas: conecta conectores livres coincidentes (< 2 mm), inclusive nos bocais.
Nao mexe em geometria. Unioes Bronze (entre coletores) ficam de fora: ligadas em um lado so."""
from pyrevit import revit, DB, script, forms
import aquakit_mep as T

doc = revit.doc
uidoc = revit.uidoc
out = script.get_output()
TOL = 2 * T.MM

els, escopo = T.scope_elements(doc, uidoc)
# parceiros podem estar fora da selecao: procurar em tudo que esta na vista ativa
pool = {e.Id.IntegerValue: e for e in T.collect_view_elements(doc, doc.ActiveView)}
for e in els:
    pool[e.Id.IntegerValue] = e
scope_ids = set(e.Id.IntegerValue for e in els)


def livres(elements):
    res = []
    for e in elements:
        if T.is_bronze_union(e):
            continue
        for c in T.pipe_connectors(e):
            if not c.IsConnected:
                res.append(c)
    return res


alvo = livres(els)
candidatos = livres(pool.values())

pares, desalinhados, usados = [], [], set()
for c1 in alvo:
    k1 = (c1.Owner.Id.IntegerValue, c1.Id)
    if k1 in usados:
        continue
    for c2 in candidatos:
        k2 = (c2.Owner.Id.IntegerValue, c2.Id)
        if k2 == k1 or k2 in usados or c2.Owner.Id == c1.Owner.Id:
            continue
        if c1.Origin.DistanceTo(c2.Origin) > TOL:
            continue
        z1 = c1.CoordinateSystem.BasisZ
        z2 = c2.CoordinateSystem.BasisZ
        if z1.DotProduct(z2) < -0.999:
            pares.append((c1, c2))
            usados.add(k1); usados.add(k2)
            break
        else:
            desalinhados.append((c1, c2))

key = lambda c: (c.Owner.Id.IntegerValue, c.Id)
_vistos, _d = set(), []
for a, b in desalinhados:
    kk = tuple(sorted([key(a), key(b)]))
    if key(a) in usados or key(b) in usados or kk in _vistos:
        continue
    _vistos.add(kk); _d.append((a, b))
desalinhados = _d

if not pares and not desalinhados:
    forms.alert(u"Nenhuma ponta livre coincidente em {}.".format(escopo), title=u"Religar pontas")
    script.exit()

ok, falhas = [], []
if pares:
    with revit.Transaction(u"Religar pontas"):
        for c1, c2 in pares:
            try:
                c1.ConnectTo(c2)
                ok.append((c1, c2))
            except Exception as ex:
                falhas.append((c1, c2, str(ex)))

lk = lambda c: out.linkify(c.Owner.Id)
out.print_md(u"# Religar pontas")
out.print_md(u"Escopo: **{}**. Uniões bronze ignoradas (regra: ligadas em um lado só).".format(escopo))
out.print_md(u"## Religadas ({})".format(len(ok)))
if ok:
    out.print_table([[lk(a), T.describe(a.Owner), lk(b), T.describe(b.Owner)] for a, b in ok],
                    columns=[u"ID", u"Elemento", u"ID", u"Ligado a"])
if falhas:
    out.print_md(u"## Falharam ({})".format(len(falhas)))
    out.print_table([[lk(a), lk(b), m] for a, b, m in falhas], columns=[u"ID", u"ID", u"Erro"])
if desalinhados:
    out.print_md(u"## Coincidentes mas sem alinhamento — não religadas ({})".format(len(desalinhados)))
    out.print_table([[lk(a), T.describe(a.Owner), lk(b), T.describe(b.Owner)] for a, b in desalinhados],
                    columns=[u"ID", u"Elemento", u"ID", u"Elemento"])
