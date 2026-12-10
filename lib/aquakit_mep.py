# -*- coding: utf-8 -*-
"""Funcoes comuns da extensao AquaKit (tubulacao de centrais de aquecimento)."""
import math
from pyrevit import revit, DB
from System.Collections.Generic import List

MM = 1.0 / 304.8  # 1 mm em pes (unidade interna do Revit)

PIPE_CATS = [
    DB.BuiltInCategory.OST_PipeCurves,
    DB.BuiltInCategory.OST_PipeFitting,
    DB.BuiltInCategory.OST_PipeAccessory,
    DB.BuiltInCategory.OST_MechanicalEquipment,
    DB.BuiltInCategory.OST_PlumbingFixtures,
]


def to_mm(ft):
    return ft * 304.8


def collect_view_elements(doc, view):
    filt = DB.ElementMulticategoryFilter(List[DB.BuiltInCategory](PIPE_CATS))
    return list(DB.FilteredElementCollector(doc, view.Id)
                .WherePasses(filt)
                .WhereElementIsNotElementType()
                .ToElements())


def scope_elements(doc, uidoc):
    """Selecao atual; sem selecao, tudo de tubulacao visivel na vista ativa."""
    ids = list(uidoc.Selection.GetElementIds())
    if ids:
        return [doc.GetElement(i) for i in ids], u"seleção ({} elementos)".format(len(ids))
    els = collect_view_elements(doc, doc.ActiveView)
    return els, u"vista ativa '{}' ({} elementos)".format(doc.ActiveView.Name, len(els))


def connector_manager(el):
    if isinstance(el, DB.MEPCurve):
        return el.ConnectorManager
    if isinstance(el, DB.FamilyInstance):
        mep = el.MEPModel
        if mep is not None:
            return mep.ConnectorManager
    return None


def pipe_connectors(el):
    """Conectores fisicos (End) de tubulacao do elemento."""
    cm = connector_manager(el)
    out = []
    if cm is None:
        return out
    for c in cm.Connectors:
        try:
            if c.ConnectorType == DB.ConnectorType.End and c.Domain == DB.Domain.DomainPiping:
                out.append(c)
        except Exception:
            pass
    return out


def connected_refs(c):
    """Conectores fisicos ligados a c (ignora o sistema logico)."""
    out = []
    if not c.IsConnected:
        return out
    for r in c.AllRefs:
        try:
            if r.ConnectorType != DB.ConnectorType.End:
                continue
            if isinstance(r.Owner, DB.MEPSystem):
                continue
            if r.Owner.Id == c.Owner.Id:
                continue
            out.append(r)
        except Exception:
            pass
    return out


def cat_is(el, bic):
    try:
        return el.Category is not None and el.Category.Id.IntegerValue == int(bic)
    except Exception:
        return False


def is_pipe(el):
    return isinstance(el, DB.Plumbing.Pipe)


def is_equipment(el):
    return cat_is(el, DB.BuiltInCategory.OST_MechanicalEquipment) or \
        cat_is(el, DB.BuiltInCategory.OST_PlumbingFixtures)


def is_elbow(el):
    if not cat_is(el, DB.BuiltInCategory.OST_PipeFitting):
        return False
    try:
        if el.MEPModel.PartType == DB.PartType.Elbow:
            return True
    except Exception:
        pass
    return len(pipe_connectors(el)) == 2


def names(el):
    """Familia + tipo, em minusculas, para filtros por nome."""
    txt = u""
    try:
        txt += el.Symbol.Family.Name + u" "
    except Exception:
        pass
    try:
        txt += el.Name
    except Exception:
        pass
    return txt.lower()


def is_bronze_union(el):
    n = names(el)
    return u"bronze" in n and (u"uni" in n)


def describe(el):
    try:
        cat = el.Category.Name
    except Exception:
        cat = u"?"
    try:
        fam = el.Symbol.Family.Name
    except Exception:
        fam = u""
    return u"{} {}".format(cat, (u"- " + fam) if fam else u"").strip()


def pipe_line(p):
    crv = p.Location.Curve
    return crv.GetEndPoint(0), crv.GetEndPoint(1)


def pipe_dir(p):
    a, b = pipe_line(p)
    return (b - a).Normalize()


def outer_diameter(p):
    for bip in (DB.BuiltInParameter.RBS_PIPE_OUTER_DIAMETER,
                DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM):
        prm = p.get_Parameter(bip)
        if prm is not None and prm.AsDouble() > 0:
            return prm.AsDouble()
    return 0.0


def nominal_mm(p):
    prm = p.get_Parameter(DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
    return int(round(to_mm(prm.AsDouble()))) if prm else 0


def seg_seg_distance(p1, q1, p2, q2):
    """Menor distancia entre dois segmentos 3D (tuplas de floats)."""
    def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
    def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
    d1 = sub(q1, p1); d2 = sub(q2, p2); r = sub(p1, p2)
    a = dot(d1, d1); e = dot(d2, d2); f = dot(d2, r)
    eps = 1e-12
    if a <= eps and e <= eps:
        s = t = 0.0
    elif a <= eps:
        s = 0.0; t = min(max(f / e, 0.0), 1.0)
    else:
        c = dot(d1, r)
        if e <= eps:
            t = 0.0; s = min(max(-c / a, 0.0), 1.0)
        else:
            b = dot(d1, d2); den = a * e - b * b
            s = min(max((b * f - c * e) / den, 0.0), 1.0) if den > eps else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t = 0.0; s = min(max(-c / a, 0.0), 1.0)
            elif t > 1.0:
                t = 1.0; s = min(max((b - c) / a, 0.0), 1.0)
    c1 = (p1[0] + d1[0] * s, p1[1] + d1[1] * s, p1[2] + d1[2] * s)
    c2 = (p2[0] + d2[0] * t, p2[1] + d2[1] * t, p2[2] + d2[2] * t)
    dd = sub(c1, c2)
    return math.sqrt(dot(dd, dd))


def xyz_t(p):
    return (p.X, p.Y, p.Z)


def set_selection(uidoc, elements):
    uidoc.Selection.SetElementIds(List[DB.ElementId]([e.Id for e in elements]))


def ename(el):
    """Nome do elemento/tipo, compativel com IronPython e CPython."""
    try:
        return el.Name
    except Exception:
        pass
    try:
        return DB.Element.Name.__get__(el)
    except Exception:
        return u"?"
