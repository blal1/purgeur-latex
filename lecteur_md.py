"""Lecteur Markdown du purgeur : traduit le Markdown (CommonMark, GFM, Pandoc, Mathpix, Obsidian)
en LaTeX, que purgeur.py convertit ensuite. Le LaTeX déjà présent dans le .md passe tel quel.

Le texte ordinaire est « protégé » : les caractères spéciaux de LaTeX (% & # _ ...) y deviennent des
caractères privés, invisibles pour le moteur, et sont rétablis à la toute fin (restaurer).
"""
import html
import re

PRIVE = 0xE000
SPECIAUX = '\\{}$%&#_^~`\'"-<>'
_TOUT = {k: PRIVE + k for k in range(32, 127) if not chr(k).isalnum()}
_TEXTE = {ord(c): PRIVE + ord(c) for c in SPECIAUX}
_RETOUR = {PRIVE + k: k for k in range(32, 127)}


def proteger(t, tout=False):
    """Rend t littéral pour le moteur LaTeX. tout=True : ponctuation et espaces aussi (code)."""
    return t.translate(_TOUT if tout else _TEXTE)


def restaurer(t):
    return t.translate(_RETOUR)


# Commandes dont les arguments ne sont pas du texte : recopiées telles quelles
ARGS_BRUTS = set('''newcommand renewcommand providecommand DeclareRobustCommand DeclareMathOperator newtheorem
newenvironment renewenvironment NewDocumentCommand RenewDocumentCommand ProvideDocumentCommand
DeclareDocumentCommand NewDocumentEnvironment DeclarePairedDelimiter DeclarePairedDelimiterX def gdef let
label ref eqref pageref autoref cref Cref nameref cite citep citet parencite textcite autocite
includegraphics input include usepackage documentclass
setcounter addtocounter stepcounter newcounter setlength addtolength hspace vspace SI si qty unit num ang ce
ensuremath captionsetup hypersetup setlist color definecolor bibliography bibliographystyle graphicspath'''.split())

ENV_BRUTS = re.compile(r'(?:equation|align|alignat|flalign|gather|multline|eqnarray|displaymath|math|aligned|split|'
                       r'array|cases|[pbBvV]?matrix|smallmatrix|tikzpicture|pspicture|picture|tikzcd|CD|'
                       r'tabular[x*]?|longtable|tblr)\*?$')
ENV_CODE = ('verbatim', 'Verbatim', 'lstlisting', 'minted', 'alltt')

ENCADRES = {'note': 'Note', 'info': 'Info', 'tip': 'Astuce', 'hint': 'Astuce', 'important': 'Important',
            'warning': 'Attention', 'caution': 'Attention', 'danger': 'Danger', 'example': 'Exemple',
            'question': 'Question', 'quote': 'Citation', 'abstract': 'Résumé', 'summary': 'Résumé',
            'success': 'Réussi', 'failure': 'Échec', 'bug': 'Bogue', 'todo': 'À faire',
            'theorem': 'Théorème', 'definition': 'Définition', 'proof': 'Démo', 'lemma': 'Lemme',
            'proposition': 'Proposition', 'corollary': 'Corollaire', 'remark': 'Remarque', 'exercise': 'Exercice',
            'solution': 'Solution'}

BALISES_BLOC = set('''address article aside blockquote body center dd details dialog div dl dt fieldset figcaption
figure footer form h1 h2 h3 h4 h5 h6 header hr html main menu nav p section summary table tbody td tfoot th
thead title tr br'''.split())

RE_PUCE = re.compile(r'( {0,3})([-+*]|\d{1,9}[.)])(?=[ \t]|$)([ \t]*)')
RE_FENCE = re.compile(r'( {0,3})(`{3,}|~{3,})[ \t]*(.*)$')
RE_TITRE = re.compile(r' {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$')
RE_REGLE = re.compile(r' {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$')
RE_SEP_TABLE = re.compile(r' {0,3}\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$')
RE_REF = re.compile(r' {0,3}\[((?:[^\[\]\\]|\\.)+)\]:[ \t]*\n?[ \t]*(<[^<>\n]*>|[^\s<]\S*)'
                    r'(?:(?:[ \t]+|[ \t]*\n[ \t]*)("(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|\((?:[^()\\]|\\.)*\)))?[ \t]*(?=\n|$)')
RE_NOTE = re.compile(r' {0,3}\[\^([^\]\s]+)\]:[ \t]*(.*)$')
RE_BALISE = re.compile(r'</?([A-Za-z][A-Za-z0-9-]*)((?:\s+[A-Za-z_:@][\w:.@-]*(?:\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s"\'=<>`]+))?)*)\s*/?>')
RE_ENCADRE = re.compile(r'\[!([A-Za-z]+)\][+-]?[ \t]*(.*)$')
RE_AUTOLIEN = re.compile(r'<([A-Za-z][A-Za-z0-9+.-]{1,31}:[^\s<>]*|[\w.+-]+@[\w-]+(?:\.[\w-]+)+)>')
RE_URL = re.compile(r'(?:https?://|ftp://|www\.)[^\s<>]*[^\s<>?!.,:*_~\'")\]]')
RE_ATTRIBUTS = re.compile(r'\{[#.:][^{}\n]*\}')
RE_MATHS_LATEX = re.compile(r'[\\^_=<>+]')


def normaliser_ref(t):
    return re.sub(r'\s+', ' ', t.strip()).casefold()


def fin_groupe(s, i, ouvre='{', ferme='}'):
    """Indice après le groupe fermé qui commence en i, ou -1."""
    prof, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == '\\':
            i += 2
            continue
        if c == ouvre:
            prof += 1
        elif c == ferme:
            prof -= 1
            if prof == 0:
                return i + 1
        i += 1
    return -1


class LecteurMd:
    def __init__(self, connue, retours='majuscule'):
        self.connue = connue      # connue(nom) : la commande LaTeX existe-t-elle ?
        self.retours = retours    # majuscule | tous | phrase
        self.refs, self.notes = {}, {}
        self.doc_cmd = set()
        self.niveau = 0

    # ------------------------------------------------------------ document
    def document(self, source):
        source = source.replace('\r\n', '\n').replace('\r', '\n').replace('\0', '\ufffd')
        self.doc_cmd = set(re.findall(
            r'\\(?:(?:re)?newcommand|providecommand|DeclareMathOperator|DeclarePairedDelimiterX?|\w*DocumentCommand|def)'
            r'\*?\s*\{?\\([A-Za-z]+)', source))
        lignes = source.split('\n')
        tete = []
        if lignes and lignes[0].strip() in ('---', '+++'):
            fin = next((k for k in range(1, len(lignes)) if lignes[k].strip() in (lignes[0].strip(), '...')), 0)
            if fin and all(re.match(r'\s*$|\s*#|[\w"\'-]+\s*[:=]|\s+\S|- ', l) for l in lignes[1:fin]):
                for l in lignes[1:fin]:
                    m = re.match(r'(title|titre|subtitle)\s*[:=]\s*(.+)', l, re.I)
                    if m:
                        tete.append(self.titre(m.group(2).strip().strip('"\'')))
                lignes = lignes[fin + 1:]
        lignes = self.definitions(lignes)
        return ''.join(tete) + self.blocs(lignes)

    def definitions(self, lignes):
        """Retire et mémorise les définitions de liens [x]: url et de notes [^x]: texte."""
        res, i, fence = [], 0, None
        while i < len(lignes):
            l = lignes[i]
            m = RE_FENCE.match(l.lstrip('> '))
            if fence:
                if m and m.group(2).startswith(fence) and not m.group(3).strip():
                    fence = None
            elif m:
                fence = m.group(2)
            elif not l.startswith('    '):
                m = RE_NOTE.match(l)
                if m:
                    corps = [m.group(2)]
                    i += 1
                    while i < len(lignes) and (re.match(r'(?: {2,}|\t)\S', lignes[i]) or (
                            not lignes[i].strip() and i + 1 < len(lignes) and re.match(r'(?: {4}|\t)\S', lignes[i + 1]))):
                        corps.append(lignes[i].strip())
                        i += 1
                    self.notes.setdefault(m.group(1).casefold(), corps)
                    continue
                if not res or not res[-1].strip() or RE_TITRE.match(res[-1]) or res[-1] == '\x00':
                    m = RE_REF.match('\n'.join(lignes[i:i + 4]))
                    if m and normaliser_ref(m.group(1)):
                        self.refs.setdefault(normaliser_ref(m.group(1)), m.group(2).strip('<>'))
                        i += m.group(0).count('\n') + 1
                        res.append('\x00')
                        continue
            res.append(l)
            i += 1
        return [l for l in res if l != '\x00']

    # ------------------------------------------------------------ blocs
    def titre(self, t):
        t = RE_ATTRIBUTS.sub('', t).strip()
        return '\n\n\\mdtitre{' + self.inline(t) + '}\n\n' if t else ''

    @staticmethod
    def absorber(lignes, i):
        """Si la ligne i ouvre une formule ou un environnement LaTeX : indice de la ligne qui suit sa fin."""
        l = lignes[i].strip()
        for ouvre, ferme in (('$$', '$$'), ('\\[', '\\]')):
            if ouvre in l:
                reste = l[l.rfind(ouvre) + 2:] if ouvre == '\\[' else l
                ouvert = l.count('$$') % 2 == 1 if ouvre == '$$' else ferme not in reste
                if ouvert and (l.startswith(ouvre) or ouvre == '$$'):
                    for k in range(i + 1, len(lignes)):
                        if ferme in lignes[k]:
                            return k + 1
                        if not lignes[k].strip() and ouvre == '\\[':
                            break
        m = re.match(r'<(!--|\?|!\[CDATA\[|(?:script|style|pre|textarea)\b)', l, re.I)
        if m:
            ferme = {'!--': '-->', '?': '?>', '![CDATA[': ']]>'}.get(m.group(1), '</' + m.group(1).lower())
            for k in range(i, len(lignes)):
                if ferme in lignes[k].lower():
                    return k + 1
        if re.match(r'\\begin\s*\{', l):
            prof = 0
            for k in range(i, len(lignes)):
                prof += len(re.findall(r'\\begin\s*\{', lignes[k])) - len(re.findall(r'\\end\s*\{', lignes[k]))
                if prof <= 0:
                    return k + 1
        return i

    def debut_bloc(self, l, suivante=''):
        """La ligne interrompt-elle un paragraphe ?"""
        if RE_TITRE.match(l) or RE_REGLE.match(l) or re.match(r' {0,3}>', l) or re.match(r'\s{0,3}:::', l):
            return True
        m = RE_FENCE.match(l)
        if m and not (m.group(2)[0] == '`' and '`' in m.group(3)):
            return True
        m = RE_PUCE.match(l)
        if m and l[m.end():].strip() and (m.group(2) in '-+*' or m.group(2)[:-1] == '1'):
            return True
        return False

    def blocs(self, lignes):
        self.niveau += 1
        if self.niveau > 60:       # imbrication absurde : texte brut
            self.niveau -= 1
            return proteger('\n'.join(lignes))
        try:
            return self._blocs(lignes)
        finally:
            self.niveau -= 1

    def _blocs(self, lignes):
        lignes = [l.expandtabs(4) if '\t' in l[:len(l) - len(l.lstrip())] or RE_PUCE.match(l) else l for l in lignes]
        out, para = [], []
        i, n = 0, len(lignes)

        def clore():
            if para:
                out.append('\n\n' + self.inline('\n'.join(x.lstrip() for x in para).rstrip()) + '\n\n')
                para.clear()

        while i < n:
            l = lignes[i]
            if not l.strip():
                clore()
                i += 1
                continue
            fin = self.absorber(lignes, i)
            if fin > i:
                para.extend(lignes[i:fin])
                i = fin
                continue
            m = RE_FENCE.match(l)
            if m and not (m.group(2)[0] == '`' and '`' in m.group(3)):
                clore()
                retrait, clot, info = len(m.group(1)), m.group(2), m.group(3).strip()
                code = []
                i += 1
                while i < n and not re.match(r' {0,3}' + re.escape(clot[0]) + '{' + str(len(clot)) + r',}[ \t]*$', lignes[i]):
                    code.append(re.sub('^ {0,' + str(retrait) + '}', '', lignes[i]))
                    i += 1
                i += 1
                if re.match(r'\{?\.?math\b', info):
                    out.append('\n\n\\[' + '\n'.join(code) + '\\]\n\n')
                else:
                    out.append(self.code(code))
                continue
            if l.startswith('    ') and not para and '\\' not in l and '$' not in l:
                code = []
                while i < n and (lignes[i].startswith('    ') or not lignes[i].strip()):
                    code.append(lignes[i][4:])
                    i += 1
                out.append(self.code(code))
                continue
            m = RE_TITRE.match(l)
            if m:
                clore()
                out.append(self.titre(m.group(2) or ''))
                i += 1
                continue
            if para and re.match(r' {0,3}(=+|-+)[ \t]*$', l):     # titre souligné
                t = '\n'.join(x.strip() for x in para)
                para.clear()
                out.append(self.titre(t))
                i += 1
                continue
            if RE_REGLE.match(l):
                clore()
                i += 1
                continue
            if re.match(r' {0,3}>', l):
                clore()
                corps = []
                while i < n and lignes[i].strip():
                    if re.match(r' {0,3}>', lignes[i]):
                        corps.append(re.sub(r'^ {0,3}> ?', '', lignes[i]))
                    elif corps and corps[-1].strip() and not self.debut_bloc(lignes[i]):
                        corps.append(lignes[i])
                    else:
                        break
                    i += 1
                out.append(self.citation(corps))
                continue
            m = re.match(r'\s{0,3}(:{3,})[ \t]*(\S.*)$', l) or re.match(r'(!!!|\?\?\?)\+?[ \t]+(\S.*)$', l)
            if m:
                clore()
                corps, i = self.corps_encadre(lignes, i, m.group(1))
                nom = re.sub(r'^\{?\s*\.?', '', m.group(2)).split('}')[0].strip()
                cle, _, titre = nom.partition(' ')
                out.append(self.encadre(cle, titre.strip(' "') if not re.match(r'[.#]', titre) else '', corps))
                continue
            m = RE_PUCE.match(l)
            if m and (not para or self.debut_bloc(l)):
                clore()
                i = self.liste(lignes, i, out)
                continue
            if i + 1 < n and '|' in l and RE_SEP_TABLE.match(lignes[i + 1]) and \
                    len(self.cellules(l)) == len(self.cellules(lignes[i + 1])):
                clore()
                rangees = [self.cellules(l)]
                large = len(rangees[0])
                i += 2
                while i < n and '|' in lignes[i] and not self.debut_bloc(lignes[i]) \
                        and not (i + 1 < n and RE_SEP_TABLE.match(lignes[i + 1])):
                    c = self.cellules(lignes[i])
                    rangees.append((c + [''] * large)[:large])
                    i += 1
                out.append(self.table([[self.inline(c) for c in r] for r in rangees]))
                continue
            m = re.match(r' {0,3}[:~][ \t]+(\S.*)$', l)
            if m and (para or (out and out[-1].startswith('\n\n\\begin{description}'))):   # liste de définitions
                if para:
                    terme = para.pop()
                    clore()
                    out.append('\n\n\\begin{description}\\item[{' + self.inline(terme.strip()) + '}] ')
                corps = [m.group(1)]
                i += 1
                while i < n and (lignes[i].startswith('  ') or (
                        lignes[i].strip() and not re.match(r' {0,3}[:~][ \t]', lignes[i]) and not self.debut_bloc(lignes[i]))):
                    corps.append(lignes[i].strip())
                    i += 1
                debut = out.pop()
                out.append(debut.replace('\\end{description}\n\n', '\n\n') + self.blocs(corps).strip('\n') + '\\end{description}\n\n')
                continue
            if re.fullmatch(r'\s*(\[TOC\]|\[\[_TOC_\]\]|\[\[toc\]\]|:{3,})\s*', l, re.I):
                clore()
                i += 1
                continue
            para.append(l)
            i += 1
        clore()
        return ''.join(out)

    def corps_encadre(self, lignes, i, marque):
        i += 1
        corps = []
        if marque[0] != ':':       # MkDocs : contenu indenté
            while i < len(lignes) and (lignes[i].startswith('    ') or not lignes[i].strip()):
                corps.append(lignes[i][4:])
                i += 1
            return corps, i
        prof = 1
        while i < len(lignes):
            if re.match(r'\s{0,3}:{3,}\s*$', lignes[i]):
                prof -= 1
                if not prof:
                    return corps, i + 1
            elif re.match(r'\s{0,3}:{3,}\s*\S', lignes[i]):
                prof += 1
            corps.append(lignes[i])
            i += 1
        return corps, i

    def encadre(self, cle, titre, corps):
        nom = titre or ENCADRES.get(cle.lower(), cle.capitalize())
        return '\n\n\\begin{mdencadre}{' + self.inline(nom) + '}' + self.blocs(corps).strip('\n') + '\\end{mdencadre}\n\n'

    def citation(self, corps):
        m = RE_ENCADRE.match(corps[0].strip())
        if m:
            return self.encadre(m.group(1), m.group(2), corps[1:])
        return '\n\n\\begin{mdcitation}' + self.blocs(corps).strip('\n') + '\\end{mdcitation}\n\n'

    @staticmethod
    def code(lignes):
        while lignes and not lignes[-1].strip():
            lignes.pop()
        return '\n\n\\begin{mdcode}' + '\n'.join(proteger(x, True) for x in lignes) + '\\end{mdcode}\n\n' if lignes else ''

    @staticmethod
    def table(rangees):
        return '\n\n\\begin{mdtable}' + '\\\\'.join('&'.join(r) for r in rangees) + '\\end{mdtable}\n\n'

    def cellules(self, l):
        """Découpe une ligne de tableau aux | (hors code, formules et \\|)."""
        l = l.strip()
        l = l[1:] if l.startswith('|') else l
        res, cour, i = [], '', 0
        while i < len(l):
            c = l[i]
            if c == '\\' and i + 1 < len(l):
                cour += '|' if l[i + 1] == '|' and '$' not in cour else l[i:i + 2]
                i += 2
                continue
            if c == '`':
                k = l.find('`', i + 1)
                if k > 0 and '|' not in l[i:k]:
                    cour += l[i:k + 1]
                    i = k + 1
                    continue
            if c == '$':
                k = self.fin_dollar(l, i)
                if k > 0:
                    cour += l[i:k]
                    i = k
                    continue
            if c == '|':
                res.append(cour.strip())
                cour = ''
            else:
                cour += c
            i += 1
        if cour.strip() or not res or not l.endswith('|'):
            res.append(cour.strip())
        return res

    def liste(self, lignes, i, out):
        m = RE_PUCE.match(lignes[i])
        puce = m.group(2)
        ordonnee = puce[-1] in '.)'
        genre = puce[-1]
        items = []
        n = len(lignes)
        while i < n:
            m = RE_PUCE.match(lignes[i])
            if not m or m.group(2)[-1] != genre or RE_REGLE.match(lignes[i]):
                break
            espaces = len(m.group(3))
            contenu = lignes[i][m.end():]
            retrait = len(m.group(1)) + len(m.group(2)) + (espaces if 1 <= espaces <= 4 and contenu.strip() else 1)
            corps = [lignes[i][retrait:] if contenu.strip() else '']
            i += 1
            fence = RE_FENCE.match(corps[0])
            fence = fence.group(2) if fence else None
            while i < n:
                l = lignes[i]
                if not l.strip():
                    k = i
                    while k < n and not lignes[k].strip():
                        k += 1
                    if k < n and len(lignes[k]) - len(lignes[k].lstrip()) >= retrait and any(x.strip() for x in corps):
                        corps.extend([''] * (k - i))
                        i = k
                        continue
                    break
                if len(l) - len(l.lstrip()) >= retrait:
                    corps.append(l[retrait:])
                    f = RE_FENCE.match(l[retrait:])
                    if f:
                        fence = None if fence and f.group(2).startswith(fence) else (fence or f.group(2))
                    i += 1
                    continue
                if fence or not corps[-1].strip() or RE_PUCE.match(l) or self.debut_bloc(l) \
                        or re.match(r'\s*\\(section|subsection|end|item)', l):
                    break
                corps.append(l.lstrip())   # suite « paresseuse » du paragraphe
                i += 1
            items.append(corps)
            k = i
            while k < n and not lignes[k].strip():
                k += 1
            if k < n and k > i:
                m2 = RE_PUCE.match(lignes[k])
                if not m2 or m2.group(2)[-1] != genre:
                    break
                i = k
        env = 'enumerate' if ordonnee else 'itemize'
        opt = f'[label=\\arabic*{genre},start={int(puce[:-1])}]' if ordonnee else ''
        out.append('\n\n\\begin{' + env + '}' + opt)
        for corps in items:
            m = re.match(r'\[([ xX])\][ \t]+', corps[0])
            coche = ''
            if m:
                corps[0] = corps[0][m.end():]
                coche = '\\mdreste ' if m.group(1) == ' ' else '\\mdfait '
            out.append('\n\\item {}' + coche + self.blocs(corps).strip('\n') + '\n')
        out.append('\\end{' + env + '}\n\n')
        return i

    # ------------------------------------------------------------ texte
    @staticmethod
    def fin_dollar(s, i):
        """s[i] == '$' : indice après la formule, ou -1 si ce $ est un simple dollar."""
        if s.startswith('$$', i):
            k = s.find('$$', i + 2)
            return k + 2 if k > 0 else -1
        k = i + 1
        while k < len(s):
            if s[k] == '\\':
                k += 2
                continue
            if s[k] == '$':
                break
            if s.startswith('\n\n', k):
                return -1
            k += 1
        else:
            return -1
        if k >= len(s):
            return -1
        dedans = s[i + 1:k]
        if not dedans.strip():
            return -1
        if s[k + 1:k + 2].isdigit() and not re.search(r'[\\^_=]', dedans):
            return -1          # $20 et $30
        if dedans[0].isspace() and not RE_MATHS_LATEX.search(dedans) and not re.fullmatch(r'\s*[A-Za-z]\s*', dedans):
            return -1          # 5 $ et 10 $
        if dedans[-1].isspace() and not dedans[0].isspace() and not RE_MATHS_LATEX.search(dedans) and len(dedans.split()) > 1:
            return -1
        return k + 1

    def latex(self, s, i):
        """s[i] == '\\'. Renvoie (sortie, indice)."""
        suiv = s[i + 1:i + 2]
        if not suiv:
            return proteger('\\'), i + 1
        if suiv == '\n':
            return '\n\n', i + 2
        if suiv in '([':
            ferme = '\\)' if suiv == '(' else '\\]'
            k = s.find(ferme, i + 2)
            if k > 0:
                return s[i:k + 2], k + 2
            return proteger(suiv), i + 2
        if suiv == '\\':
            if re.match(r'\\\\(?:\[[^\]\n]*\])?\s*(\n|$)', s[i:i + 40]) or re.search(r'[\s}]$', s[max(0, i - 1):i]):
                return '\n\n', i + 2
            return proteger('\\'), i + 2
        avant = s[i - 1:i]
        if suiv in '\'`^"~=.' and re.match(r'\{?\\?[A-Za-z]', s[i + 2:i + 4]) and (
                s[i + 2] == '{' or suiv in "'`^" and s[i + 2] in 'aeiouyAEIOUY\\' or avant.isalpha()):
            k = fin_groupe(s, i + 2) if s[i + 2] == '{' else i + 3
            if s[i + 2] == '\\':
                k = i + 4
            return s[i:k], k
        if suiv in ',;: ' or (suiv == '!' and avant.isalnum()):
            return s[i:i + 2], i + 2
        if not (suiv.isascii() and suiv.isalpha()):
            if suiv.isascii() and not suiv.isalnum():
                return proteger(suiv), i + 2
            return proteger('\\'), i + 1
        nom = re.match(r'[A-Za-z]+', s[i + 1:i + 60]).group(0)
        j = i + 1 + len(nom)
        chemin = re.search(r'(?:[A-Za-z]:|[\w.]\\[\w.]*|\\\\[\w.]+)$', s[max(0, i - 40):i]) or re.match(r'\\\w+\\\w+\\', s[i:i + 80])
        if (chemin and s[j:j + 1] not in ('{', '[')) or not (
                self.connue(nom) or nom in self.doc_cmd or s[j:j + 1] in ('{', '*')):
            m = re.match(r'\\[\w.\\-]*', s[i:])
            return proteger(m.group(0)), i + m.end()
        if nom in ('begin', 'end'):
            return self.environnement(s, i, j, nom)
        if nom in ('verb', 'lstinline', 'mintinline', 'url', 'path', 'nolinkurl'):
            k = j
            if s[k:k + 1] == '*':
                k += 1
            if nom == 'mintinline':
                k = max(fin_groupe(s, k), k)
            if s[k:k + 1] == '[':
                k = max(fin_groupe(s, k, '[', ']'), k)
            if s[k:k + 1] == '{' and nom != 'verb':
                f = fin_groupe(s, k)
            else:
                f = s.find(s[k:k + 1] or '\0', k + 1) + 1
            return (proteger(s[k + 1:f - 1], True), f) if f > k else (proteger(s[i:j]), j)
        if s[j:j + 1] == '*':
            j += 1
        if nom == 'def' or nom == 'let':
            m = re.match(r'\s*\\[A-Za-z@]+[^{\n]*', s[j:])
            j += m.end() if m else 0
            if nom == 'let':
                return s[i:j], j
        if nom in ARGS_BRUTS:
            while True:
                k = j
                while s[k:k + 1] == ' ':
                    k += 1
                if s[k:k + 1] == '{':
                    f = fin_groupe(s, k)
                elif s[k:k + 1] == '[':
                    f = fin_groupe(s, k, '[', ']')
                elif nom.endswith(('newcommand', 'let', 'DocumentCommand', 'Delimiter')) and re.match(r'\\[A-Za-z]+', s[k:]):
                    f = k + re.match(r'\\[A-Za-z]+', s[k:]).end()
                else:
                    break
                if f < 0:
                    break
                j = f
            return s[i:j] + ' ' if nom not in ('ref', 'eqref', 'cite') else s[i:j], j
        # commande ordinaire : options brutes, arguments convertis comme du texte
        res = s[i:j]
        while s[j:j + 1] in ('[', '{') and j < len(s):
            if s[j] == '[':
                f = fin_groupe(s, j, '[', ']')
                if f < 0 or '\n\n' in s[j:f] or (nom != 'item' and '{' not in s[f:f + 1] and nom not in ('footnote',)):
                    break
                res += '[' + self.inline(s[j + 1:f - 1]) + ']'
            else:
                f = fin_groupe(s, j)
                if f < 0:
                    break
                res += '{' + self.inline(s[j + 1:f - 1]) + '}'
            j = f
        if res[-1].isalpha():
            res += ' '
            while s[j:j + 1] == ' ' and nom != 'item':
                j += 1
        return res, j

    def environnement(self, s, i, j, genre):
        f = fin_groupe(s, j) if s[j:j + 1] == '{' else -1
        if f < 0:
            return proteger(s[i:j]), j
        env = s[j + 1:f - 1].strip()
        if genre == 'end':
            return s[i:f], f
        if ENV_BRUTS.match(env) or env in ENV_CODE:
            prof, fin = 0, -1
            for m in re.finditer(r'\\(begin|end)\s*\{' + re.escape(env) + r'\}', s[i:]):
                prof += 1 if m.group(1) == 'begin' else -1
                if prof == 0:
                    fin = i + m.end()
                    break
            if fin > 0:
                bloc = s[i:fin]
                if env in ENV_CODE:
                    dedans = bloc[f - i:bloc.rfind('\\end')]
                    dedans = re.sub(r'^\s*?(\[[^\]]*\])?(\{[^}]*\})?\n', '', dedans) if env in ('lstlisting', 'minted') else dedans
                    return self.code(dedans.strip('\n').split('\n')), fin
                return bloc, fin
        res, k = s[i:f], f       # options et arguments de l'environnement : bruts
        while s[k:k + 1] in ('[', '{') and k < len(s):
            g = fin_groupe(s, k, s[k], ']' if s[k] == '[' else '}')
            if g < 0:
                break
            res += s[k:g]
            k = g
        return res, k

    def html(self, s, i, noeuds):
        """s[i] == '<'. Renvoie l'indice suivant ou -1."""
        m = RE_AUTOLIEN.match(s, i)
        if m:
            noeuds.append(proteger(m.group(1), True))
            return m.end()
        if s.startswith('<!--', i):
            k = s.find('-->', i + 4)
            return k + 3 if k > 0 else -1
        m = re.compile(r'<\?.*?\?>|<![A-Z][^>]*>|<!\[CDATA\[.*?\]\]>', re.S).match(s, i)
        if m:
            return m.end()
        m = RE_BALISE.match(s, i)
        if not m:
            return -1
        nom, attrs, ferme = m.group(1).lower(), m.group(2) or '', s[i + 1] == '/'
        if not ferme and nom in ('script', 'style', 'pre', 'table', 'a', 'sub', 'sup', 'code', 'kbd', 'del', 's', 'svg', 'math'):
            f = re.compile(r'</' + nom + r'\s*>', re.I).search(s, m.end())
            if f:
                dedans = s[m.end():f.start()]
                if nom in ('script', 'style', 'svg'):
                    pass
                elif nom == 'math':
                    alt = re.search(r'alttext="([^"]*)"', attrs)
                    noeuds.append('$' + html.unescape(alt.group(1)) + '$' if alt else proteger(html.unescape(re.sub('<[^>]+>', ' ', dedans))))
                elif nom == 'pre':
                    noeuds.append(self.code(html.unescape(re.sub('<[^>]+>', '', dedans)).strip('\n').split('\n')))
                elif nom == 'table':
                    noeuds.append(self.table_html(dedans))
                elif nom == 'a':
                    url = re.search(r'href\s*=\s*["\']?([^"\'\s>]+)', attrs)
                    texte = self.inline(dedans)
                    noeuds.append(self.lien(html.unescape(url.group(1)), texte) if url else texte)
                elif nom in ('sub', 'sup'):
                    noeuds.append(('\\textsubscript{' if nom == 'sub' else '\\textsuperscript{') + self.inline(dedans) + '}')
                elif nom in ('del', 's'):
                    noeuds.append('\\sout{' + self.inline(dedans) + '}')
                else:
                    noeuds.append(self.inline(dedans))
                return f.end()
        if nom == 'img':
            alt = re.search(r'alt\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', attrs)
            noeuds.append(self.image(proteger(html.unescape((alt.group(1) or alt.group(2) or '') if alt else ''))))
        elif nom in ('ul', 'ol'):
            noeuds.append('\\' + ('end' if ferme else 'begin') + '{' + ('itemize' if nom == 'ul' else 'enumerate') + '}')
        elif nom == 'li':
            noeuds.append('' if ferme else '\\item{} ')
        elif nom in BALISES_BLOC:
            noeuds.append('\n\n')
        return m.end()

    def table_html(self, t):
        rangees = []
        for r in re.findall(r'<tr\b[^>]*>(.*?)(?=</tr|<tr\b|$)', t, re.S | re.I):
            ligne = []
            for a, c in re.findall(r'<t[dh]\b([^>]*)>(.*?)(?=</t[dh]|<t[dh]\b|$)', r, re.S | re.I):
                ligne.append(self.inline(re.sub(r'\s+', ' ', c.strip())))
                span = re.search(r'colspan\s*=\s*["\']?(\d+)', a)
                ligne += [''] * (min(int(span.group(1)), 50) - 1 if span else 0)
            if ligne:
                rangees.append(ligne)
        return self.table(rangees) if rangees else ''

    @staticmethod
    def lien(url, texte):
        u = proteger(url, True)
        return u if restaurer(texte) == url or not texte.strip() else '\\href{' + u + '}{' + texte + '}'

    @staticmethod
    def image(alt):
        return '\\mdimage{' + alt + '}' if alt.strip() else '\\includegraphics{}'

    def crochet(self, s, i):
        """Lien, image, note ou citation. Renvoie (sortie, indice) ou None."""
        img = s[i] == '!'
        d = i + 1 if img else i
        # wiki-lien Obsidian
        m = re.compile(r'\[\[([^\[\]|\n]+)(?:\|([^\[\]\n]+))?\]\]').match(s, d)
        if m:
            return (self.image(proteger(m.group(1))) if img else proteger(m.group(2) or m.group(1))), m.end()
        m = re.compile(r'\[\^([^\]\s]+)\]').match(s, d)
        if m and m.group(1).casefold() in self.notes and self.niveau < 40:
            self.niveau += 1
            note = self.inline(' '.join(x for x in self.notes[m.group(1).casefold()] if x))
            self.niveau -= 1
            return '\\footnote{' + note + '}', m.end()
        f = self.fin_crochet(s, d)
        if f < 0:
            return None
        texte, url, fin = s[d + 1:f - 1], None, f
        if s[f:f + 1] == '(':
            m = re.compile(r'\(\s*(?:<((?:[^<>\n\\]|\\.)*)>|((?:[^\s()\\]|\\.|\((?:[^\s()\\]|\\.|\([^\s()\\]*\))*\))*))'
                           r'(?:\s+("(?:[^"\\]|\\.)*"|\'(?:[^\'\\]|\\.)*\'|\((?:[^()\\]|\\.)*\)))?\s*\)').match(s, f)
            if m:
                url, fin = m.group(1) if m.group(1) is not None else m.group(2), m.end()
        if url is None:
            m = re.compile(r'\[((?:[^\[\]\\]|\\.)*)\]').match(s, f)
            cle = normaliser_ref(m.group(1)) if m and m.group(1).strip() else normaliser_ref(texte)
            if cle in self.refs:
                url, fin = self.refs[cle], m.end() if m else f
        if url is None:
            m = re.match(r'(-?@[\w:.#$%&+?/-]+.*)$', texte)
            if m and not img:           # citation Pandoc [@cle, p. 3]
                return '[' + proteger(re.sub(r'-?@', '', texte)) + ']', f
            m = RE_ATTRIBUTS.match(s, f)
            if m:                       # [texte]{.classe}
                return self.inline(texte), m.end()
            return None
        m = RE_ATTRIBUTS.match(s, fin)
        fin = m.end() if m else fin
        url = html.unescape(re.sub(r'\\([!-/:-@\[-`{-~])', r'\1', url))
        dedans = self.inline(texte)
        return (self.image(dedans) if img else self.lien(url, dedans)), fin

    def fin_crochet(self, s, i):
        prof, k = 0, i
        while k < len(s):
            c = s[k]
            if c == '\\':
                k += 2
                continue
            if c == '`':
                m = re.compile(r'(`+)(?!`).*?(?<!`)\1(?!`)', re.S).match(s, k)
                k = m.end() if m else k + 1
                continue
            if c == '$':
                f = self.fin_dollar(s, k)
                k = f if f > 0 else k + 1
                continue
            if s.startswith('\n\n', k):
                return -1
            if c == '[':
                prof += 1
            elif c == ']':
                prof -= 1
                if prof == 0:
                    return k + 1
            k += 1
        return -1

    def saut(self, s, i, long_max):
        """Retour à la ligne simple en s[i] : fin de ligne gardée ou phrase recollée."""
        avant = s[s.rfind('\n', 0, i) + 1:i]
        if avant.endswith('  '):
            return '\n\n'
        suite = s[i + 1:i + 40].lstrip()
        if self.retours == 'tous':
            return '\n\n'
        if self.retours == 'phrase' or not suite or not avant.strip():
            return '\n'
        c = suite[0]
        if not (c.isupper() or c.isdigit() or c in '«-—•[(') or avant.rstrip()[-1:] in ',(':
            return '\n'
        if 60 <= len(avant) and long_max <= 100 and avant.rstrip()[-1:] not in '.:;!?$':
            return '\n'        # paragraphe coupé automatiquement à largeur fixe
        return '\n\n'

    def inline(self, s):
        self.niveau += 1
        try:
            if self.niveau > 90:
                return proteger(s)
            return self._inline(s)
        finally:
            self.niveau -= 1

    def _inline(self, s):
        noeuds, texte = [], []        # noeuds : chaîne prête, ou [char, nombre, ouvre, ferme]
        i, n = 0, len(s)
        accolades = []
        long_max = max((len(l) for l in s.split('\n')), default=0)

        def vider():
            if texte:
                noeuds.append(proteger(''.join(texte)))
                texte.clear()

        while i < n:
            c = s[i]
            if c == '\\':
                vider()
                r, i = self.latex(s, i)
                noeuds.append(r)
                continue
            if c == '`':
                m = re.compile(r'(`+)(.+?)(?<!`)\1(?!`)', re.S).match(s, i)
                if m:
                    vider()
                    code = m.group(2).replace('\n', ' ')
                    if code.strip() and code[0] == code[-1] == ' ':
                        code = code[1:-1]
                    noeuds.append(proteger(code, True))
                    i = m.end()
                    a = RE_ATTRIBUTS.match(s, i)
                    i = a.end() if a else i
                else:
                    k = i
                    while k < n and s[k] == '`':
                        k += 1
                    texte.append(s[i:k])
                    i = k
                continue
            if c == '$':
                if s.startswith('$`', i):       # GitLab / GitHub $`x`$
                    k = s.find('`$', i + 2)
                    if k > 0:
                        vider()
                        noeuds.append('$' + s[i + 2:k] + '$')
                        i = k + 2
                        continue
                k = self.fin_dollar(s, i)
                if k > 0:
                    vider()
                    noeuds.append(s[i:k])
                    i = k
                    continue
            elif c == '<':
                vider()
                k = self.html(s, i, noeuds)
                if k > 0:
                    i = k
                    continue
            elif c == '[' or (c == '!' and s[i + 1:i + 2] == '['):
                r = self.crochet(s, i)
                if r:
                    vider()
                    noeuds.append(r[0])
                    i = r[1]
                    continue
            elif c == '&':
                m = re.compile(r'&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});').match(s, i)
                if m:
                    vider()
                    noeuds.append(proteger(html.unescape(m.group(0))))
                    i = m.end()
                    continue
            elif c in '*_' or (c in '~=+' and s.startswith(c * 2, i)):
                k = i
                while k < n and s[k] == c:
                    k += 1
                vider()
                av, ap = s[i - 1:i] or ' ', s[k:k + 1] or ' '
                if c == '*' and k - i == 1 and av.isdigit() and ap.isdigit():
                    noeuds.append(proteger(c) if c in SPECIAUX else c)   # 2*3*4 : un produit, pas de l'italique
                    i = k
                    continue
                pav, pap = not (av.isalnum() or av.isspace()), not (ap.isalnum() or ap.isspace())
                gauche = not ap.isspace() and (not pap or av.isspace() or pav)
                droite = not av.isspace() and (not pav or ap.isspace() or pap)
                if c == '_':
                    gauche, droite = gauche and (not droite or pav), droite and (not gauche or pap)
                noeuds.append([c, k - i, gauche, droite])
                i = k
                continue
            elif c in '^~':                     # Pandoc : 2^10^ et H~2~O
                m = re.compile(re.escape(c) + r'([^\s^~]+)' + re.escape(c) + r'(?!' + re.escape(c) + ')').match(s, i)
                if m:
                    vider()
                    noeuds.append(('\\textsuperscript{' if c == '^' else '\\textsubscript{') + self.inline(m.group(1)) + '}')
                    i = m.end()
                    continue
                if c == '^' and s[i + 1:i + 2] == '[':     # note en ligne ^[texte]
                    f = self.fin_crochet(s, i + 1)
                    if f > 0:
                        vider()
                        noeuds.append('\\footnote{' + self.inline(s[i + 2:f - 1]) + '}')
                        i = f
                        continue
            elif c == '{':
                f = fin_groupe(s, i)
                if f > 0 and re.match(r'\{\s*\\[A-Za-z]+', s[i:i + 30]):      # {\bf texte}
                    vider()
                    noeuds.append('{' + self.inline(s[i + 1:f - 1]) + '}')
                    i = f
                    continue
            elif c in 'hfw' and (i == 0 or not s[i - 1].isalnum()):
                m = RE_URL.match(s, i)
                if m:
                    vider()
                    noeuds.append(proteger(m.group(0), True))
                    i = m.end()
                    continue
            elif c == '\n':
                vider()
                if s.startswith('\n\n', i) or not s[i + 1:].split('\n', 1)[0].strip():
                    noeuds.append('\n\n')
                else:
                    noeuds.append(self.saut(s, i, long_max))
                i += 1
                while i < n and s[i] in ' \t':
                    i += 1
                continue
            texte.append(c)
            i += 1
        vider()
        self.emphase(noeuds)
        return ''.join(x if isinstance(x, str) else proteger(x[0] * x[1]) for x in noeuds)

    @staticmethod
    def emphase(noeuds):
        """Retire les marqueurs * _ ~~ == ++ appariés (algorithme de CommonMark)."""
        pile = []        # indices des ouvrants
        for k, nd in enumerate(noeuds):
            if isinstance(nd, str):
                continue
            c, _, ouvre, ferme = nd
            while ferme and nd[1] > 0:
                trouve = None
                for p in reversed(pile):
                    o = noeuds[p]
                    if o[0] == c and o[1] > 0 and not (
                            c in '*_' and (o[3] or ouvre) and (o[4] + nd[4 if len(nd) > 4 else 1]) % 3 == 0
                            and not (o[4] % 3 == 0 and nd[1] % 3 == 0)):
                        trouve = p
                        break
                if trouve is None:
                    break
                o = noeuds[trouve]
                pas = 2 if c in '~=+' or (o[1] >= 2 and nd[1] >= 2) else 1
                if o[1] < pas or nd[1] < pas:
                    break
                o[1] -= pas
                nd[1] -= pas
                if c == '~':        # barré : le sens change, on le signale
                    noeuds[trouve] = '\\sout{'
                    noeuds[k] = '}'
                    pile = [p for p in pile if p < trouve]
                    break
                pile = [p for p in pile if p < trouve or (p == trouve and o[1] > 0)]
            if isinstance(noeuds[k], list) and ouvre and nd[1] > 0:
                nd.append(nd[1])
                pile.append(k)


def vers_latex(source, connue, retours='majuscule'):
    return LecteurMd(connue, retours).document(simple_echappement(source, connue))


def simple_echappement(source, connue):
    r"""Texte échappé deux fois (\\\\mathbb, \\\\item\\[a.]), fréquent après un export JSON ou une OCR."""
    doubles = [n for n in re.findall(r'(?<!\\)\\\\([A-Za-z]{2,})', source) if connue(n)]
    simples = [n for n in re.findall(r'(?<!\\)\\([A-Za-z]{2,})', source) if connue(n)]
    if len(doubles) < 2 or len(simples) >= len(doubles):
        return source
    source = source.replace('\\\\', '\\')
    return re.sub(r'(\\(?:item|(?:sub)*section|paragraph|chapter|begin|end))\\([*\[])', r'\1\2', source)
