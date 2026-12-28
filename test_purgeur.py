"""Tests du purgeur : python test_purgeur.py  (aucune sortie = tout va bien)."""
from purgeur import convertir_texte, charger_regles

BASE, PERSO = charger_regles()


def c(tex):
    return convertir_texte(tex, BASE, PERSO).strip()


CAS = [
    # symboles et notation linéaire (tes txt)
    (r'$n\in\N$', 'n in N'),
    (r'$p\leq n$ et $f^{-1}$', 'p<=n et f^-1'),
    (r'$N_{n+1}$', 'N_(n+1)'),
    (r'$\#(F^E)=\#F^{\#E}$', '#(F^E)=#F^#E'),
    (r'$\begin{pmatrix}n\\p\end{pmatrix}$', '(n{p)'),
    (r'$\begin{pmatrix}3&7\\4&9\end{pmatrix}$', '(3 7\n4 9)'),
    (r'$\dfrac{n!}{(n-p)!}$', 'n!/(n-p)!'),
    (r'$\dfrac{x+1}{2}$', '(x+1)/2'),
    (r'$\dsum_{k=0}^n a_k$', 'sum_(k=0)^n a_k'),
    (r'$\lim\limits_{x\to a} f(x)$', 'lim_(x->a) f(x)'),
    (r'$\sqrt{1-x^2}$', 'sqrt(1-x^2)'),
    (r'$x\ln x$', 'xlnx'),
    (r'$\overline{A\cup B}$', '(A U B)_bar'),
    (r'$\emptyset$', '{\\}'),
    (r'$A\Rightarrow B$', 'A => B'),
    (r'$a_{n}$, $e^{2x}$, $a^{+}$', 'a_n, e^(2x), a^+'),
    (r'$\forall x\in\R,\exists y>0, x<y$', 'forall x in R, exists y>0, x<y'),
    (r'$]a-\eta,a+\eta[\subset V$', ']a-eta,a+eta[ subset V'),
    (r'$f(x)\underset{x\to a}{\rightarrow}\ell$ donc', 'f(x)->l quand x->a donc'),
    (r'$A_n^p=\left\{\begin{array}{ll}1& si p=0\\0& si p>n\end{array}\right.$', 'A_n^p={1 si p=0{0 si p>n}'),
    (r'$\left\{1\right\}$', '{1}'),
    (r'$$f est bijective \Leftrightarrow f est injective$$', 'f est bijective <=> f est injective'),
    # texte
    (r"\'Etude \`a \c{c}a, \og bien \fg{} !", 'Étude à ça, «bien»!'),
    (r'\textbf{Gras} et \emph{penché}', 'Gras et penché'),
    # structure
    ('\\section{Ensembles}\n\\begin{Def}[\\textbf{Fini}]\nTexte.\n\\end{Def}\n\\begin{demo}\nPreuve.\n\\end{demo}',
     '1 Ensembles\nDéfinition 1.1 (Fini):\nTexte.\nDémo 1.1:\nPreuve.'),
    ('\\Rq{Si $E$ est fini.}', 'Remarque: Si E est fini.'),
    ('\\exemple{\nLigne.}', 'Exemple:\nLigne.'),
    ('\\begin{itemize}\n\\item A\n\\begin{itemize}\\item[$\\star$] B\\end{itemize}\n\\end{itemize}', '—A\n•(*) B'),
    ('\\begin{description}\\item[ Hérédité: ] On suppose.\\end{description}', '—(Hérédité): On suppose.'),
    ('\\begin{enumerate}\\item un\\item deux\\end{enumerate}', '1. un\n2. deux'),
    ('\\title{- Chapitre 12- \\\\\nDénombrement}', '-Chapitre 12-\nDénombrement'),
    ('\\begin{exo}[$(\\star\\star)$ Calcul]\nCalculer.\n\\end{exo}', 'EXERCICE 1 (**) (Calcul):\nCalculer.'),
    ('une phrase\ncoupée. Suite\nici.', 'une phrase coupée. Suite ici.'),
    ('Fin.\nNouvelle ligne', 'Fin.\nNouvelle ligne'),
    # macros du document et macros perso
    ('\\newcommand{\\ens}[1]{\\left\\{#1\\right\\}}\n$\\ens{a,b}$', '{a,b}'),
    ('\\def\\carre#1{#1^2}$\\carre{x}$', 'x^2'),
    ('\\DeclareMathOperator{\\Tr}{Tr}$\\Tr A$', 'TrA'),
    ('\\newcommand{\\prof}[1]{}\\prof{gardé}', 'gardé'),   # macros-perso.txt prioritaire
    # lshort : constructions générales
    (r'\begin{equation*} a^2 + b^2 = c^2 \end{equation*}', 'a^2+b^2=c^2'),
    ('\\begin{align*}a &= b + c \\\\\n&= d\\end{align*}', 'a=b+c=d'),
    (r'$|x| = \begin{cases} -x & x < 0\\ x & x \geq 0 \end{cases}$', '|x|={-x x<0{x x>=0}'),
    (r'$\binom{n}{k}$', '(n{k)'),
    (r'\begin{tabular}{|c|c|}\hline P & Q \\ \hline V & F \\\hline\end{tabular}', 'P|Q\nV|F'),
    (r'\begin{tikzpicture}\draw (0,0) -- (1,1);\end{tikzpicture}', '[Figure]'),
    (r'$\sqrt[3]{2}$ et $\vec{a}$', 'sqrt[3](2) et vec a'),
    # \newenvironment maison : boîte tcolorbox qui redéfinit definition/proof, {,}, \setcounter{section}{-1}
    ('\\newenvironment{bloc}[2]{\\textbf{#1\\if\\relax\\detokenize{#2}\\relax\\else\\ --- #2\\fi}\\par}{}\n'
     '\\newenvironment{definition}[1][]{\\begin{bloc}{Definition \\theblk}{#1}}{\\end{bloc}}\n'
     '\\newenvironment{aside}[1][Note]{\\begin{bloc}{#1}{}}{\\end{bloc}}\n'
     '\\setcounter{section}{-1}\\section{Zero}\n\\begin{definition}[Rank]\nLet $x=28{,}000$.\n\\end{definition}\n'
     '\\begin{aside}\nTexte.\n\\end{aside}',
     '0 Zero\nDefinition 0.1 (Rank):\nLet x=28,000.\nNote\nTexte.'),
]

if __name__ == '__main__':
    echecs = 0
    for tex, attendu in CAS:
        obtenu = c(tex)
        if obtenu != attendu:
            echecs += 1
            print(f'ÉCHEC\n  source  : {tex!r}\n  attendu : {attendu!r}\n  obtenu  : {obtenu!r}')
    # aucun crash ni commande laissée brute sur les sources de lshort
    import pathlib
    from purgeur import convertir
    src = pathlib.Path(__file__).parent / 'ref' / 'lshort' / 'english' / 'src' / 'lshort-6.4' / 'src'
    if src.exists():
        texte, _ = convertir(src / 'lshort.tex', BASE, PERSO)
        assert len(texte) > 50000, 'lshort trop court : inclusion ratée ?'
    print(f'{len(CAS) - echecs}/{len(CAS)} cas réussis')
