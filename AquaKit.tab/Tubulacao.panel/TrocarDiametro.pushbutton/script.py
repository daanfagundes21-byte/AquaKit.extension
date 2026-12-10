# -*- coding: utf-8 -*-
"""Trocar diametro: muda o Ø dos tubos selecionados e ajusta joelhos, tes, registros e
unioes ligados a eles quando todos os tubos daquela peca ficam com o mesmo Ø
(parametros "Raio Nominal", "Raio Nominal 1/2", "RN1/RN2"), que nao acompanham sozinhos.
Pecas com Ø misto (te de reducao, bucha) sao so listadas para conferir."""
from pyrevit import revit, DB, script, forms
import aquakit_mep as T

doc = revit.doc
uidoc = revit.uidoc
out = script.get_output()

sel = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
pipes = [e for e in sel if T.is_pipe(e)]
if not pipes:
    forms.alert(u"Selecione os tubos (dica: use Selecionar Rede antes).", title=u"Trocar Ø", exitscript=True)

# tamanhos disponiveis no segmento do primeiro tubo
sizes = set()
try:
    rpm = doc.GetElement(pipes[0].GetTypeId()).RoutingPreferenceManager
    for i in range(rpm.GetNumberOfRules(DB.RoutingPreferenceRuleGroupType.Segments)):
        seg = doc.GetElement(rpm.GetRule(DB.RoutingPreferenceRuleGroupType.Segments, i).MEPPartId)
        for s in seg.GetSizes():
            sizes.add(int(round(T.to_mm(s.NominalDiameter))))
except Exception:
    pass
opcoes = [str(s) for s in sorted(sizes)] or [u"20", u"25", u"32", u"40", u"50", u"63", u"75", u"90", u"110"]
atuais = sorted(set(T.nominal_mm(p) for p in pipes))
esc = forms.SelectFromList.show(opcoes, title=u"Novo Ø (atual: {})".format(u", ".join(str(a) for a in atuais)),
                                button_name=u"Aplicar")
if not esc:
    script.exit()
novo = float(esc) / 304.8

RAIO = [u"Raio Nominal", u"Raio Nominal 1", u"Raio Nominal 2", u"RN1", u"RN2", u"RN"]
DIAM = [u"Diâmetro Nominal", u"Diâmetro Nominal 1", u"Diâmetro Nominal 2", u"DN", u"DN1", u"DN2"]


def ajustar_peca(f, d):
    mudou = False
    for nome_lista, valor in ((RAIO, d / 2.0), (DIAM, d)):
        for nome in nome_lista:
            prm = f.LookupParameter(nome)
            if prm is not None and not prm.IsReadOnly and prm.StorageType == DB.StorageType.Double:
                prm.Set(valor)
                mudou = True
    return mudou


ids_tubos = set(p.Id.IntegerValue for p in pipes)
ajustadas, mistas, sem_param = [], [], []
with revit.Transaction(u"Trocar Ø para {}".format(esc)):
    for p in pipes:
        p.get_Parameter(DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM).Set(novo)
    doc.Regenerate()
    pecas = {}
    for p in pipes:
        for c in T.pipe_connectors(p):
            for r in T.connected_refs(c):
                o = r.Owner
                if not T.is_pipe(o) and not T.is_equipment(o):
                    pecas[o.Id.IntegerValue] = o
    for f in pecas.values():
        diams = set()
        for c in T.pipe_connectors(f):
            for r in T.connected_refs(c):
                if T.is_pipe(r.Owner):
                    diams.add(round(r.Owner.get_Parameter(DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM).AsDouble(), 6))
        if len(diams) == 1:
            if ajustar_peca(f, list(diams)[0]):
                ajustadas.append(f)
            else:
                sem_param.append(f)
        else:
            mistas.append(f)

out.print_md(u"# Trocar Ø → {} mm".format(esc))
out.print_md(u"**{}** tubos alterados, **{}** peças ajustadas.".format(len(pipes), len(ajustadas)))
if mistas:
    out.print_md(u"## Peças com Ø misto — conferir à mão ({})".format(len(mistas)))
    out.print_table([[out.linkify(f.Id), T.describe(f)] for f in mistas], columns=[u"ID", u"Peça"])
if sem_param:
    out.print_md(u"## Peças sem parâmetro de tamanho conhecido ({})".format(len(sem_param)))
    out.print_table([[out.linkify(f.Id), T.describe(f)] for f in sem_param], columns=[u"ID", u"Peça"])
out.print_md(u"> Rode **Checar Central** depois para ver se sobrou ligação com Ø diferente.")
