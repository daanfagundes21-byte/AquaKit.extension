# -*- coding: utf-8 -*-
"""Escala que cabe: na PRANCHA ATIVA, ajusta a escala de cada vista para o maior desenho (escala padrao)
que cabe no espaco da vista equivalente de uma prancha de REFERENCIA. Vistas pareadas pelo nome sem
GRAV/PRESS/TORRE. Opcao de copiar tambem o centro do viewport e o LabelOffset. Altera o modelo (um Ctrl+Z desfaz)."""
from pyrevit import revit, DB, forms, script
from aquakit_docs import normaliza, escala_editavel, acha_escala_que_cabe, tam_outline, MM

doc = revit.doc
alvo = revit.active_view
if not isinstance(alvo, DB.ViewSheet):
    forms.alert(u"Abra a PRANCHA que sera ajustada e rode de novo.", exitscript=True)

ref = forms.select_sheets(title=u"Prancha de REFERENCIA (de onde vem o espaco)", button_name=u"Usar como referencia",
                          multiple=False)
if not ref:
    script.exit()
if isinstance(ref, list):
    ref = ref[0]
if ref.Id == alvo.Id:
    forms.alert(u"A referencia deve ser outra prancha.", exitscript=True)

modo = forms.CommandSwitchWindow.show([u"Escala + centro + LabelOffset", u"So escala"],
                                      message=u"O que copiar da referencia?")
if not modo:
    script.exit()

# pareia viewports por nome normalizado, na ordem
def agrupa(sheet):
    d = {}
    for i in sheet.GetAllViewports():
        vp = doc.GetElement(i)
        v = doc.GetElement(vp.ViewId)
        if v.ViewType in (DB.ViewType.Legend, DB.ViewType.Schedule):
            continue
        d.setdefault(normaliza(v.Name), []).append(vp)
    return d

g_ref = agrupa(ref)
g_alvo = agrupa(alvo)
linhas = []
sem_par = []

with revit.TransactionGroup(u"Escala que cabe") as tg:
    with revit.Transaction(u"Escala que cabe"):
        for chave, lista in g_alvo.items():
            cands = g_ref.get(chave, [])
            for k, vp in enumerate(lista):
                v = doc.GetElement(vp.ViewId)
                if k >= len(cands):
                    sem_par.append(v.Name)
                    continue
                rp = cands[k]
                if not escala_editavel(v):
                    linhas.append([v.Name, u"1:{}".format(v.Scale), u"-", u"Escala controlada por modelo de vista"])
                    continue
                rw, rh = tam_outline(rp)
                antes = v.Scale
                esc, coube = acha_escala_que_cabe(doc, vp, rw, rh)
                if modo.startswith(u"Escala +"):
                    vp.SetBoxCenter(rp.GetBoxCenter())
                    try:
                        vp.LabelOffset = rp.LabelOffset
                    except Exception:
                        pass
                linhas.append([v.Name, u"1:{}".format(antes), u"1:{}".format(esc),
                               u"ok" if coube else u"NAO ACHEI escala que caiba (revisar a mao)"])

out = script.get_output()
out.print_md(u"## Escala que cabe: {} -> {}".format(ref.SheetNumber + u" " + ref.Name, alvo.SheetNumber + u" " + alvo.Name))
if linhas:
    out.print_table(table_data=linhas, columns=[u"Vista", u"Antes", u"Depois", u"Situacao"])
if sem_par:
    out.print_md(u"**Sem vista equivalente na referencia (nao alteradas):** " + u"; ".join(sem_par))
out.print_md(u"_Confira visualmente (mínimo de branco, recorte). Ctrl+Z desfaz tudo._")
