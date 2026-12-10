# -*- coding: utf-8 -*-
"""Checar Prancha (SO LEITURA): confere as pranchas escolhidas e gera um relatorio, sem alterar o modelo.
Verifica: projetista do carimbo diferente de DANIEL, textos genericos do template (XXXX, NOME DO
EMPREENDIMENTO, DD/MM/AAAA, KARINA) em carimbo e textos da folha, folha sem vistas, vistas fora do
carimbo, vista sem escala definida no titulo (aviso), ordem de ESPECIFICACOES RESERVATORIOS (deve ser a
ultima) e etiquetas/cotas ausentes nao sao checadas aqui (usar find_untagged_elements do MCP)."""
from pyrevit import revit, DB, forms, script

doc = revit.doc
out = script.get_output()

PROIBIDOS = [u"KARINA", u"XXXX", u"NOME DO EMPREENDIMENTO", u"DD/MM/AAAA", u"ENDEREÇO"]


def norm(s):
    return (s or u"").upper()


def achados_texto(texto):
    t = norm(texto)
    return [p for p in PROIBIDOS if p in t]


def params_texto(elem):
    """Gera (nome, valor) dos parametros de texto de um elemento."""
    for p in elem.Parameters:
        try:
            if p.StorageType == DB.StorageType.String:
                v = p.AsString()
                if v:
                    yield p.Definition.Name, v
        except Exception:
            pass


# Escolha das pranchas (ou a prancha ativa)
sheets = forms.select_sheets(title=u"Checar prancha (somente leitura)", button_name=u"Checar")
if not sheets:
    script.exit()

problemas = []  # (prancha, gravidade, mensagem)

for sh in sheets:
    nome = u"{} - {}".format(sh.SheetNumber, sh.Name)

    # 1) Carimbo: projetista e textos de template
    tbs = DB.FilteredElementCollector(doc, sh.Id).OfCategory(DB.BuiltInCategory.OST_TitleBlocks) \
        .WhereElementIsNotElementType().ToElements()
    tb_box = None
    if not tbs:
        problemas.append((nome, u"ERRO", u"Prancha sem carimbo."))
    for tb in tbs:
        fontes = [tb, doc.GetElement(tb.GetTypeId())]
        for f in fontes:
            if f is None:
                continue
            for pn, pv in params_texto(f):
                if pn.upper().startswith(u"PROJETISTAREV") and pv.strip() and norm(pv).strip() != u"DANIEL":
                    problemas.append((nome, u"ERRO", u"Carimbo: {} = '{}' (deve ser DANIEL).".format(pn, pv)))
                else:
                    for a in achados_texto(pv):
                        if a == u"KARINA" or not pn.upper().startswith(u"PROJETISTAREV"):
                            problemas.append((nome, u"AVISO", u"Carimbo: {} contem '{}'.".format(pn, a)))
        tb_box = tb.get_BoundingBox(sh)

    # 2) Textos soltos na folha
    for tn in DB.FilteredElementCollector(doc, sh.Id).OfClass(DB.TextNote).ToElements():
        for a in achados_texto(tn.Text):
            problemas.append((nome, u"AVISO", u"Texto na folha contem '{}': {}".format(a, tn.Text[:40].replace(u"\n", u" "))))

    # 3) Vistas
    vps = [doc.GetElement(i) for i in sh.GetAllViewports()]
    if not vps:
        problemas.append((nome, u"AVISO", u"Prancha sem nenhuma vista/legenda."))
    for vp in vps:
        v = doc.GetElement(vp.ViewId)
        try:
            ol = vp.GetBoxOutline()
            if tb_box is not None:
                exc = max(tb_box.Min.X - ol.MinimumPoint.X, ol.MaximumPoint.X - tb_box.Max.X,
                          tb_box.Min.Y - ol.MinimumPoint.Y, ol.MaximumPoint.Y - tb_box.Max.Y) * 304.8
                if exc > 1.0:
                    problemas.append((nome, u"ERRO", u"Vista '{}' passa {:.0f} mm da borda do carimbo.".format(v.Name, exc)))
        except Exception:
            pass
        try:
            if v.ViewType not in (DB.ViewType.Legend, DB.ViewType.Schedule) and v.Scale <= 0:
                problemas.append((nome, u"AVISO", u"Vista '{}' sem escala valida.".format(v.Name)))
        except Exception:
            pass

# 4) ESPECIFICACOES RESERVATORIOS deve ser a ultima entre as escolhidas
ordenadas = sorted(sheets, key=lambda s: s.SheetNumber)
if len(ordenadas) > 1:
    for i, s in enumerate(ordenadas[:-1]):
        n = norm(s.Name)
        if u"ESPECIFICA" in n and u"RESERVAT" in n:
            problemas.append((u"{} - {}".format(s.SheetNumber, s.Name), u"AVISO",
                              u"Especificacao dos reservatorios deveria ser a ULTIMA prancha (depois de Registros)."))

# Relatorio
out.print_md(u"## Checar prancha: {} prancha(s) verificada(s)".format(len(sheets)))
if not problemas:
    out.print_md(u"**Nenhum problema encontrado.** Ainda conferir visualmente (300 dpi, recortes).")
else:
    out.print_table(table_data=[[p, g, m] for p, g, m in problemas],
                    title=u"{} ocorrencia(s)".format(len(problemas)),
                    columns=[u"Prancha", u"Gravidade", u"Mensagem"])
out.print_md(u"_Somente leitura. Nao confere etiquetas/Ø, posicao de chamadas nem fidelidade a PDF de referencia._")
