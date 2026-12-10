# -*- coding: utf-8 -*-
"""Lista de materiais padrao (so leitura do modelo).
Equipamentos, conexoes/acessorios (unidades) e tubulacao (metros +10%, arredondado para cima),
descricao so com o material, sem marca. Salva .xlsx, .docx (modelo da lista) e .pdf."""
import clr
import io
import math
import os
import re
from collections import defaultdict

clr.AddReference("System.IO.Compression")
clr.AddReference("System.IO.Compression.FileSystem")
import System
from System.IO import File, StreamReader, StreamWriter
from System.IO.Compression import ZipFile, ZipArchiveMode
from System.Text import UTF8Encoding
from System.Collections.Generic import List

from pyrevit import revit, DB, script, forms
import regras_lista as R

doc = revit.doc
uidoc = revit.uidoc
out = script.get_output()
TITULO = u"Lista de materiais"
ACRESCIMO = 1.10

CATS = [DB.BuiltInCategory.OST_PipeCurves, DB.BuiltInCategory.OST_PipeFitting,
        DB.BuiltInCategory.OST_PipeAccessory, DB.BuiltInCategory.OST_MechanicalEquipment,
        DB.BuiltInCategory.OST_PlumbingFixtures]
CAT_IDS = set(int(c) for c in CATS)


def cat_int(e):
    try:
        c = e.Category.Id
        return c.Value if hasattr(c, "Value") else c.IntegerValue
    except Exception:
        return None


# ---------------------------------------------------------------- escopo
sel = list(uidoc.Selection.GetElementIds())
opcoes = [u"Projeto inteiro", u"Vista ativa ({})".format(doc.ActiveView.Name)]
if sel:
    opcoes.append(u"Seleção ({} elementos)".format(len(sel)))
escolha = forms.CommandSwitchWindow.show(opcoes, message=u"Gerar a lista de materiais de:")
if not escolha:
    script.exit()

filtro = DB.ElementMulticategoryFilter(List[DB.BuiltInCategory](CATS))
if escolha.startswith(u"Projeto"):
    els = list(DB.FilteredElementCollector(doc).WherePasses(filtro).WhereElementIsNotElementType())
    escopo = u"projeto inteiro"
elif escolha.startswith(u"Vista"):
    els = list(DB.FilteredElementCollector(doc, doc.ActiveView.Id).WherePasses(filtro)
               .WhereElementIsNotElementType())
    escopo = u"vista '{}'".format(doc.ActiveView.Name)
else:
    els = [doc.GetElement(i) for i in sel]
    els = [e for e in els if e is not None and cat_int(e) in CAT_IDS]
    escopo = u"seleção"

# ---------------------------------------------------------------- classificacao
EQ = defaultdict(int)          # texto -> qtd
EQ_ORD = {}
CX = defaultdict(int)
TB = defaultdict(float)        # texto -> metros medidos
TB_ORD = {}
TB_DIAM = {}                   # texto -> diametro (mm)
conferir = defaultdict(list)   # texto -> ids
fora = defaultdict(int)        # motivo -> qtd

BIC_EQ = (int(DB.BuiltInCategory.OST_MechanicalEquipment), int(DB.BuiltInCategory.OST_PlumbingFixtures))
BIC_TB = int(DB.BuiltInCategory.OST_PipeCurves)

for e in els:
    tipo = doc.GetElement(e.GetTypeId())
    ci = cat_int(e)
    if ci == BIC_TB:
        prm = e.get_Parameter(DB.BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
        d = int(round(prm.AsDouble() * R.FT_MM)) if prm else 0
        r = R.classifica_tubo(e, tipo, d)
        if r is None:
            fora[u"Tubos 'Não listar'"] += 1
            continue
        txt, ordem = r
        TB[txt] += e.Location.Curve.Length * 0.3048
        TB_ORD[txt] = ordem
        TB_DIAM[txt] = d
        continue

    fam, nome_tipo = R.familia_tipo(e, tipo)
    vaso = re.search(u"expansion|vaso de expans", fam.lower(), re.U) is not None
    if ci in BIC_EQ or vaso:
        # pecas de chamine cadastradas como equipamento vao para conexoes
        if re.search(u"terminal.*chamin", (fam + u" " + nome_tipo).lower(), re.U):
            r = R.classifica_peca(e, tipo)
            if r:
                CX[r[0]] += 1
            continue
        aninhado = getattr(e, "SuperComponent", None) is not None
        desc = R.par(e, tipo, u"Descrição do Material", u"Descrição", u"Description")
        r = R.classifica_equipamento(fam, nome_tipo, desc)
        # template de agua quente (2026-11-18): a descricao da lista de equipamentos das pranchas manda
        aq = R.par(e, tipo, u"AQ_Descrição Lista")
        if aq:
            r = (r[0] if r else R.ORDEM_PADRAO_EQ, aq, False)
        if r is None:
            fora[u"Bases e suportes de apoio"] += 1
            continue
        ordem, txt, conf = r
        if aninhado and ordem != 60:   # aninhado so conta se for suporte de coletor
            fora[u"Peças aninhadas em equipamentos"] += 1
            continue
        EQ[txt] += 1
        EQ_ORD[txt] = ordem
        if conf:
            conferir[u"Equipamento: " + txt].append(e.Id)
        continue

    # conexoes e acessorios
    if isinstance(e, DB.FamilyInstance) and e.SuperComponent is not None:
        sup = e.SuperComponent
        if cat_int(sup) in (int(DB.BuiltInCategory.OST_PipeFitting), int(DB.BuiltInCategory.OST_PipeAccessory)):
            fora[u"Peças aninhadas em conexões"] += 1
            continue
    r = R.classifica_peca(e, tipo)
    if r is None:
        fora[u"Peças 'Não listar'"] += 1
        continue
    txt, conf = r
    CX[txt] += 1
    if conf:
        conferir[txt].append(e.Id)


def natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(u"(\\d+)", s, flags=re.U)]


linhas_eq = sorted(EQ.items(), key=lambda kv: (EQ_ORD[kv[0]], natural(kv[0])))
linhas_cx = sorted(CX.items(), key=lambda kv: natural(kv[0]))
linhas_tb = [(t, int(math.ceil(m * ACRESCIMO - 1e-6)), m)
             for t, m in sorted(TB.items(), key=lambda kv: (TB_ORD[kv[0]], natural(kv[0])))]

# isolamento termico (regra do Micael, 2026-10-27): coquilha = metros de tubo (ja com +10%) por diametro;
# fita manta asfaltica 10 cm = pi*(D+9+9) por volta, sobreposicao de 1/3 (avanco 66,7 mm), em metros
ESP_COQ = 9.0
FITA_LARG = 100.0
isol_m = defaultdict(int)      # diametro -> metros de coquilha
for t, q, m in linhas_tb:
    isol_m[TB_DIAM[t]] += q
linhas_is = []
fita_total = 0.0
for d in sorted(isol_m):
    linhas_is.append((u"COQUILHA SH/ARMAFLEX Ø{}MM - 9MM (METROS)".format(d), isol_m[d]))
    voltas_por_m = 1000.0 / (FITA_LARG * 2.0 / 3.0)
    fita_total += isol_m[d] * math.pi * (d + 2 * ESP_COQ) / 1000.0 * voltas_por_m
if linhas_is:
    linhas_is.append((u"FITA MANTA ASFÁLTICA MULTIUSO DRYKO - 10CM (METROS)", int(math.ceil(fita_total - 1e-6))))

# ---------------------------------------------------------------- janela
out.print_md(u"# Lista de materiais — {}".format(escopo))
out.print_md(u"## LISTA DE EQUIPAMENTOS")
out.print_table([[t, q] for t, q in linhas_eq], columns=[u"DESCRIÇÃO", u"QUANTIDADE"])
out.print_md(u"## LISTA DE MATERIAIS HIDRÁULICOS - CONEXÕES / ACESSÓRIOS")
out.print_table([[t, q] for t, q in linhas_cx], columns=[u"DESCRIÇÃO", u"QUANTIDADE"])
out.print_md(u"## LISTA DE MATERIAIS - TUBULAÇÃO")
out.print_table([[t, q, u"{:.2f}".format(m)] for t, q, m in linhas_tb],
                columns=[u"DESCRIÇÃO", u"METROS (+10%)", u"Medido no modelo (m)"])
out.print_md(u"_*Considerado 10% de forma linear nas unidades medidas em projetos_")
out.print_md(u"## LISTA DE MATERIAIS - ISOLAMENTO TÉRMICO")
out.print_table([[t, q] for t, q in linhas_is], columns=[u"DESCRIÇÃO", u"METROS"])
if fora:
    out.print_md(u"**Fora da lista:** " + u" · ".join(u"{} = {}".format(k, v) for k, v in sorted(fora.items())))
if conferir:
    out.print_md(u"## Conferir antes de enviar")
    for t, ids in sorted(conferir.items()):
        out.print_md(u"- {} ({}) {}".format(t, len(ids), out.linkify(ids[:50])))


# ---------------------------------------------------------------- arquivos
def esc(t):
    return (u"{}".format(t)).replace(u"&", u"&amp;").replace(u"<", u"&lt;").replace(u">", u"&gt;")


def preenche(xml, tag, linhas):
    i = xml.find(u"{{" + tag + u"_D}}")
    if i < 0:
        return xml
    a = xml.rfind(u"<w:tr ", 0, i)
    a2 = xml.rfind(u"<w:tr>", 0, i)
    a = max(a, a2)
    b = xml.find(u"</w:tr>", i) + len(u"</w:tr>")
    modelo = xml[a:b]
    novas = u"".join(modelo.replace(u"{{" + tag + u"_D}}", esc(d)).replace(u"{{" + tag + u"_Q}}", esc(q))
                     for d, q in linhas)
    return xml[:a] + novas + xml[b:]


def salva_docx(caminho):
    File.Copy(script.get_bundle_file(u"Modelo-Lista-Materiais.docx"), caminho, True)
    z = ZipFile.Open(caminho, ZipArchiveMode.Update)
    try:
        ent = z.GetEntry(u"word/document.xml")
        rd = StreamReader(ent.Open(), UTF8Encoding(False))
        xml = rd.ReadToEnd()
        rd.Close()
        xml = preenche(xml, u"EQ", linhas_eq)
        xml = preenche(xml, u"CX", linhas_cx)
        if linhas_is:
            # clona a tabela de tubulacao como tabela de isolamento termico
            i = xml.find(u"{{TB_D}}")
            a = xml.rfind(u"<w:tbl>", 0, i)
            b = xml.find(u"</w:tbl>", i) + len(u"</w:tbl>")
            # no modelo CX e TB dividem a mesma <w:tbl>: clonar so o cabecalho da tabela + linhas da
            # tubulacao (a partir da linha do titulo), senao a lista de conexoes sai duplicada (2026-12-10)
            ti = xml.find(u"LISTA DE MATERIAIS - TUBULAÇÃO", a, i)
            if ti >= 0:
                ra = max(xml.rfind(u"<w:tr ", a, ti), xml.rfind(u"<w:tr>", a, ti))
                h1 = xml.find(u"<w:tr", a)
                cab = xml[a:h1]
                corpo = xml[ra:b]
            else:
                cab, corpo = u"", xml[a:b]
            tab = ((cab + corpo).replace(u"{{TB_", u"{{IS_")
                   .replace(u"LISTA DE MATERIAIS - TUBULAÇÃO", u"LISTA DE MATERIAIS - ISOLAMENTO TÉRMICO"))
            vazio = u"<w:p><w:pPr><w:spacing w:after=\"0\"/></w:pPr></w:p>"
            xml = xml[:b] + vazio + tab + xml[b:]
            xml = preenche(xml, u"IS", linhas_is)
        xml = preenche(xml, u"TB", [(t, q) for t, q, m in linhas_tb])
        ent.Delete()
        novo = z.CreateEntry(u"word/document.xml")
        wr = StreamWriter(novo.Open(), UTF8Encoding(False))
        wr.Write(xml)
        wr.Close()
    finally:
        z.Dispose()


def salva_pdf(docx, pdf):
    word = None
    try:
        word = System.Activator.CreateInstance(System.Type.GetTypeFromProgID("Word.Application"))
        word.Visible = False
        d = word.Documents.Open(docx, False, True)
        d.ExportAsFixedFormat(pdf, 17)
        d.Close(False)
        return True
    except Exception as ex:
        out.print_md(u"_PDF não gerado (Word): {}_".format(ex))
        return False
    finally:
        if word is not None:
            try:
                word.Quit(False)
            except Exception:
                pass


def salva_xlsx(caminho):
    import xlsxwriter
    wb = xlsxwriter.Workbook(caminho)
    ws = wb.add_worksheet(u"Lista")
    cab = wb.add_format({"bold": True, "bg_color": "#D9D9D9", "border": 1, "font_name": "Arial", "font_size": 9})
    txt = wb.add_format({"border": 1, "font_name": "Arial", "font_size": 9})
    num = wb.add_format({"border": 1, "font_name": "Arial", "font_size": 9, "align": "center"})
    dec = wb.add_format({"border": 1, "font_name": "Arial", "font_size": 9, "num_format": "0.00"})
    for c, (t, w) in enumerate([(u"Categoria", 22), (u"Descrição", 70), (u"Quantidade", 12),
                                (u"Unidade", 10), (u"Medido no modelo (m)", 20)]):
        ws.write(0, c, t, cab)
        ws.set_column(c, c, w)
    r = 1
    for t, q in linhas_eq:
        ws.write_row(r, 0, [u"Equipamentos", t], txt); ws.write(r, 2, q, num); ws.write(r, 3, u"Peça", txt); r += 1
    for t, q in linhas_cx:
        ws.write_row(r, 0, [u"Conexões e Acessórios", t], txt); ws.write(r, 2, q, num); ws.write(r, 3, u"Peça", txt); r += 1
    for t, q, m in linhas_tb:
        ws.write_row(r, 0, [u"Tubulação", t], txt); ws.write(r, 2, q, num); ws.write(r, 3, u"Metros", txt)
        ws.write(r, 4, round(m, 2), dec); r += 1
    for t, q in linhas_is:
        ws.write_row(r, 0, [u"Isolamento Térmico", t], txt); ws.write(r, 2, q, num); ws.write(r, 3, u"Metros", txt); r += 1
    ws.freeze_panes(1, 0)
    wb.close()


if forms.alert(u"Salvar a lista em .xlsx, .docx e .pdf?", title=TITULO, yes=True, no=True):
    nome = re.sub(u'[\\\\/:*?"<>|]', u"", doc.Title) + u"-MATE-R00"
    caminho = forms.save_file(file_ext="docx", default_name=nome, title=TITULO)
    if caminho:
        base = os.path.splitext(caminho)[0]
        feitos = []
        try:
            salva_docx(base + u".docx")
            feitos.append(u".docx")
        except Exception as ex:
            out.print_md(u"_Erro no .docx: {}_".format(ex))
        try:
            salva_xlsx(base + u".xlsx")
            feitos.append(u".xlsx")
        except Exception as ex:
            out.print_md(u"_Erro no .xlsx: {}_".format(ex))
        if u".docx" in feitos and salva_pdf(base + u".docx", base + u".pdf"):
            feitos.append(u".pdf")
        out.print_md(u"**Salvo:** {} ({})".format(base, u", ".join(feitos)))
        forms.toast(u"Lista salva: " + u", ".join(feitos), title=TITULO)
