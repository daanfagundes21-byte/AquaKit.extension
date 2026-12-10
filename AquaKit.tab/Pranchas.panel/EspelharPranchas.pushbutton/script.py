# -*- coding: utf-8 -*-
"""Espelhar pranchas: escolhe pranchas de ORIGEM e cria a copia de cada uma (ex.: Torre A -> Torre B,
GRAV -> PRESS, 100X -> 200X). Para cada prancha: nova folha com o mesmo carimbo, numero deslocado, nome com
troca de texto, copia dos parametros de texto da folha (ArquivoX etc., com a troca), copia das anotacoes
soltas (textos, linhas), e para cada viewport: duplica a vista com detalhamento (mesmos recorte, escala,
modelo, filtros), troca o texto no nome e poe o viewport na mesma posicao, tipo e LabelOffset. Legendas e
tabelas sao colocadas de novo, sem duplicar. Altera o modelo (um Ctrl+Z desfaz tudo)."""
from pyrevit import revit, DB, forms, script
from aquakit_docs import nome_unico

doc = revit.doc

origens = forms.select_sheets(title=u"Pranchas de ORIGEM a espelhar", button_name=u"Espelhar")
if not origens:
    script.exit()

troca = forms.ask_for_string(default=u"GRAV.|PRESS.;GRAVIDADE|PRESSURIZADO",
                             prompt=u"Trocar no nome (de|para; separe varios com ;). Ex.: TA|TB",
                             title=u"Espelhar pranchas")
if not troca or u"|" not in troca:
    forms.alert(u"Use o formato de|para.", exitscript=True)
pares = [tuple(x.strip() for x in p.split(u"|", 1)) for p in troca.split(u";") if u"|" in p]
de = u"; ".join(p[0] for p in pares)
para = u"; ".join(p[1] for p in pares)
desl = forms.ask_for_string(default=u"5", prompt=u"Somar quanto ao numero da prancha? (ex.: 5 -> 03 vira 08; 100 -> 1001 vira 1101)",
                            title=u"Espelhar pranchas")
if desl is None:
    script.exit()
try:
    desl = int(desl)
except ValueError:
    forms.alert(u"Deslocamento invalido.", exitscript=True)


def troca_txt(s):
    s = s or u""
    for a, b in pares:
        if a:
            s = s.replace(a, b)
    return s


def novo_numero(num):
    """Soma desl ao numero mantendo zeros a esquerda; se nao for numerico, acrescenta o sufixo '-E'."""
    try:
        n = int(num)
        return str(n + desl).zfill(len(num))
    except ValueError:
        return num + u"-E"


numeros_existentes = set(s.SheetNumber for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet))
resumo = []
avisos = []

with revit.TransactionGroup(u"Espelhar pranchas"):
    with revit.Transaction(u"Espelhar pranchas"):
        for sh in sorted(origens, key=lambda s: s.SheetNumber):
            numero = novo_numero(sh.SheetNumber)
            if numero in numeros_existentes:
                avisos.append(u"{}: numero {} ja existe, prancha ignorada.".format(sh.SheetNumber, numero))
                continue
            tb_orig = DB.FilteredElementCollector(doc, sh.Id).OfCategory(DB.BuiltInCategory.OST_TitleBlocks) \
                .WhereElementIsNotElementType().FirstElement()
            tb_tipo = tb_orig.GetTypeId() if tb_orig is not None else DB.ElementId.InvalidElementId
            nova = DB.ViewSheet.Create(doc, tb_tipo)
            nova.SheetNumber = numero
            nova.Name = troca_txt(sh.Name)
            numeros_existentes.add(numero)

            # parametros de texto da folha (ArquivoX etc.), com a troca
            for p in sh.Parameters:
                try:
                    if p.IsReadOnly or p.StorageType != DB.StorageType.String:
                        continue
                    if p.Definition.Name in (u"Sheet Number", u"Número da folha", u"Sheet Name", u"Nome da folha"):
                        continue
                    np = nova.get_Parameter(p.Definition)
                    if np is not None and not np.IsReadOnly and p.AsString():
                        np.Set(troca_txt(p.AsString()))
                except Exception:
                    pass

            # anotacoes soltas na folha (textos, linhas, simbolos), exceto carimbo e viewports
            ids = []
            for e in DB.FilteredElementCollector(doc, sh.Id).WhereElementIsNotElementType():
                if isinstance(e, (DB.Viewport, DB.ScheduleSheetInstance)):
                    continue
                if e.Category is not None and e.Category.Id.IntegerValue == int(DB.BuiltInCategory.OST_TitleBlocks):
                    continue
                if e.Category is None or e.OwnerViewId != sh.Id:
                    continue
                ids.append(e.Id)
            if ids:
                try:
                    from System.Collections.Generic import List
                    DB.ElementTransformUtils.CopyElements(sh, List[DB.ElementId](ids), nova, DB.Transform.Identity,
                                                          DB.CopyPasteOptions())
                except Exception as ex:
                    avisos.append(u"{}: anotacoes nao copiadas ({}).".format(sh.SheetNumber, ex))

            n_vps = 0
            for vid in sh.GetAllViewports():
                vp = doc.GetElement(vid)
                v = doc.GetElement(vp.ViewId)
                try:
                    if v.ViewType == DB.ViewType.Legend:
                        nv_id = v.Id
                    else:
                        nv_id = v.Duplicate(DB.ViewDuplicateOption.WithDetailing)
                        nv = doc.GetElement(nv_id)
                        nv.Name = nome_unico(doc, troca_txt(v.Name))
                    novo_vp = DB.Viewport.Create(doc, nova.Id, nv_id, vp.GetBoxCenter())
                    try:
                        novo_vp.ChangeTypeId(vp.GetTypeId())
                    except Exception:
                        pass
                    try:
                        novo_vp.LabelOffset = vp.LabelOffset
                    except Exception:
                        pass
                    n_vps += 1
                except Exception as ex:
                    avisos.append(u"{} / {}: viewport nao criado ({}).".format(sh.SheetNumber, v.Name, ex))
            for e in DB.FilteredElementCollector(doc, sh.Id).OfClass(DB.ScheduleSheetInstance):
                try:
                    DB.ScheduleSheetInstance.Create(doc, nova.Id, e.ScheduleId, e.Point)
                except Exception as ex:
                    avisos.append(u"{} / tabela: nao criada ({}).".format(sh.SheetNumber, ex))
            resumo.append([sh.SheetNumber + u" " + sh.Name, numero + u" " + nova.Name, n_vps, len(ids)])

out = script.get_output()
out.print_md(u"## Espelhar pranchas ({} -> {}): {} criada(s)".format(de, para, len(resumo)))
if resumo:
    out.print_table(table_data=resumo, columns=[u"Origem", u"Nova", u"Viewports", u"Anotacoes copiadas"])
for a in avisos:
    out.print_md(u"- " + a)
out.print_md(u"_Depois: rodar **Escala que cabe** se a geometria mudou, conferir recortes/chamadas e rodar **Checar Prancha**. "
             u"Ctrl+Z desfaz._")
