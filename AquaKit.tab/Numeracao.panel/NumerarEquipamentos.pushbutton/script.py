# -*- coding: utf-8 -*-
"""Numerar equipamentos: preenche a Marca (ITEM da lista/legenda de equipamentos)
de todos os equipamentos com AQ_Descricao Lista preenchida.

- Ordem fixa: reservatorios, coletores, aquecedores (inclui bomba de calor),
  bombas (motobombas, pressurizadores, recirculador), vasos de expansao, outros.
- Numeracao por sistema (campo AQ_Sistema):
    SISTEMA POR GRAVIDADE -> 101, 102...
    SISTEMA PRESSURIZADO  -> 201, 202...
    vazio (obra de um sistema so) -> 01, 02...
- Itens iguais (mesma descricao + complemento, no mesmo sistema) recebem o mesmo numero.
Altera o modelo (so a Marca). Rodar de novo sempre que entrar ou sair equipamento."""
from pyrevit import revit, DB, script, forms
import aquakit_equip as AQ

doc = revit.doc
out = script.get_output()
TITULO = u"Numerar equipamentos"

equip = AQ.coletar(doc)
if not equip:
    forms.alert(u"Nenhum equipamento com 'AQ_Descrição Lista' preenchida.\n"
                u"O projeto foi criado pelo TEMPLATE AQUECIMENTO TECSET?", title=TITULO, exitscript=True)

# Sistema escrito errado: para tudo e mostra quais sao
errados = [x for x in equip if AQ.base_sistema(x[u"sis"]) is None]
if errados:
    out.print_md(u"## Campo AQ_Sistema com texto não reconhecido")
    out.print_md(u"Use **SISTEMA POR GRAVIDADE** ou **SISTEMA PRESSURIZADO** (ou deixe vazio). Nada foi numerado.")
    for x in errados:
        out.print_md(u"- {} | \"{}\" | {}".format(out.linkify(x[u"el"].Id), x[u"sis"], x[u"desc"]))
    script.exit()

plano = AQ.plano_numeracao(equip)
mudou = 0
with revit.Transaction(TITULO):
    for marca, k, elementos in plano:
        for e in elementos:
            p = e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
            if p is None or p.IsReadOnly:
                continue
            if (p.AsString() or u"") != marca:
                p.Set(marca)
                mudou += 1

nomes_sis = {0: u"Sistema único", 100: u"Sistema por gravidade", 200: u"Sistema pressurizado"}
linhas = []
for marca, k, elementos in plano:
    linhas.append([nomes_sis[k[0]], marca, k[3] + (u" " + k[4] if k[4] else u""), str(len(elementos))])
out.print_table(linhas, columns=[u"Sistema", u"ITEM", u"Descrição", u"QTD"], title=TITULO)
forms.toast(u"{} itens, {} marcas alteradas".format(len(plano), mudou), title=TITULO)
