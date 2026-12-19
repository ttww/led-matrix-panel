# Text Ticker sources

**Wise sayings** includes 280 sayings in each of five UTF-8 text files.
The collection contains 120 literary excerpts, 130 original lines credited
to **AI** and 30 traditional proverbs (IDs 251–280). The proverbs use local
equivalents or translations and carry a generic credit in each language.

[Deutsch](../src/led_matrix/sayings/de.txt) · [English](../src/led_matrix/sayings/en.txt) · [Español](../src/led_matrix/sayings/es.txt) · [Français](../src/led_matrix/sayings/fr.txt) · [Italiano](../src/led_matrix/sayings/it.txt)

## Editing the catalogs

Open a file in [src/led_matrix/sayings](../src/led_matrix/sayings) with a text
editor. The first nonempty, non-comment line gives the checkbox label.
Blank lines and lines beginning with `#` are ignored.

- To add a saying to just one language, append `Credit | Text` on its own line.
- For translations, use `ID | Credit | Text` with the same ID in each language.
  Choose an unused ID such as `281` for a new saying. A translation can be
  added later. Each round draws an ID only once across all checked languages.
- To add a language, create a file such as `nl.txt` with `Nederlands` on the
  first line and at least one entry below it. The filename stem is the code
  stored in the layout. Choose a font that covers the characters you need.
- Keep each ID and each text unique within its file. Reserve `|` for field
  separators. Save as UTF-8 and restart the simulator to load the changes.
  For the panel, run `./copy_to_ledi.sh` and restart the receiver service.
  The copy script checks the catalogs before transfer and reports invalid
  entries with their file and line number.

## Literary sources

The author credit identifies the writer of the work, including when a
fictional character speaks the line. The ticker uses short excerpts with
modernized spelling and punctuation. Translations are adapted for the display.
The IDs below match the first field in the language files.

| ID | Author | Source |
| --- | --- | --- |
| 1 | Johann Wolfgang von Goethe | [Faust I, Prolog im Himmel](https://www.gutenberg.org/files/2229/2229-h/2229-h.htm) |
| 4 | Marie von Ebner-Eschenbach | [Aphorismen](https://www.gutenberg.org/files/77889/77889-h/77889-h.htm) |
| 7 | Arthur Conan Doyle | [The Adventures of Sherlock Holmes](https://www.gutenberg.org/files/1661/1661-h/1661-h.htm) |
| 10 | William Shakespeare | [Hamlet, Act 2, Scene 2](https://www.folger.edu/explore/shakespeares-works/hamlet/read/2/2/) |
| 13 | William Shakespeare | [Hamlet I.3](https://www.folger.edu/explore/shakespeares-works/hamlet/read/1/3/) |
| 16 | Benjamin Franklin | [The Way to Wealth](https://www.gutenberg.org/cache/epub/20203/pg20203-images.html) |
| 19 | Jane Austen | [Emma](https://www.gutenberg.org/files/158/158-h/158-h.htm) |
| 21 | Oscar Wilde | [The Importance of Being Earnest](https://www.gutenberg.org/files/844/844-h/844-h.htm) |
| 24 | Friedrich Nietzsche | [Götzen-Dämmerung](https://www.gutenberg.org/cache/epub/7203/pg7203-images.html) |
| 27 | Alexander Pope | [An Essay on Criticism](https://www.gutenberg.org/cache/epub/7409/pg7409-images.html) |
| 30 | Henry David Thoreau | [Walden, Where I Lived, and What I Lived For](https://www.gutenberg.org/files/205/205-h/205-h.htm) |
| 33 | William Shakespeare | [As You Like It II.7](https://www.folger.edu/explore/shakespeares-works/as-you-like-it/read/2/7/) |
| 36 | Wilhelm Busch | [Max und Moritz](https://www.gutenberg.org/files/17161/17161-h/17161-h.htm) |
| 39 | Lewis Carroll | [Alice's Adventures in Wonderland](https://www.gutenberg.org/files/11/11-h/11-h.htm) |
| 41 | Immanuel Kant | [Beantwortung der Frage: Was ist Aufklärung?](https://de.wikisource.org/wiki/Beantwortung_der_Frage%3A_Was_ist_Aufkl%C3%A4rung%3F) |
| 44 | Heinrich Heine | [Deutschland. Ein Wintermärchen](https://www.gutenberg.org/cache/epub/6079/pg6079-images.html) |
| 47 | William Shakespeare | [Romeo and Juliet II.3](https://www.folger.edu/explore/shakespeares-works/romeo-and-juliet/read/2/3/) |
| 50 | Friedrich Schiller | [Wilhelm Tell, Act 3, Scene 1](https://de.wikisource.org/wiki/Seite%3ADe_Schiller_Wilhelm_Tell_104.jpg) |
| 53 | William Blake | [The Marriage of Heaven and Hell](https://www.gutenberg.org/files/45315/45315-h/45315-h.htm) |
| 56 | Alexandre Dumas | [The Count of Monte Cristo](https://www.gutenberg.org/files/1184/1184-h/1184-h.htm) |
| 59 | Charlotte Brontë | [Jane Eyre](https://www.gutenberg.org/files/1260/1260-h/1260-h.htm) |
| 61 | Ralph Waldo Emerson | [Essays, Circles](https://www.gutenberg.org/files/16643/16643-h/16643-h.htm) |
| 64 | William Shakespeare | [The Merchant of Venice II.7](https://www.folger.edu/explore/shakespeares-works/the-merchant-of-venice/read/2/7/) |
| 67 | Francis Bacon | [Essays](https://www.gutenberg.org/files/575/575-h/575-h.htm) |
| 70 | William Shakespeare | [The Tempest, Act 2, Scene 1](https://www.folger.edu/explore/shakespeares-works/the-tempest/read/2/1/) |
| 73 | Marie von Ebner-Eschenbach | [Aphorismen](https://www.gutenberg.org/files/77889/77889-h/77889-h.htm) |
| 76 | H. G. Wells | [The Time Machine](https://www.gutenberg.org/files/35/35-h/35-h.htm) |
| 79 | William Shakespeare | [King Lear I.1](https://www.folger.edu/explore/shakespeares-works/king-lear/read/1/1/) |
| 81 | Jane Austen | [Pride and Prejudice](https://www.gutenberg.org/files/1342/1342-h/1342-h.htm) |
| 84 | Charles Dickens | [A Christmas Carol](https://www.gutenberg.org/files/46/46-h/46-h.htm) |
| 87 | Benjamin Franklin | [The Way to Wealth](https://www.gutenberg.org/cache/epub/20203/pg20203-images.html) |
| 90 | Johann Wolfgang von Goethe | [Faust I, Studierzimmer](https://www.gutenberg.org/files/2229/2229-h/2229-h.htm) |
| 93 | William Shakespeare | [A Midsummer Night's Dream I.1](https://www.folger.edu/explore/shakespeares-works/a-midsummer-nights-dream/read/1/1/) |
| 96 | Arthur Conan Doyle | [The Adventures of Sherlock Holmes](https://www.gutenberg.org/files/1661/1661-h/1661-h.htm) |
| 99 | Friedrich Nietzsche | [Also sprach Zarathustra](https://www.gutenberg.org/files/7205/7205-h/7205-h.htm) |
| 101 | Henry David Thoreau | [Walden, Economy](https://www.gutenberg.org/files/205/205-h/205-h.htm) |
| 104 | Alexander Pope | [An Essay on Criticism](https://www.gutenberg.org/cache/epub/7409/pg7409-images.html) |
| 107 | William Shakespeare | [Hamlet I.5](https://www.folger.edu/explore/shakespeares-works/hamlet/read/1/5/) |
| 110 | Mark Twain | [The Adventures of Tom Sawyer, Chapter II](https://www.gutenberg.org/files/74/74-h/74-h.htm) |
| 113 | J. M. Barrie | [Peter Pan](https://www.gutenberg.org/files/16/16-h/16-h.htm) |
| 116 | Charlotte Brontë | [Jane Eyre](https://www.gutenberg.org/files/1260/1260-h/1260-h.htm) |
| 119 | Sun Tzu | [The Art of War](https://www.gutenberg.org/files/132/132-h/132-h.htm) |
| 121 | Friedrich Nietzsche | [Thus Spake Zarathustra, Prologue, section 5, translated by Thomas Common](https://www.gutenberg.org/files/1998/1998-h/1998-h.htm) |
| 124 | William Shakespeare | [Twelfth Night II.5](https://www.folger.edu/explore/shakespeares-works/twelfth-night/read/2/5/) |
| 127 | Arthur Conan Doyle | [A Study in Scarlet](https://www.gutenberg.org/files/244/244-h/244-h.htm) |
| 130 | Lewis Carroll | [Through the Looking-Glass, Chapter V](https://www.gutenberg.org/files/12/12-h/12-h.htm) |
| 133 | William Blake | [The Marriage of Heaven and Hell](https://www.gutenberg.org/files/45315/45315-h/45315-h.htm) |
| 136 | Jane Austen | [Emma](https://www.gutenberg.org/files/158/158-h/158-h.htm) |
| 139 | William Shakespeare | [Macbeth III.2](https://www.folger.edu/explore/shakespeares-works/macbeth/read/3/2/) |
| 141 | Oscar Wilde | [The Picture of Dorian Gray](https://www.gutenberg.org/files/174/174-h/174-h.htm) |
| 144 | Heinrich Heine | [Deutschland. Ein Wintermärchen](https://www.gutenberg.org/cache/epub/6079/pg6079-images.html) |
| 147 | Benjamin Franklin | [The Way to Wealth](https://www.gutenberg.org/cache/epub/20203/pg20203-images.html) |
| 150 | Ralph Waldo Emerson | [Essays, Self-Reliance](https://www.gutenberg.org/files/16643/16643-h/16643-h.htm) |
| 153 | William Shakespeare | [Hamlet I.3](https://www.folger.edu/explore/shakespeares-works/hamlet/read/1/3/) |
| 156 | Leo Tolstoy | [Anna Karenina](https://www.gutenberg.org/files/1399/1399-h/1399-h.htm) |
| 159 | Lewis Carroll | [Alice's Adventures in Wonderland](https://www.gutenberg.org/files/11/11-h/11-h.htm) |
| 161 | Johann Wolfgang von Goethe | [Faust I, Vor dem Tor](https://www.gutenberg.org/files/2229/2229-h/2229-h.htm) |
| 164 | Francis Bacon | [Essays](https://www.gutenberg.org/files/575/575-h/575-h.htm) |
| 167 | William Shakespeare | [Measure for Measure I.4](https://www.folger.edu/explore/shakespeares-works/measure-for-measure/read/1/4/) |
| 170 | Jane Austen | [Pride and Prejudice](https://www.gutenberg.org/files/1342/1342-h/1342-h.htm) |
| 173 | Marie von Ebner-Eschenbach | [Aphorismen](https://www.gutenberg.org/files/77889/77889-h/77889-h.htm) |
| 176 | Alexander Pope | [An Essay on Criticism](https://www.gutenberg.org/cache/epub/7409/pg7409-images.html) |
| 179 | Friedrich Nietzsche | [Götzen-Dämmerung](https://www.gutenberg.org/cache/epub/7203/pg7203-images.html) |
| 181 | Herman Melville | [Moby-Dick, Chapter 12](https://www.gutenberg.org/files/2701/2701-h/2701-h.htm) |
| 184 | William Shakespeare | [A Midsummer Night's Dream I.1](https://www.folger.edu/explore/shakespeares-works/a-midsummer-nights-dream/read/1/1/) |
| 187 | Charles Dickens | [A Christmas Carol](https://www.gutenberg.org/files/46/46-h/46-h.htm) |
| 190 | William Shakespeare | [Hamlet, Act 5, Scene 2](https://www.folger.edu/explore/shakespeares-works/hamlet/read/5/2/) |
| 193 | William Shakespeare | [The Tempest IV.1](https://www.folger.edu/explore/shakespeares-works/the-tempest/read/4/1/) |
| 196 | Jane Austen | [Sense and Sensibility](https://www.gutenberg.org/files/161/161-h/161-h.htm) |
| 199 | F. Scott Fitzgerald | [The Great Gatsby](https://www.gutenberg.org/files/64317/64317-h/64317-h.htm) |
| 201 | Lewis Carroll | [Through the Looking-Glass, Chapter V](https://www.gutenberg.org/files/12/12-h/12-h.htm) |
| 202 | Friedrich Schiller | [Wilhelm Tell, Act I](https://de.wikisource.org/wiki/Wilhelm_Tell/Erster_Aufzug) |
| 203 | Oscar Wilde | [Lady Windermere's Fan](https://www.gutenberg.org/files/790/790-h/790-h.htm) |
| 204 | Blaise Pascal | [Pensées](https://www.gutenberg.org/files/18269/18269-h/18269-h.htm) |
| 205 | L. Frank Baum | [The Wonderful Wizard of Oz](https://www.gutenberg.org/files/55/55-h/55-h.htm) |
| 206 | Friedrich Nietzsche | [Also sprach Zarathustra](https://www.gutenberg.org/files/7205/7205-h/7205-h.htm) |
| 207 | Arthur Conan Doyle | [The Hound of the Baskervilles](https://www.gutenberg.org/files/2852/2852-h/2852-h.htm) |
| 208 | Voltaire | [Candide](https://www.gutenberg.org/files/19942/19942-h/19942-h.htm) |
| 209 | William Shakespeare | [Twelfth Night I.1](https://www.folger.edu/explore/shakespeares-works/twelfth-night/read/1/1/) |
| 210 | Hermann Hesse | [Siddhartha, Govinda](https://www.gutenberg.org/files/2500/2500-h/2500-h.htm) |
| 211 | L. M. Montgomery | [Anne of Green Gables](https://www.gutenberg.org/files/45/45-h/45-h.htm) |
| 212 | Johann Wolfgang von Goethe | [Faust II, Chorus mysticus](https://de.wikisource.org/wiki/Seite%3AFaust_II_%28Goethe%29_343.jpg) |
| 213 | Miguel de Cervantes | [Don Quixote](https://www.gutenberg.org/files/996/996-h/996-h.htm) |
| 214 | Mary Shelley | [Frankenstein](https://www.gutenberg.org/files/84/84-h/84-h.htm) |
| 215 | Confucius | [The Analects, Book II](https://classics.mit.edu/Confucius/analects.1.1.html) |
| 216 | Friedrich Schiller | [Wilhelm Tell, Act III](https://de.wikisource.org/wiki/Wilhelm_Tell/Dritter_Aufzug) |
| 217 | Kahlil Gibran | [The Prophet](https://www.gutenberg.org/files/58585/58585-h/58585-h.htm) |
| 218 | Charles Dickens | [Great Expectations](https://www.gutenberg.org/files/1400/1400-h/1400-h.htm) |
| 219 | Louisa May Alcott | [Little Women](https://www.gutenberg.org/files/514/514-h/514-h.htm) |
| 220 | William Shakespeare | [King Lear I.4](https://www.folger.edu/explore/shakespeares-works/king-lear/read/1/4/) |
| 221 | Leo Tolstoy | [Anna Karenina](https://www.gutenberg.org/files/1399/1399-h/1399-h.htm) |
| 222 | Rainer Maria Rilke | [Archaïscher Torso Apollos](https://de.wikisource.org/wiki/Archa%C3%AFscher_Torso_Apollos) |
| 223 | Epictetus | [The Enchiridion, 43](https://classics.mit.edu/Epictetus/epicench.html) |
| 224 | Oscar Wilde | [An Ideal Husband](https://www.gutenberg.org/files/885/885-h/885-h.htm) |
| 225 | Rudyard Kipling | [The Jungle Book](https://www.gutenberg.org/files/236/236-h/236-h.htm) |
| 226 | Friedrich Schiller | [Wilhelm Tell, Act II](https://de.wikisource.org/wiki/Wilhelm_Tell/Zweiter_Aufzug) |
| 227 | Homer | [The Odyssey](https://www.gutenberg.org/files/1727/1727-h/1727-h.htm) |
| 228 | H. G. Wells | [The Time Machine](https://www.gutenberg.org/files/35/35-h/35-h.htm) |
| 229 | Aristotle | [Nicomachean Ethics, Book I](https://classics.mit.edu/Aristotle/nicomachaen.1.i.html) |
| 230 | William Shakespeare | [Hamlet II.2](https://www.folger.edu/explore/shakespeares-works/hamlet/read/2/2/) |
| 231 | Voltaire | [Candide](https://www.gutenberg.org/files/19942/19942-h/19942-h.htm) |
| 232 | Johann Wolfgang von Goethe | [Das Göttliche](https://de.wikisource.org/wiki/Das_G%C3%B6ttliche) |
| 233 | Arthur Conan Doyle | [The Sign of the Four](https://www.gutenberg.org/files/2097/2097-h/2097-h.htm) |
| 234 | Kahlil Gibran | [The Prophet](https://www.gutenberg.org/files/58585/58585-h/58585-h.htm) |
| 235 | Daniel Defoe | [Robinson Crusoe](https://www.gutenberg.org/files/521/521-h/521-h.htm) |
| 236 | William Shakespeare | [Twelfth Night I.5](https://www.folger.edu/explore/shakespeares-works/twelfth-night/read/1/5/) |
| 237 | Blaise Pascal | [Pensées](https://www.gutenberg.org/files/18269/18269-h/18269-h.htm) |
| 238 | L. Frank Baum | [The Wonderful Wizard of Oz](https://www.gutenberg.org/files/55/55-h/55-h.htm) |
| 239 | Friedrich Schiller | [Wilhelm Tell, Act IV](https://de.wikisource.org/wiki/Wilhelm_Tell/Vierter_Aufzug) |
| 240 | Marcus Aurelius | [Meditations, Book IV](https://classics.mit.edu/Antoninus/meditations.4.four.html) |
| 241 | Oscar Wilde | [Lady Windermere's Fan](https://www.gutenberg.org/files/790/790-h/790-h.htm) |
| 242 | Immanuel Kant | [Über Pädagogik](https://de.wikisource.org/wiki/%C3%9Cber_P%C3%A4dagogik) |
| 243 | Hermann Hesse | [Siddhartha, Govinda](https://www.gutenberg.org/files/2500/2500-h/2500-h.htm) |
| 244 | William Shakespeare | [The Merchant of Venice V.1](https://www.folger.edu/explore/shakespeares-works/the-merchant-of-venice/read/5/1/) |
| 245 | Michel de Montaigne | [Essays](https://www.gutenberg.org/files/3600/3600-h/3600-h.htm) |
| 246 | Johann Wolfgang von Goethe | [Faust I, Marthens Garten](https://de.wikisource.org/wiki/Seite%3AFaust_I_%28Goethe%29_229.jpg) |
| 247 | Sun Tzu | [The Art of War](https://www.gutenberg.org/files/132/132-h/132-h.htm) |
| 248 | Charles Dickens | [Great Expectations](https://www.gutenberg.org/files/1400/1400-h/1400-h.htm) |
| 249 | Plato | [Apology](https://classics.mit.edu/Plato/apology.html) |
| 250 | William Shakespeare | [As You Like It V.1](https://www.folger.edu/explore/shakespeares-works/as-you-like-it/read/5/1/) |
