r"""Constructions LaTeX qu'une simple règle ne sait pas exprimer : commandes à syntaxe spéciale,
packages (siunitx, mhchem, physics, xparse, tkz-tab, beamer...), colonnes de tableaux.

Appelé par purgeur.py : commande() et environnement() renvoient None quand elles ne s'appliquent pas.
"""
import re

import purgeur as P

JAMAIS = re.compile(r'(?!)')

BEAMER = set('''only uncover visible invisible onslide alert alt temporal textbf textit emph item pause color
textcolor includegraphics structure action frametitle framesubtitle frame hyperlink footnote note'''.split())

# Commandes traitées par ce module ou par le moteur (sert aussi au lecteur Markdown)
INTERNES = set('''newcommand renewcommand providecommand DeclareRobustCommand def gdef edef xdef let
DeclareMathOperator newtheorem newenvironment renewenvironment part chapter section subsection subsubsection
paragraph subparagraph title maketitle item left right middle big Big bigg Bigg bigl bigr Bigl Bigr frac dfrac
tfrac cfrac binom dbinom tbinom sqrt underset overset stackrel substack verb operatorname mathop stepcounter
refstepcounter addtocounter setcounter arabic alph Alph roman Roman
long outer global protected mdtitre mdimage mdfait mdreste ref eqref pageref autoref cref Cref vref nameref Ref hyperref label bibitem
cite citep citet parencite textcite autocite footcite supercite citeauthor citeyear
NewDocumentCommand RenewDocumentCommand ProvideDocumentCommand DeclareDocumentCommand
NewExpandableDocumentCommand NewDocumentEnvironment RenewDocumentEnvironment DeclareDocumentEnvironment
ProvideDocumentEnvironment IfBooleanTF IfBooleanT IfBooleanF IfNoValueTF IfNoValueT IfNoValueF IfValueTF IfValueT
IfValueF IfBlankTF ifblank ifstrempty ifstrequal ifthenelse iftoggle ifdef ifundef
DeclarePairedDelimiter DeclarePairedDelimiterX DeclarePairedDelimiterXPP
NewCommandCopy newif newboolean newtoggle setboolean toggletrue togglefalse newtcolorbox renewtcolorbox newtcbtheorem declaretheorem
newlist setlist SetEnumitemKey newlength newcounter
genfrac sideset prescript not xrightarrow xleftarrow bordermatrix pmatrix matrix cases overunderset
SI si qty unit num ang SIrange qtyrange numrange SIlist qtylist numlist DeclareSIUnit np numprint nombre ce cf
dv pdv fdv dd derivative mqty pmqty bmqty vmqty mdet smqty eval ket bra braket ev expval
savebox sbox usebox lrbox newglossaryentry newacronym gls Gls glspl acrshort acrlong ac
MakeUppercase uppercase MakeTextUppercase MakeLowercase lowercase romannumeral symbol char ding
foreach multido tikz pspicture question appendix lettrine textsuperscript up textsubscript fup
tkzTabInit iftrue iffalse ifmmode ifprof ifnum ifodd ifx ifdefined multirow the numexpr dimexpr csname
textcolor colorbox fcolorbox MoveEqLeft includegraphics caption unskip IfFileExists'''.split())

SI_IGNORE = ('iff', 'ifthenelse', 'iftoggle', 'ifblank', 'ifstrempty', 'ifstrequal', 'ifdef', 'ifundef')
CONDITIONS_TEX = {'if', 'ifx', 'ifnum', 'ifdim', 'ifodd', 'ifmmode', 'iftrue', 'iffalse', 'ifcase', 'ifvmode', 'ifhmode',
                  'ifinner', 'ifdefined', 'ifcsname', 'ifcat', 'ifeof', 'ifvoid', 'ifhbox', 'ifvbox'}


# ---------------------------------------------------------------- lecture

def nb_args(arite):
    return arite if isinstance(arite, int) else arite.count('m')


def sauter_options(s, i):
    """Saute toutes les options [..] consécutives."""
    while True:
        o, k = P.lire_opt(s, i)
        if o is None:
            return i
        i = k


def sauter_dessin(s, j):
    """PSTricks et picture : saute *, [options], {->} et (coordonnées)."""
    motif = re.compile(r'\s*(?:\*|\[[^\]]*\]|\{[-<>|()*oc\[\]]*\}|\{-?\d*\.?\d*\}(?=\s*[(\[])|\((?:[^()]|\([^()]*\))*\))')
    while True:
        m = motif.match(s, j)
        if not m:
            return j
        j = m.end()


def virgules(t, sep=','):
    """Découpe aux séparateurs de premier niveau (hors accolades, crochets et formules)."""
    res, prof, cour, maths, i = [], 0, '', False, 0
    while i < len(t):
        c = t[i]
        if c == '\\':
            cour += t[i:i + 2]
            i += 2
            continue
        if c == '$':
            maths = not maths
        elif c in '{[':
            prof += 1
        elif c in '}]':
            prof -= 1
        if c == sep and prof <= 0 and not maths:
            res.append(cour)
            cour = ''
        else:
            cour += c
        i += 1
    res.append(cour)
    return res


def sans_groupe(v):
    v = v.strip()
    while v.startswith('{') and P.fin_accolade(v, 0) == len(v):
        v = v[1:-1].strip()
    return v


def options(o):
    for x in virgules(o):
        cle, egal, v = x.partition('=')
        if cle.strip():
            yield cle.strip(), sans_groupe(v) if egal else ''


CLES_LISTE = {'resume', 'resume*', 'noitemsep', 'nosep', 'wide', 'leftmargin', 'align', 'font', 'ref', 'label', 'start',
              'itemsep', 'topsep', 'parsep', 'left', 'before', 'after', 'series', 'compact', 'inline', 'label*', 'first'}


def options_liste(o):
    """enumitem (label=\\alph*), start=3, resume) ou forme courte [a)] [(i)] [Question 1]."""
    paires = dict(options(o))
    if 'label*' in paires:
        paires['label'] = paires.pop('label*')
    if any(k in CLES_LISTE or '=' in o for k in paires):
        if '\\' in o or 'label' not in paires:
            return {k: v for k, v in paires.items() if k in CLES_LISTE}
        v = paires['label']
        return {**paires, **court(v)} if re.search(r'[1aAiI]', v) else paires
    return court(o)


def court(o):
    prof = 0
    for i, c in enumerate(o):
        if c == '{':
            prof += 1
        elif c == '}':
            prof -= 1
        elif prof == 0 and c in '1aAiI' and not o[i - 1:i].isalpha() and not o[i + 1:i + 2].isalpha() and o[i - 1:i] != '\\':
            style = {'1': 'arabic', 'a': 'alph', 'A': 'Alph', 'i': 'roman', 'I': 'Roman'}[c]
            return {'label': o[:i] + '\\' + style + '*' + o[i + 1:]}
    return {}


def lire_spec(s, j, spec, etoile):
    """Arguments d'une commande xparse. spec : liste de (type, délimiteurs, défaut)."""
    args = []
    for genre, d, defaut in spec:
        k = P.sauter_blancs(s, j)
        if genre == 's':
            if etoile or s[k:k + 1] == '*':
                args.append('\\BooleanTrue')
                j = j if etoile else k + 1
                etoile = False
            else:
                args.append('\\BooleanFalse')
        elif genre == 't':
            vu = s[k:k + 1] == d
            args.append('\\BooleanTrue' if vu else '\\BooleanFalse')
            j = k + 1 if vu else j
        elif genre == 'm':
            a, j = P.lire_arg(s, j)
            args.append(a)
        elif genre == 'v':
            f = P.fin_accolade(s, k) if s[k:k + 1] == '{' else s.find(s[k:k + 1] or '\0', k + 1) + 1
            args.append(P.proteger(s[k + 1:f - 1], True) if f else '')
            j = f or j
        elif genre == 'b':
            args.append(s[j:])
            j = len(s)
        elif genre == 'e':
            trouves = {}
            while s[k:k + 1] and s[k] in d and s[k] not in trouves:
                a, j = P.lire_arg(s, k + 1)
                trouves[s[k]] = a
                k = P.sauter_blancs(s, j)
            args += [trouves.get(x, '\\NoValue') for x in d]
        else:                                    # o, O, d, D, r, R : argument délimité
            if d == '[]':
                a, f = P.lire_opt(s, j)
            else:
                f = s.find(d[1], k + 1) + 1 if s[k:k + 1] == d[0] else 0
                a = s[k + 1:f - 1] if f else None
            if a is None:
                args.append(defaut)
            else:
                args.append(a)
                j = f
    return args, j


def analyser_spec(t):
    res, i = [], 0
    while i < len(t):
        c = t[i]
        i += 1
        if c in '+! \t\r\n':
            continue
        if c == '>':
            _, i = P.lire_arg(t, i)
        elif c in 'msvb':
            res.append((c, '', ''))
        elif c == 'o':
            res.append(('o', '[]', '\\NoValue'))
        elif c == 'O':
            v, i = P.lire_arg(t, i)
            res.append(('o', '[]', v))
        elif c in 'dr':
            i = P.sauter_blancs(t, i)
            res.append(('d', t[i:i + 2].ljust(2), '\\NoValue'))
            i += 2
        elif c in 'DR':
            i = P.sauter_blancs(t, i)
            v, k = P.lire_arg(t, i + 2)
            res.append(('d', t[i:i + 2].ljust(2), v))
            i = k
        elif c == 't':
            res.append(('t', t[i:i + 1], ''))
            i += 1
        elif c in 'eE':
            v, i = P.lire_arg(t, i)
            if c == 'E':
                _, i = P.lire_arg(t, i)
            res.append(('e', v.replace(' ', ''), ''))
    return res


def lire_delimites(s, j, motif):
    r"""\def\paire(#1,#2){..} : lit les arguments selon le motif « (#1,#2) »."""
    morceaux = re.split(r'#(\d)', motif)
    args = {}
    tete = morceaux[0].strip()
    k = P.sauter_blancs(s, j)
    if tete:
        if not s.startswith(tete, k):
            return [], j
        j = k + len(tete)
    for num, fin in zip(morceaux[1::2], morceaux[2::2]):
        fin = fin.strip()
        if not fin:
            args[int(num)], j = P.lire_arg(s, j)
            continue
        prof, k = 0, j
        while k < len(s) and not (prof == 0 and s.startswith(fin, k)):
            if s[k] == '\\':
                k += 1
            elif s[k] == '{':
                prof += 1
            elif s[k] == '}':
                prof -= 1
            k += 1
        if k >= len(s) or s.find('\n\n', j, k) >= 0:
            return [args.get(q, '') for q in range(1, 10)], j
        args[int(num)] = sans_groupe(s[j:k])
        j = k + len(fin)
    return [args.get(q, '') for q in range(1, max(args, default=0) + 1)], j


def ifstar(corps, s, j, etoile):
    k = corps.index('\\@ifstar') + 8
    a, k = P.lire_arg(corps, k)
    b, k2 = P.lire_arg(corps, k)
    if not etoile and s[j:j + 1] == '*':
        etoile, j = True, j + 1
    # les arguments éventuels suivent dans le source : on les rattache au corps choisi
    choix = (a if etoile else b)
    reste = []
    while s[j:j + 1] in ('{', '['):
        f = P.fin_accolade(s, j) if s[j] == '{' else P.lire_opt(s, j)[1]
        if f <= j:
            break
        reste.append(s[j:f])
        j = f
    return corps[:corps.index('\\@ifstar')] + choix + ''.join(reste) + corps[k2:], j


def infixe(s):
    r"""a \over b, n \choose k, \atop, \brace, \brack au premier niveau : (gauche, nom, droite)."""
    if not re.search(r'\\(over|choose|atop|brace|brack)(?![A-Za-z])', s):
        return None
    prof, i = 0, 0
    while i < len(s):
        c = s[i]
        if c == '\\':
            nom, j = P.lire_nom(s, i)
            if prof == 0 and nom in ('over', 'choose', 'atop', 'brace', 'brack'):
                return s[:i], nom, s[j:]
            if nom in ('begin', 'left'):
                prof += 1
            elif nom in ('end', 'right'):
                prof -= 1
            i = j
            continue
        if c == '{':
            prof += 1
        elif c == '}':
            prof -= 1
        elif c == '&' and prof == 0:
            return None
        i += 1
    return None


def deballer(contenu):
    r"""\begin{aligned}..\end{aligned} seul dans une formule centrée : renvoie (contenu, ponctuation)."""
    m = re.match(r'\s*\\begin\s*\{(aligned|gathered|split|alignedat|lgathered|rgathered|multlined)\}', contenu)
    if m:
        k, fin = P.fin_env(contenu, m.end(), m.group(1))
        reste = contenu[fin:].strip()
        if re.fullmatch(r'[.,;]?', reste):
            p = sauter_options(contenu, m.end())
            if m.group(1) == 'alignedat':
                _, p = P.lire_arg(contenu, p)
            return contenu[p:k], reste
    return contenu, ''


# ---------------------------------------------------------------- tableaux

FILETS = re.compile(
    r'\\(?:hline|Xhline|hhline|toprule|midrule|bottomrule|endhead|endfirsthead|endfoot|endlastfoot|hdashline|firsthline|lasthline|'
    r'cline|cmidrule|cdashline|specialrule|addlinespace|noalign|rowcolor|cellcolor|columncolor|rowfont|arrayrulecolor|'
    r'morecmidrules|midrulesep|tabucline|Hline|SetRow|SetCell|SetHline|SetColumn|vspace\*?)(?![A-Za-z])')
ARGS_FILETS = {'Xhline': 1, 'hhline': 1, 'cline': 1, 'cmidrule': 1, 'cdashline': 1, 'specialrule': 3, 'noalign': 1, 'rowcolor': 1,
               'cellcolor': 1, 'columncolor': 1, 'rowfont': 1, 'arrayrulecolor': 1, 'SetRow': 1, 'SetCell': 1, 'SetHline': 1,
               'SetColumn': 1, 'vspace': 1, 'vspace*': 1}


def sans_filets(s):
    if '\\' not in s:
        return s
    out, i = [], 0
    for m in FILETS.finditer(s):
        if m.start() < i or s[m.start() - 1:m.start()] == '\\' and s[m.start() - 2:m.start() - 1] != '\\':
            continue
        out.append(s[i:m.start()])
        i, nom = m.end(), m.group(0)[1:]
        for _ in range(3):
            q = re.compile(r'\s*(?:\[[^\]]*\]|\([^)]*\))').match(s, i) if nom not in ('hline', 'Hline') else None
            i = q.end() if q else i
        for _ in range(ARGS_FILETS.get(nom, 0)):
            _, i = P.lire_arg(s, i)
    out.append(s[i:])
    return ''.join(out)


def ordre_longtable(s):
    """longtable : garde le premier en-tête, puis les données, puis le dernier pied."""
    parts = re.split(r'\\(endfirsthead|endhead|endfoot|endlastfoot)(?![A-Za-z])', s)
    if len(parts) == 1:
        return s
    blocs = {parts[k + 1]: parts[k] for k in range(0, len(parts) - 1, 2)}
    return (blocs.get('endfirsthead') or blocs.get('endhead', '')) + parts[-1] + '\\\\' + blocs.get('endlastfoot', '')


class Colonnes:
    """Textes insérés par le format des colonnes : >{..} <{..} @{..} !{..}."""

    def __init__(self):
        self.avant, self.apres, self.entre = {}, {}, {}

    def joindre(self, cellules, sep):
        res = []
        for k, c in enumerate(cellules):
            if k:
                e = self.entre.get(k)
                res.append(sep if e is None else e)
            elif self.entre.get(0) and any(cellules):
                res.append(self.entre[0])
            if c:
                c = self.avant.get(k, '') + c + self.apres.get(k, '')
            res.append(c)
        if self.entre.get(len(cellules)) and any(cellules) and cellules:
            res.append(self.entre[len(cellules)])
        return ''.join(res)


def colonnes(p, spec, maths):
    res, k, i, prof = Colonnes(), 0, 0, 0
    m = re.search(r'\*\s*\{(\d+)\}\s*\{', spec)
    while m and prof < 20:
        f = P.fin_accolade(spec, m.end() - 1)
        spec = spec[:m.start()] + spec[m.end():f - 1] * min(int(m.group(1)), 60) + spec[f:]
        m = re.search(r'\*\s*\{(\d+)\}\s*\{', spec)
        prof += 1
    if not re.search(r'[@!<>]\s*\{', spec):
        return res

    def texte(t):
        if re.search(r'\\(color|columncolor|raggedright|centering|hspace|extracolsep|arraybackslash|bfseries|itshape|vrule|vline|hskip)', t):
            t = re.sub(r'\\(?:hspace\*?|extracolsep|color|columncolor)\s*(?:\[[^\]]*\])?\s*\{(?:[^{}]|\{[^{}]*\})*\}', '', t)
        if t.strip() in ('$', '$$'):
            return ''
        r = P.sans_marqueurs(p.maths(t) if maths else p.conv(t, False)).replace(P.SAUT, ' ').replace(P.LIGNE, '')
        return r if r.strip() else ''

    while i < len(spec):
        c = spec[i]
        if c in '@!<>' and P.sauter_blancs(spec, i + 1) < len(spec):
            a, i = P.lire_arg(spec, i + 1)
            t = texte(a)
            if t and c in '@!':
                res.entre[k] = t
            elif t and c == '>':
                res.avant[k] = t
            elif t and k:
                res.apres[k - 1] = t
            continue
        if c.isalpha():
            k += 1
        i += 1
        if spec[i:i + 1] == '{' and c.isalpha():
            i = P.fin_accolade(spec, i)
    return res


def tableau_signes(p, contenu):
    r"""tkz-tab : \tkzTabInit, \tkzTabLine, \tkzTabVar -> une ligne par rangée, cellules séparées par |."""
    m = re.search(r'\\tkzTabInit\s*', contenu)
    if not m:
        return None
    _, k = P.lire_opt(contenu, m.end())
    noms, k = P.lire_arg(contenu, k)
    vals, k = P.lire_arg(contenu, k)

    def txt(t):
        t = sans_groupe(t)
        return P.sans_marqueurs(p.conv(t, False)).replace(P.SAUT, ' ').replace(P.LIGNE, ' ').strip()

    noms = [txt(virgules(x, '/')[0]) for x in virgules(noms)]
    vals = [txt(x) for x in virgules(vals)]
    sep = p.opt('separateur_tableau')
    rangees = [[noms[0] if noms else ''] + _alterner(vals)]
    rang = 1
    for m in re.finditer(r'\\tkzTab(Line|Var|Ima|Val)\s*', contenu[k:]):
        if m.group(1) in ('Ima', 'Val'):
            continue
        _, q = P.lire_opt(contenu, k + m.end())
        arg, _ = P.lire_arg(contenu, q)
        items = [x.strip() for x in virgules(arg)]
        nom = noms[rang] if rang < len(noms) else ''
        rang += 1
        if m.group(1) == 'Line':
            sens = {'z': '0', 't': '', 'd': '||', 'h': 'non défini', '': ''}
            rangees.append([nom] + [sens[x] if x in sens else txt(x) for x in items])
        else:
            rangees.append([nom] + _variations(items, txt))
    return P.LIGNE + '[Tableau]' + P.LIGNE + P.LIGNE.join(sep.join(r) for r in rangees) + P.LIGNE


def _alterner(vals):
    res = []
    for k, v in enumerate(vals):
        res += ([''] if k else []) + [v]
    return res


def _variations(items, txt):
    codes = []
    for x in items:
        parts = virgules(x, '/')
        code = parts[0].strip()
        signes = [c for c in code if c in '+-']
        textes = [txt(y) for y in parts[1:] if y.strip()]
        codes.append((code, signes, (' || ' if 'D' in code else ' ').join(textes) or ('||' if 'D' in code else '')))
    res = []
    for k, (code, signes, t) in enumerate(codes):
        if k:
            av = next((c[1][-1] for c in reversed(codes[:k]) if c[1]), '')
            ap = next((c[1][0] for c in codes[k:] if c[1]), '')
            res.append({('-', '+'): 'croissant', ('+', '-'): 'décroissant'}.get((av, ap), 'constant' if av and ap else ''))
        res.append(t)
    return res


# ---------------------------------------------------------------- unités et chimie

PREFIXES = dict(zip('yocto zepto atto femto pico nano micro milli centi deci deca deka hecto kilo mega giga tera peta exa'.split(),
                    'y z a f p n µ m c d da da h k M G T P E'.split()))
UNITES = {'metre': 'm', 'meter': 'm', 'gram': 'g', 'second': 's', 'ampere': 'A', 'kelvin': 'K', 'mole': 'mol', 'candela': 'cd',
          'kilogram': 'kg', 'hertz': 'Hz', 'newton': 'N', 'pascal': 'Pa', 'joule': 'J', 'watt': 'W', 'coulomb': 'C', 'volt': 'V',
          'farad': 'F', 'ohm': 'ohm', 'siemens': 'S', 'weber': 'Wb', 'tesla': 'T', 'henry': 'H', 'lumen': 'lm', 'lux': 'lx',
          'becquerel': 'Bq', 'gray': 'Gy', 'sievert': 'Sv', 'katal': 'kat', 'radian': 'rad', 'steradian': 'sr',
          'celsius': '°C', 'degreeCelsius': '°C', 'degree': '°', 'arcminute': "'", 'arcsecond': "''", 'percent': '%',
          'minute': 'min', 'hour': 'h', 'day': 'j', 'litre': 'L', 'liter': 'L', 'tonne': 't', 'hectare': 'ha', 'bar': 'bar',
          'electronvolt': 'eV', 'eV': 'eV', 'decibel': 'dB', 'bit': 'bit', 'byte': 'o', 'angstrom': 'Å', 'dalton': 'Da',
          'astronomicalunit': 'ua', 'atmosphere': 'atm', 'mmHg': 'mmHg', 'neper': 'Np', 'bel': 'B', 'clight': 'c',
          'electronmass': 'm_e', 'elementarycharge': 'e', 'hbar': 'hbar'}
ABREGES = {'km': 'km', 'cm': 'cm', 'mm': 'mm', 'um': 'µm', 'nm': 'nm', 'pm': 'pm', 'dm': 'dm', 'm': 'm', 'kg': 'kg', 'g': 'g', 'mg': 'mg', 'ug': 'µg',
           's': 's', 'ms': 'ms', 'us': 'µs', 'ns': 'ns', 'Hz': 'Hz', 'kHz': 'kHz', 'MHz': 'MHz', 'GHz': 'GHz', 'N': 'N', 'kN': 'kN',
           'Pa': 'Pa', 'kPa': 'kPa', 'MPa': 'MPa', 'J': 'J', 'kJ': 'kJ', 'W': 'W', 'kW': 'kW', 'MW': 'MW', 'kWh': 'kWh', 'V': 'V', 'mV': 'mV', 'kV': 'kV',
           'A': 'A', 'mA': 'mA', 'uA': 'µA', 'K': 'K', 'mol': 'mol', 'mmol': 'mmol', 'l': 'L', 'L': 'L', 'ml': 'mL', 'mL': 'mL',
           'F': 'F', 'uF': 'µF', 'nF': 'nF', 'pF': 'pF', 'H': 'H', 'mH': 'mH', 'C': 'C', 'T': 'T', 'keV': 'keV', 'MeV': 'MeV', 'GeV': 'GeV', 'TeV': 'TeV', 'dB': 'dB'}


def unite(p, u):
    haut, bas, prefixe, puissance, sous = [], [], '', '', False
    i, libre = 0, ''

    def poser(x):
        nonlocal prefixe, puissance, sous, libre
        t = prefixe + x + puissance
        (bas if sous else haut).append(t)
        prefixe, puissance, sous = '', '', False

    while i < len(u):
        c = u[i]
        if c != '\\':
            if c in '^_':
                a, i = P.lire_arg(u, i + 1)
                t = p.maths(a)
                cible = bas if bas and not haut else haut
                if libre:
                    libre += c + P.paren(t) if not re.fullmatch(r'-?\d+', t) else c + t
                elif cible:
                    cible[-1] += c + t
                continue
            libre += '.' if c == '~' else '' if c in '{} ' else c
            i += 1
            continue
        nom, i = P.lire_nom(u, i)
        if libre.strip('.'):
            haut.append(libre)
            libre = ''
        if nom in ('per', 'reciprocal'):
            sous = True
        elif nom in ('square', 'cubic'):
            puissance = '^2' if nom == 'square' else '^3'
        elif nom in ('squared', 'cubed', 'tothe'):
            v = {'squared': '2', 'cubed': '3'}.get(nom)
            if v is None:
                v, i = P.lire_arg(u, i)
            dernier = bas if bas and (not haut or _dernier_bas(u, i, bas)) else haut
            if dernier:
                dernier[-1] += '^' + v
        elif nom in ('raiseto',):
            v, i = P.lire_arg(u, i)
            puissance = '^' + v
        elif nom in ('of',):
            v, i = P.lire_arg(u, i)
            (bas or haut or [''])[-1] += '_' + v
        elif nom in PREFIXES:
            prefixe = PREFIXES[nom]
        elif nom in p.unites:
            poser(unite(p, p.unites[nom]))
        elif nom in UNITES:
            poser(UNITES[nom])
        elif nom in ABREGES:
            poser(ABREGES[nom])
        elif nom in (',', ' ', ';', 'cdot', 'times', 'usk'):
            pass
        elif nom in ('highlight', 'cancel'):
            _, i = P.lire_arg(u, i)
        elif nom.isalpha():
            r = p.regle_cmd(nom)
            poser(P.sans_marqueurs(p.conv('\\' + nom + ' ', True)).strip() if r else nom)
    if libre.strip('.'):
        haut.append(libre.strip('.'))
    t = '.'.join(haut)
    if bas:
        t = (t or '1') + '/' + (bas[0] if len(bas) == 1 else '(' + '.'.join(bas) + ')')
    return t


def _dernier_bas(u, i, bas):
    r"""La dernière unité lue était-elle après \per ?"""
    avant = re.findall(r'\\(per|[A-Za-z]+)', u[:i])
    avant = [x for x in avant if x not in ('squared', 'cubed', 'tothe') and x not in PREFIXES]
    return len(avant) >= 2 and avant[-2] == 'per'


def nombre(p, t):
    t = t.strip()
    m = re.fullmatch(r'([-+]?[\d.,\s()]*(?:\+-[\d.,]+|\\pm\s*[\d.,]+)?)\s*[eEdD]\s*([-+]?\d+)', t)
    exp = ''
    if m:
        t, exp = m.group(1), m.group(2).lstrip('+')
        exp = ('×' if t.strip() else '') + '10^' + exp
    t = t.replace('+-', '±').replace('\\pm', '±')
    if '\\' in t or '^' in t:
        t = p.maths(t)
    return re.sub(r'(?<=\d)\s+(?=\d)', '', t).strip() + exp


def valeur_unite(v, u):
    return v + ('' if u[:1] in ('°', "'") and u != '°C' or not u or not v else ' ') + u


def chimie(p, t):
    t = re.sub(r'\$([^$]*)\$', lambda m: p.maths(m.group(1)), t)
    t = re.sub(r'\\[A-Za-z]+', lambda m: P.sans_marqueurs(p.conv(m.group(0) + ' ', True)).strip(), t)
    t = re.sub(r'(<?[-=]+>{1,2}|<-+|<=+>>?)\s*\[([^\]]*)\](?:\s*\[([^\]]*)\])?',
               lambda m: m.group(1) + ' (' + ', '.join(re.sub(r'[{}]', '', x) for x in m.groups()[1:] if x) + ')', t)
    t = t.replace('{', '').replace('}', '').replace('~', ' ')
    return re.sub(r'\s+', ' ', t).strip()


# ---------------------------------------------------------------- conditions

def branche(s, j):
    r"""Après \ifxxx : (branche vraie, branche fausse, indice après \fi)."""
    prof, sinon, i = 0, None, j
    for m in re.compile(r'\\([A-Za-z@]+)').finditer(s, j):
        if s[m.start() - 1:m.start()] == '\\' and s[m.start() - 2:m.start() - 1] != '\\':
            continue
        nom = m.group(1)
        if nom == 'fi':
            if prof == 0:
                return s[j:sinon[0] if sinon else m.start()], s[sinon[1]:m.start()] if sinon else '', m.end()
            prof -= 1
        elif nom == 'else' and prof == 0 and sinon is None:
            sinon = (m.start(), m.end())
        elif nom in CONDITIONS_TEX or (nom.startswith('if') and nom[2:] and nom in _conditions_doc):
            prof += 1
    return None


_conditions_doc = set()


def evaluer(p, c):
    r"""Condition de \ifthenelse : True, False ou None si on ne sait pas."""
    c = c.strip()
    m = re.fullmatch(r'\\\(?\s*(.*?)\s*\\\)', c)
    if m:
        c = m.group(1)
    m = re.match(r'\\(?:not|NOT)\b(.*)$', c, re.S)
    if m:
        v = evaluer(p, m.group(1))
        return None if v is None else not v
    for nom, f in (('or', any), ('and', all)):
        parts = re.split(r'\\(?:' + nom + '|' + nom.upper() + r')(?![A-Za-z])', c)
        if len(parts) > 1:
            v = [evaluer(p, x) for x in parts]
            return None if None in v else f(v)
    m = re.match(r'\\(boolean|equal|isodd|isundefined|lengthtest)\s*', c)
    if m:
        a, k = P.lire_arg(c, m.end())
        if m.group(1) == 'boolean':
            return p.conditions.get(a.strip())
        if m.group(1) == 'equal':
            b, _ = P.lire_arg(c, k)
            return P.sans_marqueurs(p.conv(a, False)).strip() == P.sans_marqueurs(p.conv(b, False)).strip()
        if m.group(1) == 'isodd':
            a = P.sans_marqueurs(p.conv(a, False)).strip()
            return int(a) % 2 == 1 if a.isdigit() else None
        return None
    m = re.fullmatch(r'(.+?)\s*([<>=])\s*(.+)', c, re.S)
    if m:
        a, b = (P.sans_marqueurs(p.conv(x, False)).strip() for x in (m.group(1), m.group(3)))
        if re.fullmatch(r'-?\d+', a) and re.fullmatch(r'-?\d+', b):
            a, b = int(a), int(b)
            return {'<': a < b, '>': a > b, '=': a == b}[m.group(2)]
    return None


# ---------------------------------------------------------------- commandes

def commande(p, s, j, nom, etoile, maths, out):
    f = _TABLE.get(nom)
    return f(p, s, j, nom, etoile, maths, out) if f else None


_TABLE = {}


def pour(*noms):
    def deco(f):
        for n in noms:
            _TABLE[n] = f
        return f
    return deco


@pour('long', 'outer', 'global', 'protected')
def _prefixe(p, s, j, nom, etoile, maths, out):
    return '', j


# --- Markdown
@pour('mdtitre')
def _mdtitre(p, s, j, nom, etoile, maths, out):
    return p.section(s, j, 'section', True)


@pour('mdimage')
def _mdimage(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    return '[Image: ' + p.conv(a, False).strip() + ']', j


@pour('mdfait', 'mdreste')
def _mdcase(p, s, j, nom, etoile, maths, out):
    return '(fait) ' if nom == 'mdfait' else '(à faire) ', j


# --- renvois
@pour('label')
def _label(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    p.nouveaux_labels[a.strip()] = None if maths else p.numero_courant
    return '', j


@pour('ref', 'eqref', 'autoref', 'cref', 'Cref', 'vref', 'Ref', 'nameref', 'pageref')
def _ref(p, s, j, nom, etoile, maths, out):
    if nom in p.perso.cmd:
        return None
    a, j = P.lire_arg(s, j)
    noms = [x.strip() for x in a.split(',')]
    p.refs += noms
    if nom == 'pageref':
        return '', j
    t = ', '.join(filter(None, (p.labels.get(x) for x in noms)))
    return (f'({t})' if nom == 'eqref' and t else t), j


@pour('hyperref')
def _hyperref(p, s, j, nom, etoile, maths, out):
    _, j = P.lire_opt(s, j)
    a, j = P.lire_arg(s, j)
    return p.conv(a, maths), j


@pour('bibitem')
def _bibitem(p, s, j, nom, etoile, maths, out):
    o, j = P.lire_opt(s, j)
    a, j = P.lire_arg(s, j)
    p.compteurs['c:bib'] += 1
    num = str(p.compteurs['c:bib']) if o is None else P.sans_marqueurs(p.conv(o, False)).strip()
    p.biblio[a.strip()] = num
    return P.LIGNE + '[' + num + '] ', j


@pour('cite', 'citep', 'citet', 'parencite', 'textcite', 'autocite', 'footcite', 'supercite', 'citeauthor')
def _cite(p, s, j, nom, etoile, maths, out):
    o, k = P.lire_opt(s, j)
    o2, k = P.lire_opt(s, k)
    a, k = P.lire_arg(s, k)
    nums = [p.biblio.get(x.strip()) for x in a.split(',')]
    if not p.biblio or None in nums:
        return None
    note = P.sans_marqueurs(p.conv(o2 or o or '', False)).strip()
    return '[' + ', '.join(nums + ([note] if note else [])) + ']', k


# --- définitions
@pour('NewDocumentCommand', 'RenewDocumentCommand', 'ProvideDocumentCommand', 'DeclareDocumentCommand', 'NewExpandableDocumentCommand')
def _xparse(p, s, j, nom, etoile, maths, out):
    n, j = P.lire_arg(s, j)
    spec, j = P.lire_arg(s, j)
    corps, j = P.lire_arg(s, j)
    n = n.strip().lstrip('\\')
    if not (nom.startswith('Provide') and (n in p.doc_cmd or n in p.base.cmd)):
        p.doc_cmd[n] = ('x', analyser_spec(spec), corps)
    return '', j


@pour('NewDocumentEnvironment', 'RenewDocumentEnvironment', 'DeclareDocumentEnvironment', 'ProvideDocumentEnvironment')
def _xenv(p, s, j, nom, etoile, maths, out):
    n, j = P.lire_arg(s, j)
    spec, j = P.lire_arg(s, j)
    a, j = P.lire_arg(s, j)
    b, j = P.lire_arg(s, j)
    p.doc_env[n.strip()] = ('x', analyser_spec(spec), a, b)
    return '', j


@pour('IfBooleanTF', 'IfBooleanT', 'IfBooleanF', 'IfNoValueTF', 'IfNoValueT', 'IfNoValueF', 'IfValueTF', 'IfValueT', 'IfValueF',
      'IfBlankTF', 'ifblank', 'ifstrempty', 'ifdef', 'ifundef', 'ifstrequal', 'ifthenelse', 'iftoggle', 'IfFileExists')
def _si(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    a = a.strip()
    if nom == 'ifstrequal':
        b, j = P.lire_arg(s, j)
        v = a == b.strip()
    elif nom.startswith('IfBoolean'):
        v = a == '\\BooleanTrue'
    elif nom.startswith('IfNoValue'):
        v = a == '\\NoValue'
    elif nom.startswith('IfValue'):
        v = a != '\\NoValue'
    elif nom in ('ifdef', 'ifundef'):
        v = (p.regle_cmd(a.lstrip('\\')) is not None) == (nom == 'ifdef')
    elif nom == 'iftoggle':
        v = p.conditions.get(a)
    elif nom == 'ifthenelse':
        v = evaluer(p, a)
    elif nom == 'IfFileExists':
        v = (p.dossier / a).is_file() if re.fullmatch(r'[\w ./-]+', a) and '..' not in a else False
    else:
        v = not a
    seul = nom[-1] if re.search(r'[a-z](T|F)$', nom) else ''
    oui = non = ''
    if seul != 'F':
        oui, j = P.lire_arg(s, j)
    if seul != 'T':
        non, j = P.lire_arg(s, j)
    return p.conv(non if v is False else oui, maths), j


@pour('newif', 'newboolean', 'newtoggle', 'setboolean', 'toggletrue', 'togglefalse')
def _newif(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    a = a.strip().lstrip('\\')
    if nom == 'newif':
        _conditions_doc.add(a)
        p.conditions.setdefault(a[2:], False)
    elif nom == 'setboolean':
        v, j = P.lire_arg(s, j)
        p.conditions[a] = v.strip() == 'true'
    elif nom in ('toggletrue', 'togglefalse'):
        p.conditions[a] = nom == 'toggletrue'
    else:
        p.conditions.setdefault(a, False)
    return '', j


@pour('DeclarePairedDelimiter', 'DeclarePairedDelimiterX', 'DeclarePairedDelimiterXPP')
def _delimiteurs(p, s, j, nom, etoile, maths, out):
    n, j = P.lire_arg(s, j)
    ar, j = P.lire_opt(s, j)
    avant = apres = ''
    if nom.endswith('XPP'):
        avant, j = P.lire_arg(s, j)
    g, j = P.lire_arg(s, j)
    d, j = P.lire_arg(s, j)
    if nom.endswith('XPP'):
        apres, j = P.lire_arg(s, j)
    corps = '#1'
    if 'X' in nom:
        corps, j = P.lire_arg(s, j)
        corps = corps.replace('\\delimsize', '')
    k = int(ar) if ar and ar.strip().isdigit() else 1
    decale = re.sub(r'#(\d)', lambda m: '#' + str(int(m.group(1)) + 2), f'{avant}{g} {corps}{d} {apres}')
    p.doc_cmd[n.strip().lstrip('\\')] = ('x', [('s', '', ''), ('o', '[]', '')] + [('m', '', '')] * k, decale)
    return '', j


@pour('NewCommandCopy')
def _copie(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    b, j = P.lire_arg(s, j)
    a, b = a.strip().lstrip('\\'), b.strip().lstrip('\\')
    if a != b:
        p.doc_cmd[a] = p.doc_cmd.get(b) or ('let', None, b)
    return '', j


@pour('newtcolorbox', 'renewtcolorbox')
def _tcolorbox(p, s, j, nom, etoile, maths, out):
    _, j = P.lire_opt(s, j)
    n, j = P.lire_arg(s, j)
    ar, j = P.lire_opt(s, j)
    defaut, j = P.lire_opt(s, j)
    opt, j = P.lire_arg(s, j)
    p.doc_env[n.strip()] = (int(ar) if ar and ar.strip().isdigit() else 0, defaut,
                            '\\begin{tcolorbox}[' + opt + ']', '\\end{tcolorbox}')
    return '', j


@pour('newtcbtheorem', 'declaretheorem')
def _tcbthm(p, s, j, nom, etoile, maths, out):
    o, j = P.lire_opt(s, j)
    n, j = P.lire_arg(s, j)
    if nom == 'declaretheorem':
        o2, j = P.lire_opt(s, j)
        d = dict(options(o or o2 or ''))
        numerote = d.get('numbered', 'yes') not in ('no', 'false')
        p.doc_thm[n.strip()] = ('thm' if numerote else 'thm*', d.get('name') or d.get('title') or n.strip().capitalize())
        return '', j
    t, j = P.lire_arg(s, j)
    _, j = P.lire_arg(s, j)
    _, j = P.lire_arg(s, j)
    p.doc_thm[n.strip()] = ('tcbthm', P.sans_marqueurs(p.conv(t, False)).strip())
    return '', j


@pour('newlist', 'setlist')
def _listes(p, s, j, nom, etoile, maths, out):
    if nom == 'newlist':
        n, j = P.lire_arg(s, j)
        t, j = P.lire_arg(s, j)
        _, j = P.lire_arg(s, j)
        p.doc_thm[n.strip()] = ('liste', t.strip().rstrip('*'))
        return '', j
    cible, j = P.lire_opt(s, j)
    a, j = P.lire_arg(s, j)
    cible = (cible or '').split(',')
    if len(cible) < 2 or cible[1].strip() in ('', '1'):
        p.format_listes.setdefault(cible[0].strip(), {}).update(options_liste(a) if a.strip() else {})
    return '', j


@pour('newlength', 'newcounter')
def _declare(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    a = a.strip().lstrip('\\')
    if nom == 'newlength':
        p.doc_cmd[a] = (0, None, '')
    else:
        _, j = P.lire_opt(s, j)
        p.compteurs['c:' + a] = 0
    return '', j


# --- maths
@pour('genfrac')
def _genfrac(p, s, j, nom, etoile, maths, out):
    v = []
    for _ in range(6):
        a, j = P.lire_arg(s, j)
        v.append(a)
    g, d = (p.maths(x) for x in v[:2])
    if re.match(r'\s*0', v[2]):
        return (g or '') + p.maths(v[4]) + '{' + p.maths(v[5]) + (d or ''), j
    return g + p.conv('\\frac{' + v[4] + '}{' + v[5] + '}', True) + d, j


@pour('sideset')
def _sideset(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    b, j = P.lire_arg(s, j)
    j = P.sauter_blancs(s, j)
    if s[j:j + 1] != '\\':
        return p.conv(a + '{}' + b, True), j
    op, j = p.commande(s, j, True, [])
    return p.conv(a, True) + P.sans_marqueurs(op).strip() + p.conv(b, True) + P.GRAND, j


@pour('prescript')
def _prescript(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    b, j = P.lire_arg(s, j)
    c, j = P.lire_arg(s, j)
    t = ''.join(x + P.paren(p.maths(y)) for x, y in (('^', a), ('_', b)) if y.strip())
    return t + ' ' + p.maths(c), j


@pour('not')
def _not(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    t = P.sans_marqueurs(p.conv(a, True)).strip()
    neg = {'in': ' notin ', '=': '!=', 'subset': ' nsubset ', 'exists': ' nexists ', '|': ' ne divise pas ', '//': ' non // ',
           '<=': ' non <= ', '=>': ' n\'implique pas '}
    return neg.get(t, f' non {t} '), j


@pour('xrightarrow', 'xleftarrow')
def _xfleche(p, s, j, nom, etoile, maths, out):
    o, j = P.lire_opt(s, j)
    a, j = P.lire_arg(s, j)
    haut, bas = p.maths(a), p.maths(o or '')
    if nom == 'xleftarrow':
        return ('<-(' + ', '.join(filter(None, (haut, bas))) + ')-' if haut or bas else '<-'), j
    t = f'-({haut})->' if haut else '->'
    return t + (P.QUAND + bas + P.QUAND if bas else ''), j


@pour('bordermatrix', 'pmatrix', 'matrix', 'cases')
def _plain(p, s, j, nom, etoile, maths, out):
    k = P.sauter_blancs(s, j)
    if s[k:k + 1] != '{' or not maths:
        return None
    a, j = P.lire_arg(s, j)
    if nom == 'cases':
        return p.alignement(a, 'cases', True), j
    if nom == 'bordermatrix':
        return P.LIGNE + p.matrice(a, '').strip(P.LIGNE) + P.LIGNE, j
    return p.matrice(a, '( )' if nom == 'pmatrix' else ''), j


@pour('overunderset')
def _overunder(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    b, j = P.lire_arg(s, j)
    c, j = P.lire_arg(s, j)
    return p.maths(c) + '^' + P.paren(p.maths(a)) + '_' + P.paren(p.maths(b)), j


# --- physics
@pour('dv', 'pdv', 'fdv', 'derivative')
def _derivee(p, s, j, nom, etoile, maths, out):
    o, j = P.lire_opt(s, j)
    v = []
    while len(v) < (3 if nom == 'pdv' else 2) and s[P.sauter_blancs(s, j):][:1] == '{':
        a, j = P.lire_arg(s, j)
        v.append(p.maths(a))
    if not v:
        return None
    d = 'δ' if nom == 'fdv' else 'd'
    f = v[0] if len(v) > 1 else ''
    f = f if P.simple(f) else f'({f})'
    n = '^' + P.paren(p.maths(o)) if o else ''
    if len(v) == 3:
        return f'{d}^2{f}/({d}{v[1]}{d}{v[2]})', j
    t = f'{d}{n}{f}/{d}{v[-1]}{n}'
    return (t if f else f'({t})'), j


@pour('dd')
def _dd(p, s, j, nom, etoile, maths, out):
    o, j = P.lire_opt(s, j)
    return 'd' + ('^' + p.maths(o) if o else ''), j


@pour('eval')
def _eval(p, s, j, nom, etoile, maths, out):
    if s[j:j + 1] != '{':
        return None
    a, j = P.lire_arg(s, j)
    return p.maths(a) + '|', j


@pour('mqty', 'pmqty', 'bmqty', 'vmqty', 'smqty', 'mdet')
def _mqty(p, s, j, nom, etoile, maths, out):
    c = s[j:j + 1]
    fin = {'(': ')', '[': ']', '|': '|', '{': '}'}.get(c)
    if not fin:
        return None
    if c == '{':
        a, j = P.lire_arg(s, j)
    else:
        k = s.find(fin, j + 1)
        if k < 0:
            return None
        a, j = s[j + 1:k], k + 1
    val = {'pmqty': '( )', 'bmqty': '[ ]', 'vmqty': '| |', 'mdet': '| |'}.get(nom, '' if c == '{' else c + ' ' + fin)
    return p.matrice(a, val), j


@pour('bra', 'ket', 'braket', 'ev', 'expval')
def _bra(p, s, j, nom, etoile, maths, out):
    v = []
    while len(v) < (1 if nom in ('bra', 'ket') else 2) and s[j:j + 1] == '{':
        a, j = P.lire_arg(s, j)
        v.append(p.maths(a))
    if not v:
        return None
    if nom == 'bra':
        m = re.compile(r'\s*\\ket\*?(?=\{)').match(s, j)
        if m:
            b, j = P.lire_arg(s, m.end())
            return f'<{v[0]}|{p.maths(b)}>', j
        return f'<{v[0]}|', j
    if nom == 'ket':
        return f'|{v[0]}>', j
    if nom == 'braket':
        return f'<{v[0]}>' if len(v) == 1 else f'<{v[0]}|{v[1]}>', j
    return (f'<{v[0]}>' if len(v) == 1 else f'<{v[1]}|{v[0]}|{v[1]}>'), j


# --- siunitx, mhchem
@pour('SI', 'si', 'qty', 'unit', 'num', 'ang', 'SIrange', 'qtyrange', 'numrange', 'SIlist', 'qtylist', 'numlist', 'np', 'numprint', 'nombre')
def _unites(p, s, j, nom, etoile, maths, out):
    k = P.sauter_blancs(s, j)
    if nom == 'qty' and s[k:k + 1] not in ('{', '['):
        return '', j             # physics : \qty(...)
    o, k = P.lire_opt(s, j)
    if s[P.sauter_blancs(s, k):][:1] != '{':
        return ('', j) if nom == 'qty' else None
    a, k = P.lire_arg(s, k)
    if nom == 'qty' and s[P.sauter_blancs(s, k):][:1] not in ('{', '['):
        return '{' + p.maths(a) + '}', k      # physics : \qty{...}
    if nom in ('num', 'nombre'):
        return nombre(p, a), k
    if nom in ('np', 'numprint'):
        return valeur_unite(nombre(p, a), P.sans_marqueurs(p.conv(o or '', True)).strip()), k
    if nom in ('si', 'unit'):
        return unite(p, a), k
    if nom == 'ang':
        return ''.join(nombre(p, x) + y for x, y in zip(a.split(';'), ('°', "'", "''")) if x.strip()), k
    if nom.endswith('list'):
        vals = [nombre(p, x) for x in a.split(';')]
        t = ', '.join(vals[:-1]) + ' et ' + vals[-1] if len(vals) > 1 else vals[0]
    elif nom.endswith('range'):
        b, k = P.lire_arg(s, k)
        t = nombre(p, a) + ' à ' + nombre(p, b)
    else:
        t = nombre(p, a)
    if nom.startswith('num'):
        return t, k
    _, k = P.lire_opt(s, k)
    u, k = P.lire_arg(s, k)
    return valeur_unite(t, unite(p, u)), k


@pour('DeclareSIUnit')
def _siunit(p, s, j, nom, etoile, maths, out):
    _, j = P.lire_opt(s, j)
    a, j = P.lire_arg(s, j)
    b, j = P.lire_arg(s, j)
    p.unites[a.strip().lstrip('\\')] = b
    return '', j


@pour('ce', 'cf')
def _ce(p, s, j, nom, etoile, maths, out):
    if s[j:j + 1] != '{':
        return None
    a, j = P.lire_arg(s, j)
    return chimie(p, a), j


# --- boîtes et glossaires
@pour('sbox', 'savebox')
def _sbox(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    j = sauter_options(s, sauter_dessin(s, j) if s[j:j + 1] == '(' else j)
    b, j = P.lire_arg(s, j)
    p.boites[a.strip()] = b
    return '', j


@pour('usebox')
def _usebox(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    return p.conv(p.boites.get(a.strip(), ''), maths), j


@pour('newglossaryentry', 'newacronym')
def _glossaire(p, s, j, nom, etoile, maths, out):
    _, j = P.lire_opt(s, j)
    a, j = P.lire_arg(s, j)
    b, j = P.lire_arg(s, j)
    if nom == 'newacronym':
        c, j = P.lire_arg(s, j)
        p.glossaire[a.strip()] = (b, c)
    else:
        p.glossaire[a.strip()] = (dict(options(b)).get('name', a),) * 2
    return '', j


@pour('gls', 'Gls', 'glspl', 'ac', 'acrshort', 'acrlong')
def _gls(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    v = p.glossaire.get(a.strip(), (a, a))
    return p.conv(v[1] if nom == 'acrlong' else v[0], maths), j


# --- texte
@pour('MakeUppercase', 'uppercase', 'MakeTextUppercase', 'MakeLowercase', 'lowercase')
def _casse(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    t = p.conv(a, maths)
    return (t.lower() if 'ower' in nom else t.upper()), j


@pour('romannumeral')
def _romain(p, s, j, nom, etoile, maths, out):
    m = re.compile(r'\s*(\d+) ?').match(s, j)
    return (P.romain(int(m.group(1))), m.end()) if m else ('', j)


@pour('symbol', 'char')
def _symbole(p, s, j, nom, etoile, maths, out):
    m = re.compile(r"\s*(\{)?\s*(?:(\d+)|'([0-7]+)|\"([0-9A-Fa-f]+)|`\\?(.))\s*(?(1)\})").match(s, j)
    if not m:
        return '', j
    n = int(m.group(2)) if m.group(2) else int(m.group(3), 8) if m.group(3) else int(m.group(4), 16) if m.group(4) else ord(m.group(5))
    return (P.proteger(chr(n), True) if 32 <= n < 0xD800 else ''), m.end()


@pour('ding')
def _ding(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    n = int(a) if a.strip().isdigit() else 0
    if 33 <= n <= 126:
        return chr(0x2700 + n - 32), j
    for d, f, base in ((161, 167, 0x2761), (172, 181, 0x2460), (182, 191, 0x2776), (192, 201, 0x2780), (202, 211, 0x278A),
                       (212, 212, 0x2794), (216, 254, 0x2798)):
        if d <= n <= f:
            return chr(base + n - d), j
    return '•', j


@pour('textsuperscript', 'up', 'textsubscript', 'fup')
def _exposant(p, s, j, nom, etoile, maths, out):
    a, j = P.lire_arg(s, j)
    t = p.conv(a, False).strip()
    nu = P.restaurer(P.sans_marqueurs(t))
    if nom != 'textsubscript' and re.fullmatch(r'(?:er|re|ers|res|e|è|ère|es|ème|nd|nde|nds|o|os|os?|st|th|rd|[A-Za-z]{2,4}|[®©™°])\.?', nu):
        return t, j              # 1er, 2e, Mme
    return ('_' if nom == 'textsubscript' else '^') + P.paren(t), j


@pour('lettrine')
def _lettrine(p, s, j, nom, etoile, maths, out):
    _, j = P.lire_opt(s, j)
    a, j = P.lire_arg(s, j)
    b, j = P.lire_arg(s, j)
    return p.conv(a, False) + p.conv(b, False), j


@pour('multirow')
def _multirow(p, s, j, nom, etoile, maths, out):
    for _ in range(3):
        j = sauter_options(s, j)
        a, j = P.lire_arg(s, j)
    return p.conv(a, maths), j


@pour('the', 'numexpr', 'dimexpr')
def _the(p, s, j, nom, etoile, maths, out):
    m = re.compile(r'\s*\\value\s*\{([^}]*)\}').match(s, j)
    if m:
        return str(p.compteurs['c:' + m.group(1).strip()]), m.end()
    m = re.compile(r'\s*(?:\\(?:dimexpr|numexpr)[^\n{}$]*?\\relax|\\[A-Za-z@]+)').match(s, j)
    return '', m.end() if m else j


@pour('question')
def _question(p, s, j, nom, etoile, maths, out):
    if not p.listes:
        return None
    o, j = P.lire_opt(s, j)
    t, _ = p.item('', 0)
    return t + (f'({o.strip()} point{"s" if o.strip() not in ("1", "0") else ""}) ' if o else ''), j


@pour('part')
def _part(p, s, j, nom, etoile, maths, out):
    if p.listes and s[P.sauter_blancs(s, j):][:1] != '{':     # classe exam : \begin{parts} \part ...
        return _question(p, s, j, nom, etoile, maths, out)
    return None


@pour('appendix')
def _appendix(p, s, j, nom, etoile, maths, out):
    p.annexe = True
    p.compteurs['s:chapter' if p.compteurs['s:chapter'] else 's:section'] = 0
    return '', j


@pour('includegraphics')
def _image(p, s, j, nom, etoile, maths, out):
    if nom in p.perso.cmd:
        return None
    o, j = P.lire_opt(s, j)
    j = sauter_options(s, j)
    _, j = P.lire_arg(s, j)
    alt = dict(options(o or '')).get('alt')
    return (f'[Image: {p.conv(alt, False).strip()}]' if alt else '[Image]'), j


# --- dessins et boucles
@pour('tikz')
def _tikz(p, s, j, nom, etoile, maths, out):
    _, j = P.lire_opt(s, j)
    k = P.sauter_blancs(s, j)
    if s[k:k + 1] == '{':
        return '[Figure]', P.fin_accolade(s, k)
    prof = 0
    for q in range(k, len(s)):
        prof += {'{': 1, '}': -1}.get(s[q], 0)
        if s[q] == ';' and prof <= 0:
            return '[Figure]', q + 1
        if prof < 0 or s.startswith('\n\n', q):
            return '[Figure]', q
    return '[Figure]', len(s)


@pour('pspicture')
def _pspicture(p, s, j, nom, etoile, maths, out):
    k = s.find('\\endpspicture', j)
    return P.LIGNE + '[Figure]' + P.LIGNE, (k + 13 if k > 0 else sauter_dessin(s, j))


@pour('foreach', 'multido')
def _boucle(p, s, j, nom, etoile, maths, out):
    if nom == 'multido':
        a, j = P.lire_arg(s, j)
        n, j = P.lire_arg(s, j)
        corps, j = P.lire_arg(s, j)
        m = re.match(r'\s*\\([A-Za-z]+)\s*=\s*(-?\d+)\s*\+\s*(-?\d+)', a)
        if not m or not n.strip().isdigit():
            return '', j
        v = [str(int(m.group(2)) + k * int(m.group(3))) for k in range(min(int(n), 50))]
        var = m.group(1)
    else:
        m = re.compile(r'\s*\\([A-Za-z]+)\s*(?:\[[^\]]*\])?\s*in\s*').match(s, j)
        if not m:
            return '', j
        var = m.group(1)
        a, j = P.lire_arg(s, m.end())
        corps, j = P.lire_arg(s, j)
        v = [x.strip() for x in virgules(a)]
        if '...' in v and v.index('...') > 0 and v.index('...') + 1 < len(v):
            q = v.index('...')
            if v[q - 1].lstrip('-').isdigit() and v[q + 1].lstrip('-').isdigit():
                pas = int(v[q - 1]) - int(v[q - 2]) if q > 1 and v[q - 2].lstrip('-').isdigit() else 1
                v = v[:q] + [str(x) for x in range(int(v[q - 1]) + (pas or 1), int(v[q + 1]) + (1 if pas > 0 else -1), pas or 1)][:50]
    res = []
    ancien = p.doc_cmd.get(var)
    for x in v[:60]:
        p.doc_cmd[var] = (0, None, x)
        res.append(p.conv(corps, maths))
    if ancien:
        p.doc_cmd[var] = ancien
    else:
        p.doc_cmd.pop(var, None)
    return ''.join(res), j


@pour('MoveEqLeft')
def _move(p, s, j, nom, etoile, maths, out):
    return '', sauter_options(s, j)


@pour('unskip')
def _unskip(p, s, j, nom, etoile, maths, out):
    return '', j


def condition_tex(p, s, j, nom, maths):
    r"""\ifprof .. \else .. \fi : garde la bonne branche. None si on ne sait pas évaluer."""
    if nom == 'iftrue':
        v = True
    elif nom == 'iffalse':
        v = False
    elif nom == 'ifmmode':
        v = maths
    elif nom in ('ifnum', 'ifodd'):
        m = re.compile(r'\s*(-?\d+|\\value\s*\{[^}]*\})\s*' + (r'([<>=])\s*(-?\d+|\\value\s*\{[^}]*\})' if nom == 'ifnum' else '()()')).match(s, j)
        if not m:
            return None
        a = p.nombre(m.group(1))
        b = p.nombre(m.group(3)) if nom == 'ifnum' else 0
        v = {'<': a < b, '>': a > b, '=': a == b}[m.group(2)] if nom == 'ifnum' else a % 2 == 1
        j = m.end()
    elif nom[2:] in p.conditions and nom not in CONDITIONS_TEX:
        v = p.conditions[nom[2:]]
        _conditions_doc.add(nom)
    else:
        return None
    r = branche(s, j)
    if r is None:
        return '', j
    return p.conv(r[0] if v else r[1], maths), r[2]


# ---------------------------------------------------------------- environnements

def environnement(p, nom, contenu, maths):
    if nom == 'mdcode':
        return P.LIGNE + contenu.replace('\n', P.LIGNE) + P.LIGNE
    if nom == 'mdtable':
        rangees = [[re.sub(r'\s+', ' ', P.sans_marqueurs(p.conv(c, False)).replace(P.SAUT, ' ').replace(P.LIGNE, ' ')).strip()
                    for c in l] for l in P.decouper(contenu)]
        return P.LIGNE + P.LIGNE.join(p.opt('separateur_tableau').join(r) for r in rangees if any(r)) + P.LIGNE
    if nom == 'mdencadre':
        return p.boite(contenu, '{}')
    if nom == 'mdcitation' and nom not in p.base.env:
        return P.LIGNE + 'Citation: ' + p.conv(contenu, False).strip(' \n' + P.LIGNE) + P.LIGNE
    if nom in ('tikzpicture', 'tikzpicture*'):
        t = tableau_signes(p, contenu)
        if t:
            return t
        return None
    if nom == 'thebibliography':
        _, k = P.lire_arg(contenu, 0)
        return P.LIGNE + 'Bibliographie' + P.LIGNE + p.conv(contenu[k:], False) + P.LIGNE
    if nom in ('frame', 'slide') and (p.regle_env(nom) or ('', ('',)))[1][0] == 'boite':
        k = 0
        while True:
            m = P.RE_COUCHE.match(contenu, k)
            q = m.end() if m else sauter_options(contenu, k)
            if q == k:
                break
            k = q
        titre = ''
        for _ in range(2):
            q = P.sauter_blancs(contenu, k)
            if contenu[q:q + 1] == '{':
                a, k = P.lire_arg(contenu, q)
                titre += P.LIGNE + p.conv(a, False).replace(P.LIGNE, ' ').strip()
        return titre + P.LIGNE + p.conv(contenu[k:], False) + P.LIGNE
    if nom == 'list':
        lab, k = P.lire_arg(contenu, 0)
        dec, k = P.lire_arg(contenu, k)
        m = re.search(r'\\usecounter\s*\{([^}]*)\}', dec)
        if m and lab.strip():
            p.listes.append(['enumerate', 'c:enumlist', {'compteur': m.group(1).strip(), 'label': lab}])
            p.compteurs['c:enumlist'] = 0
        else:
            p.listes.append(['itemize', 'c:enumlist', {}])
        try:
            return P.LIGNE + p.conv(contenu[k:], False) + P.LIGNE
        finally:
            p.listes.pop()
    if nom == 'lrbox':
        a, k = P.lire_arg(contenu, 0)
        p.boites[a.strip()] = contenu[k:]
        return ''
    if nom == 'tabbing':
        t = re.sub(r"\\[=>](?![A-Za-z])", ' ~', contenu)
        t = re.sub(r"\\[+\-<'`](?![A-Za-z])", '', t)
        t = re.sub(r"\\a(['`=])", r'\\\1', t)
        lignes = []
        for l in re.split(r'\\\\(?:\[[^\]]*\])?|(\\kill)(?![A-Za-z])', t):
            if l == '\\kill':
                lignes.pop()
            elif l is not None:
                lignes.append(l)
        return P.LIGNE + P.LIGNE.join(p.conv(' '.join(l.split()), False) for l in lignes) + P.LIGNE
    if nom == 'CD':
        t = re.sub(r'@(>|<)([^@]*?)\1([^@]*?)\1', lambda m: ('\\xrightarrow' if m.group(1) == '>' else '\\xleftarrow') + '[' + m.group(3) + ']{' + m.group(2) + '}', contenu)
        t = re.sub(r'@([VA])([^@]*?)\1([^@]*?)\1', lambda m: ('\\downarrow ' if m.group(1) == 'V' else '\\uparrow ') + '{' + m.group(2) + ' ' + m.group(3) + '}\\quad ', t)
        t = t.replace('@=', '=').replace('@|', '\\Vert ').replace('@.', '\\quad ')
        return P.LIGNE + P.LIGNE.join(p.maths(''.join(l)) for l in P.decouper(t)) + P.LIGNE
    if nom == 'empheq':
        _, k = P.lire_opt(contenu, 0)
        a, k = P.lire_arg(contenu, k)
        return p.conv('\\begin{' + a.split('=')[0] + '}' + contenu[k:] + '\\end{' + a.split('=')[0] + '}', maths)
    r = p.doc_thm.get(nom)
    if r and r[0] == 'tcbthm':
        o, k = P.lire_opt(contenu, 0)
        t, k = P.lire_arg(contenu, k)
        lab, k = P.lire_arg(contenu, k)
        return p.enonce('thm', r[1], ('[' + t + ']' if t.strip() else '') + ('\\label{' + lab + '}' if lab.strip() else '') + contenu[k:])
    return None
