# -*- coding: utf-8 -*-
"""Cortes de reservatorio: para cada reservatorio SELECIONADO cria 3 cortes de elevacao (VISTA FRONTAL,
VISTA POSTERIOR e VISTA LATERAL) ao redor do equipamento, orientados pelo proprio equipamento, e nomeia como
'VISTA FRONTAL <volume>L'. Altera o modelo (cria vistas; Ctrl+Z desfaz). Os cortes sao feitos por fora do
tanque (nao o cortam). Frontal = lado para onde aponta o FacingOrientation (conferir; trocar com Posterior se preciso)."""
import re
import math
from pyrevit import revit, DB, forms, script
from aquakit_docs import MM, ESCALAS, nome_unico

doc = revit.doc
sel = [e for e in revit.get_selection().elements if isinstance(e, DB.FamilyInstance)]
if not sel:
    forms.alert(u"Selecione um ou mais RESERVATORIOS (instancias de familia) e rode de novo.", exitscript=True)

esc_txt = forms.ask_for_string(default=u"15", prompt=u"Escala dos cortes (1:x)", title=u"Cortes de reservatorio")
if not esc_txt:
    script.exit()
try:
    escala = int(esc_txt)
except ValueError:
    forms.alert(u"Escala invalida.", exitscript=True)
marg = 100.0 / MM  # folga de 100 mm em volta do tanque

vft = [t for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType)
       if t.ViewFamily == DB.ViewFamily.Section]
if not vft:
    forms.alert(u"Nao ha tipo de vista de corte no projeto.", exitscript=True)
tipo_corte = vft[0]
for t in vft:
    if u"BUILDING" in t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString().upper():
        tipo_corte = t


def volume_do_nome(inst):
    for txt in (inst.Symbol.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString(), inst.Symbol.FamilyName):
        m = re.search(u"(\\d{3,5})\\s*L", txt or u"", re.I)
        if m:
            return m.group(1) + u"L"
    mk = inst.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
    return (mk.AsString() if mk and mk.AsString() else u"id{}".format(inst.Id.IntegerValue))


def caixa_local(inst, ex, ey, ez):
    """Extensao do equipamento projetada nos eixos locais (ex, ey, ez): devolve (centro_mundo, tamanhos)."""
    bb = inst.get_BoundingBox(None)
    pts = [DB.XYZ(x, y, z) for x in (bb.Min.X, bb.Max.X) for y in (bb.Min.Y, bb.Max.Y) for z in (bb.Min.Z, bb.Max.Z)]
    c0 = (bb.Min + bb.Max) * 0.5
    res = []
    for ax in (ex, ey, ez):
        ds = [(p - c0).DotProduct(ax) for p in pts]
        res.append((min(ds), max(ds)))
    centro = c0 + ex * ((res[0][0] + res[0][1]) / 2) + ey * ((res[1][0] + res[1][1]) / 2) + ez * ((res[2][0] + res[2][1]) / 2)
    tam = [r[1] - r[0] for r in res]
    return centro, tam


criadas = []
with revit.Transaction(u"Cortes de reservatorio"):
    for inst in sel:
        vol = volume_do_nome(inst)
        # eixos do equipamento no plano horizontal
        f = inst.FacingOrientation
        f = DB.XYZ(f.X, f.Y, 0).Normalize() if (abs(f.X) + abs(f.Y)) > 1e-9 else DB.XYZ.BasisY
        dir_ = DB.XYZ.BasisZ.CrossProduct(f)  # lateral (direita de quem olha de frente)
        centro, tam = caixa_local(inst, dir_, f, DB.XYZ.BasisZ)
        larg_lat, prof, alt = tam[0], tam[1], tam[2]
        # (nome, normal que aponta para o observador, largura visivel, profundidade atravessada)
        defs = [(u"VISTA FRONTAL", f, larg_lat, prof),
                (u"VISTA POSTERIOR", f.Negate(), larg_lat, prof),
                (u"VISTA LATERAL", dir_, prof, larg_lat)]
        for nome, n, w, d in defs:
            t = DB.Transform.Identity
            t.BasisZ = n
            t.BasisY = DB.XYZ.BasisZ
            t.BasisX = DB.XYZ.BasisZ.CrossProduct(n)
            t.Origin = centro + n * (d / 2.0 + marg)
            box = DB.BoundingBoxXYZ()
            box.Transform = t
            box.Min = DB.XYZ(-(w / 2.0 + marg), -(alt / 2.0 + marg) + (centro.Z - t.Origin.Z) * 0, -(d + 2 * marg))
            box.Max = DB.XYZ((w / 2.0 + marg), (alt / 2.0 + marg), 0)
            sec = DB.ViewSection.CreateSection(doc, tipo_corte.Id, box)
            sec.Scale = escala
            sec.Name = nome_unico(doc, u"{} {}".format(nome, vol))
            criadas.append([sec.Name, u"1:{}".format(escala), inst.Id.IntegerValue])

out = script.get_output()
out.print_md(u"## Cortes de reservatorio: {} vista(s) criada(s)".format(len(criadas)))
out.print_table(table_data=criadas, columns=[u"Vista", u"Escala", u"Id do reservatorio"])
out.print_md(u"_Vistas criadas fora de folha. Abra cada uma e confira se FRONTAL mostra a frente do tanque; "
             u"se estiver invertido, troque os nomes FRONTAL/POSTERIOR._")
