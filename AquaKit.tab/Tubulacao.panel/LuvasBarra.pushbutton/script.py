# -*- coding: utf-8 -*-
"""Luvas a cada barra: divide tubos maiores que o comprimento da barra (padrao 3,00 m)
e coloca uma luva a cada barra, contando a partir da ponta inicial do tubo.
Usa a luva das preferencias de roteamento do tipo de tubo ("Unions"); se o tipo nao
tiver, pede a familia de luva uma vez por tipo e usa so durante o comando."""
from pyrevit import revit, DB, script, forms
from Autodesk.Revit.DB.Plumbing import PlumbingUtils
import aquakit_mep as T

doc = revit.doc
uidoc = revit.uidoc
out = script.get_output()
UNIONS = DB.RoutingPreferenceRuleGroupType.Unions

els, escopo = T.scope_elements(doc, uidoc)
pipes = [e for e in els if T.is_pipe(e)]
if not pipes:
    forms.alert(u"Nenhum tubo em {}.".format(escopo), title=u"Luvas", exitscript=True)

txt = forms.ask_for_string(default=u"3,00", prompt=u"Comprimento da barra (m):", title=u"Luvas a cada barra")
if not txt:
    script.exit()
barra_m = float(txt.replace(u",", u"."))
txt2 = forms.ask_for_string(default=u"0,10", title=u"Luvas a cada barra",
                            prompt=u"Sobra mínima no fim do tubo (m). Se o último pedaço ficar menor, essa luva não entra:")
if not txt2:
    script.exit()
barra = barra_m / 0.3048
sobra = float(txt2.replace(u",", u".")) / 0.3048


def pontos(p):
    crv = p.Location.Curve
    a, b = crv.GetEndPoint(0), crv.GetEndPoint(1)
    L = crv.Length
    d = (b - a).Normalize()
    pts, k = [], 1
    while k * barra < L - sobra - 1e-9:
        pts.append(a + d * (k * barra))
        k += 1
    return pts


plano = [(p, pontos(p)) for p in pipes]
plano = [(p, pts) for p, pts in plano if pts]
if not plano:
    forms.alert(u"Nenhum tubo maior que {:.2f} m em {}.".format(barra_m, escopo), title=u"Luvas", exitscript=True)

n_luvas = sum(len(pts) for _, pts in plano)
if not forms.alert(u"{} tubos maiores que {:.2f} m ({}).\nSerão colocadas {} luvas.\n\nContinuar?".format(
        len(plano), barra_m, escopo, n_luvas), title=u"Luvas a cada barra", yes=True, no=True):
    script.exit()

# ---- luva por tipo de tubo
tipos = {}
for p, _ in plano:
    tipos[p.GetTypeId().IntegerValue] = doc.GetElement(p.GetTypeId())

luvas_modelo = [s for s in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_PipeFitting)
                .WhereElementIsElementType() if u"luva" in (s.FamilyName + u" " + T.ename(s)).lower()]
temporarias = {}  # tipo -> simbolo a adicionar so durante o comando
for tid, pt in tipos.items():
    if pt.RoutingPreferenceManager.GetNumberOfRules(UNIONS) > 0:
        continue
    if not luvas_modelo:
        forms.alert(u"O tipo de tubo '{}' não tem luva nas preferências de roteamento e não há família de luva carregada.".format(
            T.ename(pt)), exitscript=True)
    chave = [w for w in T.ename(pt).lower().replace(u"-", u" ").split() if len(w) > 2]
    ordem = sorted(luvas_modelo, key=lambda s: -sum(1 for w in chave if w in s.FamilyName.lower()))
    nomes = [u"{} : {}".format(s.FamilyName, T.ename(s)) for s in ordem]
    esc = forms.SelectFromList.show(nomes, title=u"Luva para o tipo '{}'".format(T.ename(pt)),
                                    button_name=u"Usar esta luva")
    if not esc:
        script.exit()
    temporarias[tid] = ordem[nomes.index(esc)]

feitos, falhas = [], []
with revit.Transaction(u"Luvas a cada {:.2f} m".format(barra_m)):
    regras = []
    for tid, sym in temporarias.items():
        if not sym.IsActive:
            sym.Activate()
        rpm = tipos[tid].RoutingPreferenceManager
        rpm.AddRule(UNIONS, DB.RoutingPreferenceRule(sym.Id, u"Luva (AquaKit temporária)"))
        regras.append(rpm)
    doc.Regenerate()

    for p, pts in plano:
        pid = p.Id
        st = DB.SubTransaction(doc)
        st.Start()
        try:
            segs = [pid]
            for q in pts:
                for sid in list(segs):
                    c = doc.GetElement(sid).Location.Curve
                    if c.Distance(q) < 1e-6 and q.DistanceTo(c.GetEndPoint(0)) > 1e-4 and q.DistanceTo(c.GetEndPoint(1)) > 1e-4:
                        segs.append(PlumbingUtils.BreakCurve(doc, sid, q))
                        break
            doc.Regenerate()
            n = 0
            for q in pts:
                cs = []
                for sid in segs:
                    for c in T.pipe_connectors(doc.GetElement(sid)):
                        if c.Origin.DistanceTo(q) < 1e-4:
                            cs.append(c)
                if len(cs) != 2:
                    raise Exception(u"ponta não encontrada a {:.2f} m".format(q.DistanceTo(p.Location.Curve.GetEndPoint(0)) * 0.3048))
                if cs[0].IsConnectedTo(cs[1]):
                    cs[0].DisconnectFrom(cs[1])
                doc.Create.NewUnionFitting(cs[0], cs[1])
                n += 1
            st.Commit()
            feitos.append((pid, n))
        except Exception as ex:
            st.RollBack()
            falhas.append((pid, str(ex)))

    for rpm in regras:  # tira a luva temporaria das preferencias
        rpm.RemoveRule(UNIONS, rpm.GetNumberOfRules(UNIONS) - 1)

out.print_md(u"# Luvas a cada {:.2f} m".format(barra_m))
out.print_md(u"Escopo: **{}**. **{}** luvas em **{}** tubos.".format(escopo, sum(n for _, n in feitos), len(feitos)))
if feitos:
    out.print_table([[out.linkify(i), n] for i, n in feitos], columns=[u"Tubo (1º trecho)", u"Luvas"])
if falhas:
    out.print_md(u"## Não feitos ({}) — tubo ficou como estava".format(len(falhas)))
    out.print_table([[out.linkify(i), m] for i, m in falhas], columns=[u"Tubo", u"Motivo"])
