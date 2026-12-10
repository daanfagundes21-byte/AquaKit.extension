# -*- coding: utf-8 -*-
"""Regras comuns da lista de equipamentos (TEMPLATE AQUECIMENTO TECSET).
Usado pelos botoes Numerar Equipamentos e Gerar Legenda de Equipamentos.

Parametros lidos (todos de texto):
  AQ_Descrição Lista  (tipo/formula)  descricao padrao do equipamento
  AQ_Objetivo, AQ_Vazão Q l/min, AQ_Pressão P m.c.a (instancia, bombas): "Coletores", "20", "6"
  AQ_Complemento      (instancia)     texto livre que entra no fim da descricao
  AQ_Sistema          (instancia)     "SISTEMA POR GRAVIDADE" / "SISTEMA PRESSURIZADO" / vazio
  Marca               (instancia)     numero do item (101, 201, 01...)
"""
import re
from pyrevit import DB

CATS = [DB.BuiltInCategory.OST_MechanicalEquipment,
        DB.BuiltInCategory.OST_PlumbingFixtures,
        DB.BuiltInCategory.OST_PipeAccessory]

# Ordem fixa na lista: palavra procurada na descricao -> grupo
ORDEM = [
    (1, [u"reservat"]),
    (2, [u"coletor"]),
    (3, [u"aquecedor", u"bomba de calor"]),
    (4, [u"motobomba", u"pressurizador", u"recirculador", u"bomba"]),
    (5, [u"vaso"]),
]
OUTROS = 6


def texto(doc, e, nome):
    """Parametro de texto da instancia (ou do tipo); '' se nao houver."""
    p = e.LookupParameter(nome)
    if p is None:
        tipo = doc.GetElement(e.GetTypeId())
        p = tipo.LookupParameter(nome) if tipo else None
    if p is None or not p.HasValue:
        return u""
    return (p.AsString() or u"").strip()


def grupo_ordem(desc):
    d = desc.lower()
    for n, palavras in ORDEM:
        for w in palavras:
            if w in d:
                return n
    return OUTROS


def base_sistema(sis):
    """(base, digitos) do sistema; None se o texto nao for reconhecido."""
    s = (sis or u"").upper()
    if s == u"":
        return (0, 2)
    if u"GRAVIDADE" in s:
        return (100, 3)
    if u"PRESSURIZ" in s:
        return (200, 3)
    return None


def _com_unidade(v, unidade):
    v = v.strip()
    return v if v.lower().replace(u" ", u"").endswith(unidade) else v + unidade


def complemento(doc, e, q=None, p=None):
    """Complemento da descricao. Nas bombas vem de 3 campos separados:
      AQ_Objetivo        "Coletores" -> "para os Coletores"; "Recirculação das Prumadas" -> "- Recirculação das Prumadas"
      AQ_Vazão Q l/min   Q total do sistema (planilha de dimensionamento), ex. "58,8" -> "Q: 58,8l/min"
      AQ_Pressão P m.c.a "6"   -> "P: 6m.c.a"
    e AQ_Complemento (texto livre) entra no fim, se houver.
    q/p podem vir de fora (valor copiado da bomba irma, ver coletar)."""
    obj = texto(doc, e, u"AQ_Objetivo")
    if q is None:
        q = texto(doc, e, u"AQ_Vazão Q l/min")
    if p is None:
        p = texto(doc, e, u"AQ_Pressão P m.c.a")
    extra = texto(doc, e, u"AQ_Complemento")
    s = u""
    if obj:
        ol = obj.lower()
        if ol.startswith(u"recircula"):
            s = u"- " + obj
        elif ol.startswith(u"para ") or obj.startswith(u"-"):
            s = obj
        else:
            s = u"para os " + obj
    qp = []
    if q:
        qp.append(u"Q: " + _com_unidade(q, u"l/min"))
    if p:
        qp.append(u"P: " + _com_unidade(p, u"m.c.a"))
    if qp:
        s = (s + u" - " if s else u"") + u" ".join(qp)
    if extra:
        s = (s + u" " + extra).strip()
    return s


def coletar(doc):
    """Lista de dicts {el, desc, comp, sis, marca} dos equipamentos com descricao.
    Bombas iguais (mesmo sistema, modelo e objetivo, ex. o par de um conjunto) dividem o Q e o P:
    basta digitar numa delas."""
    brutos = []
    for bic in CATS:
        for e in DB.FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            if not isinstance(e, DB.FamilyInstance):
                continue
            desc = texto(doc, e, u"AQ_Descrição Lista")
            if desc:
                brutos.append((e, desc, texto(doc, e, u"AQ_Sistema")))
    # Q e P digitados em qualquer bomba do grupo valem para as irmas
    qp = {}
    for e, desc, sis in brutos:
        k = (sis.upper(), desc, texto(doc, e, u"AQ_Objetivo").lower())
        q, p = texto(doc, e, u"AQ_Vazão Q l/min"), texto(doc, e, u"AQ_Pressão P m.c.a")
        aq, ap = qp.get(k, (u"", u""))
        qp[k] = (aq or q, ap or p)
    res = []
    for e, desc, sis in brutos:
        k = (sis.upper(), desc, texto(doc, e, u"AQ_Objetivo").lower())
        q = texto(doc, e, u"AQ_Vazão Q l/min") or qp[k][0]
        p = texto(doc, e, u"AQ_Pressão P m.c.a") or qp[k][1]
        mp = e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
        res.append({u"el": e, u"desc": desc, u"comp": complemento(doc, e, q, p), u"sis": sis,
                    u"marca": (mp.AsString() or u"").strip() if mp else u""})
    return res


def plano_numeracao(equip):
    """Lista ordenada de (marca, chave, [elementos]); chave = (base, digitos, ordem, desc, comp)."""
    itens = {}
    for x in equip:
        base, dig = base_sistema(x[u"sis"])
        k = (base, dig, grupo_ordem(x[u"desc"]), x[u"desc"], x[u"comp"])
        itens.setdefault(k, []).append(x[u"el"])
    chaves = sorted(itens.keys(), key=lambda k: (k[0], k[2], k[3].lower(), k[4].lower()))
    contador = {}
    plano = []
    for k in chaves:
        contador[k[0]] = contador.get(k[0], 0) + 1
        plano.append((str(k[0] + contador[k[0]]).zfill(k[1]), k, itens[k]))
    return plano


def _corta(s, marcador):
    """Divide s no marcador (o marcador fica no inicio da 2a parte)."""
    i = s.find(marcador)
    if i <= 0:
        return None
    return s[:i].rstrip(u" -"), s[i:].lstrip(u" -")


MAX_LINHA = 66  # caracteres que cabem numa linha da coluna DESCRICAO (2,5mm Arial, 106 mm)


def _equilibra(l1, l2):
    """Se a 1a linha nao couber, passa o ultimo trecho ' - ...' para o inicio da 2a."""
    while len(l1) > MAX_LINHA and u" - " in l1:
        i = l1.rfind(u" - ")
        l2 = l1[i + 3:] + (u" - " + l2 if l2 else u"")
        l1 = l1[:i]
    return l1, l2


def duas_linhas(desc, comp):
    l1, l2 = _duas_linhas(desc, comp)
    return _equilibra(l1, l2)


def _duas_linhas(desc, comp):
    """Texto da legenda em 1 ou 2 linhas, no padrao Tecset:
    Reservatório Térmico Horizontal 4.000 litros - Peso Vazio: 412kg
    Alta Pressão Inox 316 Dimensões: ø=122cm x c=436,5cm"""
    comp = comp or u""
    dl = desc.lower()
    # Motobombas: "Motobomba de Circulação para os Coletores" / "Q: .. P: .. - Modelo Ref.: ..."
    if dl.startswith(u"motobomba"):
        base, modelo = desc, u""
        r = _corta(desc, u"Modelo Ref.")
        if r:
            base, modelo = r
        destino, qp = comp, u""
        m = re.search(u"Q:", comp)
        if m:
            destino, qp = comp[:m.start()].rstrip(u" -"), comp[m.start():].strip()
        destino = destino.strip()
        if destino.startswith(u"-"):
            l1 = u"Motobomba " + destino
        else:
            l1 = (base + u" " + destino).strip()
        l2 = u" - ".join([p for p in (qp, modelo) if p])
        return l1, l2
    txt = (desc + u" " + comp).strip() if comp else desc
    for marcador in (u"Alta Pressão Inox", u"Baixa Pressão Inox", u"Produção Mensal", u"Gás: "):
        r = _corta(txt, marcador)
        if r:
            l1, l2 = r
            l2 = l2.replace(u" - Dimensões:", u" Dimensões:")
            return l1, l2
    m = re.match(u"^(Vaso de Expansão)\\s+(.+)$", txt)
    if m:
        return m.group(1), m.group(2)
    if len(txt) > 70:
        # quebra no " - " mais proximo do meio
        partes = [i for i in range(len(txt)) if txt.startswith(u" - ", i)]
        if partes:
            i = min(partes, key=lambda p: abs(p - len(txt) / 2))
            return txt[:i], txt[i + 3:]
    return txt, u""
