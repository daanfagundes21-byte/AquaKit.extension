# -*- coding: utf-8 -*-
"""Vaso de expansao: com os RESERVATORIOS PRESSURIZADOS selecionados, calcula 5% do volume (regra do cofre,
Regras-Reservatorios), propoe quantidade e tamanho Caleffi 568 (ate 50 L: 1 vaso; acima: 2 vasos iguais, como
2x1500 L -> 150 L -> 2x80 L) e compara com os vasos que ja estao no modelo. Se houver vasos, oferece trocar o
TIPO deles para o tamanho proposto. Nunca cria, apaga nem move vasos (posicao e ligacao sao decisao do Daniel).
Altera o modelo so se voce confirmar (Ctrl+Z desfaz)."""
import re
from pyrevit import revit, DB, forms, script

doc = revit.doc
TAMANHOS = [8, 12, 18, 25, 33, 50, 60, 80, 100, 200, 300, 400, 500]
PCT = 0.05


def volume_de(inst):
    for txt in (inst.Symbol.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString(), inst.Symbol.FamilyName):
        m = re.search(u"(\\d{3,5})\\s*L", txt or u"", re.I)
        if m:
            return int(m.group(1))
    return None


def proposta(necessario):
    n = 1 if necessario <= 50 else 2
    while n <= 12:
        for t in TAMANHOS:
            if t * n >= necessario - 1e-9:
                return n, t
        n += 1
    return None, None


sel = [e for e in revit.get_selection().elements if isinstance(e, DB.FamilyInstance) and volume_de(e)]
if not sel:
    forms.alert(u"Selecione os RESERVATORIOS PRESSURIZADOS (so eles) e rode de novo.", exitscript=True)

total = sum(volume_de(e) for e in sel)
nec = total * PCT
qtd, tam = proposta(nec)

# vasos que ja existem
vasos = []
for i in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_PipeAccessory).WhereElementIsNotElementType():
    if not isinstance(i, DB.FamilyInstance):
        continue
    fam = i.Symbol.FamilyName.lower()
    if u"expansion" in fam or u"vaso de expans" in fam:
        vasos.append(i)


def tam_do_tipo(sym):
    m = re.search(u"(\\d+)\\s*(Liters|Litros|L)\\b", sym.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString() or u"", re.I)
    return int(m.group(1)) if m else None


out = script.get_output()
out.print_md(u"## Vaso de expansao (5% do volume pressurizado)")
out.print_table(table_data=[[u"{}".format(e.Id.IntegerValue), e.Symbol.FamilyName, volume_de(e)] for e in sel],
                columns=[u"Id", u"Reservatorio", u"Litros"], title=u"Reservatorios selecionados")
out.print_md(u"- Volume total: **{} L**  ->  5% = **{:.1f} L**".format(total, nec))
if qtd:
    out.print_md(u"- Proposta: **{} x {} L** (Caleffi 568, total {} L)".format(qtd, tam, qtd * tam))
else:
    out.print_md(u"- Nenhum tamanho da tabela atende; definir a mao.")
if vasos:
    out.print_table(table_data=[[u"{}".format(v.Id.IntegerValue), v.Symbol.FamilyName,
                                 u"{} L".format(tam_do_tipo(v.Symbol))] for v in vasos],
                    columns=[u"Id", u"Familia", u"Tipo atual"], title=u"Vasos ja no modelo")
    if qtd and len(vasos) != qtd:
        out.print_md(u"- **Atencao:** o modelo tem {} vaso(s) e a proposta pede {}. Nao criei nem apaguei nada.".format(len(vasos), qtd))
else:
    out.print_md(u"- Nao ha vasos de expansao no modelo. Posicionar e ligar pelo padrao (tê na AF antes da divisao R1/R4).")

erros = [v for v in vasos if tam_do_tipo(v.Symbol) != tam]
if qtd and erros and forms.alert(u"Trocar o tipo de {} vaso(s) para {} L?".format(len(erros), tam), yes=True, no=True):
    feitos = []
    with revit.Transaction(u"Vaso de expansao"):
        for v in erros:
            alvo = None
            for sid in v.Symbol.Family.GetFamilySymbolIds():
                s = doc.GetElement(sid)
                if tam_do_tipo(s) == tam:
                    alvo = s
                    break
            if alvo is None:
                feitos.append([u"{}".format(v.Id.IntegerValue), u"SEM tipo de {} L na familia".format(tam)])
                continue
            if not alvo.IsActive:
                alvo.Activate()
            v.Symbol = alvo
            feitos.append([u"{}".format(v.Id.IntegerValue), u"trocado para {} L".format(tam)])
    out.print_table(table_data=feitos, columns=[u"Vaso", u"Resultado"])
out.print_md(u"_Conferir pre-carga e tag; legenda de equipamentos pode precisar do novo volume._")
