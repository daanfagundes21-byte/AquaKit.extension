# -*- coding: utf-8 -*-
"""Checar Central: relatorio de qualidade da rede (so leitura, nao altera o modelo)."""
import math
from collections import Counter
from pyrevit import revit, DB, script
import aquakit_mep as T

doc = revit.doc
uidoc = revit.uidoc
out = script.get_output()
out.set_title(u"Checar Central")

els, escopo = T.scope_elements(doc, uidoc)
out.print_md(u"# Checar Central")
out.print_md(u"Escopo: **{}**. Nada é alterado no modelo; clique no ID para selecionar.".format(escopo))

pipes = [e for e in els if T.is_pipe(e)]
ids_scope = set(e.Id.IntegerValue for e in els)
lk = lambda e: out.linkify(e.Id)
total_problemas = 0

# ---------------------------------------------------------------- 1. pontas livres
pontas, bocais = [], []
for e in els:
    for c in T.pipe_connectors(e):
        if c.IsConnected:
            continue
        p = c.Origin
        row = [lk(e), T.describe(e), u"{:.0f}".format(T.to_mm(2 * c.Radius)) if c.Shape == DB.ConnectorProfileType.Round else u"-",
               u"{:.3f}".format(p.Z * 0.3048)]
        (bocais if T.is_equipment(e) else pontas).append(row)

out.print_md(u"## 1. Pontas livres de tubo / conexão / acessório ({})".format(len(pontas)))
if pontas:
    out.print_table(pontas, columns=[u"ID", u"Elemento", u"Ø mm", u"Cota m"])
    out.print_md(u"> Use **Religar pontas** para as que estão coincidentes com outra ponta.")
total_problemas += len(pontas)

out.print_md(u"## 2. Bocais de equipamento sem ligação ({}) — conferir se é proposital".format(len(bocais)))
if bocais:
    out.print_table(bocais, columns=[u"ID", u"Equipamento", u"Ø mm", u"Cota m"])

# ---------------------------------------------------------------- 3. diametro incompativel
mism, seen = [], set()
for e in els:
    for c in T.pipe_connectors(e):
        for r in T.connected_refs(c):
            key = tuple(sorted([e.Id.IntegerValue, r.Owner.Id.IntegerValue]))
            if key in seen:
                continue
            try:
                if abs(c.Radius - r.Radius) > 1e-6:
                    seen.add(key)
                    mism.append([lk(e), T.describe(e), u"{:.0f}".format(T.to_mm(2 * c.Radius)),
                                 lk(r.Owner), T.describe(r.Owner), u"{:.0f}".format(T.to_mm(2 * r.Radius))])
            except Exception:
                pass
out.print_md(u"## 3. Ligações com Ø diferente ({})".format(len(mism)))
if mism:
    out.print_table(mism, columns=[u"ID", u"Elemento", u"Ø", u"ID", u"Ligado a", u"Ø"])
    out.print_md(u"> Joelhos e tês não acompanham a troca de Ø do tubo: ajustar \"Raio Nominal\" / \"Raio Nominal 1/2\".")
total_problemas += len(mism)

# ---------------------------------------------------------------- 4. fora de eixo
# angulo de referencia em planta = o mais comum (centrais giradas: reto e relativo a central)
plan_angles = []
for p in pipes:
    d = T.pipe_dir(p)
    if abs(d.Z) < 0.9999999 and (abs(d.X) + abs(d.Y)) > 1e-9:
        plan_angles.append(math.degrees(math.atan2(d.Y, d.X)) % 45.0)
base = 0.0
if plan_angles:
    base = Counter(round(a, 2) for a in plan_angles).most_common(1)[0][0]

fora = []
for p in pipes:
    d = T.pipe_dir(p)
    dz = abs(d.Z)
    motivo = []
    if not (dz < 1e-6 or dz > 0.9999999 or abs(dz - math.sqrt(0.5)) < 1e-5):
        motivo.append(u"inclinação {:.3f}°".format(math.degrees(math.asin(min(dz, 1.0)))))
    if dz < 0.9999999:
        a = (math.degrees(math.atan2(d.Y, d.X)) - base) % 45.0
        dev = min(a, 45.0 - a)
        if dev > 0.01:
            motivo.append(u"planta {:.2f}° fora de 0/45/90".format(dev))
    if motivo:
        fora.append([lk(p), u"Ø{}".format(T.nominal_mm(p)), u"; ".join(motivo)])
out.print_md(u"## 4. Tubos fora de eixo ({}) — referência em planta {:.2f}°".format(len(fora), base))
if fora:
    out.print_table(fora, columns=[u"ID", u"Ø", u"Problema"])
total_problemas += len(fora)

# ---------------------------------------------------------------- 5. lombadas e sifoes


def far_end_z_through_elbow(c_end, z0):
    """Da ponta de um tubo horizontal, passa pelo joelho e devolve a cota da ponta
    distante do tubo seguinte, se ele for vertical ou a 45 graus."""
    for r in T.connected_refs(c_end):
        f = r.Owner
        if not T.is_elbow(f):
            continue
        for c2 in T.pipe_connectors(f):
            if c2.Id == r.Id:
                continue
            for r2 in T.connected_refs(c2):
                v = r2.Owner
                if not T.is_pipe(v):
                    continue
                if abs(T.pipe_dir(v).Z) < 0.5:
                    continue
                a, b = T.pipe_line(v)
                far = a if a.DistanceTo(c2.Origin) > b.DistanceTo(c2.Origin) else b
                return far.Z - z0, v
    return None, None


lomb = []
tol = 5 * T.MM
for p in pipes:
    if abs(T.pipe_dir(p).Z) > 1e-6:
        continue
    z0 = T.pipe_line(p)[0].Z
    res = []
    for c in T.pipe_connectors(p):
        dz, v = far_end_z_through_elbow(c, z0)
        if dz is not None:
            res.append((dz, v))
    if len(res) == 2:
        if res[0][0] < -tol and res[1][0] < -tol:
            lomb.append([lk(p), u"Ø{}".format(T.nominal_mm(p)), u"LOMBADA (ponto alto, bolsa de ar)",
                         u"{:.3f}".format(z0 * 0.3048), lk(res[0][1]), lk(res[1][1])])
        elif res[0][0] > tol and res[1][0] > tol:
            lomb.append([lk(p), u"Ø{}".format(T.nominal_mm(p)), u"SIFÃO (ponto baixo)",
                         u"{:.3f}".format(z0 * 0.3048), lk(res[0][1]), lk(res[1][1])])
out.print_md(u"## 5. Trechos que sobem e voltam a descer (ou o inverso) ({})".format(len(lomb)))
if lomb:
    out.print_table(lomb, columns=[u"Tubo", u"Ø", u"Tipo", u"Cota m", u"Vertical 1", u"Vertical 2"])
    out.print_md(u"> Mudança de cota = 2 joelhos, vertical direto até a cota final. "
                 u"Recalque bomba → piso → subida não conta; desvio de viga real pode ser justificado.")
total_problemas += len(lomb)

# ---------------------------------------------------------------- 6. interferencias tubo x tubo
neighbors = {}
for p in pipes:
    s = set()
    for c in T.pipe_connectors(p):
        for r in T.connected_refs(c):
            o = r.Owner
            s.add(o.Id.IntegerValue)
            if not T.is_pipe(o):
                for c2 in T.pipe_connectors(o):
                    for r2 in T.connected_refs(c2):
                        s.add(r2.Owner.Id.IntegerValue)
    neighbors[p.Id.IntegerValue] = s

data = []
for p in pipes:
    a, b = T.pipe_line(p)
    od = T.outer_diameter(p)
    lo = (min(a.X, b.X) - od, min(a.Y, b.Y) - od, min(a.Z, b.Z) - od)
    hi = (max(a.X, b.X) + od, max(a.Y, b.Y) + od, max(a.Z, b.Z) + od)
    data.append((p, T.xyz_t(a), T.xyz_t(b), od, lo, hi))

clash = []
for i in range(len(data)):
    p1, a1, b1, od1, lo1, hi1 = data[i]
    nb = neighbors.get(p1.Id.IntegerValue, set())
    for j in range(i + 1, len(data)):
        p2, a2, b2, od2, lo2, hi2 = data[j]
        if lo1[0] > hi2[0] or lo2[0] > hi1[0] or lo1[1] > hi2[1] or lo2[1] > hi1[1] or lo1[2] > hi2[2] or lo2[2] > hi1[2]:
            continue
        if p2.Id.IntegerValue in nb:
            continue
        dist = T.seg_seg_distance(a1, b1, a2, b2)
        folga = dist - (od1 + od2) / 2.0
        if folga < -1 * T.MM:
            clash.append([lk(p1), u"Ø{}".format(T.nominal_mm(p1)), lk(p2), u"Ø{}".format(T.nominal_mm(p2)),
                          u"{:.0f}".format(T.to_mm(-folga))])
out.print_md(u"## 6. Interferência tubo × tubo ({})".format(len(clash)))
if clash:
    out.print_table(clash, columns=[u"Tubo 1", u"Ø", u"Tubo 2", u"Ø", u"Sobreposição mm"])
total_problemas += len(clash)

# ---------------------------------------------------------------- 7. produto inexistente
# As familias Topfusion usam size_lookup(..., "PRODUTO INEXISTENTE", ...) em
# "TOPFUSION: Descrição": quando o diametro nao existe no catalogo, a descricao
# vira esse texto. O parametro nao e compartilhado, entao nenhum filtro de vista
# enxerga; aqui lemos o texto direto da peca (qualquer parametro de texto).
def _texto_inexistente(el):
    try:
        prm = el.LookupParameter(u"TOPFUSION: Descrição")
        v = prm.AsString() if prm else None
        if v and u"INEXISTENTE" in v.upper():
            return prm.Definition.Name
    except Exception:
        pass
    params = list(el.Parameters)
    try:
        params += list(el.Symbol.Parameters)
    except Exception:
        pass
    for prm in params:
        try:
            if prm.StorageType != DB.StorageType.String:
                continue
            v = prm.AsString()
        except Exception:
            continue
        if v and u"INEXISTENTE" in v.upper():
            return prm.Definition.Name
    return None

inex = []
for e in els:
    if not isinstance(e, DB.FamilyInstance):
        continue
    if not (T.cat_is(e, DB.BuiltInCategory.OST_PipeFitting) or T.cat_is(e, DB.BuiltInCategory.OST_PipeAccessory)):
        continue
    pname = _texto_inexistente(e)
    if not pname:
        continue
    dias = sorted(set(u"{:.0f}".format(T.to_mm(2 * c.Radius)) for c in T.pipe_connectors(e)
                      if c.Shape == DB.ConnectorProfileType.Round), key=lambda s: float(s))
    try:
        tipo = e.Symbol.Family.Name
    except Exception:
        tipo = T.describe(e)
    try:
        cota = u"{:.3f}".format(e.Location.Point.Z * 0.3048)
    except Exception:
        cota = u"-"
    inex.append([lk(e), tipo, u" × ".join(dias) or u"-", pname, cota])

out.print_md(u"## 7. Peças com \"PRODUTO INEXISTENTE\" ({})".format(len(inex)))
if inex:
    out.print_table(inex, columns=[u"ID", u"Família", u"Ø mm (conectores)", u"Parâmetro", u"Cota m"])
    out.print_md(u"> Diâmetro fora do catálogo do fabricante: trocar a peça ou a combinação de Ø (ex.: duas buchas).")
total_problemas += len(inex)

# ---------------------------------------------------------------- resumo
out.print_md(u"---")
if total_problemas == 0:
    out.print_md(u"**Nenhum problema encontrado** em {} tubos.".format(len(pipes)))
else:
    out.print_md(u"**{} itens para conferir** em {} tubos (bocais livres não entram na conta).".format(total_problemas, len(pipes)))
