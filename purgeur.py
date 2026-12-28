#!/usr/bin/env python3
"""Purgeur LaTeX et Markdown -> texte linéaire lisible au lecteur d'écran.

Usage :
  python purgeur.py FICHIER.tex            écrit FICHIER.txt à côté (n'écrase jamais sans --ecraser)
  python purgeur.py COURS.md               même chose pour le Markdown (avec ou sans LaTeX dedans)
  python purgeur.py DOSSIER                convertit tous les .tex et .md du dossier et sous-dossiers
  python purgeur.py X.tex -o sortie.txt    sortie choisie
  python purgeur.py X.tex --ecran          affiche le résultat au lieu d'écrire
  python purgeur.py DOSSIER --comparer     compare avec les .txt existants (pourcentage), n'écrit rien
  python purgeur.py DOSSIER --ecraser      autorise le remplacement des .txt existants

Règles : regles.txt (base) puis macros-perso.txt (prioritaire). Voir l'en-tête de regles.txt.
"""
import argparse
import collections
import difflib
import re
import sys
import unicodedata
from pathlib import Path

sys.modules.setdefault('purgeur', sys.modules[__name__])
import modules_latex as ml  # noqa: E402 (utilise ce module)
from lecteur_md import proteger, restaurer, vers_latex

ICI = Path(__file__).resolve().parent

# Marqueurs internes, résolus à la fin (finaliser)
SOUPLE = '\x01'   # espace seulement entre deux lettres
FONC = '\x02'     # fin d'un nom de fonction (sup, max...) : rien, mais permet sup_(..) suivi d'espace
CELLULE = '\x03'  # espace si les deux voisins sont alphanumériques
GRAND = '\x04'    # après sum/int/lim et leurs bornes : espace avant ce qui suit
LIGNE = '\x05'    # retour à la ligne forcé
SAUT = '\x06'     # retour à la ligne du source : gardé après . : ; ! ? sinon espace
QUAND = '\x07'    # encadre la condition d'un \underset sous une flèche
VIRGULE = '\x08'  # {,} : virgule collée (28{,}000, 3{,}5)
ESPACEMENTS = SOUPLE + FONC + CELLULE + GRAND

ACCENTS = {"'": '\u0301', '`': '\u0300', '^': '\u0302', '"': '\u0308', '~': '\u0303',
           '=': '\u0304', '.': '\u0307', 'c': '\u0327', 'u': '\u0306', 'v': '\u030c',
           'H': '\u030b', 'k': '\u0328', 'r': '\u030a', 'd': '\u0323', 'b': '\u0331'}

# Arguments absorbés quand ces commandes servent d'exposant/indice (x^\frac12)
ARITE_SCRIPT = {'frac': 2, 'dfrac': 2, 'tfrac': 2, 'binom': 2, 'dbinom': 2, 'sqrt': 1,
                'mathbb': 1, 'mathcal': 1, 'mathrm': 1, 'text': 1, 'overline': 1, 'bar': 1}

TYPES_ENV = ('thm', 'thm*', 'preuve', 'exo', 'transparent', 'supprime', 'liste',
             'matrice', 'maths', 'tableau', 'verbatim', 'boite')

EXTENSIONS_MD = ('.md', '.markdown', '.mdown', '.mkd', '.mmd', '.qmd', '.rmd')
EXTENSIONS_TEX = ('.tex', '.ltx', '.latex')

OPTIONS = {   # nom -> (valeur par défaut, valeurs possibles ou None)
    'titres_numerotes': ('auto', ('auto', 'oui', 'non')),
    'suite_alignement': ('coller', ('coller', 'ligne')),
    'fractions': ('strictes', ('strictes', 'compactes')),
    'retours_md': ('majuscule', ('majuscule', 'tous', 'phrase')),
    'puce1': ('—', None),
    'puce2': ('•', None),
    'separateur_tableau': ('|', None),
}


# ---------------------------------------------------------------- règles

class Regles:
    """Correspondances lues dans regles.txt / macros-perso.txt."""

    def __init__(self):
        self.cmd = {}   # nom -> (arite, mode, modele) ; mode : lit | tex | mot | fonc | grand | bloc
        self.env = {}   # nom -> (type, valeur)
        self.options = {}      # option nom = valeur
        self.conditions = {}   # condition prof = vrai (pour \\ifprof ... \\else ... \\fi)

    def option(self, nom, val):
        if nom not in OPTIONS:
            raise ValueError(f'option inconnue : {nom} (possibles : {", ".join(OPTIONS)})')
        permis = OPTIONS[nom][1]
        if permis and val not in permis:
            raise ValueError(f'option {nom} : valeur {val!r} refusée (possibles : {", ".join(permis)})')
        self.options[nom] = val

    def charger(self, chemin):
        if not chemin.exists():
            return
        for n, ligne in enumerate(chemin.read_text(encoding='utf-8-sig').splitlines(), 1):
            l = ligne.strip()
            if not l or l.startswith('#'):
                continue
            try:
                self._ligne(l)
            except ValueError as e:
                print(f'{chemin.name} ligne {n} ignorée : {e}', file=sys.stderr)

    def _ligne(self, l):
        mot, _, reste = l.partition(' ')
        if mot in ('option', 'condition'):
            nom, egal, val = reste.partition('=')
            if not egal:
                raise ValueError(f'format attendu : {mot} nom = valeur')
            if mot == 'option':
                self.option(nom.strip(), val.strip())
            else:
                self.conditions[nom.strip()] = val.strip().lower() in ('vrai', 'oui', 'true', '1')
            return
        if mot in TYPES_ENV:
            nom, _, val = reste.partition('=')
            self.env[nom.strip()] = (mot, val.strip())
            return
        mode = 'lit'
        if mot in ('mot', 'fonction', 'grand', 'bloc', 'dessin'):
            mode = {'fonction': 'fonc'}.get(mot, mot)
            l = reste.strip()
        m = re.match(r'\\([A-Za-z@]+|.)(?:\[(\d|[mo]+)\])?\s*(:=|=)\s?(.*)$', l)
        if not m:
            raise ValueError('format attendu : \\nom[n] = texte   ou   \\nom[n] := latex')
        nom, arite, op, modele = m.group(1), m.group(2) or '0', m.group(3), m.group(4)
        if arite.isdigit():
            arite = int(arite)   # sinon signature : m = argument, o = [option] à sauter
        if op == ':=' and mode == 'lit':
            mode = 'tex'
        if mode == 'bloc' and not m.group(2):
            arite = 1   # un encadré prend toujours son contenu en argument
        if mode != 'tex':
            modele = modele.replace('{ESPACE}', ' ').replace('{NL}', LIGNE).replace('{JOINT}', CELLULE)
        else:
            modele = modele.replace('{ESPACE}', '~').replace('{NL}', '\n\n')
        self.cmd[nom] = (arite, mode, modele)


# ---------------------------------------------------------------- lecture bas niveau

def fin_accolade(s, i):
    """s[i] == '{' ; indice juste après l'accolade fermante correspondante."""
    prof, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == '\\':
            i += 2
            continue
        if c == '{':
            prof += 1
        elif c == '}':
            prof -= 1
            if prof == 0:
                return i + 1
        i += 1
    return n


def sauter_blancs(s, i):
    n = len(s)
    while i < n and s[i] in ' \t\r\n':
        if s[i] == '\n' and re.match(r'\n[ \t\r]*\n', s[i:i + 40]):
            break   # ne traverse pas un changement de paragraphe
        i += 1
    return i


def lire_nom(s, i):
    """s[i] == '\\' ; renvoie (nom, indice après)."""
    j = i + 1
    if j < len(s) and (s[j].isalpha() or s[j] == '@'):
        while j < len(s) and (s[j].isalpha() or s[j] == '@'):
            j += 1
        return s[i + 1:j], j
    return s[i + 1:j + 1], j + 1


def lire_arg(s, i):
    """Argument obligatoire : {groupe}, \\commande ou caractère. Renvoie (texte, indice)."""
    i = sauter_blancs(s, i)
    if i >= len(s):
        return '', i
    if s[i] == '{':
        j = fin_accolade(s, i)
        return s[i + 1:j - 1], j
    if s[i] == '\\':
        _, j = lire_nom(s, i)
        return s[i:j], j
    return s[i], i + 1


def lire_opt(s, i):
    """Argument optionnel [..]. Renvoie (texte|None, indice)."""
    j = sauter_blancs(s, i)
    if j >= len(s) or s[j] != '[':
        return None, i
    prof, k = 0, j + 1
    while k < len(s):
        c = s[k]
        if c == '\\':
            k += 2
            continue
        if c == '{':
            prof += 1
        elif c == '}':
            prof -= 1
        elif c == ']' and prof == 0:
            return s[j + 1:k], k + 1
        k += 1
    return None, i


def fin_env(s, i, nom):
    """Cherche le \\end{nom} correspondant. Renvoie (début du \\end, indice après)."""
    motif = re.compile(r'\\(begin|end)\s*\{' + re.escape(nom) + r'\}')
    prof = 1
    for m in motif.finditer(s, i):
        prof += 1 if m.group(1) == 'begin' else -1
        if prof == 0:
            return m.start(), m.end()
    return len(s), len(s)


DIMENSION = (r'[-+]?\s*(?:\d+[.,]?\d*|[.,]\d+)?\s*(?:true\s*)?(?:pt|mm|cm|in|ex|em|bp|pc|dd|cc|sp|mu|fill?l?|\\[A-Za-z@]+)(?![A-Za-z])')
RE_DIMENSION = re.compile(r'\s*=?\s*' + DIMENSION + r'(?:\s*(?:plus|minus)\s*' + DIMENSION + r')*')
RE_VALEUR = re.compile(r'\s*=\s*(?:' + DIMENSION + r'(?:\s*(?:plus|minus)\s*' + DIMENSION + r')*|[-+]?\d+)')
RE_OPT_DIM = re.compile(r'\*?(?:\s*\[\s*' + DIMENSION + r'\s*\])?')
RE_SUITE = re.compile(r'\s*(?:[^\w\s(\[{|]|\\|(?:equiv|approx|sim|in|notin|subset|inter|U|et|ou|si|car|donc)\b)')
RE_ATTENTE = re.compile(r'(?:[^\w\s)\]}|.;!\'°]|\b(?:equiv|approx|sim|in|et|ou))\s*$')
RE_LISTE = re.compile(r'\s*(?:et|ou|and|or)\s*\$?\d+(?!,?\d)')
RE_BLANC_FIN = re.compile(r'[ \t]*(\r?\n|$)')
RE_COUCHE = re.compile(r'<(?=[^<>\n]*[\d+])[\d\-+.,| a-z:@()]*>')   # couches Beamer <1->, <+->, <handout:0>
RE_LONGUEUR = re.compile(r'(?:sep|skip|width|height|depth|indent|margin\w*|factor|penalty|length|rule|spread|jot|offset|badness|tolerance|fuzz|day|month|year)$')


MOTS_COURTS = set('et ou si de du un une le la les est sont car donc or alors avec pour tel que qui par sur dans des on il ie and for if then with is the'.split())
PAS_DES_MOTS = set('sinh cosh tanh arcsin arccos arctan sqrt ceil floor argmin argmax'.split())


def est_mot(m):
    m = m.lower()
    return m in MOTS_COURTS or len(m) >= 4 and m not in PAS_DES_MOTS


def mot_francais(s, i):
    """Un vrai mot (et, donc, solution) commence-t-il en s[i] ?"""
    m = re.compile(r'[^\W\d_]+').match(s, i)
    return bool(m) and est_mot(m.group(0))


def mot_francais_avant(s, i):
    m = re.search(r'(?<![\\A-Za-z])[^\W\d_]+$', s[max(0, i - 25):i])
    return bool(m) and est_mot(m.group(0))


def fin_dollar(s, i):
    """s[i] juste après un $ ouvrant : indice du $ fermant (ignore ceux de \\text{si $n$ pair})."""
    prof, k, secours = 0, i, -1
    while k < len(s):
        c = s[k]
        if c == '\\':
            k += 2
            continue
        if c == '{':
            prof += 1
        elif c == '}':
            prof -= 1
        elif c == '$':
            if prof <= 0:
                return k
            secours = k if secours < 0 else secours
        k += 1
    return secours if secours >= 0 else len(s)


def decouper(s):
    """Contenu tabulaire -> liste de lignes (\\\\ ou \\cr), chaque ligne = liste de cellules (&)."""
    lignes, cellules, courant = [], [], []
    prof, i, n = 0, 0, len(s)
    while i < n:
        c = s[i]
        if c == '\\':
            nom, j = lire_nom(s, i)
            if nom in ('\\', 'cr', 'tabularnewline', 'crcr') and prof == 0:
                cellules.append(''.join(courant)); courant = []
                lignes.append(cellules); cellules = []
                i = RE_OPT_DIM.match(s, j).end()   # \\\\*[2mm], mais pas \\\\ [a,b]
                continue
            if nom == 'begin':
                prof += 1
            elif nom == 'end':
                prof -= 1
            courant.append(s[i:j]); i = j
            continue
        if c == '{':
            prof += 1
        elif c == '}':
            prof -= 1
        elif c == '&' and prof == 0:
            cellules.append(''.join(courant)); courant = []
            i += 1
            continue
        courant.append(c)
        i += 1
    cellules.append(''.join(courant))
    lignes.append(cellules)
    if len(lignes) > 1 and all(not x.strip() for x in lignes[-1]):
        lignes.pop()
    return lignes


def sans_marqueurs(t):
    return re.sub('[' + ESPACEMENTS + ']', '', t)


def simple(t):
    """Vrai si t se lit sans ambiguïté sans parenthèses (pas d'opérateur au premier niveau)."""
    t = sans_marqueurs(t).strip()
    if len(t) <= 1:
        return True
    if t.startswith('-'):
        t = t[1:]
    prof = 0
    for c in t:
        if c in '([{':
            prof += 1
        elif c in ')]}':
            prof -= 1
        elif prof == 0 and c in ' +-=<>,/:;±':
            return False
    return True


def paren(t):
    t = t.strip()
    return t if simple(t) else f'({t})'


def denominateur(t, connus):   # connus=None : style compact, 1/2n
    """Comme paren, mais entoure aussi les produits : 1/(2n), 1/(2sqrt(3)), dx/dt."""
    t = t.strip()
    if not simple(t):
        return f'({t})'
    u = sans_marqueurs(t)
    if len(u) <= 1 or connus is None or not u.isprintable():
        return t
    m = re.match(r"-?(?:[\d.,]+|[^\W\d_]+|(?=[(\[|{]))", u)
    if not m:
        return t
    mot, k = m.group(0).lstrip('-'), m.end()
    if len(mot) > 1 and mot.isalpha() and mot not in connus and not (mot[0] == 'd' and (len(mot) == 2 or mot[1:] in connus)):
        return f'({t})'
    fonction = mot in connus and len(mot) > 1
    while k < len(u):       # suites permises : indices, exposants, primes, !, (arguments)
        c = u[k]
        if c in "'!°%":
            k += 1
        elif c in '^_':
            k += 1
            if u[k:k + 1] in ('(', '{', '['):
                k = fin_paire(u, k)
            else:
                k = re.compile(r'-?(?:\d+|[^\W\d_]+|.)?').match(u, k).end()
        elif c in '([|{' and (k == 0 or (c == '(' and mot.isalpha()) or (c == '[' and mot == 'sqrt')):
            k = fin_paire(u, k)
        elif fonction and k == m.end():     # lnx, cos2
            k = re.compile(r'\d+|[^\W\d_]+|').match(u, k).end()
            if k == m.end():
                return f'({t})'
        else:
            return f'({t})'
    return t


def fin_paire(u, k):
    ouvre = u[k]
    ferme = {'(': ')', '[': ']', '{': '}', '|': '|'}[ouvre]
    prof = 0
    for q in range(k, len(u)):
        if u[q] == ouvre and not (ouvre == '|' and prof):
            prof += 1
        elif u[q] == ferme:
            prof -= 1
            if prof == 0:
                return q + 1
    return len(u)


# ---------------------------------------------------------------- convertisseur

class Purgeur:
    def __init__(self, regles, perso, dossier=Path('.')):
        self.base = regles
        self.perso = perso
        self.doc_cmd = {}   # \newcommand du document : nom -> (arite, defaut, corps)
        self.doc_env = {}   # \newenvironment : nom -> (arite, defaut, debut, fin)
        self.doc_thm = {}   # \newtheorem : nom -> (type, titre)
        self.dossier = dossier
        self.inconnues = collections.Counter()
        self.compteurs = collections.Counter()
        self.dernier_num = ''
        self.titre = None
        self.profondeur = 0
        self.listes = []           # pile [type, compteur]
        self.mode_td = False       # fichier d'exercices : sections non numérotées
        self.dernier_delim = ''
        self.markdown = False
        self.budget = 3_000_000
        self.conditions = {**regles.conditions, **perso.conditions}
        self.labels = {}          # étiquette -> numéro, rempli par un premier passage
        self.nouveaux_labels = {}
        self.refs = []            # étiquettes citées
        self.numero_courant = ''
        self.biblio = {}
        self.boites = {}          # \\sbox, \\savebox
        self.glossaire = {}
        self.masque = set()       # définitions du document ignorées le temps d'un \\let
        self.annexe = False
        self.format_listes = {}   # \\setlist[enumerate]{label=...}
        self.reprise = {}         # enumitem resume
        self.unites = {}          # \\DeclareSIUnit
        self.connus = {v[2] for t in (regles, perso) for v in t.cmd.values() if v[2].isalpha()} | {'sqrt'}

    def opt(self, nom):
        for t in (self.perso, self.base):
            if nom in t.options:
                return t.options[nom]
        return OPTIONS[nom][0]

    # --- tables (perso > document > base)
    def regle_cmd(self, nom):
        doc = self.doc_cmd.get(nom) if nom not in self.masque else None
        if nom in self.perso.cmd:
            # une macro du document qui n'a pas le même nombre d'arguments est une autre macro
            r = self.perso.cmd[nom]
            if doc is None or not isinstance(doc[0], int) or doc[0] - (doc[1] is not None) == ml.nb_args(r[0]):
                return ('regle', r)
        if doc is not None:
            return ('doc', doc)
        if nom in self.base.cmd:
            return ('regle', self.base.cmd[nom])
        return None

    def regle_env(self, nom):
        for table in (self.perso.env, None, self.base.env):
            if table is None:
                if nom in self.doc_env:
                    return ('doc', self.doc_env[nom])
                if nom in self.doc_thm:
                    return ('regle', self.doc_thm[nom])
            elif nom in table:
                return ('regle', table[nom])
        return None

    def env_doc_ombre(self, nom):
        """\\newenvironment du document qui redéfinit un énoncé connu (boîte tcolorbox...) :
        on garde le format énoncé, avec l'étiquette du document si on la trouve (Definition, Proof)."""
        base = self.base.env.get(nom)
        if nom in self.perso.env or base is None or base[0] not in ('thm', 'thm*', 'preuve', 'exo'):
            return None
        m = re.search(r'\{([A-ZÀ-Ý][^\W\d_]+)\.?(?:\s*\\the[A-Za-z]+)?\}', self.doc_env[nom][2])
        return (base[0], m.group(1) if m else base[1])

    # --- document complet
    def document(self, source, markdown=False):
        """Convertit un document. S'il contient des renvois, un premier passage relève les numéros."""
        if markdown:
            source = vers_latex(source, self.commande_connue, self.opt('retours_md'))
        else:
            source = self.inclure(self.preparer(source), 0)
        texte = self.passage(source, markdown)
        if self.nouveaux_labels and any(r in self.nouveaux_labels for r in self.refs) or self.biblio:
            labels, k = {}, 0
            for nom, num in self.nouveaux_labels.items():
                if num is None:            # équation : numérotée seulement si elle est citée
                    if nom not in self.refs:
                        continue
                    k += 1
                    num = str(k)
                labels[nom] = num
            second = Purgeur(self.base, self.perso, self.dossier)
            second.labels, second.biblio = labels, self.biblio
            texte = second.passage(source, markdown)
        return texte

    def commande_connue(self, nom):
        return self.regle_cmd(nom) is not None or nom in ml.INTERNES or nom in ('begin', 'end', 'item')

    def passage(self, source, markdown):
        self.markdown = markdown
        self.budget = 3_000_000 + 60 * len(source)
        source = source.replace('{,}', VIRGULE)
        types_exo = {k for k, v in {**self.base.env, **self.perso.env}.items() if v[0] == 'exo'}
        self.mode_td = any(re.search(r'\\begin\s*\{' + re.escape(e) + r'\}', source) for e in types_exo)
        m = re.search(r'\\begin\s*\{document\}', source)
        sortie = ''
        if m:
            preambule, corps = source[:m.start()], source[m.end():]
            fins = list(re.finditer(r'\\end\s*\{document\}', corps))
            if fins:
                corps = corps[:fins[-1].start()]
            self.conv(preambule, False)   # n'enregistre que les définitions
            if self.titre and not re.search(r'\\maketitle|\\titlepage', corps):
                sortie = self.titre + LIGNE
        else:
            corps = source
        sortie += self.conv(corps, False)
        return finaliser(sortie)

    def preparer(self, s):
        """Protège le code (verbatim, \\verb, \\url...) puis retire les commentaires."""
        code = {k for t in (self.base, self.perso) for k, v in t.env.items() if v[0] == 'verbatim'}
        code |= set(re.findall(r'\\(?:lstnewenvironment|newtcblisting|DefineVerbatimEnvironment|newverbatim)\s*(?:\[[^\]]*\])?\{([^}]+)\}', s))
        code |= {x + 'code' for x in re.findall(r'\\newminted(?:\[[^\]]*\])?\{([^}]+)\}', s)}
        noms = '|'.join(sorted(map(re.escape, code), key=len, reverse=True))
        motif = re.compile(
            r'\\begin\s*\{(?P<env>' + noms + r')\}(?P<corps>.*?)\\end\s*\{(?P=env)\}'
            r'|\\begin\s*\{comment\}.*?\\end\s*\{comment\}'
            r'|\\ExplSyntaxOn\b.*?(?:\\ExplSyntaxOff\b|$)'
            r'|\\(?P<verb>verb|lstinline|mintinline|url|path|nolinkurl)(?![A-Za-z])\*?'
            r'|\\href\s*\{(?P<href>[^{}]*)\}'
            r'|(?P<fin>\\endinput(?![A-Za-z]).*)'
            r'|\\[^A-Za-z]'
            r'|(?P<com>%[^\n]*)', re.S)
        out, i = [], 0
        for_ = motif.search(s, i)
        while for_:
            m = for_
            out.append(s[i:m.start()])
            i = m.end()
            if m.group('env'):
                corps = m.group('corps')
                e = re.match(r'(?:\[(?:[^\[\]]|\[[^\]]*\])*\]|\{[^{}\n]*\})*[ \t]*\n', corps)
                if e and m.group('env') not in ('verbatim', 'verbatim*'):
                    titre = re.search(r'(?:title|caption)\s*=\s*(\{[^{}]*\}|[^,\]]*)', e.group(0))
                    out.append('\n\n' + titre.group(1).strip('{}') + ':\n\n' if titre else '')
                    corps = corps[e.end():]
                out.append('\\begin{mdcode}' + '\n'.join(proteger(x, True) for x in corps.strip('\n').split('\n')) + '\\end{mdcode}')
            elif m.group('verb'):
                k, nom = i, m.group('verb')
                if nom == 'mintinline':
                    _, k = lire_opt(s, k)
                    _, k = lire_arg(s, k)
                elif nom == 'lstinline':
                    _, k = lire_opt(s, k)
                d = s[k:k + 1]
                if d == '{' and nom != 'verb':
                    f = fin_accolade(s, k)
                elif d and not d.isspace() and (nom not in ('url', 'path', 'nolinkurl') or d in '|!+'):
                    f = s.find(d, k + 1, (s.find('\n', k) + 1 or len(s) + 1) - 1) + 1
                else:
                    f = 0
                if f:
                    out.append('{' + proteger(s[k + 1:f - 1], True) + '}')
                    i = f
                else:
                    out.append(m.group(0))
            elif m.group('href') is not None:
                out.append('\\href{' + proteger(m.group('href'), True) + '}')
            elif m.group('fin'):
                break
            elif m.group('com'):
                debut = s.rfind('\n', 0, m.start()) + 1
                suite = re.compile(r'\n[ \t]*(?=[^\s])').match(s, i)
                if not s[debut:m.start()].strip():
                    i = min(i + 1, len(s))                 # ligne de commentaire seule : retirée en entier
                elif suite and not s[m.start() - 1].isspace() and s[m.start() - 2:m.start()] != '\\\\':
                    i = suite.end()                        # mot%<retour> : pas d'espace, comme TeX
            elif m.group(0)[1] in 'bE' and not m.group(0)[1:2].isspace() and len(m.group(0)) > 2:
                pass                                       # comment, ExplSyntax : retirés
            else:
                out.append(m.group(0))
            for_ = motif.search(s, i)
        else:
            out.append(s[i:])
        return ''.join(out)

    def inclure(self, s, niveau):
        if niveau > 10:
            return s

        def rempl(m):
            nom = (m.group(2) or m.group(3)).strip().strip('"')
            for cand in (nom, nom + '.tex'):
                p = self.dossier / cand
                if p.is_file():
                    return self.inclure(self.preparer(lire_fichier(p)), niveau + 1)
            print(f'  fichier inclus introuvable : {nom}', file=sys.stderr)
            return ''
        return re.sub(r'\\(?:(input|include|subfile)\s*\{([^}]*)\}|input\s+([^\s\\{}]+))', rempl, s)

    # --- boucle principale
    def conv(self, s, maths):
        self.profondeur += 1
        if self.profondeur > 80:
            self.profondeur -= 1
            self.inconnues['(macro qui s\'appelle elle-même)'] += 1
            return ''
        self.budget -= len(s) + 20
        if self.budget < 0:     # macros qui se développent sans fin (texinfo.tex...)
            self.profondeur -= 1
            self.inconnues['(développement de macros interrompu : trop long)'] = 1
            return ''
        try:
            return self._conv(s, maths)
        finally:
            self.profondeur -= 1

    def _conv(self, s, maths):
        if maths:
            m = ml.infixe(s)      # a \\over b, n \\choose k (syntaxe TeX)
            if m:
                g, nom, d = m
                if nom == 'over':
                    return paren(self.conv(g, True)) + '/' + denominateur(self.conv(d, True), self.mots())
                return '(' + self.maths(g) + '{' + self.maths(d) + ')'
        out = []
        i, n = 0, len(s)
        while i < n:
            c = s[i]
            if c == '\\':
                debut = i
                texte, i = self.commande(s, i, maths, out)
                out.append(texte)
                if maths and texte[-1:].isalnum():
                    k = sauter_blancs(s, i)
                    if k > debut and s[k - 1:k].isspace() and mot_francais(s, k):
                        out.append(' ')          # \\phi est solution
            elif c == '$':
                if s[i + 1:i + 2] == '$' and not maths:
                    j = s.find('$$', i + 2)
                    j = n if j < 0 else j
                    if re.search(r'\n[ \t\r]*\n', s[i:j].rstrip()) and re.search(r'(?<!\\)\$|\\(?:end|sub)*(?:section)?\{', s[i + 2:j]):
                        i += 2      # $$ orphelin : une formule ne contient ni paragraphe ni autre $
                        continue
                    out.append(self.affiche(s[i + 2:j]))
                    i = j + 2
                else:
                    j = fin_dollar(s, i + 1)
                    dedans = s[i + 1:j]
                    if not maths and re.search(r'\n[ \t\r]*\n', dedans.rstrip()):
                        out.append('$')     # $ orphelin : une formule ne contient jamais de ligne vide
                        i += 1
                        continue
                    if re.fullmatch(r'\s*\d+,\d+\s*', dedans) and RE_LISTE.match(s, j + 1):
                        dedans = dedans.replace(',', ',\\,')      # $6,8$ et $9$ : une liste, pas un décimal
                    out.append(self.conv(dedans, True) if maths else self.maths(dedans).replace(',', ', ') if '\\,' in dedans and len(dedans) < 12 and re.fullmatch(r'\s*\d+,\\,\d+\s*', dedans) else self.maths(dedans))
                    i = j + 1
            elif c == '{':
                j = fin_accolade(s, i)
                interieur = s[i + 1:j - 1]
                t = self.conv(interieur, maths)
                if maths and s[j:j + 1] in ('^', '\'') and re.search(r'/', t) and not simple(t):
                    t = '(' + t + ')'       # {\\frac{a}{b}}^2
                out.append(t)
                i = j
            elif c == '}':
                i += 1
            elif c in '^_' and maths:
                brut, i = self.arg_script(s, i + 1)
                self.script(out, c, brut)
                k = sauter_blancs(s, i)
                if out[-1][-1:].isdigit() and s[k:k + 1].isdigit():
                    out.append(' ')          # x^{2} 3 ne doit pas se lire x^23
            elif c == '~':
                out.append(' ')
                i += 1
            elif c == '&':
                out.append(CELLULE if maths else ' ')
                i += 1
            elif c in ' \t\r\n':
                j = i
                while j < n and s[j] in ' \t\r\n':
                    j += 1
                bloc = s[i:j]
                if maths:
                    # espace gardé seulement entre deux mots (f est injective), pas dans x y ni 4 i z
                    if mot_francais(s, j) and s[i - 1:i] not in '=+-*/<>_^{&(' or mot_francais_avant(s, i) and s[j:j + 1] not in '=+-*/<>_^}&)$':
                        out.append(' ')          # $f(x)=0 et g(x)=0$ sans \\text
                    elif not (lettre_seule(s, i - 1) and lettre_seule(s, j)):
                        out.append(SOUPLE)
                elif re.search(r'\n[ \t\r]*\n', bloc):
                    out.append(LIGNE)
                elif '\n' in bloc:
                    out.append(SAUT)
                else:
                    out.append(' ')
                i = j
            elif c == ':' and maths and self.markdown and s[i + 1:i + 2] == ' ' and not re.search(r'\\(?:to|\w*mapsto|(?:long|hook|x|two\w*)?rightarrow)\b', s[i:]):
                out.append(': ')     # $x y: x>0$ : fin de phrase avalée dans la formule (OCR)
                i += 1
            elif not maths and c in '<>!?':
                if s.startswith('<<', i) or s.startswith('>>', i):
                    out.append('«' if c == '<' else '»')
                    i += 2
                elif c in '!?' and s.startswith('`', i + 1):
                    out.append('¡' if c == '!' else '¿')
                    i += 2
                else:
                    out.append(c)
                    i += 1
            elif not maths and c in '`\'-':
                if s.startswith('---', i):
                    out.append('—'); i += 3
                elif s.startswith('--', i):
                    out.append('–'); i += 2
                elif s.startswith('``', i) or s.startswith("''", i):
                    out.append('"'); i += 2
                else:
                    out.append(c); i += 1
            else:
                out.append(c)
                i += 1
        return ''.join(out)

    def arg_script(self, s, i):
        """Renvoie le texte brut de l'exposant/indice, accolades comprises s'il y en a."""
        j = sauter_blancs(s, i)
        if s[j:j + 1] == '{':
            k = fin_accolade(s, j)
            return s[j:k], k
        arg, j = lire_arg(s, j)
        if arg.startswith('\\'):
            for _ in range(ARITE_SCRIPT.get(arg[1:], 0)):
                a, j = lire_arg(s, j)
                arg += '{' + a + '}'
        return arg, j

    def script(self, out, c, brut):
        ferme = brut.strip('{} \t\n').replace(' ', '')
        if c == '^' and re.fullmatch(r"(?:\\prime|')+", ferme):
            out.append("'" * (ferme.count('prime') + ferme.count("'")))
            return
        if c == '^' and ferme in ('\\circ', '\\degree', '°'):
            avant = sans_marqueurs(''.join(out[-3:]))[-1:]
            out.append('°' if avant.isdigit() or avant == ')' else '^°')
            return
        if brut.startswith('{') and brut.endswith('}'):
            interieur = brut[1:-1].strip()
            if c == '^' and re.fullmatch(r'i?[èe]me|[èe]re|er|nd|nde', restaurer(sans_marqueurs(self.conv(interieur, False))).strip()) \
                    and sans_marqueurs(''.join(out[-3:]))[-1:].isalnum():
                out.append(sans_marqueurs(self.conv(interieur, False)).strip())        # 5^{ème} terme
                return
            t = nettoyer_maths(self.conv(interieur, True))
            seul = (re.fullmatch(r'-?(\\[A-Za-z]+|[^\\{}])', interieur) is not None
                    or re.fullmatch(r'-?\d+|-?#?[A-Za-z]', sans_marqueurs(t)) is not None
                    or (t.startswith('(') and simple(t) and t.endswith(')')))
            t = t if seul else f'({t})'
        else:
            t = paren(nettoyer_maths(self.conv(brut, True)))
        # sum/int/lim/sup... : les bornes se collent, puis un espace avant l'expression
        k = len(out) - 1
        while k >= 0 and out[k] == '':
            k -= 1
        if k >= 0 and (out[k].endswith(GRAND) or out[k].endswith(FONC)):
            out[k] = out[k].rstrip(GRAND + FONC)
            out.append(c + t + GRAND)
        else:
            out.append(c + t)

    def maths(self, contenu):
        tete = ''
        if self.markdown and ',' in contenu:      # -1 \leq y \leq 3,0 \leq y^2 \leq 9 : deux encadrements, pas « 3,0 »
            borne = r'(?:\\leq?|\\geq?|<|>)(?![A-Za-z])'
            contenu = re.sub(r'(' + borne + r'[^,=]*?[A-Za-z][^,=]*?' + borne + r'\s*-?\d+),(?=-?\d+\s*' + borne + r'[^,]*[A-Za-z][^,]*' + borne + ')',
                             r'\1,\\ ', contenu)
        if self.markdown:          # OCR : le barème [1,5] collé en tête de formule
            m = re.match(r'\s*\[\s*\\mathbf\s*\{([^{}]*)\}\s*\]\s*(?=[^\s,;.])', contenu)
            if m:
                tete, contenu = '[' + re.sub(r'\s', '', m.group(1)) + '] ', contenu[m.end():]
        return tete + virgules(quand(nettoyer_maths(self.conv(contenu, True))))

    def affiche(self, contenu):
        """Formule centrée ($$, \\[, equation*) : collée au texte qui précède s'il n'y a pas de ponctuation,
        le texte qui suit repart à la ligne."""
        contenu, fin = ml.deballer(contenu)
        if len(decouper(contenu)) > 1:
            t = self.alignement(contenu, 'bloc', True, 'align')
            return t.rstrip(LIGNE) + fin + LIGNE
        contenu, suffixe = self.etiquettes(contenu)
        return SAUT + self.maths(contenu) + fin + suffixe + LIGNE

    def etiquettes(self, ligne):
        """Retire \\label et \\tag d'une équation ; renvoie (ligne, ' (numéro)' ou '')."""
        tag, i = None, 0
        res = []
        for m in re.finditer(r'\\(label|tag\*?)\s*(?=\{)|\\(?:nonumber|notag|IEEEnonumber|IEEEyesnumber|qedhere)(?![A-Za-z])', ligne):
            if m.start() < i:
                continue
            res.append(ligne[i:m.start()])
            i = m.end()
            if m.group(1):
                arg, i = lire_arg(ligne, i)
                if m.group(1) == 'label':
                    res.append('\x00' + arg + '\x00')
                else:
                    tag = sans_marqueurs(self.conv(arg, False)).strip()
        res.append(ligne[i:])
        ligne = ''.join(res)
        suffixe = f' ({tag})' if tag else ''
        for lab in re.findall('\x00([^\x00]*)\x00', ligne):
            self.nouveaux_labels[lab.strip()] = tag
            if not tag and self.labels.get(lab.strip()):
                suffixe = f' ({self.labels[lab.strip()]})'
        return re.sub('\x00[^\x00]*\x00', '', ligne), suffixe

    # --- commandes
    def commande(self, s, i, maths, out):
        nom, j = lire_nom(s, i)
        n = len(s)
        etoile = False
        propre = self.regle_cmd(nom) if nom in self.doc_cmd or nom in self.perso.cmd else None
        if s[j:j + 1] == '*' and nom.isalpha():
            symbole = propre or self.regle_cmd(nom)
            # $\\alpha*x$ : l'étoile est une multiplication, pas une variante de la commande
            if not (maths and nom not in ml.INTERNES and symbole and symbole[1][0] == 0 and nom not in self.doc_cmd):
                etoile, j = True, j + 1
        if s[j:j + 1] == '<' and not maths and nom in ml.BEAMER:
            m = RE_COUCHE.match(s, j)
            j = m.end() if m else j
        if maths and nom.isalpha():
            while j < n and s[j] in ' \t':   # comme TeX : l'espace après \lambda ne compte pas
                j += 1

        if nom in ('{', '}', '%', '&', '#', '_', '$'):
            return nom, j
        if nom == '\\':
            j = RE_OPT_DIM.match(s, j).end()
            if maths:
                return CELLULE, j
            return (LIGNE if RE_BLANC_FIN.match(s, j) else ' '), j
        if nom in (',', ';', ':', '>', ' ', '\n', '\t', '\r'):
            return (SOUPLE if maths else ' '), j
        if nom in ('!', '/', '-', '@'):
            return '', j
        if nom in ACCENTS and propre is None and not (nom.isalpha() and j < n and s[j].isalpha()):
            arg, j = lire_arg(s, j)
            lettre = self.conv(arg, False).strip()
            if not lettre:
                return ({'^': '^', '~': '~'}.get(nom, '')), j
            lettre = {'ı': 'i', 'ȷ': 'j'}.get(lettre[0], lettre[0]) + lettre[1:]
            return unicodedata.normalize('NFC', lettre[0] + ACCENTS[nom] + lettre[1:]), j
        if nom in ('[', '('):
            fin = '\\]' if nom == '[' else '\\)'
            k = s.find(fin, j)
            k = n if k < 0 else k
            return (self.affiche(s[j:k]) if nom == '[' else self.maths(s[j:k])), k + 2
        if nom in (']', ')'):
            return '', j
        if nom.startswith('if') and nom not in ml.SI_IGNORE:
            t = ml.condition_tex(self, s, j, nom, maths)
            if t is not None:
                return t
        if nom.endswith(('true', 'false')) and re.sub('(true|false)$', '', nom) in self.conditions:
            self.conditions[re.sub('(true|false)$', '', nom)] = nom.endswith('true')
            return '', j
        if propre is not None and nom not in ('begin', 'end', 'item'):
            if propre[0] == 'doc':
                return self.expand_doc(s, j, propre[1], maths, etoile)
            return self.appliquer(s, j, nom, propre[1], maths, out)

        if nom in ml.INTERNES:
            t = ml.commande(self, s, j, nom, etoile, maths, out)
            if t is not None:
                return t
        # structure
        if nom == 'begin':
            return self.environnement(s, j, maths)
        if nom == 'end':
            _, j = lire_arg(s, j)
            return '', j
        if nom in ('newcommand', 'renewcommand', 'providecommand', 'DeclareRobustCommand'):
            return '', self.def_newcommand(s, j, nom == 'providecommand')
        if nom in ('def', 'gdef', 'edef', 'xdef'):
            return '', self.def_def(s, j)
        if nom == 'let':
            m = re.compile(r'\s*\\([A-Za-z@]+|.)\s*=?\s*(?:\\([A-Za-z@]+|.)|\S)').match(s, j)
            if m:
                cible = m.group(2)
                if cible and m.group(1) != cible:
                    self.doc_cmd[m.group(1)] = self.doc_cmd.get(cible) or ('let', None, cible)
                return '', m.end()
            return '', j
        if nom == 'DeclareMathOperator':
            a, j = lire_arg(s, j)
            b, j = lire_arg(s, j)
            self.doc_cmd[a.strip().lstrip('\\')] = (0, None, '\\operatorname{' + b + '}')
            return '', j
        if nom == 'newtheorem':
            a, j = lire_arg(s, j)
            _, j = lire_opt(s, j)
            b, j = lire_arg(s, j)
            _, j = lire_opt(s, j)
            self.doc_thm[a.strip()] = ('thm*' if etoile else 'thm', sans_marqueurs(self.conv(b, False)).strip())
            return '', j
        if nom in ('newenvironment', 'renewenvironment'):
            a, j = lire_arg(s, j)
            ar, j = lire_opt(s, j)
            defaut, j = lire_opt(s, j)
            deb, j = lire_arg(s, j)
            fin, j = lire_arg(s, j)
            self.doc_env[a.strip()] = (int(ar) if ar and ar.strip().isdigit() else 0, defaut, deb, fin)
            return '', j
        if nom in ('part', 'chapter', 'section', 'subsection', 'subsubsection', 'paragraph', 'subparagraph'):
            return self.section(s, j, nom, etoile)
        if nom == 'title':
            _, j = lire_opt(s, j)
            a, j = lire_arg(s, j)
            t = finaliser(self.conv(re.sub(r'\\\\(\[[^\]]*\])?', '\n\n', a), False))
            lignes = [re.sub(r'\s*-\s*$', '-', re.sub(r'^-\s*', '-', x)) for x in t.split('\n') if x.strip()]
            self.titre = LIGNE.join(lignes)
            return LIGNE + self.titre + LIGNE, j
        if nom == 'maketitle':
            return (LIGNE + self.titre + LIGNE) if self.titre else '', j
        if nom == 'item' or (nom.startswith('item') and self.listes and self.regle_cmd(nom) is None
                             and not RE_LONGUEUR.search(nom)):
            reste = nom[4:]
            m = RE_COUCHE.match(s, j)
            j = m.end() if m else j
            r, j = self.item(s, j)
            return r + reste, j
        if nom in ('left', 'right', 'bigl', 'bigr', 'Bigl', 'Bigr', 'biggl', 'biggr', 'Biggl', 'Biggr',
                   'big', 'Big', 'bigg', 'Bigg', 'middle'):
            return self.delimiteur(s, j, nom)
        if nom in ('frac', 'dfrac', 'tfrac', 'cfrac'):
            a, j = lire_arg(s, j)
            b, j = lire_arg(s, j)
            r = paren(self.conv(a, True)) + '/' + denominateur(self.conv(b, True), self.mots())
            if self.facteur_avant(out, r) or self.facteur_apres(s, j):
                r = '(' + r + ')'   # fraction collée à un facteur : (1/2)x, 2(1/3), cos(pi/6)
            return r, j
        if nom in ('binom', 'dbinom', 'tbinom'):
            a, j = lire_arg(s, j)
            b, j = lire_arg(s, j)
            return '(' + self.maths(a) + '{' + self.maths(b) + ')', j
        if nom == 'sqrt':
            o, j = lire_opt(s, j)
            a, j = lire_arg(s, j)
            indice = '' if o is None else '[' + self.maths(o) + ']'
            return 'sqrt' + indice + '(' + self.maths(a) + ')', j
        if nom in ('underset', 'overset', 'stackrel'):
            a, j = lire_arg(s, j)
            b, j = lire_arg(s, j)
            autour = self.maths(a)
            brut = self.conv(b, True)
            base = nettoyer_maths(brut)
            nu = sans_marqueurs(base).strip()
            if not autour:
                return base, j
            if nom == 'underset':
                if '->' in base:
                    return base + QUAND + autour + QUAND, j
                if brut.endswith((GRAND, FONC)):
                    return base.rstrip(GRAND + FONC) + '_' + paren(autour) + GRAND, j
                return base + '_' + paren(autour), j
            if nu == '->':
                return f'-({autour})->', j
            if nu and not nu[0].isalnum() and len(nu) <= 3:      # =, ~, <=> avec un mot dessus
                return f' {nu}({autour}) ', j
            return base + '^' + paren(autour), j
        if nom in ('substack', 'atop'):
            a, j = lire_arg(s, j)
            return '{'.join(''.join(self.maths(c) for c in l) for l in decouper(a)), j
        if nom == 'verb':
            if j < n:
                d = s[j]
                k = s.find(d, j + 1)
                k = n if k < 0 else k
                return s[j + 1:k], k + 1
        if nom in ('operatorname', 'mathop'):
            a, j = lire_arg(s, j)
            return sans_marqueurs(self.conv(a, False)).strip() + FONC, j
        if nom in ('stepcounter', 'refstepcounter', 'addtocounter', 'setcounter'):
            a, j = lire_arg(s, j)
            if nom in ('addtocounter', 'setcounter'):
                v, j = lire_arg(s, j)
                v = self.nombre(v)
                a = a.strip()
                self.compteurs['c:' + a] = v + (self.compteurs['c:' + a] if nom == 'addtocounter' else 0)
                if a.strip() in ('chapter', 'section', 'subsection', 'subsubsection'):
                    self.compteurs['s:' + a.strip()] = self.compteurs['c:' + a]   # \setcounter{section}{-1}
                    self.section_forcee = True
            else:
                self.compteurs['c:' + a] += 1
                self.numero_courant = str(self.compteurs['c:' + a])
            return '', j
        if nom in ('arabic', 'alph', 'Alph', 'roman', 'Roman', 'fnsymbol', 'value'):
            a, j = lire_arg(s, j)
            return format_compteur(self.compteurs['c:' + a.strip()], nom), j
        if nom.startswith('the') and 'c:' + nom[3:] in self.compteurs and self.regle_cmd(nom) is None:
            return str(self.compteurs['c:' + nom[3:]]), j

        r = self.regle_cmd(nom)
        if r:
            if r[0] == 'doc':
                return self.expand_doc(s, j, r[1], maths, etoile)
            return self.appliquer(s, j, nom, r[1], maths, out)
        if RE_LONGUEUR.search(nom):
            m = RE_VALEUR.match(s, j)
            if m:
                return '', m.end()

        self.inconnues['\\' + nom] += 1
        return (nom if maths else ''), j

    def nombre(self, v):
        """Valeur entière d'un argument de compteur : 3, \value{x}, \value{x}+1."""
        v = re.sub(r'\\(?:value|arabic)\s*\{([^}]*)\}', lambda m: str(self.compteurs['c:' + m.group(1).strip()]), v)
        total, signe = 0, 1
        if not re.fullmatch(r'[\d\s+*-]+', v):
            return 0
        for x in re.findall(r'[+-]|\d+(?:\s*\*\s*\d+)*', v):
            if x in '+-':
                signe = -1 if x == '-' else 1
            else:
                p = 1
                for y in x.split('*'):
                    p *= int(y)
                total += signe * p
                signe = 1
        return total

    def mots(self):
        return self.connus if self.opt('fractions') == 'strictes' else None

    def facteur_avant(self, out, frac):
        """La fraction suit-elle un facteur (2, x, cos, une parenthèse) ? Sinon « 2 1/3 » se lirait 21/3."""
        for x in reversed(out):
            if not x:
                continue
            if x.endswith(GRAND):
                return False
            y = x.rstrip(SOUPLE + FONC)
            if y:
                if self.opt('fractions') == 'compactes':    # seulement si 2 suivi de 1/3 se lirait 21/3
                    return frac[:1].isdigit() and y[-1].isalnum() and not x.endswith(FONC)
                return y[-1].isalnum() or y[-1] in ")!'"
        return False

    def facteur_apres(self, s, j):
        while True:
            j = sauter_blancs(s, j)
            if s[j:j + 1] == '{' and s[j:j + 2] != '{}':
                j += 1
                continue
            if s[j:j + 2] in ('\\ ', '\\,', '\\!', '\\;', '\\:'):
                j += 2
                continue
            break
        c = s[j:j + 1]
        if c != '\\':
            return bool(c) and (c.isalnum() or c in '(^')
        nom, k = lire_nom(s, j)
        if nom in ('frac', 'dfrac', 'tfrac', 'sqrt', 'binom', 'left', 'bigl', 'Bigl', 'big', 'Big', 'operatorname', 'begin'):
            return s[k:k + 1] not in ('.', ']')
        r = self.regle_cmd(nom)
        if r is None:
            return nom in ACCENTS and nom.isalpha()
        if r[0] == 'doc':
            return True
        arite, mode, modele = r[1]
        if mode in ('mot', 'bloc', 'dessin') or nom in ('text', 'mbox', 'textrm', 'hbox', 'intertext', 'textbf'):
            return False
        if ml.nb_args(arite):
            return True
        return modele[:1].isalnum() or modele == '{'

    def appliquer(self, s, j, nom, regle, maths, out=None):
        arite, mode, modele = regle
        args = []
        if mode == 'dessin':
            j = ml.sauter_dessin(s, j)
        signature = arite if isinstance(arite, str) else ('o' + 'm' * arite if arite else '')
        for x in signature:
            if x == 'o':
                o, j = lire_opt(s, j)   # [options] ignorées : \includegraphics[width=4cm]{..}
                while o is not None:
                    o, j = lire_opt(s, j)
            else:
                a, j = lire_arg(s, j)
                args.append(a)
        if not modele and not args:
            m = (RE_VALEUR if RE_LONGUEUR.search(nom) else RE_DIMENSION if nom in ('kern', 'vskip', 'hskip', 'mkern', 'mskip')
                 else ml.JAMAIS).match(s, j)
            j = m.end() if m else j     # \itemsep=7mm, \kern2pt
        if mode == 'fonc' and maths and s[j:j + 1] == '[':       # physics : \sin[2](x)
            o, k = lire_opt(s, j)
            if o is not None and re.fullmatch(r'\s*(\d+|n|-1)\s*', o) and s[k:k + 1] in ('(', '{'):
                return modele + '^' + o.strip() + FONC, k
        if mode == 'tex':
            return self.conv(substituer(modele, args), maths), j
        en_texte = (nom.startswith('text') and nom != 'textstyle') or nom in ('mbox', 'hbox', 'fbox', 'intertext', 'emph', 'parbox', 'shortintertext')
        utiles = {int(x) for x in re.findall(r'#P?(\d)', modele)} if mode != 'bloc' else {1}
        conv_args = [self.conv(a, False if en_texte else maths) if k in utiles else '' for k, a in enumerate(args, 1)]
        if maths:
            if en_texte:
                conv_args = [re.sub(r'\s+', ' ', a.replace(SAUT, ' ').replace(LIGNE, ' ')) for a in conv_args]
            else:
                conv_args = [nettoyer_maths(a) for a in conv_args]
        if mode == 'bloc':
            contenu = conv_args[0] if conv_args else ''
            sep = LIGNE if args and re.match(r'[ \t]*\r?\n', args[0]) else ' '
            return LIGNE + modele + ':' + sep + contenu.strip(' ') + LIGNE, j
        sortie = substituer(modele, conv_args, paren)
        if mode == 'mot':
            return ' ' + sortie + ' ', j
        if not maths and not args and sortie.isalpha() and len(sortie) <= 2 and not sortie.isascii():
            while s[j:j + 1] == ' ':     # \oe uvre
                j += 1
        if mode == 'fonc':
            return sortie + FONC, j
        if mode == 'grand':
            return sortie + GRAND, j
        return sortie, j

    def expand_doc(self, s, j, defi, maths, etoile=False):
        arite, defaut, corps = defi
        if arite == 'let':        # \let\ancien\commande : sens d'origine, même si \commande est redéfinie
            deja = corps in self.masque
            self.masque.add(corps)
            try:
                if deja:
                    return '', j
                ligne = '\\' + corps + ('*' if etoile else '') + (' ' if corps.isalpha() else '')
                t, k = self.commande(ligne + s[j:], 0, maths, [])
                return t, j + max(0, k - len(ligne))
            finally:
                if not deja:
                    self.masque.discard(corps)
        if arite == 'x':          # \NewDocumentCommand
            args, j = ml.lire_spec(s, j, defaut, etoile)
            return self.conv(substituer(corps, args), maths), j
        if arite == 'delim':      # \def\paire(#1,#2){..}
            args, j = ml.lire_delimites(s, j, defaut)
            return self.conv(substituer(corps, args), maths), j
        args = []
        if arite and defaut is not None:
            o, j = lire_opt(s, j)
            args.append(defaut if o is None else o)
        while len(args) < arite:
            a, j = lire_arg(s, j)
            args.append(a)
        corps = substituer(corps, args)
        if '\\@ifstar' in corps:
            corps, j = ml.ifstar(corps, s, j, etoile)
        return self.conv(corps, maths), j

    def def_newcommand(self, s, j, provide):
        j = sauter_blancs(s, j)
        if s[j:j + 1] == '*':
            j += 1
        nom, j = lire_arg(s, j)
        nom = nom.strip().lstrip('\\')
        ar, j = lire_opt(s, j)
        defaut, j = lire_opt(s, j)
        corps, j = lire_arg(s, j)
        if provide and (nom in self.doc_cmd or nom in self.base.cmd):
            return j
        self.doc_cmd[nom] = (int(ar) if ar and ar.strip().isdigit() else 0, defaut, corps)
        return j

    def def_def(self, s, j):
        m = re.compile(r'\s*\\([A-Za-z@]+|.)([^{}\n]*)\{').match(s, j)
        if not m:
            return j
        debut = m.end() - 1
        fin = fin_accolade(s, debut)
        motif, corps = m.group(2).strip(), s[debut + 1:fin - 1]
        if re.fullmatch(r'(?:#\d)*', motif):
            self.doc_cmd[m.group(1)] = (len(motif) // 2, None, corps)
        else:
            self.doc_cmd[m.group(1)] = ('delim', motif, corps)
        return fin

    def delimiteur(self, s, j, nom):
        j = sauter_blancs(s, j)
        if j >= len(s):
            return '', j
        if s[j] == '\\':
            d, k = lire_nom(s, j)
            if d in ('{', '}', '|'):
                r = {'{': '{', '}': '}', '|': '||'}[d]
            else:
                regle = self.regle_cmd(d)
                r = regle[1][2].strip() if regle and regle[0] == 'regle' else ''
        else:
            r, k = ('' if s[j] == '.' else s[j]), j + 1
        if nom in ('left', 'bigl', 'Bigl', 'biggl', 'Biggl'):
            self.dernier_delim = r or '.'
        elif nom == 'right':
            self.dernier_delim = ''
        return r, k

    def section(self, s, j, nom, etoile):
        _, j = lire_opt(s, j)
        a, j = lire_arg(s, j)
        choix = self.opt('titres_numerotes')
        numerotes = choix == 'oui' or (choix == 'auto' and not self.markdown and not self.mode_td)
        if not numerotes:
            a = re.sub(r'\\\\\*?(\[[^\]]*\])?', '\n\n', a)
        titre = sans_marqueurs(self.conv(a, False)).replace(SAUT, ' ').strip()
        titre = titre.strip(LIGNE) if not numerotes else titre.replace(LIGNE, ' ').strip()
        niveaux = ['part', 'chapter', 'section', 'subsection', 'subsubsection', 'paragraph', 'subparagraph']
        if nom in ('section', 'chapter'):
            self.compteurs['thm'] = 0
        self.numero_courant = ''
        if not numerotes or nom in ('part', 'paragraph', 'subparagraph'):
            return LIGNE + titre + LIGNE, j
        # \section* est numérotée comme les autres (choix de tes txt)
        k = niveaux.index(nom)
        self.compteurs['s:' + nom] += 1
        for inf in niveaux[k + 1:]:
            self.compteurs['s:' + inf] = 0
        for x in niveaux:
            self.compteurs['c:' + x] = self.compteurs['s:' + x]
        self.numero_courant = self.numero_section(nom)
        prefixe = ('Annexe ' if self.annexe else 'Chapitre ') if nom == 'chapter' else ''
        return LIGNE + prefixe + self.numero_courant + ' ' + titre + LIGNE, j

    def numero_section(self, nom):
        if 'the' + nom in self.doc_cmd:         # \renewcommand{\thesection}{\Roman{section}}
            return sans_marqueurs(self.conv('\\the' + nom + ' ', False)).strip()
        haut = 'chapter' if self.compteurs['s:chapter'] else 'section'
        k = self.compteurs['s:' + nom]
        num = format_compteur(k, 'Alph') if self.annexe and nom == haut else str(k)
        parent = {'section': 'chapter', 'subsection': 'section', 'subsubsection': 'subsection'}.get(nom)
        if parent and nom != haut:
            return self.numero_section(parent) + '.' + num
        return num

    section_forcee = False

    def numero(self):
        self.compteurs['thm'] += 1
        if (self.compteurs['s:section'] or self.section_forcee) and not self.mode_td:
            return self.numero_section('section') + '.' + str(self.compteurs['thm'])
        return str(self.compteurs['thm'])

    # --- environnements
    def environnement(self, s, j, maths):
        nom, j = lire_arg(s, j)
        nom = nom.strip()
        k, apres = fin_env(s, j, nom)
        contenu = s[j:k]
        if not maths:
            m = RE_COUCHE.match(contenu)
            contenu = contenu[m.end():] if m else contenu
        if nom not in self.doc_env and nom not in self.perso.env:
            t = ml.environnement(self, nom, contenu, maths)
            if t is not None:
                return t, apres
        r = self.regle_env(nom)
        if r is None:
            self.inconnues['environnement ' + nom] += 1
            return self.conv(contenu, maths), apres
        if r[0] == 'doc':
            ombre = self.env_doc_ombre(nom)
            if ombre:
                return self.enonce(*ombre, contenu), apres
            arite, defaut, deb, fin = r[1]
            args = []
            if arite == 'x':
                args, p = ml.lire_spec(contenu, 0, defaut, False)
                contenu, arite, defaut = contenu[p:], 0, None
            if arite and defaut is not None:
                o, p = lire_opt(contenu, 0)
                args.append(defaut if o is None else o)
                contenu = contenu[p:]
            while len(args) < arite:
                a, p = lire_arg(contenu, 0)
                args.append(a)
                contenu = contenu[p:]
            fin = substituer(fin, args)
            if re.search(r'\\[A-Za-z]+$', deb):
                deb += ' '
            return self.conv(si_vide(substituer(deb, args)) + contenu + fin, maths), apres
        typ, val = r[1]
        if typ in ('thm', 'thm*', 'preuve', 'exo'):
            return self.enonce(typ, val, contenu), apres
        if typ == 'transparent':
            p = ml.sauter_options(contenu, 0)
            for _ in range(int(val) if val.isdigit() else 0):
                _, p = lire_arg(contenu, p)
                p = ml.sauter_options(contenu, p)
            return self.conv(contenu[p:], maths), apres
        if typ == 'supprime':
            return ((LIGNE + val + LIGNE) if val else ''), apres
        if typ == 'verbatim':
            return LIGNE + contenu.strip('\n').replace('\n', LIGNE) + LIGNE, apres
        if typ == 'liste':
            return self.liste(contenu, val, nom), apres
        if typ == 'boite':
            return self.boite(contenu, val), apres
        if typ == 'matrice':
            if nom.endswith('*'):
                contenu = contenu[ml.sauter_options(contenu, 0):]
            return self.matrice(contenu, val), apres
        if typ == 'maths':
            return self.alignement(contenu, val, maths, nom), apres
        if typ == 'tableau':
            return self.tableau(contenu, nom), apres
        return self.conv(contenu, maths), apres

    def enonce(self, typ, val, contenu):
        titre, p = lire_opt(contenu, 0)
        corps = contenu[p:]
        if typ == 'thm':
            self.dernier_num = self.numero()
            tete = f'{val} {self.dernier_num}'
            self.numero_courant = self.dernier_num
        elif typ == 'exo':
            self.compteurs['exo'] += 1
            self.numero_courant = str(self.compteurs['exo'])
            tete = f"{val} {self.compteurs['exo']}"
        elif typ == 'preuve':
            tete = f'{val} {self.dernier_num}' if self.dernier_num else val
        else:
            tete = val
        if titre is not None:
            t = sans_marqueurs(self.conv(titre, False)).replace(SAUT, ' ').replace(LIGNE, ' ')
            t = re.sub(r'\s+', ' ', t).strip()
            etoiles = re.match(r'\(?\s*([*\-\s]+?)\s*\)?(\s|$)', t) if typ == 'exo' else None
            if etoiles and '*' in etoiles.group(1):
                tete += ' (' + etoiles.group(1).replace(' ', '') + ')'
                t = t[etoiles.end():].strip()
            t = t.rstrip(':').strip()
            if t:
                tete += ' ' + (t if t.startswith('(') and t.endswith(')') else f'({t})')
        # texte sur la même ligne que \begin : reste sur la ligne du titre
        sep = LIGNE if re.match(r'[ \t]*(\r?\n|$)', corps) else ' '
        return LIGNE + tete + ':' + sep + self.conv(corps, False).strip(' ') + LIGNE

    def boite(self, contenu, val):
        """Encadré à titre : val = {} (titre en argument) ou nom de l'option (title)."""
        o, p = lire_opt(contenu, 0)
        titre = ''
        if val == '{}':
            titre, p = lire_arg(contenu, p) if contenu[sauter_blancs(contenu, p):][:1] == '{' else ('', p)
        elif o:
            for cle, v in ml.options(o):
                if cle in val.split():
                    titre = v
        titre = re.sub(r'\s+', ' ', sans_marqueurs(self.conv(titre, False)).replace(SAUT, ' ').replace(LIGNE, ' ')).strip()
        corps = self.conv(contenu[p:], False).strip(' ')
        if not titre:
            return LIGNE + corps + LIGNE
        return LIGNE + titre.rstrip(' :') + ':' + (LIGNE if RE_BLANC_FIN.match(contenu, p) else ' ') + corps + LIGNE

    def liste(self, contenu, typ, nom=''):
        fmt = dict(self.format_listes.get(nom) or self.format_listes.get(typ) or self.format_listes.get('') or {})
        o, p = lire_opt(contenu, 0)
        m = RE_COUCHE.fullmatch(o.strip()) if o else None
        if o and not m:
            fmt.update(ml.options_liste(o))
        niveau = 1 + sum(1 for l in self.listes if l[0] == 'enumerate')
        depart = 0
        if typ == 'enumerate':
            if 'resume' in fmt or 'resume*' in fmt:
                depart, avant = self.reprise.get((nom, niveau), (0, {}))
                fmt = {**avant, **fmt}
            if 'start' in fmt:
                depart = self.nombre(fmt['start'] or '1') - 1
        cle = 'c:enum' + romain(niveau)
        self.listes.append([typ, cle, fmt])
        sauve = self.compteurs[cle]
        self.compteurs[cle] = depart
        try:
            return LIGNE + self.conv(contenu[p:], False) + LIGNE
        finally:
            self.reprise[(nom, niveau)] = (self.compteurs[cle], {k: v for k, v in fmt.items() if k == 'label'})
            self.listes.pop()
            if typ != 'enumerate':
                self.compteurs[cle] = sauve

    def item(self, s, j):
        etiquette, j = lire_opt(s, j)
        typ = self.listes[-1][0] if self.listes else 'itemize'
        marque = self.opt('puce1') if len(self.listes) % 2 == 1 or not self.listes else self.opt('puce2')
        if etiquette is not None:
            e = sans_marqueurs(self.maths(etiquette) if etiquette.strip().startswith('$') and etiquette.strip().endswith('$')
                               else self.conv(etiquette, False)).replace(SAUT, ' ').replace(LIGNE, ' ')
            e = re.sub(r'\s+', ' ', e).strip()
            e = re.sub(r'^[•·]\s*', '', e)
            e = re.sub(r'^-\s+', '-', e)
            nu = restaurer(e)
            if typ == 'description':
                e = e.rstrip(':').strip()
                return LIGNE + marque + (f'({e}): ' if e else ''), j
            if nu in ('', '—', '-', '•', '–', '*') and '$' not in etiquette:
                return LIGNE + marque, j
            if re.fullmatch(r'\((?:\w{1,3}|\d+[.\w]*)\)|(?:[^\W\d_]|[ivxIVX]+|\d+(?:[.-]?\w)*)\s?[.)°/]-?', nu):
                return LIGNE + e + ' ', j            # déjà un numéro : 1. a) (ii)
            if nu.startswith('(') and nu.endswith(')'):
                return LIGNE + marque + e + ' ', j
            if not e:
                return LIGNE + marque, j
            return LIGNE + marque + f'({e}) ', j
        if typ != 'enumerate':
            return LIGNE + marque, j
        _, cle, fmt = self.listes[-1]
        self.compteurs[cle] += 1
        k = self.compteurs[cle]
        rang = cle[6:]           # i, ii, iii, iv
        niveau = sum(1 for l in self.listes if l[0] == 'enumerate')
        self.numero_courant = str(k) if niveau == 1 else chr(96 + k) if niveau == 2 and k <= 26 else romain(k) \
            if niveau == 3 else format_compteur(k, 'Alph')
        modele = None
        if 'compteur' in fmt:                 # \begin{list}{Question \arabic{q}}{\usecounter{q}}
            self.compteurs['c:' + fmt['compteur']] = k
            modele = fmt['label']
        elif 'label' in fmt:
            modele = re.sub(r'\\(arabic|alph|Alph|roman|Roman)\*', lambda m: '{' + format_compteur(k, m.group(1)) + '}', fmt['label'])
        elif 'labelenum' + rang in self.doc_cmd:
            modele = '\\labelenum' + rang + ' '
        elif 'theenum' + rang in self.doc_cmd:
            modele = '\\theenum' + rang + ' .'
        if modele is None:
            return f'{LIGNE}{self.numero_courant}. ', j
        e = re.sub(r'\s+', ' ', finaliser(self.conv(modele, False))).strip()
        e = re.sub(r' \.$', '.', e)
        self.numero_courant = e.strip('().: ') or self.numero_courant
        return LIGNE + e + ' ', j

    def matrice(self, contenu, val):
        g, _, d = val.partition(' ')
        lignes = decouper(ml.sans_filets(contenu))
        cell = [[self.maths(c) for c in l] for l in lignes]
        # coefficient binomial écrit avec pmatrix : (n{k)
        if g == '(' and len(cell) == 2 and all(len(l) == 1 for l in cell) \
                and not all(re.fullmatch(r'-?\d+', l[0]) for l in cell):
            return '(' + cell[0][0] + '{' + cell[1][0] + ')'
        if not g and self.dernier_delim == '{':   # \left\{ \begin{matrix} : système
            self.dernier_delim = ''
            return '{'.join(joindre_cas(l) for l in cell) + '}'
        return g + LIGNE.join(' '.join(l) for l in cell) + d

    def alignement(self, contenu, val, maths, nom=''):
        delim, colonnes = self.dernier_delim, None
        if val in ('array', 'cases', 'inline'):
            self.dernier_delim = ''
            contenu = contenu[ml.sauter_options(contenu, 0):] if val != 'array' else contenu
        if val in ('cases', 'array'):
            filets = False
            if val == 'array':
                _, p = lire_opt(contenu, 0)
                spec, p = lire_arg(contenu, p)
                contenu = contenu[p:]
                colonnes = ml.colonnes(self, spec, True)
                filets = '|' in spec or '\\hline' in contenu
            lignes = decouper(ml.sans_filets(contenu))
            brut = [[self.maths(c) for c in l] for l in lignes]
            if val == 'cases':
                gauche, droite = ('', '}') if nom.startswith(('rcases', 'drcases')) else ('{', '}')
                return gauche + '{'.join(joindre_cas(l) for l in brut) + droite
            if delim in ('(', '[', '|', '||', '.') and len(lignes) == 2 and all(len(l) == 1 for l in lignes):
                return '{'.join(l[0] for l in brut)          # binôme écrit avec array{c}
            if delim in ('{', '.'):
                rangees = [colonnes.joindre(l, CELLULE) if colonnes.entre else joindre_cas([colonnes.avant.get(k, '') + c + colonnes.apres.get(k, '') if c else c
                                                                                             for k, c in enumerate(l)]) for l in brut]
                return '{'.join(rangees) + ('}' if delim == '{' else '')
            if delim:
                return LIGNE.join(colonnes.joindre(l, ' ') for l in brut)
            if len(brut) == 1 and not filets:
                return colonnes.joindre(brut[0], CELLULE)
            if any(LIGNE in c for l in brut for c in l):     # matrices côte à côte
                return ' '.join(' '.join(l) for l in brut)
            sep = self.opt('separateur_tableau') if filets else ' '
            return LIGNE + LIGNE.join(colonnes.joindre(l, sep) for l in brut if any(l)) + LIGNE
        if val == 'inline':
            if nom in ('gathered', 'lgathered', 'rgathered', 'math'):
                if nom == 'math':
                    return self.maths(contenu)
            if nom in ('alignedat', 'subarray', 'crampedsubarray'):
                _, p = lire_arg(contenu, 0)
                contenu = contenu[p:]
            lignes = decouper(ml.sans_filets(contenu))
            rangees = [self.maths(''.join(l)) for l in lignes]
            if delim == '{' or delim == '.':
                return '{'.join(rangees) + ('}' if delim == '{' else '')
            if nom in ('subarray', 'crampedsubarray'):
                return '{'.join(rangees)
            return ' '.join(x for x in rangees if x)
        if val == 'colonnes':
            _, p = lire_arg(contenu, 0)
            contenu = contenu[p:]
        elif nom.startswith('multlined'):
            contenu = contenu[ml.sauter_options(contenu, 0):]
        contenu, fin = ml.deballer(contenu)
        contenu = re.sub(r'\\(?:short)?intertext\s*(\{)', r'\\\\\\ligneintertexte\1', contenu)
        groupes = nom.rstrip('*') in ('align', 'flalign', 'alignat', 'aligned', 'alignedat', 'split') or not nom
        rendu, neuf = [], True
        for l in decouper(ml.sans_filets(contenu)):
            inter = l[0].lstrip()
            if inter.startswith('\\ligneintertexte'):
                texte, p = lire_arg(inter, len('\\ligneintertexte'))
                rendu.append(self.conv(texte, False).replace(LIGNE, ' ').replace(SAUT, ' ').strip())
                l = [inter[p:]] + l[1:]
                neuf = True
            brut, suffixe = self.etiquettes('&'.join(l))
            l = decouper(brut)[0]
            cellules = [self.conv(c, True) for c in l]
            t = ''.join((' ' if groupes and k and k % 2 == 0 and c.strip() else '') + c for k, c in enumerate(cellules))
            t = quand(nettoyer_maths(t))
            if groupes or 'gather' in nom or not nom:
                t = virgules(t)
            if not t and not suffixe:
                continue
            if not neuf and not l[0].strip() and len(l) > 1 and self.opt('suite_alignement') == 'coller' \
                    and (RE_SUITE.match(sans_marqueurs(t)) or RE_ATTENTE.search(sans_marqueurs(rendu[-1]))):
                rendu[-1] += t + suffixe  # ligne qui continue la précédente (&= ...)
            else:
                rendu.append(t + suffixe)
            neuf = False
        return SAUT + LIGNE.join(rendu) + fin + LIGNE

    def tableau(self, contenu, nom, args=''):
        n_args = 2 if nom in ('tabular*', 'tabularx', 'tabulary') else 1
        p, spec = 0, ''
        for _ in range(n_args):
            p = ml.sauter_options(contenu, p)
            spec, p = lire_arg(contenu, p)
        if nom in ('tblr', 'longtblr', 'talltblr', 'NiceTabular'):
            spec = '' if '=' in spec else spec
        colonnes = ml.colonnes(self, spec, False)
        corps = ml.sans_filets(ml.ordre_longtable(contenu[p:]))
        rendu = []
        for l in decouper(corps):
            cell = []
            for c in l:
                large = 1
                m = re.match(r'\s*\\(?:multicolumn|SetCell)\s*', c)
                if m and 'multicolumn' in m.group(0):
                    k, q = lire_arg(c, m.end())
                    _, q = lire_arg(c, q)
                    c, q = lire_arg(c, q)
                    large = min(max(self.nombre(k), 1), 50)
                cell.append(re.sub(r'\s+', ' ', sans_marqueurs(self.conv(c, False)).replace(SAUT, ' ').replace(LIGNE, ' ')).strip())
                cell += [''] * (large - 1)
            if any(cell):
                rendu.append(colonnes.joindre(cell, self.opt('separateur_tableau')))
        return LIGNE + LIGNE.join(rendu) + LIGNE


# ---------------------------------------------------------------- utilitaires

def joindre_cas(cellules):
    """Colonnes de cases ou d'un système : « x^2 si x>0 », mais « 2x+y=1 » si une relation ou un signe les relie."""
    res = ''
    for c in cellules:
        nu, avant = sans_marqueurs(c).strip(), sans_marqueurs(res).strip()
        if nu and avant and not re.match(r'[=<>+*/×≤≥±,;.!-]|(?:in|equiv|notin|subset)\b', nu) and not re.search(r'(?:[=<>+*/×≤≥±-]|\b(?:in|equiv))$', avant):
            res += ' ' + c.lstrip()
        else:
            res += CELLULE + c if avant and nu else c
    return res


def lettre_seule(s, k):
    """s[k] est-il une lettre isolée du source (variable), ni un mot ni la fin d'une commande ?"""
    if not (0 <= k < len(s) and s[k].isascii() and s[k].isalpha()):
        return False
    avant, apres = s[k - 1:k], s[k + 1:k + 2]
    return not (avant.isalpha() or avant in ('\\', '_', '^') or apres.isalpha())


def romain(k):
    if not 0 < k < 4000:
        return str(k)
    r = ''
    for v, x in ((1000, 'm'), (900, 'cm'), (500, 'd'), (400, 'cd'), (100, 'c'), (90, 'xc'), (50, 'l'), (40, 'xl'),
                 (10, 'x'), (9, 'ix'), (5, 'v'), (4, 'iv'), (1, 'i')):
        r += x * (k // v)
        k %= v
    return r


def format_compteur(k, style):
    if style in ('alph', 'Alph'):
        r = chr(96 + k) if 0 < k <= 26 else str(k)
        return r.upper() if style == 'Alph' else r
    if style in ('roman', 'Roman'):
        r = romain(k)
        return r.upper() if style == 'Roman' else r
    if style == 'fnsymbol':
        return '*' * k
    return str(k)


def si_vide(t):
    r"""Idiome \if\relax\detokenize{#5}\relax A\else B\fi : A si l'argument est vide, sinon B."""
    return re.sub(r'\\if\\relax\\detokenize\{([^{}]*)\}\\relax(.*?)\\else(.*?)\\fi',
                  lambda m: m.group(2) if not m.group(1).strip() else m.group(3), t, flags=re.S)


def substituer(modele, args, emballer=None):
    """#1..#9 -> argument ; #P1 -> argument entre parenthèses si nécessaire."""
    def r(m):
        if m.group(0) == '##':
            return '#'
        k = int(m.group(2))
        if k > len(args):
            return ''
        a = args[k - 1]
        if emballer:
            return emballer(a) if m.group(1) else a
        # \\alpha#1 avec n ne doit pas donner \\alphan, ni #1x avec \\pi donner \\pix
        if a[:1].isalpha() and re.search(r'\\[A-Za-z@]+$', modele[:m.start()][-40:]):
            a = ' ' + a
        if modele[m.end():m.end() + 1].isalpha() and re.search(r'\\[A-Za-z@]+$', a[-40:]):
            a += ' '
        return a
    return re.sub(r'##(?=\d)|#(P?)(\d)', r, modele)


def nettoyer_maths(t):
    t = t.replace(SAUT, ' ')
    t = re.sub(r'[ ]{2,}', ' ', t)
    t = re.sub(r'([({]) ', r'\1', t)
    t = re.sub(r' ([),;])', r'\1', t)
    return t.strip(' ')


def quand(t):
    """\\underset{x\\to a}{\\rightarrow} : f(x)->l quand x->a (la condition va après la limite)."""
    return re.sub(QUAND + r'([^' + QUAND + r']*)' + QUAND + r'(\S*?)(?=[,;.]?(?:\s|$))',
                  lambda m: m.group(2) + ' quand ' + m.group(1), t)


def decimale(t, k):
    """La virgule t[k] est-elle décimale (3,5) et non un séparateur (1,2,3 ou y<=3,0<=x) ?"""
    g = re.search(r'(.?)(?<![\d])\d+$', t[max(0, k - 30):k])
    d = re.compile(r'\d+(.{0,2})').match(t, k + 1)
    if not g or not d or g.group(1) == ',' or d.group(1)[:1] == ',':
        return False
    if g.group(1) == '.' or d.group(1)[:1] == '.' and d.group(1)[1:2].isdigit():
        return False
    relation = re.compile(r'[<>=]|!=')
    return not (relation.match(d.group(1).strip() or ' ') and relation.search(t[:k]))


def virgules(t):
    """Espace après une virgule de premier niveau (hors parenthèses, accolades, intervalles)."""
    res, prof, intervalle = [], 0, False
    for k, c in enumerate(t):
        if c in '({':
            prof += 1
        elif c in ')}':
            prof -= 1
        elif c == '[' and t[k + 1:k + 2] == '|':
            prof += 1   # [|1,n|]
        elif c == ']' and t[k - 1:k] == '|':
            prof -= 1
        elif c in '[]' and prof == 0:
            intervalle = not intervalle
        res.append(c)
        if c == ',' and prof == 0 and not intervalle and t[k + 1:k + 2] not in (' ', '') and not decimale(t, k):
            res.append(' ')
    return ''.join(res)


def resoudre_espacements(t):
    def r(m):
        run = m.group(0)
        av = m.string[m.start() - 1] if m.start() > 0 else ''
        ap = m.string[m.end()] if m.end() < len(m.string) else ''
        if GRAND in run:
            return '' if (not ap or ap in ' \n)]},;.:' + LIGNE + SAUT) else ' '
        if CELLULE in run and av.isalnum() and ap.isalnum():
            return ' '
        if SOUPLE in run and av.isalpha() and ap.isalpha():
            return ' '
        return ''
    return re.sub('[' + ESPACEMENTS + ']+', r, t)


def finaliser(t):
    t = resoudre_espacements(t).replace(QUAND, ' ')
    # retours à la ligne du source : gardés après une fin de phrase, sinon espace
    morceaux = re.split('([' + SAUT + LIGNE + '])', t)
    res = []
    for m in morceaux:
        if m == LIGNE:
            res.append('\n')
        elif m == SAUT:
            avant = next((x.rstrip(' \t')[-1] for x in reversed(res) if x.rstrip(' \t')), '')
            res.append('\n' if avant in ('.', ':', ';', '!', '?', '\n', '') else ' ')
        else:
            res.append(m)
    t = ''.join(res)
    t = t.replace('« ', '«').replace(' »', '»').replace('«\u00a0', '«').replace('\u00a0»', '»')
    lignes = []
    for l in t.split('\n'):
        l = re.sub(r'[ \t]{2,}', ' ', l).strip()
        l = re.sub(r' +([,;:!?)])', r'\1', l)   # pas d'espace avant la ponctuation
        l = re.sub(r' +\.(?=$|\s+[A-ZÀ-Ý])', '.', l)
        l = re.sub(r'\( +', '(', l)
        l = re.sub(r'^([—•]) +', r'\1', l)
        if restaurer(l).strip():
            lignes.append(l)
    return restaurer('\n'.join(lignes).replace(VIRGULE, ',')).rstrip() + '\n'


def lire_fichier(p):
    data = p.read_bytes()
    for enc in ('utf-8-sig', 'cp1252'):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            pass
    return data.decode('latin-1')


def charger_regles(perso_chemin=None):
    base = Regles()
    base.charger(ICI / 'regles.txt')
    perso = Regles()
    perso.charger(Path(perso_chemin) if perso_chemin else ICI / 'macros-perso.txt')
    return base, perso


def convertir(chemin, base, perso):
    p = Purgeur(base, perso, chemin.parent)
    source = lire_fichier(chemin)
    if chemin.suffix.lower() not in EXTENSIONS_MD and '$' not in source and not re.search(r'\\(?:[A-Za-z]{3,}|[\[(])', source):
        return '\n'.join(l.rstrip() for l in source.splitlines()).strip('\n') + '\n', {}      # .tex déjà purgé : laissé tel quel
    return p.document(source, chemin.suffix.lower() in EXTENSIONS_MD), p.inconnues


def convertir_texte(source, base=None, perso=None, markdown=False):
    if base is None:
        base, perso = charger_regles()
    return Purgeur(base, perso).document(source, markdown)


def cible_txt(f):
    """cours.md -> cours.txt, ou cours.md.txt si un cours.tex voisin prend déjà ce nom."""
    if f.suffix.lower() in EXTENSIONS_MD and any(f.with_suffix(e).exists() for e in EXTENSIONS_TEX):
        return f.with_name(f.name + '.txt')
    return f.with_suffix('.txt')


# ---------------------------------------------------------------- ligne de commande

def main(argv=None):
    ap = argparse.ArgumentParser(description='Purgeur LaTeX et Markdown vers texte linéaire.')
    ap.add_argument('chemins', nargs='+', help='fichiers .tex ou .md, ou dossiers')
    ap.add_argument('-o', '--sortie', help='fichier de sortie (un seul fichier en entrée)')
    ap.add_argument('--ecran', action='store_true', help="affiche le résultat au lieu de l'écrire")
    ap.add_argument('--ecraser', action='store_true', help='autorise le remplacement des .txt existants')
    ap.add_argument('--comparer', action='store_true', help="compare avec les .txt existants, n'écrit rien")
    ap.add_argument('--diff', help='avec --comparer : dossier où écrire les différences ligne à ligne')
    ap.add_argument('--perso', help='fichier de macros perso (défaut : macros-perso.txt)')
    ap.add_argument('--option', action='append', default=[], metavar='NOM=VALEUR',
                    help='change une option pour cette conversion : ' + ', '.join(OPTIONS))
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')

    base, perso = charger_regles(a.perso)
    for o in a.option:
        nom, _, val = o.partition('=')
        try:
            perso.option(nom.strip(), val.strip())
        except ValueError as e:
            ap.error(str(e))
    fichiers = []
    for c in map(Path, a.chemins):
        if c.is_dir():
            fichiers += sorted(f for f in c.rglob('*') if f.suffix.lower() in EXTENSIONS_TEX + EXTENSIONS_MD and f.is_file())
        elif c.is_file():
            fichiers.append(c)
        else:
            print(f'Introuvable : {c}', file=sys.stderr)
    if a.sortie and len(fichiers) != 1:
        ap.error('-o demande exactement un fichier en entrée')

    total = collections.Counter()
    scores = []
    for f in fichiers:
        cible = Path(a.sortie) if a.sortie else cible_txt(f)
        if a.comparer and not cible.exists():
            continue
        try:
            texte, inconnues = convertir(f, base, perso)
        except OSError as e:
            print(f'Illisible (fichier OneDrive en ligne ?) : {f.name}', file=sys.stderr)
            continue
        total.update(inconnues)
        if a.ecran:
            print(texte)
        elif a.comparer:
            try:
                ref = lire_fichier(cible)
            except OSError:
                continue
            ref_l = [l.strip() for l in ref.splitlines() if l.strip()]
            new_l = texte.rstrip('\n').split('\n')
            ratio = difflib.SequenceMatcher(None, ref_l, new_l, autojunk=False).ratio()   # lignes identiques
            scores.append(ratio)
            print(f'{ratio * 100:5.1f} %  {f.name}')
            if a.diff:
                d = Path(a.diff)
                d.mkdir(parents=True, exist_ok=True)
                (d / (f.stem + '.diff.txt')).write_text(
                    '\n'.join(difflib.unified_diff(ref_l, new_l, 'ton txt', 'purgeur', lineterm='', n=0)),
                    encoding='utf-8')
        else:
            if cible.exists() and not a.ecraser:
                print(f'Existe déjà, non remplacé : {cible.name} (option --ecraser pour remplacer)')
                continue
            cible.write_text(texte, encoding='utf-8')
            print(f'Écrit : {cible}')
    if scores:
        print(f'Moyenne : {sum(scores) / len(scores) * 100:.1f} % sur {len(scores)} fichiers')
    if total:
        print('\nCommandes inconnues (à définir dans macros-perso.txt si besoin) :')
        for k, v in total.most_common():
            print(f'  {k} : {v} fois')


if __name__ == '__main__':
    main()
