# Purgeur LaTeX et Markdown vers texte

Le purgeur transforme un fichier de cours LaTeX (.tex, .ltx) ou Markdown (.md) en texte simple (.txt), lisible au lecteur d'écran. Il reprend la notation de tes propres fichiers txt de MPSI : formules écrites en ligne (n in N, sum_(k=0)^n, (n{k)), énoncés numérotés (Définition 1.3, Démo 1.3), listes avec tirets.

Il n'a besoin que de Python 3, sans aucune bibliothèque à installer.

## Démarrage rapide

Toutes les commandes se tapent dans un terminal ouvert dans le dossier du projet.

1. Convertir un fichier :
   `python purgeur.py "chemin\du\cours.tex"`
   Le résultat est écrit à côté, avec le même nom et l'extension .txt.
2. Lire le résultat sans rien écrire :
   `python purgeur.py "cours.tex" --ecran`
3. Convertir tout un dossier, sous-dossiers compris :
   `python purgeur.py "C:\mes cours"`
4. Choisir le nom du fichier de sortie :
   `python purgeur.py "cours.tex" -o "C:\sortie\cours.txt"`

Sans Python installé, remplace `python` par `uv run --no-project python`.

Pour un fichier Markdown, c'est la même commande avec un `.md`. Si `cours.tex` et `cours.md` sont dans le même dossier, le second donne `cours.md.txt`.

## Sécurité de tes fichiers

- Le purgeur ne remplace jamais un .txt qui existe déjà. Il affiche « Existe déjà, non remplacé » et passe au suivant. Tes txt corrigés à la main sont donc protégés.
- Pour remplacer volontairement, ajoute l'option `--ecraser`.
- Les fichiers .tex et .md ne sont jamais modifiés.

## Toutes les options

- `--ecran` : affiche le texte converti au lieu d'écrire un fichier.
- `-o FICHIER` ou `--sortie FICHIER` : nom du fichier de sortie, pour un seul fichier en entrée.
- `--ecraser` : autorise le remplacement des .txt existants.
- `--comparer` : pour chaque .tex qui a déjà un .txt, compare ton txt avec ce que produirait le purgeur, et affiche le pourcentage de lignes identiques. N'écrit rien.
- `--diff DOSSIER` : avec `--comparer`, écrit dans DOSSIER un fichier par cours qui liste les lignes différentes. Les lignes de ton txt commencent par un moins, celles du purgeur par un plus.
- `--option NOM=VALEUR` : change un réglage pour cette conversion seulement (voir « Réglages »). Peut être répété.
- `--perso FICHIER` : utilise un autre fichier de macros perso que `macros-perso.txt`.

## Les fichiers du projet

- `purgeur.py` : le programme.
- `lecteur_md.py` : la lecture du Markdown.
- `modules_latex.py` : les packages à syntaxe spéciale (siunitx, mhchem, physics, xparse, tkz-tab, beamer...).
- `regles.txt` : les règles de base, environ 3 200 lignes. Tu peux le lire et le modifier.
- `macros-perso.txt` : tes règles personnelles, prioritaires sur tout le reste. C'est le fichier à modifier en premier.
- `test_purgeur.py` : 46 tests d'origine. Il doit afficher « 46/46 cas réussis ».
- `test_nouveautes.py` : 125 tests des ajouts (maths, LaTeX personnalisable, Markdown). Il doit afficher « 125/125 cas réussis ».
- `ref/SOURCES.md` : les guides qui ont servi, avec leurs liens. Les PDF ne sont pas publiés dans le dépôt.

## Ce que produit la conversion

### Formules

- Le texte des formules est écrit en ligne. Les symboles deviennent des mots ou des signes simples :
  - `\in` donne `in`, `\notin` donne `notin`, `\subset` donne `subset`, `\cap` donne `inter` et `\cup` donne `U`.
  - `\forall` donne `forall` et `\exists` donne `exists`.
  - `\leq` donne `<=`, `\geq` donne `>=` et `\neq` donne `!=`.
  - `\rightarrow`, `\to` et `\mapsto` donnent `->`. `\Rightarrow` donne `=>` et `\Leftrightarrow` donne `<=>`.
  - `\infty` donne `inf`, `\emptyset` donne `{\}`, `\times` et `\cdot` donnent `×`, et `\circ` donne `°`.
- Les lettres grecques sont écrites en toutes lettres : alpha, phi, lambda.
- Les symboles courants deviennent des mots ou des signes ASCII (voir ci-dessus). Les milliers de symboles plus rares (toute la table unicode-math : `\otimes`, `\sqsubseteq`, `\oiiint`, flèches, opérateurs, formes) sont rendus par leur caractère Unicode, que NVDA lit par son nom. La couverture est donc complète : aucune commande de symbole standard n'est oubliée.
- `\N`, `\R`, `\mathbb{R}` et `\mathcal{P}` deviennent simplement N, R, P.
- Les indices et exposants de plusieurs caractères sont mis entre parenthèses : `N_(n+1)`, `e^(2x)`. Un seul caractère reste nu : `a_n`, `f^-1`, `a^+`.
- Les fractions s'écrivent avec une barre oblique, avec des parenthèses dès que la lecture serait ambiguë : `(x+1)/2`, `1/(2n)`, `sqrt(3)/(2sqrt(3))`, `cos(pi/6)`. Une fraction collée à un facteur est entourée : `(1/2)x`. L'option `fractions = compactes` revient à l'ancien style, `1/2n`.
- Les racines s'écrivent `sqrt(x)`, et `sqrt[3](x)` pour une racine cubique.
- Sommes, produits, intégrales et limites :
  - les bornes sont collées au symbole, puis il y a un espace : `sum_(k=0)^n a_k`, `int_0^1 f(t)dt`, `lim_(x->a) f(x)` ;
  - `\underset{x\to a}{\rightarrow}` donne `f(x)->l quand x->a`.
- Les noms de fonction sont collés à leur argument, comme dans tes txt : `xlnx`, `cosx`, `exp(t)`.
- `\overline{A}` donne `A_bar`, et `(A U B)_bar` pour plusieurs termes. `\vec{u}` donne `vec u`.
- Coefficient binomial, que ce soit `\binom{n}{k}` ou une pmatrix à deux lignes : `(n{k)`.
- Une matrice donne une ligne de texte par ligne de la matrice, avec les cellules séparées par des espaces. Par exemple, la matrice 3 7 sur 4 9 donne `(3 7` puis `4 9)`.
- Les systèmes et fonctions par cas (`cases`, ou `array` après `\left\{`) donnent `{ligne 1{ligne 2}`.
- Les alignements (`align*`, `eqnarray*`) mettent une ligne par équation. Une ligne qui commence par `&=` ou un autre signe de relation continue la précédente ; une nouvelle équation reste sur sa ligne.
- Après une virgule de premier niveau, il y a un espace (`forall x in R, exists y`), mais pas dans les intervalles ni les couples (`]a,b[`, `(x,y)`).

### Texte

- Les accents LaTeX sont convertis : `\'e` donne é et `\c{c}` donne ç.
- `\og` et `\fg` donnent des guillemets « ».
- Gras, italique, couleurs, tailles et espacements sont retirés, et le contenu est gardé.
- Les retours à la ligne du fichier source sont gardés après une fin de phrase (point, deux-points, point-virgule, point d'exclamation ou d'interrogation). Ailleurs, la phrase est recollée sur une seule ligne.
- Il n'y a pas de lignes vides dans le résultat.
- Les commentaires `%` sont supprimés.

### Structure

- Le titre `\title{- Chapitre 12- \\ Dénombrement}` donne deux lignes : `-Chapitre 12-` puis `Dénombrement`.
- Les sections sont numérotées `1 Titre` et les sous-sections `1.1 Titre`.
- Les énoncés partagent un compteur remis à zéro à chaque section : `Notation 1.1:`, `Lemme 1.2:`, `Définition 1.3 (Ensemble fini):`. Si le texte commence sur la même ligne que `\begin`, il reste sur la ligne du titre.
- Une démonstration reprend le numéro de l'énoncé précédent : `Démo 1.3:`.
- Encadrés : `\Rq{...}` donne `Remarque: ...`. Même principe pour `\Rqs`, `\exemple`, `\exemples` et `\Appl`.
- Listes :
  - `itemize` donne des tirets `—`, et `•` au deuxième niveau ;
  - `enumerate` donne `1.`, `2.`, puis `a.`, `b.` au deuxième niveau ;
  - `description` donne `—(Étiquette): texte` ;
  - un item avec étiquette, comme `\item[$\star$]`, donne `•(*)` ; si l'étiquette est déjà un numéro, comme `\item[a.]`, elle est écrite telle quelle : `a. texte` ;
  - les listes personnalisées (enumitem, `\labelenumi`, `[label=\alph*)]`, `[resume]`) gardent leur numérotation.
- Exercices de TD : `EXERCICE 1 (**) (Titre):`. Les exercices sont numérotés en continu. Dans un fichier qui contient des exercices, les sections ne sont pas numérotées.
- Devoirs : `\ex` donne `Exercice 1`, `\pb` donne `Problème 1`, `\q{...}` donne `1) ...` et `\sq{...}` donne `1a. ...`.
- Tableaux : une ligne par rangée, avec les cellules séparées par `|`.
- Figures : une figure TikZ est remplacée par `[Figure]` et une image par `[Image]`. Les notes de bas de page sont écrites entre parenthèses, après « (note: ».
- Les `\input{fichier}` et `\include{fichier}` sont lus et insérés.
- Version prof ou élève : le contenu de `\prof`, `\trou`, `\troup`, `\troud`, `\pr` et `\solution` est toujours gardé, même si le .tex est réglé en version élève. `\eleve` et `\pligne` sont supprimés. Pour changer ce choix, modifie ces lignes dans `macros-perso.txt`.

## Ajouter tes propres macros

C'est le cœur du projet. Ouvre `macros-perso.txt` dans le Bloc-notes : une règle par ligne, et les lignes qui commencent par `#` sont des commentaires.

### Méthode conseillée

1. Convertis ton fichier.
2. À la fin, le purgeur affiche « Commandes inconnues », avec chaque commande et son nombre d'apparitions, par exemple `\maMacro : 12 fois`.
3. Ajoute une ligne pour chacune dans `macros-perso.txt`.
4. Reconvertis. Si le .txt existe déjà, ajoute `--ecraser`, ou utilise `--ecran` pour vérifier d'abord.

### Les formats de règles de commande

- `\R = R` : la commande est remplacée par le texte.
- `\abs[1] = |#1|` : commande à un argument. Le chiffre entre crochets est le nombre d'arguments. `#1`, `#2`, et ainsi de suite, sont les arguments déjà convertis.
- `\norme[1] := \left\|#1\right\|` : avec `:=`, le remplacement est du LaTeX, converti ensuite. C'est pratique pour réutiliser une commande existante, par exemple `\bino[2] := \binom{#1}{#2}`.
- `mot \ssi = <=>` : le mot `mot` au début demande un espace de chaque côté du résultat, comme `in` ou `inter`.
- `fonction \ch = ch` : nom de fonction. Avec des bornes (`sup_(x in I)`), il est suivi d'un espace.
- `grand \somme = sum` : grand opérateur. Les bornes sont collées puis suivies d'un espace.
- `bloc \Attention = Attention` : encadré, qui donne `Attention: contenu` sur sa propre ligne.
- `\prof[1] =` : rien après le signe égal. La commande et son argument sont supprimés.

### Les codes spéciaux

- `{ESPACE}` : un espace. Les espaces en fin de ligne sont ignorés, d'où ce code.
- `{NL}` : un retour à la ligne.
- `#P1` : l'argument 1, mis entre parenthèses seulement s'il contient une opération. Par exemple `\overline[1] = #P1_bar` donne `A_bar` mais `(A U B)_bar`.

### Les formats de règles d'environnement

- `thm Def = Définition` : énoncé numéroté, qui partage le compteur des autres énoncés.
- `thm* remarque = Remarque` : énoncé sans numéro.
- `preuve demo = Démo` : démonstration, qui reprend le numéro de l'énoncé précédent.
- `exo exo = EXERCICE` : exercice, avec son propre compteur.
- `supprime tikzpicture = [Figure]` : l'environnement est remplacé par le texte. S'il n'y a rien après le signe égal, il disparaît.
- `transparent minipage = 1` : le contenu est gardé. Le chiffre indique combien d'arguments sauter après `\begin`, par exemple la largeur d'une minipage.
- `liste maliste = itemize` : liste. La valeur peut être `itemize`, `enumerate` ou `description`.
- `matrice pmatrix = ( )` : matrice, avec ses délimiteurs gauche et droit séparés par un espace.
- `maths monalign = bloc` : formule centrée. La valeur peut être `bloc`, `cases`, `array`, `inline` ou `colonnes`.
- `verbatim moncode` : le contenu est recopié tel quel.

### Qui gagne en cas de conflit

1. `macros-perso.txt` passe toujours en premier.
2. Ensuite viennent les définitions trouvées dans le fichier .tex lui-même : `\newcommand`, `\renewcommand`, `\def`, `\DeclareMathOperator`, `\newtheorem` et `\newenvironment`. Elles sont expansées automatiquement, avec arguments et argument optionnel.
3. En dernier vient `regles.txt`.

Par exemple, si un .tex définit `\prof` comme vide (version élève), la ligne `\prof[1] = #1` de ton fichier perso l'emporte, et le contenu est gardé.

## Markdown

Sont reconnus : titres, gras, italique, barré, listes et listes de tâches, citations, code, tableaux, liens, images, notes de bas de page, listes de définitions, encadrés (`> [!NOTE]`, `:::`, `!!!`), HTML simple, en-tête YAML, formules `$...$`, `$$...$$`, `\(...\)` et `\[...\]`. Le LaTeX mélangé au Markdown (sorties d'OCR) est converti aussi, même échappé deux fois (`\\mathbb`).

- Un titre donne sa ligne, sans dièse.
- `**gras**` donne `gras`, et `~~faux~~` donne `(barré: faux)`.
- `- [x] fait` donne `—(fait) fait`, et `- [ ] suite` donne `—(à faire) suite`.
- Un lien donne `texte (adresse)`, et une image `[Image: description]`.
- Une citation donne `Citation: ...`, et un encadré `Attention: ...`.
- Un tableau donne une ligne par rangée, avec des `|`.
- Le code est recopié tel quel.

## Réglages

Une ligne `option nom = valeur` dans `macros-perso.txt`, ou `--option nom=valeur` pour une seule conversion :

- `titres_numerotes` : `auto` (défaut), `oui` ou `non`.
- `suite_alignement` : `coller` (défaut) ou `ligne`, pour mettre chaque ligne d'un calcul sur sa ligne.
- `fractions` : `strictes` (défaut) ou `compactes`.
- `retours_md` : `majuscule` (défaut), `tous` ou `phrase`. Choisit quels retours à la ligne d'un paragraphe Markdown sont gardés.
- `puce1` et `puce2` : les puces, `—` et `•`.
- `separateur_tableau` : `|`.

Une ligne `condition prof = vrai` ou `condition prof = faux` choisit la branche gardée pour `\ifprof ... \else ... \fi`.

Autres formats de règles :

- `\nom[mom] = #2` : signature. `m` est un argument, `o` une option entre crochets à sauter.
- `dessin \rput[1] = #1` : saute d'abord les coordonnées `(0,1)`.
- `boite nom = title` : encadré dont le titre est dans l'option `title=`. Avec `{}`, le titre est le premier argument.
- `{JOINT}` : une espace seulement entre deux lettres ou chiffres.

## Régler le purgeur sur tes anciens txt

Pour voir où il diffère de tes conversions faites à la main, lance :

`python purgeur.py "dossier des cours" --comparer --diff "C:\diffs"`

Puis ouvre les fichiers de `C:\diffs`.

État au 28 décembre 2026, en lignes strictement identiques (une seule virgule de différence et toute la ligne compte comme fausse), 38,6 % en moyenne contre 35,6 % avant :
- chapitres 8 à 13 : de 63 % à 80 % ;
- chapitres 1 à 7 : de 33 % à 52 %. Ces txt ont été faits avec un ancien outil et un autre style.
- les TD : de 8 % à 34 %, car tes txt de TD contiennent aussi tes réponses et les corrigés.

Les écarts restants sont surtout des incohérences entre tes propres txt, que le purgeur ne copie volontairement pas :
- `\cdot` écrit parfois `.` et parfois `×` ;
- « Démo » ou « Preuve » ;
- « Corrolaire » ou « Corollaire » ;
- tes corrections de fautes et tes ajouts.

Pour changer un de ces choix, modifie la règle dans `macros-perso.txt`. Par exemple, `thm cor = Corrolaire` reprend ton ancienne orthographe.

## Limites connues

- Les figures TikZ et les graphiques ne sont pas décrits, seulement signalés par `[Figure]`.
- Les références croisées (`\ref`, `\eqref`, `\cref`) et les citations reçoivent le numéro calculé par le purgeur. Une référence vers un autre fichier est supprimée.
- Un code TeX très bas niveau (`\catcode`, `\csname`, macros qui se redéfinissent) n'est pas exécuté.
- Dans un .tex, une formule avec des `$` mal fermés est récupérée au paragraphe suivant.
- Le purgeur suit la notation de tes txt même quand elle est ambiguë. Par exemple, `inf` sert à la fois pour l'infini et pour la borne inférieure, et les fonctions sont collées (`cosx`).
- Les fichiers OneDrive qui ne sont pas téléchargés sur le disque ne peuvent pas être lus. Le purgeur l'indique (« Illisible ») et continue avec les autres.
