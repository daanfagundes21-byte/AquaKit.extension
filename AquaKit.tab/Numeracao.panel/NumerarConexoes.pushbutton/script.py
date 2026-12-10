# -*- coding: utf-8 -*-
"""Numerar conexoes e acessorios: clique nos Pipe Fittings e Pipe Accessories na ordem
desejada; cada um recebe a Marca C1, C2, C3... (prefixo e numero inicial configuraveis).
Esc termina. Altera o parametro Marca dos elementos clicados."""
from pyrevit import revit, DB, script, forms
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

doc = revit.doc
uidoc = revit.uidoc
TITULO = u"Numerar conexões"

# Categorias que podem ser clicadas
CATEGORIAS = (
    int(DB.BuiltInCategory.OST_PipeFitting),
    int(DB.BuiltInCategory.OST_PipeAccessory),
)


class SoConexoesEAcessorios(ISelectionFilter):
    def AllowElement(self, e):
        return e.Category is not None and e.Category.Id.IntegerValue in CATEGORIAS

    def AllowReference(self, ref, pt):
        return False


pref = forms.ask_for_string(default=u"C", prompt=u"Prefixo da marca:", title=TITULO)
if pref is None:
    script.exit()
ini = forms.ask_for_string(default=u"1", prompt=u"Começar em:", title=TITULO)
if not ini:
    script.exit()
try:
    n = int(ini)
except ValueError:
    forms.alert(u"O número inicial precisa ser um número inteiro.", title=TITULO)
    script.exit()

inicio = n
feitos = 0
# Mantem os zeros digitados no inicio: "01" gera 01, 02... 10; "001" gera 001, 002...
digitos = len(ini.strip())


def formatar(numero):
    return u"{}{}".format(pref, str(numero).zfill(digitos))


with revit.Transaction(TITULO):
    while True:
        try:
            ref = uidoc.Selection.PickObject(ObjectType.Element, SoConexoesEAcessorios(),
                                             u"Clique no elemento {} (Esc para terminar)".format(formatar(n)))
        except OperationCanceledException:
            break
        e = doc.GetElement(ref.ElementId)
        marca = e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
        # Sem Marca editavel: avisa e mantem o mesmo numero para o proximo clique
        if marca is None or marca.IsReadOnly:
            forms.alert(u"Este elemento não tem Marca editável. Clique em outro.", title=TITULO)
            continue
        marca.Set(formatar(n))
        doc.Regenerate()
        feitos += 1
        n += 1

if feitos:
    forms.toast(u"{} elementos numerados ({} a {})".format(feitos, formatar(inicio), formatar(n - 1)),
                title=TITULO)
