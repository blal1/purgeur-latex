"""Tests des ajouts : exactitude des maths, LaTeX personnalisable, Markdown."""
from purgeur import convertir_texte, charger_regles

BASE, PERSO = charger_regles()

TEX = [
    # colonnes de cases : la condition reste séparée de la valeur, les systèmes restent collés
    (r'$f(x)=\begin{cases}x^2\sin(1/x)&x\neq 0\\0&x=0\end{cases}$', 'f(x)={x^2sin(1/x) x!=0{0 x=0}'),
    (r'$g=\begin{cases}(x-1)&\text{si }x\leq 1\\(x)&\text{sinon}\end{cases}$', 'g={(x-1) si x<=1{(x) sinon}'),
    (r'$\left\{\begin{array}{rcrcl}2x&+&(y)&=&1\\x&-&y&=&(3)\end{array}\right.$', '{2x+(y)=1{x-y=(3)}'),

    # alignement : une ligne qui n'est pas la suite de la précédente reste à part
    (r'$$\begin{aligned}& x\geq 0\Rightarrow k>1\\& y\geq 0\Rightarrow k<9\end{aligned}$$', 'x>=0 => k>1\ny>=0 => k<9'),
    (r'\begin{itemize}\item[(a)] A\item[2)] B\item[Cas 1] C\end{itemize}', '(a) A\n2) B\n—(Cas 1) C'),
    # \path de TikZ et \verb non fermé n'avalent pas la suite
    (r'le $5^{ème}$ terme', 'le 5ème terme'),

    # texte tapé sans \text dans une formule, $ orphelin
    (r'$$\phi est solution de  (E) \Leftrightarrow  \phi-\phi_p   est solution de(H).$$', 'phi est solution de (E) <=> phi-phi_p est solution de(H).'),
    (r'$f(x)=0 et g(x)=0$', 'f(x)=0 et g(x)=0'),
    ('Prix 3$ environ.\n\nSoit $(E)$ un ensemble (fini) donc $x$.', 'Prix 3$ environ.\nSoit (E) un ensemble (fini) donc x.'),
    (r'$x y$ et $2 \cos (x) dx$', 'xy et 2cos(x)dx'),

    # accolade mal placée : le $$ orphelin ne doit pas avaler le paragraphe suivant
    ('\\Rq{On a:\n$$S=\\frac{a}{b}.}$$\nfin.\n\nSoit $(a_i)$ une famille.\n\n$$x=1$$', 'Remarque: On a:\nS=a/b.\nfin.\nSoit (a_i) une famille.\nx=1'),
    (r'a $6,8$ et $9$ puis $x=3,5$', 'a 6, 8 et 9 puis x=3,5'),
    (r'on pose $\begin{pmatrix}n\\k\end{pmatrix}=2$', 'on pose (n{k)=2'),

    # --- fractions : jamais d'ambiguïté mathématique
    (r'$\frac{\sqrt{3}}{2\sqrt{3}}$', 'sqrt(3)/(2sqrt(3))'),
    (r'$\frac{1}{2n}$', '1/(2n)'),
    (r'$\frac{1}{2\pi}$', '1/(2pi)'),
    (r'$\frac{1}{xy}$', '1/(xy)'),
    (r'$\frac{dx}{dt}$', 'dx/dt'),
    (r'$\frac{\partial f}{\partial x}$', 'df/dx'),
    (r'$\frac{1}{n!}$', '1/n!'),
    (r'$\frac{1}{x^2}$', '1/x^2'),
    (r'$\frac{1}{\sqrt{2}}$', '1/sqrt(2)'),
    (r'$\frac{1}{f(x)}$', '1/f(x)'),
    (r'$\frac{\pi}{12}\in I$', 'pi/12 in I'),
    (r'$\frac12\times 3$', '1/2×3'),
    (r'$2\frac{1}{3}$', '2(1/3)'),
    (r'$i \frac{1}{2}$', 'i(1/2)'),
    (r'$\cos \frac{\pi}{6}$', 'cos(pi/6)'),
    (r'$\frac12 x$', '(1/2)x'),
    (r'$\left(\frac{a}{b}\right)^2$', '(a/b)^2'),
    (r'${\frac{a}{b}}^2$', '(a/b)^2'),
    (r'$a \over b+1$', 'a/(b+1)'),
    (r'${n \choose k}$', '(n{k)'),
    (r'$\genfrac{(}{)}{0pt}{}{n}{k}$', '(n{k)'),
    (r'$\sum_{k=1}^n \frac1k$', 'sum_(k=1)^n 1/k'),
    # --- lettres et nombres
    (r'$2 x y$ et $4 i z$ et $A B=A C$', '2xy et 4iz et AB=AC'),
    (r'$f est injective$', 'f est injective'),
    (r'$x=3,5$', 'x=3,5'),
    (r'$-1\leq y\leq 3,0\leq y^2$', '-1<=y<=3, 0<=y^2'),
    (r'$1,2,3$', '1, 2, 3'),
    (r'$f^{\prime}(x)$, $f^{\prime\prime}$', "f'(x), f''"),
    (r'$90^{\circ}$ et $90^\circ$', '90° et 90°'),
    (r'$x\not\in A$, $A\not\subset B$, $a\not=b$', 'x notin A, A nsubset B, a!=b'),
    (r'$\underbrace{a+a}_{2}$', '(a+a)_2'),
    (r'$\lfloor x\rfloor+\lfloor -x\rfloor=-1$.', 'lfloor x rfloor+lfloor -x rfloor=-1.'),
    (r'$-\lfloor x\rfloor \in \mathbb{Z}$', '-lfloor x rfloor in Z'),
    (r'$$a=1\\b=2$$', 'a=1\nb=2'),
    (r'$$\begin{aligned}a&=b\\&=c\end{aligned}$$', 'a=b=c'),
    (r'$$\begin{aligned}a&=b\\c&=d\end{aligned}$$', 'a=b\nc=d'),
    (r'$$x=1 \tag{E}$$', 'x=1 (E)'),
    # --- commentaires, verbatim
    ('a\\\\% com\nb', 'a\nb'),
    (r'50\% de 3', '50% de 3'),
    ('\\begin{verbatim}\ndef f(x):\n    return x % 2\n\\end{verbatim}', 'def f(x):\n    return x % 2'),
    (r'\verb|a%b_c| et \lstinline{x_1 % 2} et \url{http://a.fr/x%20y_z}', 'a%b_c et x_1 % 2 et http://a.fr/x%20y_z'),
    ('avant \\iffalse caché \\fi après', 'avant après'),
    # --- références
    ('\\begin{Th}\\label{t}A\\end{Th} Voir le théorème \\ref{t}.', 'Théorème 1: A\nVoir le théorème 1.'),
    ('Voir \\ref{s}.\\section{Un}\\section{Deux}\\label{s}', 'Voir 2.\n1 Un\n2 Deux'),
    ('\\begin{equation}\\label{e}x=1\\end{equation} D\'après \\eqref{e}.', "x=1 (1)\nD'après (1)."),
    ('Voir \\cite{b}.\\begin{thebibliography}{9}\\bibitem{a} A.\\bibitem{b} B.\\end{thebibliography}',
     'Voir [2].\nBibliographie\n[1] A.\n[2] B.'),
    # --- commandes personnalisées
    (r'\NewDocumentCommand{\pt}{s O{x} m}{\IfBooleanTF{#1}{E}{N}(#2,#3)}\pt{1} \pt*[y]{2}', 'N(x,1) E(y,2)'),
    (r'\NewDocumentCommand\g{m o}{#1\IfNoValueTF{#2}{}{/#2}}\g{a} \g{a}[b]', 'a a/b'),
    (r'\DeclarePairedDelimiter{\abs}{\lvert}{\rvert}$\abs{x}+\abs*{y}+\abs[\big]{z}$', '|x|+|y|+|z|'),
    (r'\def\paire(#1,#2){<#1;#2>}\paire(a,b)', '<a;b>'),
    (r'\newif\ifprof \proftrue \ifprof oui\else non\fi', 'oui'),
    (r'\newif\ifbrouillon \ifbrouillon oui\else non\fi', 'non'),
    (r'\newcommand\f[2][u]{#1#2}\f{v}\f[w]{v}', 'uvwv'),
    # --- listes personnalisées
    (r'\begin{enumerate}[label=\alph*)]\item A\item B\end{enumerate}', 'a) A\nb) B'),
    (r'\begin{enumerate}[a)]\item A\item B\end{enumerate}', 'a) A\nb) B'),
    (r'\begin{enumerate}[label=\textbf{(\roman*)},start=2]\item A\item B\end{enumerate}', '(ii) A\n(iii) B'),
    (r'\renewcommand{\labelenumi}{\Alph{enumi}.}\begin{enumerate}\item A\item B\end{enumerate}', 'A. A\nB. B'),
    (r'\begin{enumerate}\item A\end{enumerate}\begin{enumerate}[resume]\item B\end{enumerate}', '1. A\n2. B'),
    (r'\begin{enumerate}\setcounter{enumi}{4}\item A\end{enumerate}', '5. A'),
    # --- tableaux
    (r'\begin{tabular}{|l|l|l|}\hline x & \multicolumn{2}{|c|}{3}\\\cmidrule{1-2} a&b&c\\\end{tabular}', 'x|3|\na|b|c'),
    (r'\begin{tabular}{ll}\multirow{2}{*}{A}&b\\&c\end{tabular}', 'A|b\n|c'),
    (r'\begin{tikzpicture}\tkzTabInit{$x$/1,$f(x)$/1}{$-\infty$,$0$,$+\infty$}\tkzTabLine{,-,z,+,}\end{tikzpicture}',
     '[Tableau]\nx|-inf||0||+inf\nf(x)||-|0|+|'),
    # --- unités, chimie
    (r'\SI{3,5}{\kilo\metre\per\second}, \qty{9.81}{\metre\per\square\second}, \num{12000}, \ang{45}',
     '3,5 km/s, 9.81 m/s^2, 12000, 45°'),
    (r'\ce{H2O}, \ce{SO4^2-}, \ce{A + B -> C}', 'H2O, SO4^2-, A + B -> C'),
    # --- divers
    (r'\begin{frame}<1->{Titre}\pause \only<2>{A} \item<3> B\end{frame}', 'Titre\nA\n—B'),
    (r'\begin{block}{Idée}Texte\end{block}', 'Idée: Texte'),
    (r'\begin{tcolorbox}[title=Rappel, colback=red]Texte\end{tcolorbox}', 'Rappel: Texte'),
    (r"na\"{\i}ve, \^{\i}le, \oe uvre, <<~oui~>>", 'naïve, île, œuvre, «oui»'),
    (r'\input fichier_absent ok', 'ok'),
    (r'x\textsuperscript{2} H\textsubscript{2}O', 'x^2 H_2O'),
    (r'\begin{tabbing}a \= b \\ c \> d\end{tabbing}', 'a b\nc d'),
]

MD = [
    # deux encadrements collés par l'OCR ; deux-points avalé par la formule
    (r'$-1 \leq y \leq 3,0 \leq y^{2} \leq 9$', '-1<=y<=3, 0<=y^2<=9'),
    (r'$1 \leq 3,5 \leq 4$', '1<=3,5<=4'),
    (r'Sur $[-1,3]: f(x)=2 x \leq 0 \Longleftrightarrow x \leq 0$', 'Sur [-1,3]: f(x)=2x<=0 <=> x<=0'),
    (r'$f: E \rightarrow F$', 'f:E->F'),

    # double échappement (\\mathbb), puces OCR, tableau sans ligne vide après
    ('\\\\section\\*{Titre}\n\nSoit $x \\\\in \\\\mathbb{R}$, $\\\\frac{1}{2}$.', 'Titre\nSoit x in R, 1/2.'),
    ('\\begin{itemize}\n\\item[-] A\n\\end{itemize}', '—A'),
    ('A | B\n--- | ---\nv | f\nTexte sans barre\nC | D\n--- | ---\n1 | 2', 'A|B\nv|f\nTexte sans barre\nC|D\n1|2'),

    ('# Titre\n\nTexte **gras** *ital* `code_x`.', 'Titre\nTexte gras ital code_x.'),
    ('Titre\n=====\n\nSous\n---\nfin', 'Titre\nSous\nfin'),
    ('- a\n- b\n  - c\n- d', '—a\n—b\n•c\n—d'),
    ('3. a\n4. b', '3. a\n4. b'),
    ('- [x] fait\n- [ ] reste', '—(fait) fait\n—(à faire) reste'),
    ('| a | b |\n|---|:-:|\n| 1 | $x|y$ |\n| 2 \\| 3 | |', 'a|b\n1|x|y\n2 | 3|'),
    ('[site](http://a.fr "t") et <http://b.fr> et [r][1]\n\n[1]: http://c.fr', 'site (http://a.fr) et http://b.fr et r (http://c.fr)'),
    ('![une courbe](a.png)', '[Image: une courbe]'),
    ('```python\ndef f(x):\n    return x_1 % 2 # ok\n```', 'def f(x):\n    return x_1 % 2 # ok'),
    ('a[^1] b\n\n[^1]: La note.', 'a (note: La note.) b'),
    ('> cité\n> suite', 'Citation: cité suite'),
    ('> [!NOTE]\n> Attention.', 'Note: Attention.'),
    ('~~faux~~ ==vrai==', '(barré: faux) vrai'),
    ('Terme\n: Définition', '—(Terme): Définition'),
    ('---\ntitle: Mon cours\nauthor: X\n---\nTexte', 'Mon cours\nTexte'),
    ('a<br>b <sub>2</sub> <!-- c --> &eacute; &lt;', 'a\nb _2 é <'),
    ('<table><tr><td>a</td><td>b</td></tr><tr><td>c</td><td>d</td></tr></table>', 'a|b\nc|d'),
    ('50% de 5 $ et 10 $, #tag, a_b_c, {x}, --option, C:\\Users\\nom', '50% de 5 $ et 10 $, #tag, a_b_c, {x}, --option, C:\\Users\\nom'),
    ('Soit $x_1^2 * y * z$ et \\(a_b\\).', 'Soit x_1^2*y*z et a_b.'),
    ('On a\n$$\nx=\\frac{1}{2}\n$$\nDonc', 'On a x=1/2\nDonc'),
    ('\\[ x=1 \\]', 'x=1'),
    ('\\* pas une liste \\*', '* pas une liste *'),
    ('\\section*{L1 Analyse \\\\ EC 1}\n\nNB : ok', 'L1 Analyse\nEC 1\nNB: ok'),
    ('Barème sur 30\nRédaction : 2 points\nsuite', 'Barème sur 30\nRédaction: 2 points suite'),
    ('\\begin{itemize}\n\\item[a.] $x=1$\nSolution -\n\\item[b.] **gras**\n\\end{itemize}', 'a. x=1\nSolution -\nb. gras'),
    ('$[\\mathbf{1 , 5}] 2 z^{2}=0$', '[1,5] 2z^2=0'),
    ('Encadrement de $x y: x>0$', 'Encadrement de xy: x>0'),
    ('Ligne  \ndure\\\nfin', 'Ligne\ndure\nfin'),
    ('\\newcommand{\\R}{\\mathbb{R}}\n$x\\in\\R$', 'x in R'),
    ('::: warning\nTexte\n:::', 'Attention: Texte'),
    ('snake_case et 2*3*4', 'snake_case et 2*3*4'),
    ('$20,000 and $30,000', '$20,000 and $30,000'),
    ('```math\nx^{2}\n```', 'x^2'),
]


def verifier_fichiers():
    """Un .tex déjà purgé est rendu tel quel."""
    import tempfile
    from pathlib import Path
    from purgeur import convertir
    texte = 'Titre\nSoit x in R_+^* et A\\B.\n' + 'Une ligne\nAutre ligne\n' * 60
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'cours.tex'
        f.write_text(texte, encoding='utf-8')
        ok = convertir(f, BASE, PERSO)[0] == texte
        f.write_text(r'\section{A} $x\in\R$', encoding='utf-8')
        ok = ok and convertir(f, BASE, PERSO)[0] == '1 A\nx in R\n'
    print('fichiers déjà purgés :', 'réussi' if ok else 'ÉCHEC')
    return 0 if ok else 1


def verifier():
    echecs = verifier_fichiers()
    for liste, md in ((TEX, False), (MD, True)):
        for src, attendu in liste:
            try:
                obtenu = convertir_texte(src, BASE, PERSO, markdown=md).strip('\n')
            except Exception as e:
                obtenu = f'{type(e).__name__}: {e}'
            if obtenu != attendu:
                echecs += 1
                print(f'ÉCHEC {src!r}\n  attendu {attendu!r}\n  obtenu  {obtenu!r}')
    n = len(TEX) + len(MD) + 1
    print(f'{n - echecs}/{n} cas réussis')
    return echecs


if __name__ == '__main__':
    raise SystemExit(verifier() > 0)
