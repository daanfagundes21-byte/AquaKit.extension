# -*- coding: utf-8 -*-
"""Funcoes comuns dos botoes de documentacao (escala que cabe, espelhar pranchas, cortes)."""
import re
from pyrevit import DB

MM = 304.8
ESCALAS = [1, 2, 5, 10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500]


def normaliza(nome):
    """Nome da vista sem marcas de sistema/torre, para parear vistas equivalentes (GRAV x PRESS, TA x TB)."""
    n = (nome or u"").upper()
    for t in (u"PRESSURIZADO", u"GRAVIDADE", u"GRAV.", u"PRESS.", u"GRAV", u"PRESS"):
        n = n.replace(t, u"")
    n = re.sub(u"TORRE\\s*[A-Z0-9]+", u"", n)
    n = re.sub(u"\\s+", u" ", n).strip(u" -")
    return n


def vps_da_folha(doc, sheet):
    """Viewports da folha (lista de Viewport), sem legendas/tabelas de ScheduleSheetInstance."""
    return [doc.GetElement(i) for i in sheet.GetAllViewports()]


def escala_editavel(view):
    p = view.get_Parameter(DB.BuiltInParameter.VIEW_SCALE)
    return p is not None and not p.IsReadOnly


def acha_escala_que_cabe(doc, vp, larg_max, alt_max):
    """Menor denominador padrao (maior desenho) em que o viewport cabe em larg_max x alt_max (pes de papel).
    Muda a escala da vista (dentro de uma transacao aberta). Devolve (escala, coube)."""
    v = doc.GetElement(vp.ViewId)
    # estimativa: o tamanho no papel e inversamente proporcional a escala
    w0, h0 = tam_outline(vp)
    s0 = max(1, int(v.Scale * max(w0 / larg_max, h0 / alt_max)) - 2)
    for s in range(s0, min(s0 + 40, 2000)):
        v.Scale = s
        doc.Regenerate()
        w, h = tam_outline(vp)
        if w <= larg_max + 1e-6 and h <= alt_max + 1e-6:
            return s, True
    return v.Scale, False


def tam_outline(vp):
    ol = vp.GetBoxOutline()
    return ol.MaximumPoint.X - ol.MinimumPoint.X, ol.MaximumPoint.Y - ol.MinimumPoint.Y


def nome_unico(doc, base, classe=DB.View):
    """Garante nome de vista nao usado."""
    usados = set(v.Name for v in DB.FilteredElementCollector(doc).OfClass(classe))
    n = base
    i = 2
    while n in usados:
        n = u"{} ({})".format(base, i)
        i += 1
    return n
